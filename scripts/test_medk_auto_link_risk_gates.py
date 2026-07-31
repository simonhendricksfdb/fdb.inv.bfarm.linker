#!/usr/bin/env python3
"""Evaluate candidate risk gates for proposed automatic MedKnowledge links."""

from __future__ import annotations

import csv
import json
from collections import Counter
from pathlib import Path
from typing import Any, Callable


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

POPULATION_BY_TIER = {
    "UNVALIDATED_BASELINE_HIGH": 830,
    "PROVISIONAL_STRAIGHT_THROUGH": 470,
}

SAMPLE_BY_TIER = {
    "UNVALIDATED_BASELINE_HIGH": 150,
    "PROVISIONAL_STRAIGHT_THROUGH": 150,
}

SAFE_CONCLUSION = "CONFIRMED_CORRECT_LINK"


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
                    f"{path}: invalid JSON on line {line_number}: {exc}"
                ) from exc

            if not isinstance(row, dict):
                raise SystemExit(
                    f"{path}: line {line_number} is not an object"
                )

            rows.append(row)

    return rows


def conclusion(row: dict[str, Any]) -> str:
    return normalise(
        row.get("reviewer_overall_conclusion")
    )


def is_safe(row: dict[str, Any]) -> bool:
    return conclusion(row) == SAFE_CONCLUSION


def is_wrong_link(row: dict[str, Any]) -> bool:
    return conclusion(row) == "INCORRECT_LINK"


def is_out_of_scope(row: dict[str, Any]) -> bool:
    return (
        conclusion(row)
        == "OUT_OF_SCOPE_NON_CONVENTIONAL"
    )


def needs_review(row: dict[str, Any]) -> bool:
    return not is_safe(row)


def issue_set(row: dict[str, Any]) -> set[str]:
    raw = normalise(row.get("llm_issues"))

    if not raw:
        return set()

    return {
        part.strip()
        for part in raw.split("|")
        if part.strip()
    }


def route(row: dict[str, Any]) -> str:
    return normalise(row.get("hybrid_route")).upper()


def baseline_route(row: dict[str, Any]) -> str:
    return normalise(row.get("baseline_route")).upper()


def is_parenteral_route(row: dict[str, Any]) -> bool:
    risky_routes = {
        "INJECTION",
        "INTRAMUSCULAR",
        "INTRAOCULAR",
    }

    return (
        route(row) in risky_routes
        or baseline_route(row) in risky_routes
    )


def has_representation_issue(
    row: dict[str, Any],
) -> bool:
    risky_issues = {
        "SOURCE_DATA_AMBIGUOUS",
        "MULTIPART_FORMULATION",
        "DOSE_FORM_REPRESENTATION_DIFFERENCE",
        "INGREDIENT_REPRESENTATION_DIFFERENCE",
        "STRENGTH_REPRESENTATION_DIFFERENCE",
        "NON_CONVENTIONAL_MEDICINE",
    }

    return bool(issue_set(row) & risky_issues)


def baseline_low_plausibility(
    row: dict[str, Any],
) -> bool:
    return (
        normalise(row.get("baseline_decision"))
        == "LOW_PLAUSIBILITY"
    )


def hybrid_strength_review(
    row: dict[str, Any],
) -> bool:
    return (
        normalise(row.get("hybrid_decision"))
        == "REVIEW_MISSING_OR_PARTIAL_STRENGTH"
    )


def baseline_hybrid_disagree(
    row: dict[str, Any],
) -> bool:
    baseline = normalise(row.get("baseline_gcn"))
    hybrid = normalise(row.get("hybrid_gcn"))

    return bool(
        baseline
        and hybrid
        and baseline != hybrid
    )


def llm_selected_vector_only(
    row: dict[str, Any],
) -> bool:
    return (
        normalise(row.get("llm_candidate_origin"))
        == "VECTOR_ONLY"
    )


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

    # Compound summary strings may accompany their component forms.
    # More than one distinct value is therefore still a useful
    # complexity signal.
    return len(values) > 1


def has_multiple_strengths_in_name(
    row: dict[str, Any],
) -> bool:
    import re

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

    normalised = {
        re.sub(r"\s+", "", value)
        .replace(",", ".")
        .casefold()
        for value in matches
    }

    return len(normalised) > 1


def release_profile(value: Any) -> str:
    import re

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


Gate = Callable[[dict[str, Any]], bool]


GATES: dict[str, Gate] = {
    "NO_GATE": lambda row: False,

    "PARENTERAL_ROUTE": (
        lambda row: is_parenteral_route(row)
    ),

    "BASELINE_LOW_PLAUSIBILITY": (
        lambda row: baseline_low_plausibility(row)
    ),

    "HYBRID_PARTIAL_STRENGTH": (
        lambda row: hybrid_strength_review(row)
    ),

    "BASELINE_HYBRID_DISAGREEMENT": (
        lambda row: baseline_hybrid_disagree(row)
    ),

    "LLM_REPRESENTATION_ISSUE": (
        lambda row: has_representation_issue(row)
    ),

    "VECTOR_ONLY_WITH_ISSUE": (
        lambda row: (
            llm_selected_vector_only(row)
            and has_representation_issue(row)
        )
    ),

    "ROUTE_OR_LOW_PLAUSIBILITY": (
        lambda row: (
            is_parenteral_route(row)
            or baseline_low_plausibility(row)
        )
    ),

    "ROUTE_OR_REPRESENTATION_ISSUE": (
        lambda row: (
            is_parenteral_route(row)
            or has_representation_issue(row)
        )
    ),

    "CONSERVATIVE_COMBINED": (
        lambda row: (
            is_parenteral_route(row)
            or baseline_low_plausibility(row)
            or hybrid_strength_review(row)
            or (
                baseline_hybrid_disagree(row)
                and has_representation_issue(row)
            )
        )
    ),

    "BASELINE_HIGH_PARENTERAL_ONLY": (
        lambda row: (
            normalise(row.get("operational_tier"))
            == "UNVALIDATED_BASELINE_HIGH"
            and is_parenteral_route(row)
        )
    ),

    "BASELINE_HIGH_ROUTE_OR_DISAGREE": (
        lambda row: (
            normalise(row.get("operational_tier"))
            == "UNVALIDATED_BASELINE_HIGH"
            and (
                is_parenteral_route(row)
                or baseline_hybrid_disagree(row)
            )
        )
    ),

    "COMPLEX_SOURCE_PRESENTATION": (
        lambda row: has_complex_source_presentation(row)
    ),

    "BASELINE_HIGH_COMPLEX_SOURCE": (
        lambda row: (
            normalise(row.get("operational_tier"))
            == "UNVALIDATED_BASELINE_HIGH"
            and has_complex_source_presentation(row)
        )
    ),

    "BASELINE_HIGH_ROUTE_OR_COMPLEX_SOURCE": (
        lambda row: (
            normalise(row.get("operational_tier"))
            == "UNVALIDATED_BASELINE_HIGH"
            and (
                is_parenteral_route(row)
                or has_complex_source_presentation(row)
            )
        )
    ),

    "ROUTE_OR_COMPLEX_SOURCE": (
        lambda row: (
            is_parenteral_route(row)
            or has_complex_source_presentation(row)
        )
    ),
}


def safe_divide(
    numerator: float,
    denominator: float,
) -> float:
    if denominator == 0:
        return 0.0

    return numerator / denominator


def percentage(
    numerator: float,
    denominator: float,
) -> float:
    return round(
        safe_divide(numerator, denominator) * 100,
        2,
    )


def evaluate_gate(
    rows: list[dict[str, Any]],
    gate_name: str,
    gate: Gate,
) -> dict[str, Any]:
    retained = []
    reviewed = []

    weighted = Counter()

    for row in rows:
        tier = normalise(row.get("operational_tier"))
        weight = (
            POPULATION_BY_TIER[tier]
            / SAMPLE_BY_TIER[tier]
        )

        send_to_review = gate(row)

        if send_to_review:
            reviewed.append(row)

            weighted["moved_to_review"] += weight

            if is_safe(row):
                weighted[
                    "safe_links_moved_to_review"
                ] += weight
            else:
                weighted[
                    "unsafe_records_intercepted"
                ] += weight

            if is_wrong_link(row):
                weighted[
                    "wrong_links_intercepted"
                ] += weight

            if is_out_of_scope(row):
                weighted[
                    "out_of_scope_intercepted"
                ] += weight

        else:
            retained.append(row)

            weighted["retained_auto_links"] += weight

            if is_safe(row):
                weighted[
                    "retained_safe_links"
                ] += weight
            else:
                weighted[
                    "retained_unsafe_links"
                ] += weight

            if is_wrong_link(row):
                weighted[
                    "retained_wrong_links"
                ] += weight

    total_safe = sum(
        (
            POPULATION_BY_TIER[
                normalise(row.get("operational_tier"))
            ]
            / SAMPLE_BY_TIER[
                normalise(row.get("operational_tier"))
            ]
        )
        for row in rows
        if is_safe(row)
    )

    total_unsafe = sum(
        (
            POPULATION_BY_TIER[
                normalise(row.get("operational_tier"))
            ]
            / SAMPLE_BY_TIER[
                normalise(row.get("operational_tier"))
            ]
        )
        for row in rows
        if needs_review(row)
    )

    total_wrong = sum(
        (
            POPULATION_BY_TIER[
                normalise(row.get("operational_tier"))
            ]
            / SAMPLE_BY_TIER[
                normalise(row.get("operational_tier"))
            ]
        )
        for row in rows
        if is_wrong_link(row)
    )

    precision = safe_divide(
        weighted["retained_safe_links"],
        weighted["retained_auto_links"],
    )

    safe_link_recall = safe_divide(
        weighted["retained_safe_links"],
        total_safe,
    )

    f1 = safe_divide(
        2 * precision * safe_link_recall,
        precision + safe_link_recall,
    )

    return {
        "gate": gate_name,

        "sample_records_moved_to_review": len(reviewed),
        "sample_records_retained_auto": len(retained),

        "weighted_moved_to_review": round(
            weighted["moved_to_review"],
            2,
        ),
        "weighted_moved_to_review_percent": percentage(
            weighted["moved_to_review"],
            sum(POPULATION_BY_TIER.values()),
        ),

        "weighted_retained_auto_links": round(
            weighted["retained_auto_links"],
            2,
        ),

        "retained_auto_link_precision_percent": round(
            precision * 100,
            2,
        ),

        "retained_safe_link_recall_percent": round(
            safe_link_recall * 100,
            2,
        ),

        "retained_auto_link_f1_percent": round(
            f1 * 100,
            2,
        ),

        "retained_wrong_link_rate_percent": percentage(
            weighted["retained_wrong_links"],
            weighted["retained_auto_links"],
        ),

        "unsafe_records_intercepted": round(
            weighted["unsafe_records_intercepted"],
            2,
        ),
        "unsafe_interception_rate_percent": percentage(
            weighted["unsafe_records_intercepted"],
            total_unsafe,
        ),

        "wrong_links_intercepted": round(
            weighted["wrong_links_intercepted"],
            2,
        ),
        "wrong_link_interception_rate_percent": percentage(
            weighted["wrong_links_intercepted"],
            total_wrong,
        ),

        "safe_links_moved_to_review": round(
            weighted["safe_links_moved_to_review"],
            2,
        ),

        "retained_wrong_links": round(
            weighted["retained_wrong_links"],
            2,
        ),

        "retained_unsafe_links": round(
            weighted["retained_unsafe_links"],
            2,
        ),
    }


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
            f"Expected 300 automatic-link validation rows, "
            f"found {len(auto_rows)}"
        )

    results = [
        evaluate_gate(
            rows=auto_rows,
            gate_name=name,
            gate=gate,
        )
        for name, gate in GATES.items()
    ]

    results.sort(
        key=lambda row: (
            -float(
                row[
                    "retained_auto_link_precision_percent"
                ]
            ),
            -float(
                row[
                    "retained_safe_link_recall_percent"
                ]
            ),
        )
    )

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    output_path = (
        OUTPUT_DIR
        / "medk_auto_link_candidate_gate_results.csv"
    )

    with output_path.open(
        "w",
        encoding="utf-8",
        newline="",
    ) as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=list(results[0].keys()),
        )
        writer.writeheader()
        writer.writerows(results)

    print("Candidate gate performance:\n")

    for row in results:
        print(
            f"{row['gate']}: "
            f"precision="
            f"{row['retained_auto_link_precision_percent']:.2f}%, "
            f"recall="
            f"{row['retained_safe_link_recall_percent']:.2f}%, "
            f"F1="
            f"{row['retained_auto_link_f1_percent']:.2f}%, "
            f"wrong-link="
            f"{row['retained_wrong_link_rate_percent']:.2f}%, "
            f"review="
            f"{row['weighted_moved_to_review']:.1f}, "
            f"errors caught="
            f"{row['wrong_links_intercepted']:.1f}"
        )

    print(f"\nOutput: {output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
