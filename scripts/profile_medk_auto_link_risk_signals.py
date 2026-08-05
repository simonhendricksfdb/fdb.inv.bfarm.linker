#!/usr/bin/env python3
"""Profile risk signals within proposed automatic MedKnowledge links."""

from __future__ import annotations

import csv
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any


INPUT = Path(
    "output/medknowledge_mapping/assessment/"
    "representative_2360_uplift_attribution/"
    "medk_representative_552_uplift_attribution.jsonl"
)

OUTPUT_DIR = Path(
    "output/medknowledge_mapping/assessment/"
    "representative_2360_auto_link_risk"
)

AUTO_LINK_TIERS = {
    "UNVALIDATED_BASELINE_HIGH",
    "PROVISIONAL_STRAIGHT_THROUGH",
}

SAFE_CONCLUSIONS = {
    "CONFIRMED_CORRECT_LINK",
}

REVIEW_CONCLUSIONS = {
    "CORRECT_BUT_REQUIRES_REVIEW",
    "INSUFFICIENT_EVIDENCE",
}

ERROR_CONCLUSIONS = {
    "INCORRECT_LINK",
    "INCORRECT_NO_LINK",
}

OUT_OF_SCOPE_CONCLUSIONS = {
    "OUT_OF_SCOPE_NON_CONVENTIONAL",
}

# Fields that are identifiers, text notes, outputs, or otherwise unsuitable
# as simple operational gate features.
EXCLUDED_FIELDS = {
    "pzn",
    "adjudicated_gcn",
    "adjudicated_gcn_notes",
    "adjudicated_candidate_source",
    "adjudicated_requires_review",
    "adjudicated_in_scope",
    "adjudicated_link_exists",
    "baseline_matches_adjudication",
    "hybrid_matches_adjudication",
    "llm_matches_adjudication",
    "reviewer_notes",
    "reviewer_overall_conclusion",
    "reviewer_confidence",
    "reviewer_ingredient",
    "reviewer_strength",
    "reviewer_dose_form",
    "reviewer_route",
    "review_source_file",
    "review_source_sheet",
    "review_imported_at_utc",
    "review_framework",
    "review_version",
    "review_tranche",
    "uplift_attribution",
    "product_name",
    "baseline_generic_name",
    "hybrid_generic_name",
    "llm_generic_name",
    "alternative_gcns",
    "sample_weight",
    "assessment_cohort",
    "review_source_file",
    "review_source_sheet",
    "review_imported_at_utc",
    "review_framework",
    "review_version",
    "review_tranche",
}


def normalise(value: Any) -> str:
    if value is None:
        return "MISSING"

    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"

    if isinstance(value, float) and value.is_integer():
        return str(int(value))

    text = str(value).strip()
    return text if text else "MISSING"


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []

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


def outcome_group(row: dict[str, Any]) -> str:
    conclusion = normalise(
        row.get("reviewer_overall_conclusion")
    )

    if conclusion in SAFE_CONCLUSIONS:
        return "SAFE_AUTO_LINK"

    if conclusion in REVIEW_CONCLUSIONS:
        return "NEEDS_REVIEW"

    if conclusion in ERROR_CONCLUSIONS:
        return "INCORRECT_LINK"

    if conclusion in OUT_OF_SCOPE_CONCLUSIONS:
        return "OUT_OF_SCOPE"

    return "OTHER"


def is_scalar(value: Any) -> bool:
    return not isinstance(value, (list, dict, tuple, set))


def percentage(
    numerator: float,
    denominator: float,
) -> float:
    if denominator == 0:
        return 0.0

    return round(numerator / denominator * 100, 2)


def main() -> int:
    rows = load_jsonl(INPUT)

    auto_rows = [
        row
        for row in rows
        if normalise(row.get("operational_tier"))
        in AUTO_LINK_TIERS
    ]

    if len(auto_rows) != 300:
        raise SystemExit(
            f"Expected 300 reviewed automatic-link rows, "
            f"found {len(auto_rows)}"
        )

    outcome_counts = Counter(
        outcome_group(row)
        for row in auto_rows
    )

    print(f"Reviewed automatic-link records: {len(auto_rows)}")
    print("\nObserved outcomes:")

    for outcome, count in outcome_counts.most_common():
        print(
            f"  {outcome}: {count} "
            f"({percentage(count, len(auto_rows)):.2f}%)"
        )

    all_keys = sorted({
        key
        for row in auto_rows
        for key, value in row.items()
        if key not in EXCLUDED_FIELDS
        and is_scalar(value)
    })

    feature_rows: list[dict[str, Any]] = []
    feature_summaries: list[dict[str, Any]] = []

    for field in all_keys:
        value_counts = Counter(
            normalise(row.get(field))
            for row in auto_rows
        )

        # Very high-cardinality fields are not useful as simple rules.
        if len(value_counts) > 30:
            continue

        grouped: dict[str, Counter] = defaultdict(Counter)

        for row in auto_rows:
            value = normalise(row.get(field))
            grouped[value][outcome_group(row)] += 1

        field_total = sum(
            sum(counts.values())
            for counts in grouped.values()
        )

        unsafe_rates = []

        for value, counts in grouped.items():
            total = sum(counts.values())
            safe = counts["SAFE_AUTO_LINK"]
            review = counts["NEEDS_REVIEW"]
            incorrect = counts["INCORRECT_LINK"]
            out_of_scope = counts["OUT_OF_SCOPE"]

            unsafe = (
                review
                + incorrect
                + out_of_scope
                + counts["OTHER"]
            )

            unsafe_rate = percentage(unsafe, total)
            wrong_link_rate = percentage(
                incorrect,
                total,
            )

            feature_rows.append({
                "feature": field,
                "value": value,
                "sample_count": total,
                "sample_share_percent": percentage(
                    total,
                    field_total,
                ),
                "safe_auto_link_count": safe,
                "needs_review_count": review,
                "incorrect_link_count": incorrect,
                "out_of_scope_count": out_of_scope,
                "unsafe_count": unsafe,
                "safe_precision_percent": percentage(
                    safe,
                    total,
                ),
                "unsafe_rate_percent": unsafe_rate,
                "wrong_link_rate_percent": wrong_link_rate,
            })

            if total >= 5:
                unsafe_rates.append(
                    (
                        unsafe_rate,
                        wrong_link_rate,
                        total,
                        value,
                    )
                )

        if not unsafe_rates:
            continue

        highest_unsafe = max(unsafe_rates)
        lowest_unsafe = min(unsafe_rates)

        feature_summaries.append({
            "feature": field,
            "distinct_values": len(grouped),
            "highest_unsafe_value": highest_unsafe[3],
            "highest_unsafe_rate_percent": highest_unsafe[0],
            "highest_wrong_link_rate_percent": highest_unsafe[1],
            "highest_unsafe_sample_count": highest_unsafe[2],
            "lowest_unsafe_value": lowest_unsafe[3],
            "lowest_unsafe_rate_percent": lowest_unsafe[0],
            "unsafe_rate_spread_points": round(
                highest_unsafe[0]
                - lowest_unsafe[0],
                2,
            ),
        })

    feature_rows.sort(
        key=lambda row: (
            -float(row["unsafe_rate_percent"]),
            -int(row["sample_count"]),
            str(row["feature"]),
        )
    )

    feature_summaries.sort(
        key=lambda row: (
            -float(row["unsafe_rate_spread_points"]),
            -float(row["highest_wrong_link_rate_percent"]),
            str(row["feature"]),
        )
    )

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    detail_path = (
        OUTPUT_DIR
        / "medk_auto_link_feature_value_risk.csv"
    )

    summary_path = (
        OUTPUT_DIR
        / "medk_auto_link_feature_risk_summary.csv"
    )

    records_path = (
        OUTPUT_DIR
        / "medk_auto_link_reviewed_records.csv"
    )

    with detail_path.open(
        "w",
        encoding="utf-8",
        newline="",
    ) as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=list(feature_rows[0]),
        )
        writer.writeheader()
        writer.writerows(feature_rows)

    with summary_path.open(
        "w",
        encoding="utf-8",
        newline="",
    ) as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=list(feature_summaries[0]),
        )
        writer.writeheader()
        writer.writerows(feature_summaries)

    record_fields = [
        "pzn",
        "operational_tier",
        "reviewer_overall_conclusion",
        "outcome_group",
        "baseline_decision",
        "hybrid_decision",
        "baseline_gcn",
        "hybrid_gcn",
        "llm_selected_gcn",
        "hybrid_origin",
        "llm_candidate_origin",
        "llm_judgement",
        "llm_confidence",
        "baseline_matches_adjudication",
        "hybrid_matches_adjudication",
        "llm_matches_adjudication",
    ]

    with records_path.open(
        "w",
        encoding="utf-8",
        newline="",
    ) as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=record_fields,
            extrasaction="ignore",
        )
        writer.writeheader()

        for row in auto_rows:
            output = dict(row)
            output["outcome_group"] = outcome_group(row)
            writer.writerow(output)

    print("\nTop feature/value risk signals "
          "(minimum five reviewed records):")

    shown = 0

    for row in feature_rows:
        if int(row["sample_count"]) < 5:
            continue

        print(
            f"  {row['feature']}={row['value']}: "
            f"n={row['sample_count']}, "
            f"unsafe={row['unsafe_rate_percent']:.2f}%, "
            f"wrong-link={row['wrong_link_rate_percent']:.2f}%"
        )

        shown += 1
        if shown >= 25:
            break

    print("\nFeatures with the greatest risk separation:")

    for row in feature_summaries[:20]:
        print(
            f"  {row['feature']}: "
            f"highest={row['highest_unsafe_value']} "
            f"({row['highest_unsafe_rate_percent']:.2f}% unsafe), "
            f"spread={row['unsafe_rate_spread_points']:.2f} points"
        )

    print(f"\nFeature details: {detail_path}")
    print(f"Feature summary: {summary_path}")
    print(f"Reviewed rows:   {records_path}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
