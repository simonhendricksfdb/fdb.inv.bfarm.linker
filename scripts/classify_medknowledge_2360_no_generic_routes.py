#!/usr/bin/env python3

import json
import re
import unicodedata
from collections import Counter
from pathlib import Path
from typing import Any


CRM_INPUT = Path(
    "output/medknowledge_pack_matching/"
    "medk_2360_crm_content_actions.jsonl"
)

SOURCE_INPUT = Path(
    "output/medknowledge_mapping/assessment/"
    "medk_assessment_2360_source_features.jsonl"
)

OUTPUT = Path(
    "output/medknowledge_pack_matching/"
    "medk_2360_no_generic_content_routes.jsonl"
)

SUMMARY = Path(
    "output/medknowledge_pack_matching/"
    "medk_2360_no_generic_content_routes_summary.json"
)


DEFINITE_NON_CONVENTIONAL_FORM_TERMS = {
    "flussige verdunnung",
    "flussige verdunnungen",
    "urtinktur",
    "streukugelchen",
    "dilution",
    "dilutionen",
    "mischung flussiger verdunnungen",
}

POSSIBLE_NON_CONVENTIONAL_FORM_TERMS = {
    "mischung",
    "globuli",
    "granulat",
}

POTENCY_TERMS = {
    "pot angaben",
    "potenz",
    "dilution",
    "urtinktur",
}

COMPLEX_DECISIONS = {
    "REVIEW_COMPLEX_FORMULATION",
    "REVIEW_MULTIPART_FORMULATION",
    "REVIEW_MISSING_OR_PARTIAL_STRENGTH",
    "REVIEW_REQUIRED",
}


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    with path.open(encoding="utf-8") as handle:
        return [
            json.loads(line)
            for line in handle
            if line.strip()
        ]


def pzn(value: Any) -> str:
    return str(value).strip().zfill(8)


def normalise(value: Any) -> str:
    text = str(value or "").lower()
    text = text.replace("ß", "ss")

    text = "".join(
        character
        for character in unicodedata.normalize("NFKD", text)
        if not unicodedata.combining(character)
    )

    text = re.sub(r"[^a-z0-9]+", " ", text)

    return re.sub(r"\s+", " ", text).strip()


def contains_term(
    values: list[Any],
    terms: set[str],
) -> list[str]:
    matches = []

    for value in values:
        text = normalise(value)

        for term in terms:
            if normalise(term) in text:
                matches.append(str(value))
                break

    return sorted(set(matches))


def classify(
    crm: dict[str, Any],
    source: dict[str, Any],
) -> dict[str, Any]:
    ingredient_names = (
        source.get("ingredient_names") or []
    )

    dose_forms = source.get("dose_forms") or []

    normalised_ingredients = [
        normalise(value)
        for value in ingredient_names
    ]

    potency_ingredients = [
        original
        for original, normalised_value
        in zip(
            ingredient_names,
            normalised_ingredients,
        )
        if any(
            normalise(term) in normalised_value
            for term in POTENCY_TERMS
        )
    ]

    definite_forms = contains_term(
        dose_forms,
        DEFINITE_NON_CONVENTIONAL_FORM_TERMS,
    )

    possible_forms = contains_term(
        dose_forms,
        POSSIBLE_NON_CONVENTIONAL_FORM_TERMS,
    )

    hybrid_decision = crm.get(
        "hybrid_top_decision"
    )

    ingredient_count = source.get(
        "ingredient_count"
    )

    reasons = []

    if potency_ingredients:
        reasons.append(
            "Ingredient evidence contains potency or "
            "dilution terminology."
        )

    if definite_forms:
        reasons.append(
            "Dose form is explicitly characteristic of "
            "non-conventional content."
        )

    if possible_forms:
        reasons.append(
            "Dose form may indicate non-conventional or "
            "specialised content."
        )

    if potency_ingredients or definite_forms:
        route = "SEPARATE_NON_CONVENTIONAL_ROUTE"
        action = (
            "DO_NOT_TREAT_AS_MISSING_CONVENTIONAL_GENERIC"
        )
        confidence = "HIGH"

    elif (
        hybrid_decision in COMPLEX_DECISIONS
        or (
            isinstance(ingredient_count, int)
            and ingredient_count >= 4
        )
    ):
        route = (
            "COMPLEX_OR_MULTIPART_NO_GENERIC_TARGET"
        )
        action = (
            "REVIEW_CONTENT_MODEL_BEFORE_GENERIC_CREATION"
        )
        confidence = "MODERATE"

        if hybrid_decision in COMPLEX_DECISIONS:
            reasons.append(
                "The matching pipeline identified a complex, "
                "multipart or incomplete-strength formulation."
            )

        if (
            isinstance(ingredient_count, int)
            and ingredient_count >= 4
        ):
            reasons.append(
                "The product contains four or more source "
                "ingredients."
            )

    elif possible_forms:
        route = (
            "POSSIBLE_NON_CONVENTIONAL_REVIEW"
        )
        action = (
            "CONFIRM_CONTENT_ROUTE_BEFORE_GENERIC_CREATION"
        )
        confidence = "MODERATE"

    else:
        route = (
            "CONVENTIONAL_NO_GENERIC_TARGET_IDENTIFIED"
        )
        action = (
            "INVESTIGATE_EXISTING_CONTENT_OR_CREATE_HIERARCHY"
        )
        confidence = "PROVISIONAL_HIGH"

        reasons.append(
            "Structured source evidence contains no explicit "
            "non-conventional signal under the current rules."
        )

    return {
        **crm,
        "source_ingredient_count": ingredient_count,
        "source_ingredient_names": ingredient_names,
        "source_dose_forms": dose_forms,
        "source_routes": source.get("routes"),
        "no_generic_content_route": route,
        "no_generic_route_confidence": confidence,
        "no_generic_recommended_action": action,
        "non_conventional_potency_ingredients": (
            potency_ingredients
        ),
        "definite_non_conventional_forms": (
            definite_forms
        ),
        "possible_non_conventional_forms": (
            possible_forms
        ),
        "no_generic_route_reasons": reasons,
    }


def main() -> None:
    crm_records = load_jsonl(CRM_INPUT)

    sources = {
        pzn(record.get("pzn")): record
        for record in load_jsonl(SOURCE_INPUT)
    }

    output_records = []

    for crm in crm_records:
        if (
            crm.get("generic_evidence_level")
            != "NOT_IDENTIFIED"
        ):
            continue

        record_pzn = pzn(crm.get("pzn"))
        source = sources.get(record_pzn)

        if source is None:
            raise RuntimeError(
                f"Missing source record for PZN {record_pzn}"
            )

        output_records.append(
            classify(crm, source)
        )

    OUTPUT.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    with OUTPUT.open(
        "w",
        encoding="utf-8",
    ) as handle:
        for record in output_records:
            handle.write(
                json.dumps(
                    record,
                    ensure_ascii=False,
                )
                + "\n"
            )

    route_counts = Counter(
        record["no_generic_content_route"]
        for record in output_records
    )

    action_counts = Counter(
        record["no_generic_recommended_action"]
        for record in output_records
    )

    summary = {
        "record_count": len(output_records),
        "route_counts": dict(
            route_counts.most_common()
        ),
        "action_counts": dict(
            action_counts.most_common()
        ),
        "explicit_non_conventional_count": sum(
            record["no_generic_content_route"]
            == "SEPARATE_NON_CONVENTIONAL_ROUTE"
            for record in output_records
        ),
        "conventional_no_generic_count": sum(
            record["no_generic_content_route"]
            == (
                "CONVENTIONAL_NO_GENERIC_TARGET_"
                "IDENTIFIED"
            )
            for record in output_records
        ),
        "interpretation": (
            "Classification uses structured ingredient and "
            "dose-form evidence. It separates explicit "
            "non-conventional content from conventional "
            "products for which no generic target was found. "
            "It does not prove that every conventional no-link "
            "requires new content."
        ),
    }

    SUMMARY.write_text(
        json.dumps(
            summary,
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    print(f"Records written: {len(output_records):,}")
    print(f"Output: {OUTPUT}")
    print(f"Summary: {SUMMARY}")

    print("\nNO-GENERIC CONTENT ROUTES")

    for route, count in route_counts.most_common():
        print(f"{count:5d}  {route}")


if __name__ == "__main__":
    main()
