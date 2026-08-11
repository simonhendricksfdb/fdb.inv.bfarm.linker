#!/usr/bin/env python3

import json
import re
import unicodedata
from collections import Counter
from pathlib import Path
from typing import Any


INPUT = Path(
    "output/medknowledge_pack_matching/"
    "medk_2360_no_generic_content_routes_refined.jsonl"
)

OUTPUT = Path(
    "output/medknowledge_pack_matching/"
    "medk_2360_full_hierarchy_candidates_refined.jsonl"
)

SUMMARY = Path(
    "output/medknowledge_pack_matching/"
    "medk_2360_full_hierarchy_candidates_refined_summary.json"
)


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    with path.open(encoding="utf-8") as handle:
        return [
            json.loads(line)
            for line in handle
            if line.strip()
        ]


def normalise(value: Any) -> str:
    text = str(value or "").lower().replace("ß", "ss")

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
    ]

    return " ".join(normalise(value) for value in values)


def contains_any(text: str, terms: tuple[str, ...]) -> bool:
    return any(normalise(term) in text for term in terms)


def classify(record: dict[str, Any]) -> dict[str, Any]:
    text = combined_text(record)
    hybrid_decision = record.get("hybrid_top_decision")

    if hybrid_decision == "HIGH_CONFIDENCE_CANDIDATE":
        route = "PIPELINE_ROUTING_ANOMALY"
        action = "INVESTIGATE_WHY_HIGH_CONFIDENCE_CANDIDATE_BECAME_NO_LINK"
        confidence = "HIGH"

    elif contains_any(text, (
        "heilerde",
        "efeublatter",
        "thymian",
        "eibischwurzel",
        "arzneitee",
        "pflanzen",
        "krautsaft",
        "mistel",
        "viscum",
        "zitronensaft",
        "quitten",
        "trockenextrakt",
        "extrakt",
    )):
        route = "HERBAL_ANTHROPOSOPHIC_OR_TRADITIONAL"
        action = "HANDLE_VIA_SEPARATE_SPECIALIST_CONTENT_ROUTE"
        confidence = "HIGH"

    elif contains_any(text, (
        "sars cov 2",
        "mrna",
        "meningokokken",
        "crm197",
        "impfstoff",
        "vaccin",
        "attenuiert",
    )):
        route = "VACCINE_OR_BIOLOGICAL"
        action = "HANDLE_VIA_VACCINE_OR_BIOLOGICAL_CONTENT_ROUTE"
        confidence = "HIGH"

    elif contains_any(text, (
        "larven",
        "medizinischen anwendung",
        "transplantat",
        "gewebe",
    )):
        route = "SPECIALIST_NON_STANDARD_PRODUCT"
        action = "HANDLE_VIA_SPECIALIST_PRODUCT_CONTENT_ROUTE"
        confidence = "HIGH"

    elif contains_any(text, (
        "ethanol 96",
        "2 propanol",
        "desinfektion",
        "basis salbe",
        "basissalbe",
        "paraffin",
        "vaselin",
    )):
        route = "TOPICAL_BASE_OR_ANTISEPTIC_PRODUCT"
        action = "CONFIRM_TARGET_CONTENT_MODEL"
        confidence = "MODERATE"

    else:
        route = "CONVENTIONAL_MEDICINE_TARGET_ABSENCE_INVESTIGATION"
        action = (
            "VERIFY_GENERIC_ABSENCE_AND_RETRIEVAL_FAILURE_"
            "BEFORE_FULL_HIERARCHY_CREATION"
        )
        confidence = "PROVISIONAL_HIGH"

    return {
        **record,
        "full_hierarchy_candidate_route": route,
        "full_hierarchy_candidate_action": action,
        "full_hierarchy_candidate_confidence": confidence,
    }


def main() -> None:
    records = [
        record
        for record in load_jsonl(INPUT)
        if record.get("refined_no_generic_route")
        == "CONVENTIONAL_GENERIC_ABSENCE_CANDIDATE"
    ]

    output_records = [
        classify(record)
        for record in records
    ]

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)

    with OUTPUT.open("w", encoding="utf-8") as handle:
        for record in output_records:
            handle.write(
                json.dumps(record, ensure_ascii=False) + "\n"
            )

    counts = Counter(
        record["full_hierarchy_candidate_route"]
        for record in output_records
    )

    summary = {
        "record_count": len(output_records),
        "route_counts": dict(counts.most_common()),
        "conventional_absence_investigation_count": sum(
            record["full_hierarchy_candidate_route"]
            == "CONVENTIONAL_MEDICINE_TARGET_ABSENCE_INVESTIGATION"
            for record in output_records
        ),
        "pipeline_routing_anomaly_count": sum(
            record["full_hierarchy_candidate_route"]
            == "PIPELINE_ROUTING_ANOMALY"
            for record in output_records
        ),
        "interpretation": (
            "The remaining conventional medicine group is an "
            "absence-investigation cohort, not confirmed new-content "
            "creation. Existing target absence and retrieval failure "
            "must be distinguished."
        ),
    }

    SUMMARY.write_text(
        json.dumps(summary, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    print(f"Records written: {len(output_records):,}")
    print(f"Output: {OUTPUT}")
    print(f"Summary: {SUMMARY}")

    print("\nREFINED FULL-HIERARCHY CANDIDATE ROUTES")
    for route, count in counts.most_common():
        print(f"{count:5d}  {route}")


if __name__ == "__main__":
    main()
