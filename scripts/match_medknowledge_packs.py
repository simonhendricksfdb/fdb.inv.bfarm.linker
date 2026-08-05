#!/usr/bin/env python3

import argparse
import json
import math
from collections import Counter
from pathlib import Path
from typing import Any


DEFAULT_INPUT = Path(
    "output/medknowledge_pack_matching/"
    "pack_comparison_input.jsonl"
)

DEFAULT_OUTPUT = Path(
    "output/medknowledge_pack_matching/"
    "pack_match_results.jsonl"
)

DEFAULT_SUMMARY = Path(
    "output/medknowledge_pack_matching/"
    "pack_match_summary.json"
)


DISCRETE_PACKAGE_DESCRIPTIONS = {
    "Blister Pack",
    "Bottle",
    "Box",
    "Jar",
    "Sachet",
    "Single Dose Unit",
    "Blister Pack + Device",
}


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    with path.open(encoding="utf-8") as handle:
        return [
            json.loads(line)
            for line in handle
            if line.strip()
        ]


def to_number(value: Any) -> float | None:
    if value in (None, ""):
        return None

    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def same_number(
    left: float | None,
    right: float | None,
    tolerance: float = 1e-9,
) -> bool:
    if left is None or right is None:
        return False

    return math.isclose(
        left,
        right,
        rel_tol=0.0,
        abs_tol=tolerance,
    )


def normalised_total_quantity(
    product: dict[str, Any],
) -> float | None:
    package_size = to_number(
        product.get("package_size")
    )
    package_count = to_number(
        product.get("package_count")
    )

    if package_size is None:
        return None

    if package_count is None:
        package_count = 1.0

    return package_size * package_count


def evaluate_product(
    source_quantity: float,
    product: dict[str, Any],
) -> dict[str, Any]:
    package_unit = str(
        product.get("package_unit") or ""
    ).strip()

    package_description = str(
        product.get("package_description") or ""
    ).strip()

    package_size = to_number(
        product.get("package_size")
    )
    package_count = to_number(
        product.get("package_count")
    )
    total_quantity = normalised_total_quantity(
        product
    )

    evidence = []
    limitations = []

    if package_unit != "1":
        limitations.append(
            "MEDK_PACKAGE_UNIT_NOT_DISCRETE_UNIT"
        )

    if package_size is None:
        limitations.append(
            "MEDK_PACKAGE_SIZE_MISSING"
        )

    if package_count is None:
        evidence.append(
            "PACKAGE_COUNT_DEFAULTED_TO_ONE"
        )
    else:
        evidence.append(
            "PACKAGE_COUNT_AVAILABLE"
        )

    if package_description:
        evidence.append(
            "PACKAGE_DESCRIPTION_AVAILABLE"
        )
    else:
        limitations.append(
            "PACKAGE_DESCRIPTION_MISSING"
        )

    if (
        package_description
        and package_description
        not in DISCRETE_PACKAGE_DESCRIPTIONS
    ):
        limitations.append(
            "PACKAGE_DESCRIPTION_REQUIRES_REVIEW"
        )

    quantity_match = (
        package_unit == "1"
        and same_number(
            source_quantity,
            total_quantity,
        )
    )

    if quantity_match:
        evidence.append(
            "TOTAL_DISCRETE_UNIT_QUANTITY_MATCH"
        )
    elif total_quantity is not None:
        evidence.append(
            "TOTAL_DISCRETE_UNIT_QUANTITY_DIFFERS"
        )

    return {
        "product_id": product.get("product_id"),
        "product_brand_name": product.get(
            "product_brand_name"
        ),
        "product_label_name": product.get(
            "product_label_name"
        ),
        "brand_medid": product.get(
            "brand_medid"
        ),
        "generic_medid": product.get(
            "generic_medid"
        ),
        "package_description": (
            package_description or None
        ),
        "package_size": package_size,
        "package_unit": package_unit or None,
        "package_count": (
            package_count
            if package_count is not None
            else 1.0
        ),
        "normalised_total_quantity": (
            total_quantity
        ),
        "quantity_match": quantity_match,
        "evidence": evidence,
        "limitations": limitations,
    }


def classify_record(
    record: dict[str, Any],
) -> dict[str, Any]:
    source_pack = record.get(
        "source_pack"
    ) or {}

    source_quantity = to_number(
        source_pack.get("total_quantity")
    )
    source_unit = str(
        source_pack.get("quantity_unit") or ""
    ).strip().lower()

    products = record.get(
        "medk_products"
    ) or []

    result = {
        "pzn": record.get("pzn"),
        "german_product": record.get(
            "german_product"
        ),
        "adjudicated_gcn": record.get(
            "adjudicated_gcn"
        ),
        "medk_generic_name": record.get(
            "medk_generic_name"
        ),
        "medk_dose_form": record.get(
            "medk_dose_form"
        ),
        "source_pack": source_pack,
        "medk_product_count": len(products),
        "pack_match_status": None,
        "matched_medk_product_ids": [],
        "matched_medk_products": [],
        "all_medk_pack_candidates": [],
        "pack_match_evidence": [],
        "pack_match_limitations": [],
    }

    if source_quantity is None:
        result["pack_match_status"] = (
            "PACK_DATA_INSUFFICIENT"
        )
        result["pack_match_limitations"].append(
            "SOURCE_PACK_QUANTITY_MISSING"
        )
        return result

    if source_unit != "unit":
        result["pack_match_status"] = (
            "PACK_REPRESENTATION_UNSUPPORTED"
        )
        result["pack_match_limitations"].append(
            "SOURCE_PACK_UNIT_NOT_DISCRETE_UNIT"
        )
        return result

    if not products:
        result["pack_match_status"] = (
            "NO_MEDK_PACKAGED_PRODUCT_FOR_GCN"
        )
        return result

    evaluated = [
        evaluate_product(
            source_quantity,
            product,
        )
        for product in products
    ]

    result["all_medk_pack_candidates"] = (
        evaluated
    )

    matches = [
        candidate
        for candidate in evaluated
        if candidate["quantity_match"]
    ]

    if not matches:
        result["pack_match_status"] = (
            "PRODUCT_PRESENT_PACK_ABSENT"
        )
        result["pack_match_evidence"].append(
            "GCN_HAS_MEDK_PACKAGED_PRODUCTS"
        )
        result["pack_match_evidence"].append(
            "NO_MATCHING_DISCRETE_UNIT_QUANTITY"
        )
        return result

    result["matched_medk_product_ids"] = [
        candidate["product_id"]
        for candidate in matches
    ]

    result["matched_medk_products"] = (
        matches
    )

    if len(matches) == 1:
        result["pack_match_status"] = (
            "EXACT_PACK_QUANTITY_MATCH"
        )
    else:
        result["pack_match_status"] = (
            "MULTIPLE_MEDK_PRODUCTS_MATCH_PACK"
        )

    result["pack_match_evidence"].append(
        "GCN_HAS_MEDK_PACKAGED_PRODUCTS"
    )
    result["pack_match_evidence"].append(
        "TOTAL_DISCRETE_UNIT_QUANTITY_MATCH"
    )

    descriptions = {
        candidate.get("package_description")
        for candidate in matches
        if candidate.get(
            "package_description"
        )
    }

    if len(descriptions) == 1:
        result["pack_match_evidence"].append(
            "CONSISTENT_MEDK_PACKAGE_DESCRIPTION"
        )
    elif len(descriptions) > 1:
        result["pack_match_limitations"].append(
            "MULTIPLE_MEDK_PACKAGE_DESCRIPTIONS"
        )

    return result


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Compare German discrete-unit pack "
            "quantities with packaged Med Knowledge "
            "products linked to an accepted GCN."
        )
    )

    parser.add_argument(
        "--input",
        type=Path,
        default=DEFAULT_INPUT,
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT,
    )
    parser.add_argument(
        "--summary",
        type=Path,
        default=DEFAULT_SUMMARY,
    )

    args = parser.parse_args()

    records = load_jsonl(args.input)

    results = [
        classify_record(record)
        for record in records
    ]

    args.output.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    with args.output.open(
        "w",
        encoding="utf-8",
    ) as handle:
        for result in results:
            handle.write(
                json.dumps(
                    result,
                    ensure_ascii=False,
                )
                + "\n"
            )

    status_counts = Counter(
        result["pack_match_status"]
        for result in results
    )

    summary = {
        "input_record_count": len(records),
        "output_record_count": len(results),
        "status_counts": dict(
            sorted(
                status_counts.items()
            )
        ),
        "records_with_any_pack_match": sum(
            count
            for status, count
            in status_counts.items()
            if status in {
                "EXACT_PACK_QUANTITY_MATCH",
                "MULTIPLE_MEDK_PRODUCTS_MATCH_PACK",
            }
        ),
        "scope": (
            "Discrete-unit German packs only. "
            "Comparison uses Med Knowledge "
            "package_size multiplied by "
            "package_count where package_unit=1."
        ),
        "limitations": [
            (
                "A quantity match establishes that "
                "an equivalent pack quantity exists "
                "under the accepted GCN."
            ),
            (
                "It does not establish that the "
                "German brand or commercial package "
                "is represented exactly."
            ),
            (
                "Container, device, nested-pack and "
                "market-specific equivalence require "
                "separate validation."
            ),
        ],
    }

    args.summary.write_text(
        json.dumps(
            summary,
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    print(f"Input records: {len(records):,}")
    print(f"Results: {args.output}")
    print(f"Summary: {args.summary}")

    print("\nSTATUS COUNTS")
    for status, count in (
        status_counts.most_common()
    ):
        print(f"{count:5d}  {status}")


if __name__ == "__main__":
    main()
