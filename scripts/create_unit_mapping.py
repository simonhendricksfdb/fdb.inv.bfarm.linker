from __future__ import annotations

import argparse
import csv
from pathlib import Path
from typing import Any


DRAFT_MAPPINGS: dict[str, dict[str, str]] = {
    "ml": {
        "canonical_english_term": "millilitre",
        "terminology_system": "UCUM",
        "terminology_code": "mL",
        "mapping_status": "MAPPED",
        "mapping_notes": (
            "Canonical computable volume unit."
        ),
    },
    "l": {
        "canonical_english_term": "litre",
        "terminology_system": "UCUM",
        "terminology_code": "L",
        "mapping_status": "MAPPED",
        "mapping_notes": (
            "Canonical computable volume unit."
        ),
    },
    "mg": {
        "canonical_english_term": "milligram",
        "terminology_system": "UCUM",
        "terminology_code": "mg",
        "mapping_status": "MAPPED",
        "mapping_notes": (
            "Canonical computable mass unit."
        ),
    },
    "g": {
        "canonical_english_term": "gram",
        "terminology_system": "UCUM",
        "terminology_code": "g",
        "mapping_status": "MAPPED",
        "mapping_notes": (
            "Canonical computable mass unit."
        ),
    },
    "μg": {
        "canonical_english_term": "microgram",
        "terminology_system": "UCUM",
        "terminology_code": "ug",
        "mapping_status": "MAPPED",
        "mapping_notes": (
            "UCUM uses ASCII 'ug' for microgram."
        ),
    },
    "unit": {
        "canonical_english_term": "unit",
        "terminology_system": "LOCAL_PRESENTATION_UNIT",
        "terminology_code": "unit",
        "mapping_status": "MAPPED_WITH_LOCAL_CODE",
        "mapping_notes": (
            "Generic discrete presentation count. "
            "Do not interpret as an international unit."
        ),
    },
    "internationale einheit": {
        "canonical_english_term": "international unit",
        "terminology_system": "UCUM",
        "terminology_code": "[IU]",
        "mapping_status": "MAPPED",
        "mapping_notes": (
            "International Unit of biological activity."
        ),
    },
    "i.e. anti-blutgerinnungsfaktor xa aktivität": {
        "canonical_english_term": (
            "international unit of anti-factor Xa activity"
        ),
        "terminology_system": "SOURCE_SPECIFIC_ACTIVITY_UNIT",
        "terminology_code": "",
        "mapping_status": "REVIEW_REQUIRED",
        "mapping_notes": (
            "Preserve the anti-factor Xa activity qualifier. "
            "Do not reduce this to a generic international unit "
            "without confirming the MedKnowledge representation."
        ),
    },
    "organismen": {
        "canonical_english_term": "organisms",
        "terminology_system": "SOURCE_SPECIFIC_COUNT_UNIT",
        "terminology_code": "",
        "mapping_status": "REVIEW_REQUIRED",
        "mapping_notes": (
            "Biological organism count rather than a standard "
            "mass, volume or presentation unit."
        ),
    },
    "elisa-einheit": {
        "canonical_english_term": "ELISA unit",
        "terminology_system": "SOURCE_SPECIFIC_ACTIVITY_UNIT",
        "terminology_code": "",
        "mapping_status": "REVIEW_REQUIRED",
        "mapping_notes": (
            "Assay-defined activity unit. Preserve the original "
            "unit unless a target terminology provides an exact code."
        ),
    },
    "d-antigen-einheit(en)": {
        "canonical_english_term": "D-antigen unit",
        "terminology_system": "SOURCE_SPECIFIC_ACTIVITY_UNIT",
        "terminology_code": "",
        "mapping_status": "REVIEW_REQUIRED",
        "mapping_notes": (
            "Vaccine potency unit. Preserve the antigen qualifier."
        ),
    },
    "prozentgehalt masse in masse": {
        "canonical_english_term": (
            "percentage mass by mass"
        ),
        "terminology_system": "UCUM",
        "terminology_code": "%",
        "mapping_status": "MAPPED_WITH_QUALIFIER",
        "mapping_notes": (
            "UCUM '%' records the numerical proportion; retain "
            "the mass-by-mass qualifier separately."
        ),
    },
    "quadratzentimeter": {
        "canonical_english_term": "square centimetre",
        "terminology_system": "UCUM",
        "terminology_code": "cm2",
        "mapping_status": "MAPPED",
        "mapping_notes": (
            "Area unit used for some transdermal presentations."
        ),
    },
    "impfdosis": {
        "canonical_english_term": "vaccine dose",
        "terminology_system": "LOCAL_PRESENTATION_UNIT",
        "terminology_code": "vaccine_dose",
        "mapping_status": "MAPPED_WITH_LOCAL_CODE",
        "mapping_notes": (
            "Presentation unit rather than a physical SI unit."
        ),
    },
    "dose": {
        "canonical_english_term": "dose",
        "terminology_system": "LOCAL_PRESENTATION_UNIT",
        "terminology_code": "dose",
        "mapping_status": "MAPPED_WITH_LOCAL_CODE",
        "mapping_notes": (
            "Discrete administered or presentation dose."
        ),
    },
    "mikromol": {
        "canonical_english_term": "micromole",
        "terminology_system": "UCUM",
        "terminology_code": "umol",
        "mapping_status": "MAPPED",
        "mapping_notes": (
            "UCUM uses ASCII 'umol' for micromole."
        ),
    },
    "milligramm pro milliliter": {
        "canonical_english_term": "milligram per millilitre",
        "terminology_system": "UCUM",
        "terminology_code": "mg/mL",
        "mapping_status": "MAPPED",
        "mapping_notes": (
            "Mass concentration expressed as milligram per millilitre."
        ),
    },
    "reaktivitätsindex": {
        "canonical_english_term": "reactivity index",
        "terminology_system": "SOURCE_SPECIFIC_ACTIVITY_UNIT",
        "terminology_code": "",
        "mapping_status": "REVIEW_REQUIRED",
        "mapping_notes": (
            "Allergen potency or reactivity measure; preserve the source qualifier."
        ),
    },
    "histamine equivalent prick": {
        "canonical_english_term": "histamine equivalent prick",
        "terminology_system": "SOURCE_SPECIFIC_ALLERGEN_UNIT",
        "terminology_code": "",
        "mapping_status": "REVIEW_REQUIRED",
        "mapping_notes": (
            "Allergen potency unit used for skin-prick testing."
        ),
    },
    "kallikrein-inhibitor-einheit": {
        "canonical_english_term": "kallikrein inhibitor unit",
        "terminology_system": "SOURCE_SPECIFIC_ACTIVITY_UNIT",
        "terminology_code": "",
        "mapping_status": "REVIEW_REQUIRED",
        "mapping_notes": (
            "Biological activity unit; do not reduce to a generic unit."
        ),
    },
    "standard qualitätseinheit (allergene)": {
        "canonical_english_term": "standard quality unit (allergens)",
        "terminology_system": "SOURCE_SPECIFIC_ALLERGEN_UNIT",
        "terminology_code": "",
        "mapping_status": "REVIEW_REQUIRED",
        "mapping_notes": (
            "Allergen standardisation unit; preserve the source definition."
        ),
    },
    "fluoreszenz fokus bildende einheit(en)": {
        "canonical_english_term": "fluorescent focus-forming unit",
        "terminology_system": "SOURCE_SPECIFIC_BIOLOGICAL_COUNT_UNIT",
        "terminology_code": "",
        "mapping_status": "REVIEW_REQUIRED",
        "mapping_notes": (
            "Biological infectivity or viral titre measure."
        ),
    },
    "kallidinogenase-inaktivator-einheit": {
        "canonical_english_term": "kallidinogenase inactivator unit",
        "terminology_system": "SOURCE_SPECIFIC_ACTIVITY_UNIT",
        "terminology_code": "",
        "mapping_status": "REVIEW_REQUIRED",
        "mapping_notes": (
            "Biological activity unit; preserve the source definition."
        ),
    },
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Create a consolidated draft mapping for BfArM "
            "strength and pack units."
        )
    )

    parser.add_argument(
        "--strength-units",
        type=Path,
        required=True,
    )

    parser.add_argument(
        "--pack-units",
        type=Path,
        required=True,
    )

    parser.add_argument(
        "--output",
        type=Path,
        required=True,
    )

    return parser.parse_args()


def load_inventory(
    path: Path,
    source: str,
) -> list[dict[str, Any]]:
    with path.open(
        encoding="utf-8",
        newline="",
    ) as handle:
        rows = list(csv.DictReader(handle))

    for row in rows:
        row["inventory_source"] = source

    return rows


def main() -> int:
    args = parse_args()

    strength_rows = load_inventory(
        args.strength_units,
        "STRENGTH",
    )

    pack_rows = load_inventory(
        args.pack_units,
        "PACK",
    )

    combined: dict[str, dict[str, Any]] = {}

    for row in strength_rows + pack_rows:
        german_term = row["german_term"].strip()
        key = german_term.casefold()

        if key not in combined:
            combined[key] = {
                "german_term": german_term,
                "strength_occurrence_count": 0,
                "pack_occurrence_count": 0,
                "strength_unique_pzn_count": 0,
                "pack_unique_pzn_count": 0,
                "example_pzns": set(),
                "example_products": set(),
            }

        target = combined[key]

        source = row["inventory_source"]

        target[
            f"{source.casefold()}_occurrence_count"
        ] += int(
            row["occurrence_count"]
        )

        target[
            f"{source.casefold()}_unique_pzn_count"
        ] += int(
            row["unique_pzn_count"]
        )

        target["example_pzns"].update(
            value.strip()
            for value in row["example_pzns"].split("|")
            if value.strip()
        )

        target["example_products"].update(
            value.strip()
            for value in row["example_products"].split("|")
            if value.strip()
        )

    output_rows = []

    for key, item in combined.items():
        mapping = DRAFT_MAPPINGS.get(
            key,
            {
                "canonical_english_term": "",
                "terminology_system": "",
                "terminology_code": "",
                "mapping_status": "UNMAPPED",
                "mapping_notes": "",
            },
        )

        output_rows.append(
            {
                "german_term": item["german_term"],
                "canonical_english_term": mapping[
                    "canonical_english_term"
                ],
                "terminology_system": mapping[
                    "terminology_system"
                ],
                "terminology_code": mapping[
                    "terminology_code"
                ],
                "mapping_status": mapping[
                    "mapping_status"
                ],
                "mapping_notes": mapping[
                    "mapping_notes"
                ],
                "strength_occurrence_count": item[
                    "strength_occurrence_count"
                ],
                "pack_occurrence_count": item[
                    "pack_occurrence_count"
                ],
                "strength_unique_pzn_count": item[
                    "strength_unique_pzn_count"
                ],
                "pack_unique_pzn_count": item[
                    "pack_unique_pzn_count"
                ],
                "example_pzns": " | ".join(
                    sorted(
                        item["example_pzns"]
                    )[:10]
                ),
                "example_products": " | ".join(
                    sorted(
                        item["example_products"]
                    )[:5]
                ),
            }
        )

    output_rows.sort(
        key=lambda row: (
            -(
                row["strength_occurrence_count"]
                + row["pack_occurrence_count"]
            ),
            row["german_term"].casefold(),
        )
    )

    args.output.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    fieldnames = [
        "german_term",
        "canonical_english_term",
        "terminology_system",
        "terminology_code",
        "mapping_status",
        "mapping_notes",
        "strength_occurrence_count",
        "pack_occurrence_count",
        "strength_unique_pzn_count",
        "pack_unique_pzn_count",
        "example_pzns",
        "example_products",
    ]

    with args.output.open(
        "w",
        encoding="utf-8",
        newline="",
    ) as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=fieldnames,
        )

        writer.writeheader()
        writer.writerows(output_rows)

    status_counts: dict[str, int] = {}

    for row in output_rows:
        status = row["mapping_status"]
        status_counts[status] = (
            status_counts.get(status, 0) + 1
        )

    print(
        f"Unique consolidated units: "
        f"{len(output_rows)}"
    )

    for status, count in sorted(
        status_counts.items()
    ):
        print(
            f"{status:<28} {count}"
        )

    print(
        f"Output: {args.output}"
    )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
