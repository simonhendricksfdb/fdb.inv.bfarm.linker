#!/usr/bin/env python3
"""Join and summarise the representative 2,360-record MedKnowledge assessment."""

from __future__ import annotations

import argparse
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any


DEFAULT_HYBRID = Path(
    "output/medknowledge_mapping/assessment/vector_retrieval/"
    "representative_2360/hybrid/"
    "medk_representative_2360_hybrid_rescored.jsonl"
)

DEFAULT_LLM_COHORT = Path(
    "output/medknowledge_mapping/assessment/llm_review/"
    "representative_2360/"
    "medk_representative_1530_llm_cohort.jsonl"
)

DEFAULT_LLM_RESULTS = Path(
    "output/medknowledge_mapping/assessment/llm_review/"
    "representative_2360/final_1530_results/"
    "medk_representative_1530_final_results.jsonl"
)

DEFAULT_OUTPUT_DIR = Path(
    "output/medknowledge_mapping/assessment/"
    "representative_2360_analysis"
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--hybrid",
        type=Path,
        default=DEFAULT_HYBRID,
    )
    parser.add_argument(
        "--llm-cohort",
        type=Path,
        default=DEFAULT_LLM_COHORT,
    )
    parser.add_argument(
        "--llm-results",
        type=Path,
        default=DEFAULT_LLM_RESULTS,
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
    )

    return parser.parse_args()


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    rows = []

    with path.open(encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            if not line.strip():
                continue

            try:
                row = json.loads(line)
            except json.JSONDecodeError as exc:
                raise SystemExit(
                    f"{path}: invalid JSON on line "
                    f"{line_number}: {exc}"
                ) from exc

            if not isinstance(row, dict):
                raise SystemExit(
                    f"{path}: line {line_number} is not an object"
                )

            rows.append(row)

    return rows


def index_unique(
    rows: list[dict[str, Any]],
    key: str,
    label: str,
) -> dict[str, dict[str, Any]]:
    indexed = {}

    for row in rows:
        value = str(row.get(key) or "").strip()

        if not value:
            raise SystemExit(
                f"{label}: row missing {key}"
            )

        if value in indexed:
            raise SystemExit(
                f"{label}: duplicate {key} {value}"
            )

        indexed[value] = row

    return indexed


def same_gcn(left: Any, right: Any) -> bool:
    if left is None or right is None:
        return left is None and right is None

    return str(left) == str(right)


def operational_tier(
    llm_result: dict[str, Any] | None,
    stable_baseline_high: bool,
) -> str:
    if stable_baseline_high:
        return "UNVALIDATED_BASELINE_HIGH"

    if llm_result is None:
        return "MISSING_LLM_RESULT"

    judgement = llm_result.get("judgement")
    confidence = llm_result.get("confidence")
    requires_review = bool(
        llm_result.get("requires_human_review")
    )

    if (
        judgement == "SELECT_CANDIDATE"
        and confidence == "HIGH"
        and not requires_review
    ):
        return "PROVISIONAL_STRAIGHT_THROUGH"

    if (
        judgement == "NO_SUITABLE_CANDIDATE"
        and confidence == "HIGH"
        and not requires_review
    ):
        return "PROVISIONAL_CONFIDENT_NO_LINK"

    if judgement in {
        "MULTIPLE_PLAUSIBLE_CANDIDATES",
        "HUMAN_REVIEW_REQUIRED",
        "INSUFFICIENT_SOURCE_EVIDENCE",
    }:
        return "SUBSTANTIVE_REVIEW"

    if requires_review:
        return "SUBSTANTIVE_REVIEW"

    return "REVIEW_LIGHT"


def write_jsonl(
    path: Path,
    rows: list[dict[str, Any]],
) -> None:
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(
                json.dumps(
                    row,
                    ensure_ascii=False,
                    separators=(",", ":"),
                )
                + "\n"
            )


def write_counter_csv(
    path: Path,
    counter: Counter,
    label: str,
) -> None:
    total = sum(counter.values())

    with path.open(
        "w",
        encoding="utf-8",
        newline="",
    ) as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=[
                label,
                "count",
                "percentage",
            ],
        )
        writer.writeheader()

        for value, count in counter.most_common():
            writer.writerow({
                label: value,
                "count": count,
                "percentage": round(
                    count / total * 100,
                    2,
                ) if total else 0,
            })


def main() -> int:
    args = parse_args()

    hybrid_rows = load_jsonl(args.hybrid)
    cohort_rows = load_jsonl(args.llm_cohort)
    llm_rows = load_jsonl(args.llm_results)

    if len(hybrid_rows) != 2360:
        raise SystemExit(
            f"Expected 2,360 hybrid rows, found "
            f"{len(hybrid_rows):,}"
        )

    if len(cohort_rows) != 1530:
        raise SystemExit(
            f"Expected 1,530 cohort rows, found "
            f"{len(cohort_rows):,}"
        )

    if len(llm_rows) != 1530:
        raise SystemExit(
            f"Expected 1,530 LLM rows, found "
            f"{len(llm_rows):,}"
        )

    hybrid_by_pzn = index_unique(
        hybrid_rows,
        "pzn",
        "hybrid",
    )
    cohort_by_pzn = index_unique(
        cohort_rows,
        "pzn",
        "LLM cohort",
    )
    llm_by_pzn = index_unique(
        llm_rows,
        "pzn",
        "LLM results",
    )

    if set(cohort_by_pzn) != set(llm_by_pzn):
        missing_results = sorted(
            set(cohort_by_pzn) - set(llm_by_pzn)
        )
        unexpected_results = sorted(
            set(llm_by_pzn) - set(cohort_by_pzn)
        )

        raise SystemExit(
            "LLM cohort/result mismatch:\n"
            f"Missing results: {missing_results[:20]}\n"
            f"Unexpected results: {unexpected_results[:20]}"
        )

    if not set(llm_by_pzn).issubset(hybrid_by_pzn):
        raise SystemExit(
            "Some LLM PZNs are absent from the "
            "2,360 hybrid population"
        )

    joined_rows = []

    for pzn, hybrid in hybrid_by_pzn.items():
        baseline_decision = hybrid.get(
            "baseline_top_decision"
        )
        hybrid_decision = hybrid.get("top_decision")

        baseline_gcn = hybrid.get(
            "baseline_rescored_top_gcn"
        )
        hybrid_gcn = hybrid.get(
            "rescored_top_gcn"
        )

        in_llm_cohort = pzn in llm_by_pzn

        stable_baseline_high = (
            not in_llm_cohort
            and baseline_decision
            == "HIGH_CONFIDENCE_CANDIDATE"
            and hybrid_decision
            == "HIGH_CONFIDENCE_CANDIDATE"
            and same_gcn(
                baseline_gcn,
                hybrid_gcn,
            )
        )

        llm = llm_by_pzn.get(pzn)

        row = {
            "pzn": pzn,
            "product_name": hybrid.get(
                "product_name"
            ),
            "assessment_cohort": hybrid.get(
                "assessment_cohort"
            ),
            "medicine_category": hybrid.get(
                "medicine_category"
            ),
            "non_conventional_gate": bool(
                hybrid.get("non_conventional_gate")
            ),
            "baseline_top_decision": baseline_decision,
            "baseline_top_gcn": baseline_gcn,
            "hybrid_top_decision": hybrid_decision,
            "hybrid_top_gcn": hybrid_gcn,
            "hybrid_changed_top": not same_gcn(
                baseline_gcn,
                hybrid_gcn,
            ),
            "hybrid_changed_decision": (
                baseline_decision != hybrid_decision
            ),
            "in_llm_cohort": in_llm_cohort,
            "stable_baseline_high": stable_baseline_high,
            "llm_review_id": (
                llm.get("review_id")
                if llm
                else None
            ),
            "llm_judgement": (
                llm.get("judgement")
                if llm
                else None
            ),
            "llm_confidence": (
                llm.get("confidence")
                if llm
                else None
            ),
            "llm_requires_human_review": (
                bool(llm.get("requires_human_review"))
                if llm
                else None
            ),
            "llm_selected_gcn": (
                llm.get("selected_gcn_seqno")
                if llm
                else None
            ),
            "llm_selected_candidate_origin": (
                llm.get("selected_candidate_origin")
                if llm
                else None
            ),
            "llm_agrees_with_baseline_top": (
                llm.get("agrees_with_baseline_top")
                if llm
                else None
            ),
            "llm_agrees_with_hybrid_top": (
                llm.get("agrees_with_hybrid_top")
                if llm
                else None
            ),
            "llm_prompt_tokens": (
                llm.get("prompt_tokens")
                if llm
                else None
            ),
            "llm_completion_tokens": (
                llm.get("completion_tokens")
                if llm
                else None
            ),
            "llm_total_tokens": (
                llm.get("token_used")
                if llm
                else None
            ),
            "operational_tier": operational_tier(
                llm,
                stable_baseline_high,
            ),
        }

        joined_rows.append(row)

    stable_high_count = sum(
        row["stable_baseline_high"]
        for row in joined_rows
    )

    if stable_high_count != 830:
        raise SystemExit(
            f"Expected 830 stable baseline-high rows, "
            f"found {stable_high_count}"
        )

    tier_counts = Counter(
        row["operational_tier"]
        for row in joined_rows
    )

    baseline_decisions = Counter(
        row["baseline_top_decision"]
        for row in joined_rows
    )

    hybrid_decisions = Counter(
        row["hybrid_top_decision"]
        for row in joined_rows
    )

    llm_judgements = Counter(
        row["llm_judgement"]
        for row in joined_rows
        if row["in_llm_cohort"]
    )

    assessment_cohorts = Counter(
        row["assessment_cohort"]
        for row in joined_rows
    )

    source_origins = Counter(
        row["llm_selected_candidate_origin"]
        for row in joined_rows
        if row["llm_selected_candidate_origin"]
    )

    token_values = [
        int(row["llm_total_tokens"])
        for row in joined_rows
        if row["llm_total_tokens"] is not None
    ]

    summary = {
        "population": {
            "total_records": len(joined_rows),
            "llm_reviewed_records": sum(
                row["in_llm_cohort"]
                for row in joined_rows
            ),
            "excluded_stable_baseline_high": (
                stable_high_count
            ),
            "non_conventional_gate_true": sum(
                row["non_conventional_gate"]
                for row in joined_rows
            ),
            "hybrid_top_changed": sum(
                row["hybrid_changed_top"]
                for row in joined_rows
            ),
            "hybrid_decision_changed": sum(
                row["hybrid_changed_decision"]
                for row in joined_rows
            ),
        },
        "operational_tiers": dict(tier_counts),
        "baseline_decisions": dict(baseline_decisions),
        "hybrid_decisions": dict(hybrid_decisions),
        "llm_judgements": dict(llm_judgements),
        "assessment_cohorts": dict(
            assessment_cohorts
        ),
        "llm_selected_candidate_origins": dict(
            source_origins
        ),
        "llm_tokens": {
            "total": sum(token_values),
            "mean_per_reviewed_record": round(
                sum(token_values) / len(token_values),
                2,
            ) if token_values else None,
            "minimum": min(token_values)
            if token_values else None,
            "maximum": max(token_values)
            if token_values else None,
        },
        "interpretation_caveats": [
            (
                "PROVISIONAL_STRAIGHT_THROUGH is not a "
                "validated automation rate."
            ),
            (
                "PROVISIONAL_CONFIDENT_NO_LINK may include "
                "appropriate abstention and retrieval failure."
            ),
            (
                "UNVALIDATED_BASELINE_HIGH requires sampled "
                "manual adjudication before automation claims."
            ),
        ],
    }

    args.output_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    joined_path = (
        args.output_dir
        / "medk_representative_2360_joined_assessment.jsonl"
    )
    summary_path = (
        args.output_dir
        / "medk_representative_2360_operational_summary.json"
    )
    tier_csv_path = (
        args.output_dir
        / "medk_representative_2360_operational_tiers.csv"
    )

    write_jsonl(joined_path, joined_rows)

    summary_path.write_text(
        json.dumps(
            summary,
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    write_counter_csv(
        tier_csv_path,
        tier_counts,
        "operational_tier",
    )

    print(f"Population:              {len(joined_rows):,}")
    print(f"LLM reviewed:            {len(llm_rows):,}")
    print(f"Stable baseline high:    {stable_high_count:,}")
    print(
        f"Hybrid top changed:      "
        f"{summary['population']['hybrid_top_changed']:,}"
    )
    print(
        f"Hybrid decision changed: "
        f"{summary['population']['hybrid_decision_changed']:,}"
    )

    print("\nOperational tiers:")
    for tier, count in tier_counts.most_common():
        percentage = count / len(joined_rows) * 100
        print(
            f"  {tier}: {count:,} "
            f"({percentage:.1f}%)"
        )

    print(f"\nJoined:  {joined_path}")
    print(f"Summary: {summary_path}")
    print(f"Tiers:   {tier_csv_path}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
