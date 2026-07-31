#!/usr/bin/env python3
"""Build weighted routing confusion matrices and performance scorecards."""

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
    "representative_2360_routing_scorecard"
)

POPULATION_BY_TIER = {
    "PROVISIONAL_CONFIDENT_NO_LINK": 831,
    "PROVISIONAL_STRAIGHT_THROUGH": 470,
    "UNVALIDATED_BASELINE_HIGH": 830,
    "SUBSTANTIVE_REVIEW": 202,
    "REVIEW_LIGHT": 27,
}

SAMPLE_BY_TIER = {
    "PROVISIONAL_CONFIDENT_NO_LINK": 150,
    "PROVISIONAL_STRAIGHT_THROUGH": 150,
    "UNVALIDATED_BASELINE_HIGH": 150,
    "SUBSTANTIVE_REVIEW": 75,
    "REVIEW_LIGHT": 27,
}

AUTOMATIC_LINK_TIERS = {
    "UNVALIDATED_BASELINE_HIGH",
    "PROVISIONAL_STRAIGHT_THROUGH",
}

REVIEW_TIERS = {
    "REVIEW_LIGHT",
    "SUBSTANTIVE_REVIEW",
}

NO_LINK_TIER = "PROVISIONAL_CONFIDENT_NO_LINK"


def normalise(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip()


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


def predicted_operational_route(
    row: dict[str, Any],
) -> str:
    tier = normalise(row.get("operational_tier"))

    if tier in AUTOMATIC_LINK_TIERS:
        return "AUTO_LINK"

    if tier == NO_LINK_TIER:
        return "DO_NOT_LINK"

    if tier in REVIEW_TIERS:
        return "REVIEW"

    raise SystemExit(
        f"Unsupported operational tier: {tier!r}"
    )


def true_operational_route(
    row: dict[str, Any],
) -> str:
    conclusion = normalise(
        row.get("reviewer_overall_conclusion")
    )

    if conclusion == "CONFIRMED_CORRECT_LINK":
        return "AUTO_LINK"

    if conclusion in {
        "CONFIRMED_CORRECT_NO_LINK",
        "OUT_OF_SCOPE_NON_CONVENTIONAL",
    }:
        return "DO_NOT_LINK"

    if conclusion in {
        "CORRECT_BUT_REQUIRES_REVIEW",
        "INSUFFICIENT_EVIDENCE",
        "INCORRECT_LINK",
        "INCORRECT_NO_LINK",
    }:
        return "REVIEW"

    raise SystemExit(
        f"Unsupported conclusion: {conclusion!r}"
    )


def true_conventional_route(
    row: dict[str, Any],
) -> str:
    conclusion = normalise(
        row.get("reviewer_overall_conclusion")
    )

    if conclusion == "CONFIRMED_CORRECT_LINK":
        return "AUTO_LINK"

    if conclusion == "CONFIRMED_CORRECT_NO_LINK":
        return "AUTO_NO_LINK"

    if conclusion in {
        "CORRECT_BUT_REQUIRES_REVIEW",
        "INSUFFICIENT_EVIDENCE",
        "INCORRECT_LINK",
        "INCORRECT_NO_LINK",
    }:
        return "REVIEW"

    raise SystemExit(
        f"Unsupported conventional conclusion: "
        f"{conclusion!r}"
    )


def predicted_conventional_route(
    row: dict[str, Any],
) -> str:
    route = predicted_operational_route(row)

    if route == "DO_NOT_LINK":
        return "AUTO_NO_LINK"

    return route


def safe_divide(
    numerator: float,
    denominator: float,
) -> float:
    if denominator == 0:
        return 0.0
    return numerator / denominator


def percent(value: float) -> float:
    return round(value * 100, 2)


def build_scorecard(
    rows: list[dict[str, Any]],
    labels: list[str],
    true_function,
    predicted_function,
) -> dict[str, Any]:
    matrix: dict[str, Counter] = defaultdict(Counter)

    actual_support = Counter()
    predicted_support = Counter()

    total_weight = 0.0
    correct_weight = 0.0

    for row in rows:
        weight = float(row["sample_weight"])
        true_label = true_function(row)
        predicted_label = predicted_function(row)

        matrix[true_label][predicted_label] += weight
        actual_support[true_label] += weight
        predicted_support[predicted_label] += weight

        total_weight += weight

        if true_label == predicted_label:
            correct_weight += weight

    class_metrics = {}
    macro_precision = 0.0
    macro_recall = 0.0
    macro_f1 = 0.0
    weighted_f1 = 0.0

    for label in labels:
        true_positive = matrix[label][label]

        false_positive = (
            predicted_support[label]
            - true_positive
        )

        false_negative = (
            actual_support[label]
            - true_positive
        )

        true_negative = (
            total_weight
            - true_positive
            - false_positive
            - false_negative
        )

        precision_value = safe_divide(
            true_positive,
            true_positive + false_positive,
        )

        recall_value = safe_divide(
            true_positive,
            true_positive + false_negative,
        )

        f1_value = safe_divide(
            2 * precision_value * recall_value,
            precision_value + recall_value,
        )

        specificity_value = safe_divide(
            true_negative,
            true_negative + false_positive,
        )

        class_metrics[label] = {
            "true_positive": round(true_positive, 2),
            "false_positive": round(false_positive, 2),
            "false_negative": round(false_negative, 2),
            "true_negative": round(true_negative, 2),
            "actual_support": round(
                actual_support[label],
                2,
            ),
            "predicted_support": round(
                predicted_support[label],
                2,
            ),
            "precision": percent(precision_value),
            "recall": percent(recall_value),
            "f1": percent(f1_value),
            "specificity": percent(
                specificity_value
            ),
        }

        macro_precision += precision_value
        macro_recall += recall_value
        macro_f1 += f1_value

        weighted_f1 += (
            f1_value * actual_support[label]
        )

    label_count = len(labels)

    flattened_matrix = []

    for true_label in labels:
        for predicted_label in labels:
            flattened_matrix.append({
                "true_route": true_label,
                "predicted_route": predicted_label,
                "weighted_count": round(
                    matrix[true_label][predicted_label],
                    2,
                ),
                "population_percent": round(
                    safe_divide(
                        matrix[true_label][predicted_label],
                        total_weight,
                    )
                    * 100,
                    2,
                ),
            })

    return {
        "population_estimate": round(
            total_weight,
            2,
        ),
        "overall_accuracy": percent(
            safe_divide(
                correct_weight,
                total_weight,
            )
        ),
        "macro_precision": percent(
            macro_precision / label_count
        ),
        "macro_recall": percent(
            macro_recall / label_count
        ),
        "macro_f1": percent(
            macro_f1 / label_count
        ),
        "weighted_f1": percent(
            safe_divide(
                weighted_f1,
                total_weight,
            )
        ),
        "class_metrics": class_metrics,
        "confusion_matrix": flattened_matrix,
    }


def build_tier_diagnostics(
    rows: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(
        list
    )

    for row in rows:
        grouped[
            normalise(row.get("operational_tier"))
        ].append(row)

    diagnostics = []

    for tier in POPULATION_BY_TIER:
        tier_rows = grouped[tier]

        weighted_conclusions = Counter()

        for row in tier_rows:
            weighted_conclusions[
                normalise(
                    row.get(
                        "reviewer_overall_conclusion"
                    )
                )
            ] += float(row["sample_weight"])

        population = sum(
            weighted_conclusions.values()
        )

        confirmed_link = weighted_conclusions[
            "CONFIRMED_CORRECT_LINK"
        ]

        correct_but_review = weighted_conclusions[
            "CORRECT_BUT_REQUIRES_REVIEW"
        ]

        incorrect_link = weighted_conclusions[
            "INCORRECT_LINK"
        ]

        incorrect_no_link = weighted_conclusions[
            "INCORRECT_NO_LINK"
        ]

        correct_no_link = weighted_conclusions[
            "CONFIRMED_CORRECT_NO_LINK"
        ]

        out_of_scope = weighted_conclusions[
            "OUT_OF_SCOPE_NON_CONVENTIONAL"
        ]

        insufficient = weighted_conclusions[
            "INSUFFICIENT_EVIDENCE"
        ]

        safe_automatic_link_precision = (
            safe_divide(
                confirmed_link,
                population,
            )
            if tier in AUTOMATIC_LINK_TIERS
            else 0.0
        )

        wrong_link_rate = safe_divide(
            incorrect_link,
            population,
        )

        unsafe_for_straight_through = safe_divide(
            (
                correct_but_review
                + incorrect_link
                + incorrect_no_link
                + out_of_scope
                + insufficient
            ),
            population,
        )

        correct_do_not_link = (
            correct_no_link + out_of_scope
        )

        diagnostics.append({
            "operational_tier": tier,
            "population_estimate": round(
                population,
                2,
            ),
            "confirmed_correct_link": round(
                confirmed_link,
                2,
            ),
            "correct_but_requires_review": round(
                correct_but_review,
                2,
            ),
            "confirmed_correct_no_link": round(
                correct_no_link,
                2,
            ),
            "out_of_scope": round(
                out_of_scope,
                2,
            ),
            "insufficient_evidence": round(
                insufficient,
                2,
            ),
            "incorrect_link": round(
                incorrect_link,
                2,
            ),
            "incorrect_no_link": round(
                incorrect_no_link,
                2,
            ),
            "safe_automatic_link_precision": percent(
                safe_automatic_link_precision
            ),
            "wrong_link_rate": percent(
                wrong_link_rate
            ),
            "unsafe_for_straight_through_rate": (
                percent(
                    unsafe_for_straight_through
                )
            ),
            "correct_do_not_link_rate": percent(
                safe_divide(
                    correct_do_not_link,
                    population,
                )
            ),
        })

    return diagnostics


def write_matrix_csv(
    path: Path,
    scorecard: dict[str, Any],
) -> None:
    with path.open(
        "w",
        encoding="utf-8",
        newline="",
    ) as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=[
                "true_route",
                "predicted_route",
                "weighted_count",
                "population_percent",
            ],
        )
        writer.writeheader()
        writer.writerows(
            scorecard["confusion_matrix"]
        )


def write_metrics_csv(
    path: Path,
    scorecards: dict[str, dict[str, Any]],
) -> None:
    fieldnames = [
        "analysis_population",
        "class",
        "true_positive",
        "false_positive",
        "false_negative",
        "true_negative",
        "actual_support",
        "predicted_support",
        "precision",
        "recall",
        "f1",
        "specificity",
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

        for analysis_name, scorecard in scorecards.items():
            for class_name, metrics in (
                scorecard["class_metrics"].items()
            ):
                writer.writerow({
                    "analysis_population": (
                        analysis_name
                    ),
                    "class": class_name,
                    **metrics,
                })


def main() -> int:
    rows = load_jsonl(INPUT)

    if len(rows) != 552:
        raise SystemExit(
            f"Expected 552 rows, found {len(rows)}"
        )

    weights = {
        tier: (
            POPULATION_BY_TIER[tier]
            / SAMPLE_BY_TIER[tier]
        )
        for tier in POPULATION_BY_TIER
    }

    sample_counts = Counter(
        normalise(row.get("operational_tier"))
        for row in rows
    )

    if dict(sample_counts) != SAMPLE_BY_TIER:
        raise SystemExit(
            "Unexpected sample counts:\n"
            f"{dict(sample_counts)}"
        )

    weighted_rows = []

    for row in rows:
        tier = normalise(
            row.get("operational_tier")
        )

        weighted = dict(row)
        weighted["sample_weight"] = weights[tier]
        weighted_rows.append(weighted)

    conventional_rows = [
        row
        for row in weighted_rows
        if normalise(
            row.get("reviewer_overall_conclusion")
        )
        != "OUT_OF_SCOPE_NON_CONVENTIONAL"
    ]

    whole_population_scorecard = build_scorecard(
        rows=weighted_rows,
        labels=[
            "AUTO_LINK",
            "DO_NOT_LINK",
            "REVIEW",
        ],
        true_function=true_operational_route,
        predicted_function=predicted_operational_route,
    )

    conventional_scorecard = build_scorecard(
        rows=conventional_rows,
        labels=[
            "AUTO_LINK",
            "AUTO_NO_LINK",
            "REVIEW",
        ],
        true_function=true_conventional_route,
        predicted_function=predicted_conventional_route,
    )

    tier_diagnostics = build_tier_diagnostics(
        weighted_rows
    )

    summary = {
        "whole_population_operational_routing": (
            whole_population_scorecard
        ),
        "conventional_medicines_only": (
            conventional_scorecard
        ),
        "tier_diagnostics": tier_diagnostics,
        "definitions": {
            "whole_population": {
                "AUTO_LINK": (
                    "Confirmed correct link and safe for "
                    "automatic linking."
                ),
                "DO_NOT_LINK": (
                    "Either a confirmed target-database "
                    "no-link or an out-of-scope product."
                ),
                "REVIEW": (
                    "Correct but requiring review, "
                    "insufficient evidence, or an incorrect "
                    "automatic result that should have been "
                    "intercepted."
                ),
            },
            "conventional_only": {
                "AUTO_LINK": (
                    "Confirmed correct conventional medicine "
                    "link."
                ),
                "AUTO_NO_LINK": (
                    "In-scope conventional medicine with no "
                    "suitable target GCN."
                ),
                "REVIEW": (
                    "Record requiring human confirmation, "
                    "source investigation, or correction."
                ),
            },
        },
        "limitations": [
            (
                "The current confident-no-link route combines "
                "genuine target-database absence with "
                "out-of-scope homoeopathic products."
            ),
            (
                "The whole-population scorecard therefore "
                "evaluates the combined operational decision "
                "to avoid linking, rather than distinguishing "
                "no-link from scope exclusion."
            ),
            (
                "The conventional-only scorecard excludes "
                "manually adjudicated out-of-scope records."
            ),
            (
                "Metrics are post-stratified estimates based "
                "on the operational-tier validation samples."
            ),
            (
                "Incorrect automatic outcomes are assigned to "
                "the true REVIEW class because a safe router "
                "should have intercepted them."
            ),
        ],
    }

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    summary_path = (
        OUTPUT_DIR
        / "medk_representative_2360_routing_scorecard.json"
    )

    whole_matrix_path = (
        OUTPUT_DIR
        / "medk_representative_2360_whole_population_confusion_matrix.csv"
    )

    conventional_matrix_path = (
        OUTPUT_DIR
        / "medk_representative_2360_conventional_confusion_matrix.csv"
    )

    metrics_path = (
        OUTPUT_DIR
        / "medk_representative_2360_routing_metrics.csv"
    )

    tier_path = (
        OUTPUT_DIR
        / "medk_representative_2360_tier_diagnostics.csv"
    )

    summary_path.write_text(
        json.dumps(
            summary,
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    write_matrix_csv(
        whole_matrix_path,
        whole_population_scorecard,
    )

    write_matrix_csv(
        conventional_matrix_path,
        conventional_scorecard,
    )

    write_metrics_csv(
        metrics_path,
        {
            "WHOLE_POPULATION": (
                whole_population_scorecard
            ),
            "CONVENTIONAL_ONLY": (
                conventional_scorecard
            ),
        },
    )

    with tier_path.open(
        "w",
        encoding="utf-8",
        newline="",
    ) as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=list(
                tier_diagnostics[0].keys()
            ),
        )
        writer.writeheader()
        writer.writerows(tier_diagnostics)

    print("WHOLE POPULATION")
    print(
        "  Population estimate: "
        f"{whole_population_scorecard['population_estimate']:.0f}"
    )
    print(
        "  Accuracy:             "
        f"{whole_population_scorecard['overall_accuracy']:.2f}%"
    )
    print(
        "  Macro F1:             "
        f"{whole_population_scorecard['macro_f1']:.2f}%"
    )
    print(
        "  Weighted F1:          "
        f"{whole_population_scorecard['weighted_f1']:.2f}%"
    )

    for class_name, metrics in (
        whole_population_scorecard[
            "class_metrics"
        ].items()
    ):
        print(
            f"  {class_name}: "
            f"precision={metrics['precision']:.2f}% "
            f"recall={metrics['recall']:.2f}% "
            f"F1={metrics['f1']:.2f}%"
        )

    print("\nCONVENTIONAL MEDICINES ONLY")
    print(
        "  Population estimate: "
        f"{conventional_scorecard['population_estimate']:.0f}"
    )
    print(
        "  Accuracy:             "
        f"{conventional_scorecard['overall_accuracy']:.2f}%"
    )
    print(
        "  Macro F1:             "
        f"{conventional_scorecard['macro_f1']:.2f}%"
    )
    print(
        "  Weighted F1:          "
        f"{conventional_scorecard['weighted_f1']:.2f}%"
    )

    for class_name, metrics in (
        conventional_scorecard[
            "class_metrics"
        ].items()
    ):
        print(
            f"  {class_name}: "
            f"precision={metrics['precision']:.2f}% "
            f"recall={metrics['recall']:.2f}% "
            f"F1={metrics['f1']:.2f}%"
        )

    print("\nTIER DIAGNOSTICS")

    for row in tier_diagnostics:
        print(
            f"  {row['operational_tier']}: "
            f"safe-link precision="
            f"{row['safe_automatic_link_precision']:.2f}% "
            f"wrong-link rate="
            f"{row['wrong_link_rate']:.2f}% "
            f"unsafe-for-STP="
            f"{row['unsafe_for_straight_through_rate']:.2f}% "
            f"correct-do-not-link="
            f"{row['correct_do_not_link_rate']:.2f}%"
        )

    print(f"\nSummary:             {summary_path}")
    print(f"Whole matrix:        {whole_matrix_path}")
    print(
        f"Conventional matrix: {conventional_matrix_path}"
    )
    print(f"Metrics:             {metrics_path}")
    print(f"Tier diagnostics:    {tier_path}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
