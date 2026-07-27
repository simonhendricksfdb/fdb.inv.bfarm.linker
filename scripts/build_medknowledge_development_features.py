from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any

import pandas as pd


DEFAULT_SOURCE = Path(
    "output/development/"
    "medk_development_1400.jsonl"
)

DEFAULT_OUTPUT_DIR = Path(
    "output/medknowledge_mapping/development"
)

DEFAULT_OUTPUT_PREFIX = "medk_development"


MISSING_TEXT_VALUES = {
    "",
    "keine angabe",
    "information nicht vorhanden",
    "nicht angegeben",
    "nicht vorhanden",
    "nan",
    "none",
    "null",
}


def clean_text(value: Any) -> str | None:
    if value is None:
        return None

    text = re.sub(
        r"\s+",
        " ",
        str(value).strip(),
    )

    if not text:
        return None

    return text


def normalise_text(value: Any) -> str:
    text = clean_text(value)

    if text is None:
        return ""

    return text.casefold()


def meaningful_text(value: Any) -> str | None:
    text = clean_text(value)

    if text is None:
        return None

    if text.casefold() in MISSING_TEXT_VALUES:
        return None

    return text


def to_number(value: Any) -> float | int | None:
    if value is None:
        return None

    try:
        number = float(value)
    except (TypeError, ValueError):
        return None

    if number.is_integer():
        return int(number)

    return number


def unique_text(values: list[Any]) -> list[str]:
    output: list[str] = []
    seen: set[str] = set()

    for value in values:
        text = meaningful_text(value)

        if text is None:
            continue

        key = text.casefold()

        if key in seen:
            continue

        seen.add(key)
        output.append(text)

    return output


def extract_routes(product: dict[str, Any]) -> list[str]:
    values: list[Any] = []

    values.extend(
        product.get("routes")
        or []
    )

    values.append(
        product.get("route")
    )

    for part in (
        product.get("pharmaceutical_parts")
        or []
    ):
        values.append(
            part.get("route")
        )

    routes: list[str] = []

    for value in values:
        text = meaningful_text(value)

        if text is None:
            continue

        # Some source records place multiple routes in one string.
        pieces = re.split(
            r"\s*;\s*",
            text,
        )

        routes.extend(pieces)

    return unique_text(routes)


def extract_dose_forms(
    product: dict[str, Any],
) -> list[str]:
    values: list[Any] = [
        product.get("dosage_form"),
    ]

    for part in (
        product.get("pharmaceutical_parts")
        or []
    ):
        values.append(
            part.get("dosage_form")
        )

    return unique_text(values)


def extract_active_ingredients(
    product: dict[str, Any],
) -> list[dict[str, Any]]:
    rows = (
        product.get("active_ingredients")
        or []
    )

    ingredients: list[dict[str, Any]] = []

    for position, row in enumerate(
        rows,
        start=1,
    ):
        name = meaningful_text(
            row.get("name")
        )

        if name is None:
            continue

        amount = to_number(
            row.get("amount")
        )

        amount_unit = meaningful_text(
            row.get("amount_unit")
        )

        reference_quantity = to_number(
            row.get("reference_quantity")
        )

        reference_unit = meaningful_text(
            row.get("reference_unit")
        )

        # Zero frequently means that the structured amount
        # was unavailable, rather than a true zero strength.
        amount_available = (
            amount is not None
            and amount != 0
            and amount_unit is not None
        )

        ingredients.append(
            {
                "position": position,
                "bfarm_ingredient_id": meaningful_text(
                    row.get(
                        "bfarm_ingredient_id"
                    )
                ),
                "name": name,
                "normalised_name": normalise_text(
                    name
                ),
                "amount": (
                    amount
                    if amount_available
                    else None
                ),
                "amount_unit": (
                    amount_unit
                    if amount_available
                    else None
                ),
                "reference_quantity": (
                    reference_quantity
                    if amount_available
                    else None
                ),
                "reference_unit": (
                    reference_unit
                    if amount_available
                    else None
                ),
                "strength_available": (
                    amount_available
                ),
                "pharmaceutical_part_number": (
                    to_number(
                        row.get(
                            "pharmaceutical_part_number"
                        )
                    )
                ),
            }
        )

    return ingredients


def extract_declared_strengths(
    product: dict[str, Any],
) -> list[dict[str, Any]]:
    rows = (
        product.get("declared_strengths")
        or []
    )

    strengths: list[dict[str, Any]] = []

    for position, row in enumerate(
        rows,
        start=1,
    ):
        ingredient_name = meaningful_text(
            row.get("ingredient_name")
        )

        strength_text = meaningful_text(
            row.get("strength_text")
        )

        if (
            ingredient_name is None
            and strength_text is None
        ):
            continue

        strengths.append(
            {
                "position": position,
                "ingredient_name": (
                    ingredient_name
                ),
                "normalised_ingredient_name": (
                    normalise_text(
                        ingredient_name
                    )
                ),
                "strength_text": strength_text,
                "normalised_strength_text": (
                    normalise_text(
                        strength_text
                    )
                ),
            }
        )

    return strengths


def extract_atc_codes(
    product: dict[str, Any],
) -> list[dict[str, Any]]:
    codes: list[dict[str, Any]] = []

    for row in (
        product.get("atc_codes")
        or []
    ):
        code = meaningful_text(
            row.get("code")
        )

        if (
            code is None
            or code.casefold() == "ni"
        ):
            continue

        codes.append(
            {
                "code": code,
                "name": meaningful_text(
                    row.get("name")
                ),
                "hierarchy": meaningful_text(
                    row.get("hierarchy")
                ),
            }
        )

    return codes


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Build MedKnowledge source features "
            "from BfArM enrichment records."
        )
    )
    parser.add_argument(
        "--source",
        type=Path,
        default=DEFAULT_SOURCE,
        help="Input BfArM enrichment JSONL.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
        help="Directory for generated outputs.",
    )
    parser.add_argument(
        "--output-prefix",
        default=DEFAULT_OUTPUT_PREFIX,
        help="Prefix used for generated filenames.",
    )
    parser.add_argument(
        "--expected-source-records",
        type=int,
        default=None,
        help=(
            "Optional expected number of source rows. "
            "The command fails if it differs."
        ),
    )
    parser.add_argument(
        "--expected-eligible-records",
        type=int,
        default=None,
        help=(
            "Optional expected number of eligible rows. "
            "The command fails if it differs."
        ),
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()

    source = args.source
    output_dir = args.output_dir
    output_prefix = args.output_prefix

    if not source.exists():
        print(
            f"Missing source file: {source}"
        )
        return 1

    output_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    source_records = [
        json.loads(line)
        for line in source.read_text(
            encoding="utf-8"
        ).splitlines()
        if line.strip()
    ]

    if (
        args.expected_source_records is not None
        and len(source_records)
        != args.expected_source_records
    ):
        raise SystemExit(
            "Expected "
            f"{args.expected_source_records:,} source records, "
            f"found {len(source_records):,}."
        )

    eligible = [
        record
        for record in source_records
        if record.get(
            "product_mapping_ready"
        )
        is True
    ]

    if (
        args.expected_eligible_records is not None
        and len(eligible)
        != args.expected_eligible_records
    ):
        raise SystemExit(
            "Expected "
            f"{args.expected_eligible_records:,} "
            "eligible records, "
            f"found {len(eligible):,}."
        )

    output_stem = (
        f"{output_prefix}_{len(eligible)}"
        "_source_features"
    )

    output_jsonl = (
        output_dir / f"{output_stem}.jsonl"
    )
    output_csv = (
        output_dir / f"{output_stem}.csv"
    )
    summary_json = (
        output_dir / f"{output_stem}_summary.json"
    )

    features: list[dict[str, Any]] = []

    for source in eligible:
        product = (
            source.get("bfarm_product")
            or {}
        )

        product_name = (
            meaningful_text(
                product.get("product_name")
            )
            or meaningful_text(
                source.get("drug_name")
            )
        )

        ingredients = (
            extract_active_ingredients(
                product
            )
        )

        declared_strengths = (
            extract_declared_strengths(
                product
            )
        )

        dose_forms = extract_dose_forms(
            product
        )

        routes = extract_routes(
            product
        )

        atc_codes = extract_atc_codes(
            product
        )

        ingredient_names = [
            item["name"]
            for item in ingredients
        ]

        strength_available_count = sum(
            item["strength_available"]
            for item in ingredients
        )

        record = {
            "pzn": meaningful_text(
                source.get("pzn")
            ),
            "source_row": source.get(
                "source_row"
            ),
            "development_cohort": (
                source.get(
                    "_development_cohort"
                )
            ),
            "entry_number": (
                meaningful_text(
                    product.get(
                        "entry_number"
                    )
                )
                or meaningful_text(
                    source.get(
                        "entry_number"
                    )
                )
            ),
            "approval_number": (
                meaningful_text(
                    product.get(
                        "approval_number"
                    )
                )
                or meaningful_text(
                    source.get(
                        "approval_number"
                    )
                )
            ),
            "product_name": product_name,
            "normalised_product_name": (
                normalise_text(
                    product_name
                )
            ),
            "dose_forms": dose_forms,
            "normalised_dose_forms": [
                normalise_text(value)
                for value in dose_forms
            ],
            "routes": routes,
            "normalised_routes": [
                normalise_text(value)
                for value in routes
            ],
            "ingredients": ingredients,
            "ingredient_names": (
                ingredient_names
            ),
            "normalised_ingredient_names": [
                normalise_text(value)
                for value in ingredient_names
            ],
            "declared_strengths": (
                declared_strengths
            ),
            "atc_codes": atc_codes,
            "ingredient_count": len(
                ingredients
            ),
            "strength_available_count": (
                strength_available_count
            ),
            "all_strengths_available": (
                bool(ingredients)
                and strength_available_count
                == len(ingredients)
            ),
            "any_strength_available": (
                strength_available_count > 0
            ),
            "mapping_readiness": (
                source.get(
                    "mapping_readiness"
                )
            ),
            "pack_mapping_ready": (
                source.get(
                    "pack_mapping_ready"
                )
                is True
            ),
            "bfarm_status": source.get(
                "status"
            ),
            "enrichment_status": (
                source.get(
                    "enrichment_status"
                )
            ),
            "global_document_id": (
                meaningful_text(
                    source.get(
                        "global_document_id"
                    )
                )
            ),
            "source_workflow_id": (
                source.get("_workflow_id")
            ),
        }

        features.append(record)

    pzns = [
        record["pzn"]
        for record in features
    ]

    if any(pzn is None for pzn in pzns):
        raise SystemExit(
            "One or more eligible records "
            "has a blank PZN."
        )

    if len(set(pzns)) != len(features):
        raise SystemExit(
            "Eligible PZNs are not unique."
        )

    with output_jsonl.open(
        "w",
        encoding="utf-8",
    ) as handle:
        for record in features:
            handle.write(
                json.dumps(
                    record,
                    ensure_ascii=False,
                )
                + "\n"
            )

    flattened: list[
        dict[str, Any]
    ] = []

    for record in features:
        flattened.append(
            {
                "PZN": record["pzn"],
                "PRODUCT_NAME": (
                    record["product_name"]
                ),
                "DOSE_FORMS": " | ".join(
                    record["dose_forms"]
                ),
                "ROUTES": " | ".join(
                    record["routes"]
                ),
                "INGREDIENT_NAMES": (
                    " | ".join(
                        record[
                            "ingredient_names"
                        ]
                    )
                ),
                "INGREDIENT_COUNT": (
                    record[
                        "ingredient_count"
                    ]
                ),
                "STRENGTH_AVAILABLE_COUNT": (
                    record[
                        "strength_available_count"
                    ]
                ),
                "ANY_STRENGTH_AVAILABLE": (
                    record[
                        "any_strength_available"
                    ]
                ),
                "ALL_STRENGTHS_AVAILABLE": (
                    record[
                        "all_strengths_available"
                    ]
                ),
                "ATC_CODES": " | ".join(
                    item["code"]
                    for item in record[
                        "atc_codes"
                    ]
                ),
                "MAPPING_READINESS": (
                    record[
                        "mapping_readiness"
                    ]
                ),
                "PACK_MAPPING_READY": (
                    record[
                        "pack_mapping_ready"
                    ]
                ),
            }
        )

    pd.DataFrame(
        flattened
    ).to_csv(
        output_csv,
        index=False,
        encoding="utf-8",
    )

    ingredient_count_profile = Counter(
        record["ingredient_count"]
        for record in features
    )

    readiness_profile = Counter(
        str(record["mapping_readiness"])
        for record in features
    )

    summary = {
        "source_records": len(
            source_records
        ),
        "eligible_records": len(
            features
        ),
        "unique_pzns": len(set(pzns)),
        "records_with_ingredients": sum(
            record["ingredient_count"] > 0
            for record in features
        ),
        "records_with_any_strength": sum(
            record["any_strength_available"]
            for record in features
        ),
        "records_with_all_strengths": sum(
            record["all_strengths_available"]
            for record in features
        ),
        "records_with_dose_form": sum(
            bool(record["dose_forms"])
            for record in features
        ),
        "records_with_route": sum(
            bool(record["routes"])
            for record in features
        ),
        "records_with_atc": sum(
            bool(record["atc_codes"])
            for record in features
        ),
        "multi_ingredient_records": sum(
            record["ingredient_count"] > 1
            for record in features
        ),
        "ingredient_count_profile": {
            str(key): value
            for key, value in sorted(
                ingredient_count_profile.items()
            )
        },
        "mapping_readiness_profile": dict(
            readiness_profile
        ),
        "source_file": str(source),
        "output_jsonl": str(
            output_jsonl
        ),
        "output_csv": str(
            output_csv
        ),
    }

    summary_json.write_text(
        json.dumps(
            summary,
            indent=2,
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )

    print(
        "=== MEDKNOWLEDGE SOURCE FEATURES ==="
    )
    print(
        f"Eligible records:             "
        f"{summary['eligible_records']:,}"
    )
    print(
        f"Unique PZNs:                 "
        f"{summary['unique_pzns']:,}"
    )
    print(
        f"Records with ingredients:    "
        f"{summary['records_with_ingredients']:,}"
    )
    print(
        f"Records with any strength:   "
        f"{summary['records_with_any_strength']:,}"
    )
    print(
        f"Records with all strengths:  "
        f"{summary['records_with_all_strengths']:,}"
    )
    print(
        f"Records with dose form:      "
        f"{summary['records_with_dose_form']:,}"
    )
    print(
        f"Records with route:          "
        f"{summary['records_with_route']:,}"
    )
    print(
        f"Records with ATC:            "
        f"{summary['records_with_atc']:,}"
    )
    print(
        f"Multi-ingredient records:    "
        f"{summary['multi_ingredient_records']:,}"
    )
    print()
    print(f"JSONL:   {output_jsonl}")
    print(f"CSV:     {output_csv}")
    print(f"Summary: {summary_json}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
