#!/usr/bin/env python3

import json
from collections import Counter
from pathlib import Path
from typing import Any


INPUT = Path(
    "output/medknowledge_pack_matching/"
    "medk_2360_brand_entity_status.jsonl"
)

INDEX = Path(
    "output/medknowledge_index/"
    "medknowledge_gcn_candidate_index.jsonl"
)

OUTPUT = Path(
    "output/medknowledge_pack_matching/"
    "medk_2360_pack_content_status.jsonl"
)

SUMMARY = Path(
    "output/medknowledge_pack_matching/"
    "medk_2360_pack_content_status_summary.json"
)


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    with path.open(encoding="utf-8") as handle:
        return [
            json.loads(line)
            for line in handle
            if line.strip()
        ]


def normalise_gcn(value: Any) -> str | None:
    if value in (None, ""):
        return None

    try:
        return str(int(value))
    except (TypeError, ValueError):
        value = str(value).strip()
        return value or None


def numeric(value: Any) -> float | None:
    if value in (None, ""):
        return None

    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def medk_total_quantity(
    product: dict[str, Any],
) -> float | None:
    package_size = numeric(
        product.get("package_size")
    )

    package_count = numeric(
        product.get("package_count")
    )

    if package_size is None:
        return None

    if package_count is None:
        package_count = 1.0

    return package_size * package_count


def matching_brand_medids(
    record: dict[str, Any],
) -> set[str]:
    output = set()

    for entity in (
        record.get("matching_brand_entities")
        or []
    ):
        medid = entity.get("brand_medid")

        if medid not in (None, ""):
            output.add(str(medid))

    return output


def serialise_product(
    product: dict[str, Any],
) -> dict[str, Any]:
    return {
        "product_id": product.get("product_id"),
        "product_brand_name": product.get(
            "product_brand_name"
        ),
        "product_label_name": product.get(
            "product_label_name"
        ),
        "brand_medid": product.get("brand_medid"),
        "brand_medid_description": product.get(
            "brand_medid_description"
        ),
        "generic_medid": product.get(
            "generic_medid"
        ),
        "package_description": product.get(
            "package_description"
        ),
        "package_size": product.get(
            "package_size"
        ),
        "package_unit": product.get(
            "package_unit"
        ),
        "package_count": product.get(
            "package_count"
        ),
        "calculated_total_quantity": (
            medk_total_quantity(product)
        ),
    }


def classify_record(
    record: dict[str, Any],
    medk: dict[str, Any] | None,
) -> dict[str, Any]:
    output = {
        **record,
        "pack_content_status": None,
        "german_pack_quantity": None,
        "german_pack_quantity_unit": None,
        "same_quantity_product_count": 0,
        "same_quantity_matching_brand_count": 0,
        "same_quantity_other_brand_count": 0,
        "same_quantity_products": [],
        "same_quantity_matching_brand_products": [],
        "same_quantity_other_brand_products": [],
        "pack_assessment_notes": [],
    }

    selected_gcn = record.get("selected_gcn")

    if selected_gcn is None:
        output["pack_content_status"] = (
            "PACK_NOT_ASSESSABLE_NO_GENERIC_TARGET"
        )
        return output

    source_pack = record.get("source_pack")

    if not source_pack:
        output["pack_content_status"] = (
            "GERMAN_PACK_DATA_UNAVAILABLE"
        )
        return output

    quantity = numeric(
        source_pack.get("total_quantity")
    )
    quantity_unit = source_pack.get(
        "quantity_unit"
    )

    output["german_pack_quantity"] = quantity
    output["german_pack_quantity_unit"] = (
        quantity_unit
    )

    if quantity is None:
        output["pack_content_status"] = (
            "GERMAN_PACK_QUANTITY_UNUSABLE"
        )
        return output

    if quantity_unit != "unit":
        output["pack_content_status"] = (
            "PACK_MEASUREMENT_NOT_YET_SUPPORTED"
        )
        output["pack_assessment_notes"].append(
            "Current deterministic comparison supports "
            "discrete unit-count packs only."
        )
        return output

    if medk is None:
        output["pack_content_status"] = (
            "PACK_NOT_ASSESSABLE_GCN_NOT_IN_INDEX"
        )
        return output

    products = medk.get("products", []) or []

    if not products:
        output["pack_content_status"] = (
            "NO_MEDK_PACKAGED_PRODUCT_CONTENT"
        )
        return output

    comparable = [
        product
        for product in products
        if str(product.get("package_unit")) == "1"
        and medk_total_quantity(product) is not None
    ]

    if not comparable:
        output["pack_content_status"] = (
            "NO_COMPARABLE_MEDK_PACK_QUANTITY"
        )
        return output

    tolerance = 1e-9

    same_quantity = [
        product
        for product in comparable
        if abs(
            medk_total_quantity(product) - quantity
        ) <= tolerance
    ]

    output["same_quantity_product_count"] = len(
        same_quantity
    )
    output["same_quantity_products"] = [
        serialise_product(product)
        for product in same_quantity
    ]

    brand_medids = matching_brand_medids(record)

    same_brand = [
        product
        for product in same_quantity
        if (
            product.get("brand_medid") not in (None, "")
            and str(product.get("brand_medid"))
            in brand_medids
        )
    ]

    other_brand = [
        product
        for product in same_quantity
        if product not in same_brand
    ]

    output[
        "same_quantity_matching_brand_count"
    ] = len(same_brand)

    output[
        "same_quantity_other_brand_count"
    ] = len(other_brand)

    output[
        "same_quantity_matching_brand_products"
    ] = [
        serialise_product(product)
        for product in same_brand
    ]

    output[
        "same_quantity_other_brand_products"
    ] = [
        serialise_product(product)
        for product in other_brand
    ]

    if same_brand:
        if len(same_brand) == 1:
            output["pack_content_status"] = (
                "SINGLE_MATCHING_BRAND_AND_QUANTITY_PACK"
            )
        else:
            output["pack_content_status"] = (
                "MULTIPLE_MATCHING_BRAND_AND_QUANTITY_PACKS"
            )

    elif same_quantity:
        output["pack_content_status"] = (
            "EQUIVALENT_QUANTITY_PACK_OTHER_OR_UNKNOWN_BRAND"
        )

    else:
        output["pack_content_status"] = (
            "MEDK_PRODUCTS_EXIST_GERMAN_QUANTITY_ABSENT"
        )

    return output


def main() -> None:
    records = load_jsonl(INPUT)

    index_by_gcn = {
        normalise_gcn(record.get("gcn_seqno")): record
        for record in load_jsonl(INDEX)
    }

    output_records = []

    for record in records:
        selected_gcn = normalise_gcn(
            record.get("selected_gcn")
        )

        medk = (
            index_by_gcn.get(selected_gcn)
            if selected_gcn
            else None
        )

        output_records.append(
            classify_record(record, medk)
        )

    with OUTPUT.open("w", encoding="utf-8") as handle:
        for record in output_records:
            handle.write(
                json.dumps(
                    record,
                    ensure_ascii=False,
                )
                + "\n"
            )

    counts = Counter(
        record["pack_content_status"]
        for record in output_records
    )

    linked = [
        record
        for record in output_records
        if record.get("selected_gcn") is not None
    ]

    pack_available = [
        record
        for record in linked
        if record.get("source_pack")
    ]

    comparison_ready = [
        record
        for record in pack_available
        if record["pack_content_status"]
        in {
            "SINGLE_MATCHING_BRAND_AND_QUANTITY_PACK",
            "MULTIPLE_MATCHING_BRAND_AND_QUANTITY_PACKS",
            "EQUIVALENT_QUANTITY_PACK_OTHER_OR_UNKNOWN_BRAND",
            "MEDK_PRODUCTS_EXIST_GERMAN_QUANTITY_ABSENT",
        }
    ]

    summary = {
        "record_count": len(output_records),
        "records_with_selected_gcn": len(linked),
        "linked_records_with_german_pack": len(
            pack_available
        ),
        "comparison_ready_records": len(
            comparison_ready
        ),
        "pack_content_status_counts": dict(
            counts.most_common()
        ),
        "records_with_matching_brand_and_quantity": sum(
            record["pack_content_status"]
            in {
                "SINGLE_MATCHING_BRAND_AND_QUANTITY_PACK",
                "MULTIPLE_MATCHING_BRAND_AND_QUANTITY_PACKS",
            }
            for record in output_records
        ),
        "records_with_quantity_match_other_or_unknown_brand": sum(
            record["pack_content_status"]
            == (
                "EQUIVALENT_QUANTITY_PACK_"
                "OTHER_OR_UNKNOWN_BRAND"
            )
            for record in output_records
        ),
        "records_with_products_but_quantity_absent": sum(
            record["pack_content_status"]
            == (
                "MEDK_PRODUCTS_EXIST_"
                "GERMAN_QUANTITY_ABSENT"
            )
            for record in output_records
        ),
        "interpretation": (
            "Pack comparison is restricted to discrete-unit "
            "German packs and Med Knowledge package_unit 1. "
            "Matching brand means a previously identified "
            "brand entity under the selected GCN."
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

    print("\nPACK CONTENT STATUS")

    for status, count in counts.most_common():
        print(f"{count:5d}  {status}")


if __name__ == "__main__":
    main()
