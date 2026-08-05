#!/usr/bin/env python3

from __future__ import annotations

import csv
import json
from collections import Counter
from pathlib import Path


BASELINE_SOURCE = Path(
    "output/medknowledge_mapping/assessment/analysis/"
    "medk_assessment_2360_rescored_with_cohort.jsonl"
)

HYBRID_SOURCE = Path(
    "output/medknowledge_mapping/assessment/vector_retrieval/"
    "conventional_300/hybrid/"
    "medk_conventional_300_hybrid_rescored.jsonl"
)

COHORT_SOURCE = Path(
    "output/medknowledge_mapping/assessment/vector_retrieval/"
    "conventional_300/medk_conventional_300_queries.jsonl"
)

OUTPUT_DIR = Path(
    "output/medknowledge_mapping/assessment/vector_retrieval/"
    "conventional_300/analysis"
)

SUMMARY_OUTPUT = OUTPUT_DIR / "medk_conventional_300_transition_summary.json"

CHANGED_OUTPUT = OUTPUT_DIR / "medk_conventional_300_changed_candidates.csv"

IMPROVED_OUTPUT = OUTPUT_DIR / "medk_conventional_300_improved_candidates.csv"


DECISION_RANK = {
    "NO_PLAUSIBLE_MATCH": 0,
    "LOW_PLAUSIBILITY": 1,
    "REVIEW_COMPLEX_FORMULATION": 2,
    "REVIEW_MULTIPART_FORMULATION": 2,
    "REVIEW_MISSING_OR_PARTIAL_STRENGTH": 2,
    "REVIEW_REQUIRED": 3,
    "HIGH_CONFIDENCE_CANDIDATE": 4,
}


def load_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        raise SystemExit(f"File not found: {path}")

    records = []

    with path.open(encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            if not line.strip():
                continue

            try:
                records.append(json.loads(line))
            except json.JSONDecodeError as exc:
                raise SystemExit(
                    f"Invalid JSON in {path} line {line_number}: {exc}"
                ) from exc

    return records


def first_value(record: dict, *keys: str):
    for key in keys:
        value = record.get(key)
        if value not in (None, "", [], {}):
            return value
    return None


def normalise_pzn(value) -> str:
    text = str(value or "").strip()
    return text.zfill(8) if text.isdigit() else text


def top_candidate(record: dict) -> dict:
    candidates = (
        record.get("rescored_candidates")
        or record.get("candidates")
        or record.get("ranked_candidates")
        or []
    )

    if candidates:
        return candidates[0]

    return record


def extract(record: dict) -> dict:
    candidate = top_candidate(record)

    return {
        "pzn": normalise_pzn(
            first_value(record, "pzn", "PZN", "source_pzn")
        ),
        "product_name": first_value(
            record,
            "product_name",
            "source_product_name",
            "arzneimittelname",
            "medicine_name",
        ),
        "decision": first_value(
            record,
            "top_decision",
            "decision",
            "final_decision",
            "match_decision",
        ),
        "gcn": first_value(
            record,
            "rescored_top_gcn",
            "baseline_rescored_top_gcn",
            "top_gcn",
        )
        or first_value(
            candidate,
            "gcn_seqno",
            "gcn",
            "candidate_gcn",
            "medknowledge_gcn",
        ),
        "candidate_name": first_value(
            candidate,
            "generic_name",
            "candidate_name",
            "name",
            "medknowledge_name",
            "description",
        ),
        "score": first_value(
            candidate,
            "overall_score",
            "final_score",
            "score",
            "rescored_score",
            "top_score",
        ),
        "vector_rank": first_value(
            candidate,
            "vector_rank",
            "retrieval_rank",
        ),
        "vector_similarity": first_value(
            candidate,
            "vector_similarity",
            "similarity",
            "retrieval_similarity",
        ),
    }


def write_csv(path: Path, rows: list[dict]) -> None:
    fieldnames = [
        "pzn",
        "product_name",
        "baseline_decision",
        "baseline_gcn",
        "baseline_candidate",
        "baseline_score",
        "hybrid_decision",
        "hybrid_gcn",
        "hybrid_candidate",
        "hybrid_score",
        "vector_rank",
        "vector_similarity",
        "transition",
        "outcome_change",
    ]

    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def main() -> int:
    cohort_records = load_jsonl(COHORT_SOURCE)
    baseline_records = load_jsonl(BASELINE_SOURCE)
    hybrid_records = load_jsonl(HYBRID_SOURCE)

    cohort_pzns = {
        normalise_pzn(record.get("pzn"))
        for record in cohort_records
    }

    baseline_by_pzn = {
        item["pzn"]: item
        for item in map(extract, baseline_records)
        if item["pzn"] in cohort_pzns
    }

    hybrid_by_pzn = {
        item["pzn"]: item
        for item in map(extract, hybrid_records)
    }

    missing_baseline = sorted(cohort_pzns - baseline_by_pzn.keys())
    missing_hybrid = sorted(cohort_pzns - hybrid_by_pzn.keys())

    if missing_baseline:
        raise SystemExit(
            f"Missing {len(missing_baseline)} baseline records: "
            f"{missing_baseline[:10]}"
        )

    if missing_hybrid:
        raise SystemExit(
            f"Missing {len(missing_hybrid)} hybrid records: "
            f"{missing_hybrid[:10]}"
        )

    rows = []
    transition_counts = Counter()
    outcome_counts = Counter()

    for pzn in sorted(cohort_pzns):
        baseline = baseline_by_pzn[pzn]
        hybrid = hybrid_by_pzn[pzn]

        baseline_decision = baseline["decision"]
        hybrid_decision = hybrid["decision"]

        transition = f"{baseline_decision} -> {hybrid_decision}"

        baseline_rank = DECISION_RANK.get(baseline_decision, -1)
        hybrid_rank = DECISION_RANK.get(hybrid_decision, -1)

        if hybrid_rank > baseline_rank:
            outcome_change = "IMPROVED"
        elif hybrid_rank < baseline_rank:
            outcome_change = "REGRESSED"
        elif str(baseline["gcn"]) != str(hybrid["gcn"]):
            outcome_change = "SAME_DECISION_NEW_GCN"
        else:
            outcome_change = "UNCHANGED"

        transition_counts[transition] += 1
        outcome_counts[outcome_change] += 1

        rows.append(
            {
                "pzn": pzn,
                "product_name": (
                    hybrid["product_name"]
                    or baseline["product_name"]
                ),
                "baseline_decision": baseline_decision,
                "baseline_gcn": baseline["gcn"],
                "baseline_candidate": baseline["candidate_name"],
                "baseline_score": baseline["score"],
                "hybrid_decision": hybrid_decision,
                "hybrid_gcn": hybrid["gcn"],
                "hybrid_candidate": hybrid["candidate_name"],
                "hybrid_score": hybrid["score"],
                "vector_rank": hybrid["vector_rank"],
                "vector_similarity": hybrid["vector_similarity"],
                "transition": transition,
                "outcome_change": outcome_change,
            }
        )

    if len(rows) != 300:
        raise SystemExit(
            f"Expected 300 comparison rows, found {len(rows)}."
        )

    changed_rows = [
        row
        for row in rows
        if row["outcome_change"] != "UNCHANGED"
    ]

    improved_rows = [
        row
        for row in rows
        if row["outcome_change"] == "IMPROVED"
    ]

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    write_csv(CHANGED_OUTPUT, changed_rows)
    write_csv(IMPROVED_OUTPUT, improved_rows)

    summary = {
        "records": len(rows),
        "outcome_counts": dict(outcome_counts),
        "transition_counts": dict(
            sorted(transition_counts.items())
        ),
        "top_candidate_changed": sum(
            row["baseline_gcn"] != row["hybrid_gcn"]
            for row in rows
        ),
        "reviewable_or_high_confidence": sum(
            row["hybrid_decision"]
            in {
                "REVIEW_REQUIRED",
                "REVIEW_MISSING_OR_PARTIAL_STRENGTH",
                "HIGH_CONFIDENCE_CANDIDATE",
            }
            for row in rows
        ),
        "changed_output": str(CHANGED_OUTPUT),
        "improved_output": str(IMPROVED_OUTPUT),
    }

    SUMMARY_OUTPUT.write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    print("=== CONVENTIONAL 300 HYBRID ANALYSIS ===")
    print(f"Records:                  {len(rows)}")
    print(f"Improved:                 {outcome_counts['IMPROVED']}")
    print(f"Regressed:                {outcome_counts['REGRESSED']}")
    print(
        "Same decision, new GCN:  "
        f"{outcome_counts['SAME_DECISION_NEW_GCN']}"
    )
    print(f"Unchanged:                {outcome_counts['UNCHANGED']}")
    print()
    print("=== TRANSITIONS ===")

    for transition, count in sorted(transition_counts.items()):
        print(f"{transition:<65} {count:>4}")

    print()
    print(f"Summary:   {SUMMARY_OUTPUT}")
    print(f"Changed:   {CHANGED_OUTPUT}")
    print(f"Improved:  {IMPROVED_OUTPUT}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
