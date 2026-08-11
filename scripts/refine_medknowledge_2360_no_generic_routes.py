#!/usr/bin/env python3

import json
import re
import unicodedata
from collections import Counter
from pathlib import Path
from typing import Any


INPUT = Path(
    "output/medknowledge_pack_matching/"
    "medk_2360_no_generic_content_routes.jsonl"
)

OUTPUT = Path(
    "output/medknowledge_pack_matching/"
    "medk_2360_no_generic_content_routes_refined.jsonl"
)

SUMMARY = Path(
    "output/medknowledge_pack_matching/"
    "medk_2360_no_generic_content_routes_refined_summary.json"
)


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    with path.open(encoding="utf-8") as handle:
        return [
            json.loads(line)
            for line in handle
            if line.strip()
        ]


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


def combined_text(record: dict[str, Any]) -> str:
    values = [
        record.get("product_name"),
        *(record.get("source_ingredient_names") or []),
        *(record.get("source_dose_forms") or []),
        *(record.get("source_routes") or []),
    ]

    return " ".join(normalise(value) for value in values)


def contains_any(text: str, terms: tuple[str, ...]) -> bool:
    return any(normalise(term) in text for term in terms)


def classify(record: dict[str, Any]) -> dict[str, Any]:
    original_route = record.get("no_generic_content_route")
    text = combined_text(record)
    reasons = []

    if original_route == "SEPARATE_NON_CONVENTIONAL_ROUTE":
        refined_route = "HOMOEOPATHIC_OR_ANTHROPOSOPHIC_ROUTE"
        recommended_action = (
            "HANDLE_VIA_SEPARATE_NON_CONVENTIONAL_CONTENT_MODEL"
        )
        confidence = "HIGH"
        reasons.append(
            "Explicit potency, dilution or characteristic "
            "non-conventional dose-form evidence is present."
        )

    elif contains_any(text, (
        "arzneitee",
        "heilpflanze",
        "pflanzenextrakt",
        "pflanzlich",
        "blatter mit bluten",
        "schlusselblumenbluten",
        "weissdorn",
        "zitronensaft",
        "quitten",
        "honig",
        "brennnessel",
        "walderdbeeren",
        "destillat mit ethanol",
        "fe mit wasser",
        "fe mit ethanol",
    )):
        refined_route = "HERBAL_OR_TRADITIONAL_MEDICINE_ROUTE"
        recommended_action = (
            "HANDLE_VIA_HERBAL_OR_TRADITIONAL_CONTENT_MODEL"
        )
        confidence = "HIGH"
        reasons.append(
            "Structured source evidence indicates a herbal, "
            "botanical or traditional medicinal product."
        )

    elif contains_any(text, (
        "allergen",
        "pricktest",
        "provokationstest",
        "testlosung",
        "diagnost",
    )):
        refined_route = "ALLERGEN_OR_DIAGNOSTIC_ROUTE"
        recommended_action = (
            "HANDLE_VIA_SPECIALIST_ALLERGEN_OR_DIAGNOSTIC_MODEL"
        )
        confidence = "HIGH"
        reasons.append(
            "Product contains allergen or diagnostic-test evidence."
        )

    elif contains_any(text, (
        "impfstoff",
        "vaccin",
        "lebend attenuiert",
        "virus stamm",
        "h1n1",
        "h3n2",
        "fluenz",
    )):
        refined_route = "VACCINE_OR_BIOLOGICAL_ROUTE"
        recommended_action = (
            "HANDLE_VIA_VACCINE_OR_BIOLOGICAL_CONTENT_MODEL"
        )
        confidence = "HIGH"
        reasons.append(
            "Product contains vaccine strain or attenuated "
            "biological evidence."
        )

    elif contains_any(text, (
        "transplantat",
        "humanen ursprungs",
        "humane knochenspongiosa",
        "gewebekleber",
        "fibrinogen human",
        "blutgerinnungsfaktor",
        "thrombin",
    )):
        refined_route = "HUMAN_DERIVED_OR_TISSUE_PRODUCT_ROUTE"
        recommended_action = (
            "HANDLE_VIA_HUMAN_DERIVED_OR_SPECIALIST_PRODUCT_MODEL"
        )
        confidence = "HIGH"
        reasons.append(
            "Product is human-derived, tissue-related or a "
            "specialist biological material."
        )

    elif original_route == "COMPLEX_OR_MULTIPART_NO_GENERIC_TARGET":
        refined_route = "COMPLEX_OR_MULTIPART_CONVENTIONAL_REVIEW"
        recommended_action = (
            "REVIEW_CONTENT_MODEL_AND_EXISTING_GENERIC_STRUCTURE"
        )
        confidence = "MODERATE"
        reasons.append(
            "The source product is multipart, high-component or "
            "otherwise complex."
        )

    else:
        refined_route = "CONVENTIONAL_GENERIC_ABSENCE_CANDIDATE"
        recommended_action = (
            "VERIFY_MEDKNOWLEDGE_ABSENCE_THEN_CREATE_FULL_HIERARCHY"
        )
        confidence = "PROVISIONAL_HIGH"
        reasons.append(
            "No explicit non-conventional, herbal, diagnostic, "
            "vaccine, tissue or specialist-product signal was found."
        )

    return {
        **record,
        "refined_no_generic_route": refined_route,
        "refined_no_generic_action": recommended_action,
        "refined_no_generic_confidence": confidence,
        "refined_no_generic_reasons": reasons,
    }


def main() -> None:
    records = load_jsonl(INPUT)
    output_records = [classify(record) for record in records]

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)

    with OUTPUT.open("w", encoding="utf-8") as handle:
        for record in output_records:
            handle.write(
                json.dumps(record, ensure_ascii=False) + "\n"
            )

    route_counts = Counter(
        record["refined_no_generic_route"]
        for record in output_records
    )

    action_counts = Counter(
        record["refined_no_generic_action"]
        for record in output_records
    )

    summary = {
        "record_count": len(output_records),
        "refined_route_counts": dict(route_counts.most_common()),
        "refined_action_counts": dict(action_counts.most_common()),
        "full_hierarchy_creation_candidate_count": sum(
            record["refined_no_generic_route"]
            == "CONVENTIONAL_GENERIC_ABSENCE_CANDIDATE"
            for record in output_records
        ),
        "complex_conventional_review_count": sum(
            record["refined_no_generic_route"]
            == "COMPLEX_OR_MULTIPART_CONVENTIONAL_REVIEW"
            for record in output_records
        ),
        "interpretation": (
            "Only conventional generic-absence candidates should "
            "be considered possible full hierarchy creation cases. "
            "Absence must still be verified against Med Knowledge."
        ),
    }

    SUMMARY.write_text(
        json.dumps(summary, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    print(f"Records written: {len(output_records):,}")
    print(f"Output: {OUTPUT}")
    print(f"Summary: {SUMMARY}")

    print("\nREFINED NO-GENERIC ROUTES")
    for route, count in route_counts.most_common():
        print(f"{count:5d}  {route}")


if __name__ == "__main__":
    main()
