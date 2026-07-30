#!/usr/bin/env python3
"""Attribute validated MedKnowledge outcomes across baseline, hybrid and LLM stages."""

from __future__ import annotations

import csv
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any


INPUT = Path(
    "output/medknowledge_mapping/assessment/"
    "representative_2360_validation/master/"
    "medk_representative_2360_master_adjudication_with_gcn.jsonl"
)

OUTPUT_DIR = Path(
    "output/medknowledge_mapping/assessment/"
    "representative_2360_uplift_attribution"
)


def normalise(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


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
                    f"{path}: invalid JSON on line {line_number}: {exc}"
                ) from exc

            rows.append(row)

    return rows


def classify(row: dict[str, Any]) -> str:
    conclusion = normalise(
        row.get("reviewer_overall_conclusion")
    )

    adjudicated = normalise(row.get("adjudicated_gcn"))
    baseline = normalise(row.get("baseline_gcn"))
    hybrid = normalise(row.get("hybrid_gcn"))
    llm = normalise(row.get("llm_selected_gcn"))

    llm_judgement = normalise(row.get("llm_judgement"))
    llm_origin = normalise(row.get("llm_candidate_origin"))
    hybrid_origin = normalise(row.get("hybrid_origin"))

    if conclusion == "OUT_OF_SCOPE_NON_CONVENTIONAL":
        if llm_judgement == "NO_SUITABLE_CANDIDATE":
            return "LLM_CORRECT_SCOPE_ABSTENTION"
        return "OUT_OF_SCOPE_NOT_CORRECTLY_ABSTAINED"

    if conclusion == "CONFIRMED_CORRECT_NO_LINK":
        if llm_judgement == "NO_SUITABLE_CANDIDATE":
            return "LLM_CORRECT_NO_LINK_ABSTENTION"
        return "CORRECT_NO_LINK_NOT_CORRECTLY_ABSTAINED"

    if conclusion == "INSUFFICIENT_EVIDENCE":
        return "UNRESOLVED_INSUFFICIENT_EVIDENCE"

    if conclusion in {"INCORRECT_LINK", "INCORRECT_NO_LINK"}:
        return "RESIDUAL_ERROR"

    if conclusion not in {
        "CONFIRMED_CORRECT_LINK",
        "CORRECT_BUT_REQUIRES_REVIEW",
    }:
        return "UNCLASSIFIED"

    if not adjudicated:
        return "LINK_POSITIVE_UNRESOLVED_GCN"

    baseline_correct = baseline == adjudicated
    hybrid_correct = hybrid == adjudicated
    llm_correct = llm == adjudicated

    llm_evaluated = bool(
        llm
        or llm_judgement
    )

    if baseline_correct and hybrid_correct and llm_correct:
        return "BASELINE_SUFFICIENT_LLM_CONFIRMATION"

    if baseline_correct and hybrid_correct and not llm_evaluated:
        return "BASELINE_HYBRID_SUFFICIENT_LLM_NOT_EVALUATED"

    if (
        baseline_correct
        and hybrid_correct
        and llm_evaluated
        and not llm_correct
    ):
        return "LLM_OVERRULED_CORRECT_BASELINE_HYBRID"

    if baseline_correct and not hybrid_correct and llm_correct:
        return "HYBRID_REGRESSION_LLM_RECOVERY"

    if baseline_correct and not hybrid_correct and not llm_correct:
        return "HYBRID_AND_LLM_REGRESSION_FROM_BASELINE"

    if not baseline_correct and hybrid_correct and llm_correct:
        if hybrid_origin == "VECTOR_ONLY":
            return "VECTOR_RETRIEVAL_HYBRID_UPLIFT_LLM_CONFIRMATION"
        return "HYBRID_RESCORING_UPLIFT_LLM_CONFIRMATION"

    if not baseline_correct and hybrid_correct and not llm_correct:
        if hybrid_origin == "VECTOR_ONLY":
            return "VECTOR_RETRIEVAL_HYBRID_UPLIFT_LLM_OVERRULE"
        return "HYBRID_RESCORING_UPLIFT_LLM_OVERRULE"

    if not baseline_correct and not hybrid_correct and llm_correct:
        if llm_origin == "VECTOR_ONLY":
            return "VECTOR_RETRIEVAL_LLM_SELECTION_UPLIFT"
        return "LLM_SELECTION_UPLIFT_FROM_AVAILABLE_CANDIDATE"

    if (
        conclusion == "CORRECT_BUT_REQUIRES_REVIEW"
        and llm_judgement in {
            "MULTIPLE_PLAUSIBLE_CANDIDATES",
            "HUMAN_REVIEW_REQUIRED",
            "INSUFFICIENT_SOURCE_EVIDENCE",
        }
    ):
        return "LLM_CORRECT_REVIEW_ROUTING"

    return "NO_STAGE_SELECTED_ADJUDICATED_GCN"


def main() -> int:
    rows = load_jsonl(INPUT)

    if len(rows) != 552:
        raise SystemExit(
            f"Expected 552 rows, found {len(rows)}"
        )

    attributed = []
    counts = Counter()
    by_tier = defaultdict(Counter)
    by_baseline_decision = defaultdict(Counter)

    for row in rows:
        attribution = classify(row)

        output_row = dict(row)
        output_row["uplift_attribution"] = attribution
        output_row["baseline_matches_adjudication"] = (
            normalise(row.get("baseline_gcn"))
            == normalise(row.get("adjudicated_gcn"))
            and bool(normalise(row.get("adjudicated_gcn")))
        )
        output_row["hybrid_matches_adjudication"] = (
            normalise(row.get("hybrid_gcn"))
            == normalise(row.get("adjudicated_gcn"))
            and bool(normalise(row.get("adjudicated_gcn")))
        )
        output_row["llm_matches_adjudication"] = (
            normalise(row.get("llm_selected_gcn"))
            == normalise(row.get("adjudicated_gcn"))
            and bool(normalise(row.get("adjudicated_gcn")))
        )

        attributed.append(output_row)
        counts[attribution] += 1

        tier = normalise(row.get("operational_tier"))
        baseline_decision = normalise(
            row.get("baseline_decision")
        )

        by_tier[tier][attribution] += 1
        by_baseline_decision[baseline_decision][attribution] += 1

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    jsonl_path = (
        OUTPUT_DIR
        / "medk_representative_552_uplift_attribution.jsonl"
    )
    summary_path = (
        OUTPUT_DIR
        / "medk_representative_552_uplift_summary.json"
    )
    tier_path = (
        OUTPUT_DIR
        / "medk_representative_552_uplift_by_tier.csv"
    )
    decision_path = (
        OUTPUT_DIR
        / "medk_representative_552_uplift_by_baseline_decision.csv"
    )

    with jsonl_path.open("w", encoding="utf-8") as handle:
        for row in attributed:
            handle.write(
                json.dumps(row, ensure_ascii=False) + "\n"
            )

    summary = {
        "validated_records": len(rows),
        "attribution_counts": dict(
            sorted(counts.items())
        ),
    }

    summary_path.write_text(
        json.dumps(summary, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    attribution_names = sorted(counts)

    def write_matrix(
        path: Path,
        matrix: dict[str, Counter],
        first_column: str,
    ) -> None:
        fieldnames = [
            first_column,
            "total",
            *attribution_names,
        ]

        with path.open(
            "w",
            encoding="utf-8",
            newline="",
        ) as handle:
            writer = csv.DictWriter(
                handle,
                fieldnames=fieldnames,
            )
            writer.writeheader()

            for group, group_counts in sorted(matrix.items()):
                output = {
                    first_column: group,
                    "total": sum(group_counts.values()),
                }
                output.update({
                    name: group_counts.get(name, 0)
                    for name in attribution_names
                })
                writer.writerow(output)

    write_matrix(
        tier_path,
        by_tier,
        "operational_tier",
    )
    write_matrix(
        decision_path,
        by_baseline_decision,
        "baseline_decision",
    )

    print(f"Validated records: {len(rows)}")

    print("\nUplift attribution:")
    for name, count in counts.most_common():
        print(f"  {name}: {count}")

    print(f"\nRecord attribution: {jsonl_path}")
    print(f"Summary:            {summary_path}")
    print(f"By tier:            {tier_path}")
    print(f"By baseline bin:    {decision_path}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
