#!/usr/bin/env python3
"""Weighted stage metrics for baseline, hybrid and LLM-assisted matching."""

from __future__ import annotations

import csv
import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Callable


INPUT = Path(
    "output/medknowledge_mapping/assessment/"
    "representative_2360_uplift_attribution/"
    "medk_representative_552_uplift_attribution.jsonl"
)

OUTPUT_DIR = Path(
    "output/medknowledge_mapping/assessment/"
    "representative_2360_stage_metrics"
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

ROUTE_LABELS_ALL = [
    "AUTO_LINK",
    "DO_NOT_LINK",
    "REVIEW",
]

ROUTE_LABELS_CONVENTIONAL = [
    "AUTO_LINK",
    "AUTO_NO_LINK",
    "REVIEW",
]

BASELINE_AUTO_LINK_DECISIONS = {
    "HIGH_CONFIDENCE_CANDIDATE",
}

BASELINE_NO_LINK_DECISIONS = {
    "NO_PLAUSIBLE_MATCH",
}

HYBRID_AUTO_LINK_DECISIONS = {
    "HIGH_CONFIDENCE_CANDIDATE",
}

HYBRID_NO_LINK_DECISIONS = {
    "NO_PLAUSIBLE_MATCH",
}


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


def weight_for(row: dict[str, Any]) -> float:
    tier = normalise(row.get("operational_tier"))

    return (
        POPULATION_BY_TIER[tier]
        / SAMPLE_BY_TIER[tier]
    )


def safe_divide(
    numerator: float,
    denominator: float,
) -> float:
    if denominator == 0:
        return 0.0
    return numerator / denominator


def percent(value: float) -> float:
    return round(value * 100, 2)


def gcn_matches(
    selected: Any,
    adjudicated: Any,
) -> bool:
    selected_text = normalise(selected)
    adjudicated_text = normalise(adjudicated)

    return bool(
        selected_text
        and adjudicated_text
        and selected_text == adjudicated_text
    )


def baseline_matches(row: dict[str, Any]) -> bool:
    return gcn_matches(
        row.get("baseline_gcn"),
        row.get("adjudicated_gcn"),
    )


def hybrid_matches(row: dict[str, Any]) -> bool:
    return gcn_matches(
        row.get("hybrid_gcn"),
        row.get("adjudicated_gcn"),
    )


def llm_matches(row: dict[str, Any]) -> bool:
    return gcn_matches(
        row.get("llm_selected_gcn"),
        row.get("adjudicated_gcn"),
    )


def true_route_all(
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

    return "REVIEW"


def true_route_conventional(
    row: dict[str, Any],
) -> str:
    conclusion = normalise(
        row.get("reviewer_overall_conclusion")
    )

    if conclusion == "CONFIRMED_CORRECT_LINK":
        return "AUTO_LINK"

    if conclusion == "CONFIRMED_CORRECT_NO_LINK":
        return "AUTO_NO_LINK"

    return "REVIEW"


def baseline_route_prediction(
    row: dict[str, Any],
) -> str:
    decision = normalise(row.get("baseline_decision"))

    if decision in BASELINE_AUTO_LINK_DECISIONS:
        return "AUTO_LINK"

    if decision in BASELINE_NO_LINK_DECISIONS:
        return "DO_NOT_LINK"

    return "REVIEW"


def hybrid_route_prediction(
    row: dict[str, Any],
) -> str:
    decision = normalise(row.get("hybrid_decision"))

    if decision in HYBRID_AUTO_LINK_DECISIONS:
        return "AUTO_LINK"

    if decision in HYBRID_NO_LINK_DECISIONS:
        return "DO_NOT_LINK"

    return "REVIEW"


def llm_route_prediction(
    row: dict[str, Any],
) -> str:
    judgement = normalise(row.get("llm_judgement"))
    confidence = normalise(row.get("llm_confidence"))
    requires_review = normalise(
        row.get("llm_requires_review")
    ).casefold()

    # The LLM was not run on the stable baseline-high group.
    # Preserve the baseline decision for those rows.
    if not judgement:
        return baseline_route_prediction(row)

    if (
        judgement == "SELECT_CANDIDATE"
        and confidence == "HIGH"
        and requires_review == "false"
    ):
        return "AUTO_LINK"

    if (
        judgement == "NO_SUITABLE_CANDIDATE"
        and confidence == "HIGH"
        and requires_review == "false"
    ):
        return "DO_NOT_LINK"

    return "REVIEW"


def split_source_values(value: Any) -> list[str]:
    text = normalise(value)

    if not text:
        return []

    return [
        part.strip()
        for part in text.split("|")
        if part.strip()
    ]


def has_multiple_source_routes(
    row: dict[str, Any],
) -> bool:
    values = {
        value.casefold()
        for value in split_source_values(
            row.get("source_routes")
        )
    }

    return len(values) > 1


def has_multiple_source_dose_forms(
    row: dict[str, Any],
) -> bool:
    values = {
        value.casefold()
        for value in split_source_values(
            row.get("source_dose_forms")
        )
    }

    return len(values) > 1


def has_multiple_strengths_in_name(
    row: dict[str, Any],
) -> bool:
    product = normalise(
        row.get("german_product")
    ).casefold()

    matches = re.findall(
        r"(?<![a-z0-9])"
        r"\d+(?:[.,]\d+)?"
        r"\s*(?:mg|g|mcg|µg|mikrogramm|ml)"
        r"(?![a-z])",
        product,
        flags=re.IGNORECASE,
    )

    normalised_values = {
        re.sub(r"\s+", "", value)
        .replace(",", ".")
        .casefold()
        for value in matches
    }

    return len(normalised_values) > 1


def release_profile(value: Any) -> str:
    text = normalise(value).casefold()

    modified_release_patterns = [
        r"\bretard\b",
        r"\bdepot\b",
        r"extended[ -]?release",
        r"prolonged[ -]?release",
        r"modified[ -]?release",
        r"sustained[ -]?release",
        r"controlled[ -]?release",
        r"verzögerte[nr]?[ -]?freisetzung",
        r"modifizierte[nr]?[ -]?freisetzung",
        r"\b(?:xr|sr|cr|mr)\b",
    ]

    immediate_release_patterns = [
        r"hartkapsel",
        r"hard capsule",
        r"immediate[ -]?release",
    ]

    if any(
        re.search(pattern, text, re.IGNORECASE)
        for pattern in modified_release_patterns
    ):
        return "MODIFIED_RELEASE"

    if any(
        re.search(pattern, text, re.IGNORECASE)
        for pattern in immediate_release_patterns
    ):
        return "IMMEDIATE_RELEASE"

    return "UNSPECIFIED"


def has_release_mechanism_mismatch(
    row: dict[str, Any],
) -> bool:
    source_text = " | ".join([
        normalise(row.get("german_product")),
        normalise(row.get("source_dose_forms")),
    ])

    candidate_text = " | ".join([
        normalise(row.get("hybrid_generic_name")),
        normalise(row.get("hybrid_dose_form")),
    ])

    source_profile = release_profile(source_text)
    candidate_profile = release_profile(candidate_text)

    return (
        source_profile != "UNSPECIFIED"
        and candidate_profile != "UNSPECIFIED"
        and source_profile != candidate_profile
    )


def has_complex_source_presentation(
    row: dict[str, Any],
) -> bool:
    return (
        has_multiple_source_routes(row)
        or has_multiple_source_dose_forms(row)
        or has_multiple_strengths_in_name(row)
        or has_release_mechanism_mismatch(row)
    )


def is_parenteral_route(
    row: dict[str, Any],
) -> bool:
    risky_routes = {
        "INJECTION",
        "INTRAMUSCULAR",
        "INTRAOCULAR",
    }

    baseline_route = normalise(
        row.get("baseline_route")
    ).upper()

    hybrid_route = normalise(
        row.get("hybrid_route")
    ).upper()

    return (
        baseline_route in risky_routes
        or hybrid_route in risky_routes
    )


def baseline_high_risk_gate(
    row: dict[str, Any],
) -> bool:
    return (
        normalise(row.get("operational_tier"))
        == "UNVALIDATED_BASELINE_HIGH"
        and (
            is_parenteral_route(row)
            or has_complex_source_presentation(row)
        )
    )


def llm_gated_prediction(
    row: dict[str, Any],
) -> str:
    prediction = llm_route_prediction(row)

    if (
        prediction == "AUTO_LINK"
        and baseline_high_risk_gate(row)
    ):
        return "REVIEW"

    return prediction


def convert_no_link_label(
    label: str,
    conventional_only: bool,
) -> str:
    if conventional_only and label == "DO_NOT_LINK":
        return "AUTO_NO_LINK"
    return label


StageFunction = Callable[[dict[str, Any]], str]


STAGES: dict[str, StageFunction] = {
    "DETERMINISTIC_BASELINE": baseline_route_prediction,
    "HYBRID_RETRIEVAL_AND_RESCORING": hybrid_route_prediction,
    "HYBRID_PLUS_LLM_UNGATED": llm_route_prediction,
    "HYBRID_PLUS_LLM_WITH_SAFETY_GATE": llm_gated_prediction,
}


def selected_candidate_matches(
    stage: str,
    row: dict[str, Any],
) -> bool:
    if stage == "DETERMINISTIC_BASELINE":
        return baseline_matches(row)

    if stage == "HYBRID_RETRIEVAL_AND_RESCORING":
        return hybrid_matches(row)

    # Stable baseline-high records did not receive an LLM result.
    if not normalise(row.get("llm_judgement")):
        return baseline_matches(row)

    return llm_matches(row)


def build_scorecard(
    rows: list[dict[str, Any]],
    stage: str,
    prediction_function: StageFunction,
    conventional_only: bool,
) -> dict[str, Any]:
    labels = (
        ROUTE_LABELS_CONVENTIONAL
        if conventional_only
        else ROUTE_LABELS_ALL
    )

    matrix: dict[str, Counter] = defaultdict(Counter)
    actual_support = Counter()
    predicted_support = Counter()

    total_weight = 0.0
    correct_route_weight = 0.0

    predicted_auto_links = 0.0
    correct_auto_links = 0.0
    correct_concept_auto_links = 0.0
    wrong_auto_links = 0.0
    review_required_auto_links = 0.0
    out_of_scope_auto_links = 0.0

    predicted_no_links = 0.0
    correct_no_link_decisions = 0.0

    correct_concept_identified = 0.0

    for row in rows:
        weight = weight_for(row)

        true_label = (
            true_route_conventional(row)
            if conventional_only
            else true_route_all(row)
        )

        predicted_label = convert_no_link_label(
            prediction_function(row),
            conventional_only,
        )

        candidate_matches = selected_candidate_matches(
            stage,
            row,
        )

        conclusion = normalise(
            row.get("reviewer_overall_conclusion")
        )

        matrix[true_label][predicted_label] += weight
        actual_support[true_label] += weight
        predicted_support[predicted_label] += weight
        total_weight += weight

        if true_label == predicted_label:
            correct_route_weight += weight

        if predicted_label == "AUTO_LINK":
            predicted_auto_links += weight

            if (
                conclusion == "CONFIRMED_CORRECT_LINK"
                and candidate_matches
            ):
                correct_auto_links += weight
                correct_concept_auto_links += weight

            elif (
                conclusion
                == "CORRECT_BUT_REQUIRES_REVIEW"
                and candidate_matches
            ):
                correct_concept_auto_links += weight
                review_required_auto_links += weight

            elif (
                conclusion
                == "OUT_OF_SCOPE_NON_CONVENTIONAL"
            ):
                out_of_scope_auto_links += weight

            else:
                wrong_auto_links += weight

        if predicted_label in {
            "DO_NOT_LINK",
            "AUTO_NO_LINK",
        }:
            predicted_no_links += weight

            if conventional_only:
                if (
                    conclusion
                    == "CONFIRMED_CORRECT_NO_LINK"
                ):
                    correct_no_link_decisions += weight
            else:
                if conclusion in {
                    "CONFIRMED_CORRECT_NO_LINK",
                    "OUT_OF_SCOPE_NON_CONVENTIONAL",
                }:
                    correct_no_link_decisions += weight

        if (
            conclusion in {
                "CONFIRMED_CORRECT_LINK",
                "CORRECT_BUT_REQUIRES_REVIEW",
            }
            and candidate_matches
        ):
            correct_concept_identified += weight

    class_metrics: dict[str, dict[str, float]] = {}

    macro_precision = 0.0
    macro_recall = 0.0
    macro_f1 = 0.0
    weighted_f1 = 0.0

    for label in labels:
        true_positive = matrix[label][label]
        false_positive = (
            predicted_support[label] - true_positive
        )
        false_negative = (
            actual_support[label] - true_positive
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

        class_metrics[label] = {
            "actual_support": round(
                actual_support[label],
                2,
            ),
            "predicted_support": round(
                predicted_support[label],
                2,
            ),
            "true_positive": round(
                true_positive,
                2,
            ),
            "false_positive": round(
                false_positive,
                2,
            ),
            "false_negative": round(
                false_negative,
                2,
            ),
            "precision_percent": percent(
                precision_value
            ),
            "recall_percent": percent(
                recall_value
            ),
            "f1_percent": percent(f1_value),
        }

        macro_precision += precision_value
        macro_recall += recall_value
        macro_f1 += f1_value

        weighted_f1 += (
            f1_value * actual_support[label]
        )

    automatic_link_precision = safe_divide(
        correct_auto_links,
        predicted_auto_links,
    )

    automatic_link_recall = safe_divide(
        correct_auto_links,
        actual_support["AUTO_LINK"],
    )

    automatic_link_f1 = safe_divide(
        2
        * automatic_link_precision
        * automatic_link_recall,
        automatic_link_precision
        + automatic_link_recall,
    )

    concept_precision = safe_divide(
        correct_concept_auto_links,
        predicted_auto_links,
    )

    no_link_precision = safe_divide(
        correct_no_link_decisions,
        predicted_no_links,
    )

    return {
        "stage": stage,
        "population": (
            "CONVENTIONAL_ONLY"
            if conventional_only
            else "ALL_PRODUCTS"
        ),
        "population_estimate": round(
            total_weight,
            2,
        ),
        "overall_routing_accuracy_percent": percent(
            safe_divide(
                correct_route_weight,
                total_weight,
            )
        ),
        "macro_precision_percent": percent(
            macro_precision / len(labels)
        ),
        "macro_recall_percent": percent(
            macro_recall / len(labels)
        ),
        "macro_f1_percent": percent(
            macro_f1 / len(labels)
        ),
        "weighted_f1_percent": percent(
            safe_divide(
                weighted_f1,
                total_weight,
            )
        ),
        "predicted_auto_links": round(
            predicted_auto_links,
            2,
        ),
        "predicted_auto_link_percent": percent(
            safe_divide(
                predicted_auto_links,
                total_weight,
            )
        ),
        "confirmed_correct_auto_links": round(
            correct_auto_links,
            2,
        ),
        "confirmed_correct_auto_link_percent": percent(
            safe_divide(
                correct_auto_links,
                total_weight,
            )
        ),
        "auto_link_precision_percent": percent(
            automatic_link_precision
        ),
        "auto_link_recall_percent": percent(
            automatic_link_recall
        ),
        "auto_link_f1_percent": percent(
            automatic_link_f1
        ),
        "correct_concept_auto_link_precision_percent": (
            percent(concept_precision)
        ),
        "wrong_auto_links": round(
            wrong_auto_links,
            2,
        ),
        "wrong_link_rate_percent": percent(
            safe_divide(
                wrong_auto_links,
                predicted_auto_links,
            )
        ),
        "correct_but_review_auto_links": round(
            review_required_auto_links,
            2,
        ),
        "out_of_scope_auto_links": round(
            out_of_scope_auto_links,
            2,
        ),
        "predicted_no_links": round(
            predicted_no_links,
            2,
        ),
        "predicted_no_link_percent": percent(
            safe_divide(
                predicted_no_links,
                total_weight,
            )
        ),
        "correct_no_link_decisions": round(
            correct_no_link_decisions,
            2,
        ),
        "no_link_precision_percent": percent(
            no_link_precision
        ),
        "correct_concept_identified": round(
            correct_concept_identified,
            2,
        ),
        "correct_concept_identified_percent": percent(
            safe_divide(
                correct_concept_identified,
                total_weight,
            )
        ),
        "predicted_review": round(
            predicted_support["REVIEW"],
            2,
        ),
        "predicted_review_percent": percent(
            safe_divide(
                predicted_support["REVIEW"],
                total_weight,
            )
        ),
        "class_metrics": class_metrics,
        "confusion_matrix": [
            {
                "true_route": true_label,
                "predicted_route": predicted_label,
                "weighted_count": round(
                    matrix[true_label][predicted_label],
                    2,
                ),
            }
            for true_label in labels
            for predicted_label in labels
        ],
    }


def write_summary_csv(
    path: Path,
    scorecards: list[dict[str, Any]],
) -> None:
    excluded = {
        "class_metrics",
        "confusion_matrix",
    }

    fieldnames = [
        key
        for key in scorecards[0]
        if key not in excluded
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

        for scorecard in scorecards:
            writer.writerow({
                key: value
                for key, value in scorecard.items()
                if key not in excluded
            })


def write_class_metrics_csv(
    path: Path,
    scorecards: list[dict[str, Any]],
) -> None:
    fieldnames = [
        "stage",
        "population",
        "class",
        "actual_support",
        "predicted_support",
        "true_positive",
        "false_positive",
        "false_negative",
        "precision_percent",
        "recall_percent",
        "f1_percent",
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

        for scorecard in scorecards:
            for label, metrics in (
                scorecard["class_metrics"].items()
            ):
                writer.writerow({
                    "stage": scorecard["stage"],
                    "population": scorecard["population"],
                    "class": label,
                    **metrics,
                })


def main() -> int:
    rows = load_jsonl(INPUT)

    if len(rows) != 552:
        raise SystemExit(
            f"Expected 552 validation rows, "
            f"found {len(rows)}"
        )

    sample_counts = Counter(
        normalise(row.get("operational_tier"))
        for row in rows
    )

    if dict(sample_counts) != SAMPLE_BY_TIER:
        raise SystemExit(
            "Unexpected validation sample counts:\n"
            f"{dict(sample_counts)}"
        )

    conventional_rows = [
        row
        for row in rows
        if normalise(
            row.get("reviewer_overall_conclusion")
        )
        != "OUT_OF_SCOPE_NON_CONVENTIONAL"
    ]

    scorecards: list[dict[str, Any]] = []

    for stage, prediction_function in STAGES.items():
        scorecards.append(
            build_scorecard(
                rows=rows,
                stage=stage,
                prediction_function=prediction_function,
                conventional_only=False,
            )
        )

        scorecards.append(
            build_scorecard(
                rows=conventional_rows,
                stage=stage,
                prediction_function=prediction_function,
                conventional_only=True,
            )
        )

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    summary_csv = (
        OUTPUT_DIR
        / "medk_representative_2360_stage_summary.csv"
    )

    class_metrics_csv = (
        OUTPUT_DIR
        / "medk_representative_2360_stage_class_metrics.csv"
    )

    output_json = (
        OUTPUT_DIR
        / "medk_representative_2360_stage_metrics.json"
    )

    write_summary_csv(
        summary_csv,
        scorecards,
    )

    write_class_metrics_csv(
        class_metrics_csv,
        scorecards,
    )

    output_json.write_text(
        json.dumps(
            scorecards,
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    print("STAGE PERFORMANCE\n")

    for scorecard in scorecards:
        print(
            f"{scorecard['stage']} "
            f"[{scorecard['population']}]"
        )
        print(
            "  Population:             "
            f"{scorecard['population_estimate']:.0f}"
        )
        print(
            "  Proposed auto-links:    "
            f"{scorecard['predicted_auto_links']:.1f} "
            f"({scorecard['predicted_auto_link_percent']:.2f}%)"
        )
        print(
            "  Confirmed auto-links:   "
            f"{scorecard['confirmed_correct_auto_links']:.1f} "
            f"({scorecard['confirmed_correct_auto_link_percent']:.2f}%)"
        )
        print(
            "  Auto-link P/R/F1:       "
            f"{scorecard['auto_link_precision_percent']:.2f}% / "
            f"{scorecard['auto_link_recall_percent']:.2f}% / "
            f"{scorecard['auto_link_f1_percent']:.2f}%"
        )
        print(
            "  Wrong-link rate:        "
            f"{scorecard['wrong_link_rate_percent']:.2f}%"
        )
        print(
            "  Proposed no-links:      "
            f"{scorecard['predicted_no_links']:.1f} "
            f"({scorecard['predicted_no_link_percent']:.2f}%)"
        )
        print(
            "  No-link precision:      "
            f"{scorecard['no_link_precision_percent']:.2f}%"
        )
        print(
            "  Proposed review:        "
            f"{scorecard['predicted_review']:.1f} "
            f"({scorecard['predicted_review_percent']:.2f}%)"
        )
        print(
            "  Correct concept found:  "
            f"{scorecard['correct_concept_identified']:.1f} "
            f"({scorecard['correct_concept_identified_percent']:.2f}%)"
        )
        print(
            "  Macro F1:               "
            f"{scorecard['macro_f1_percent']:.2f}%"
        )
        print()

    print(f"Summary:       {summary_csv}")
    print(f"Class metrics: {class_metrics_csv}")
    print(f"JSON:          {output_json}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
