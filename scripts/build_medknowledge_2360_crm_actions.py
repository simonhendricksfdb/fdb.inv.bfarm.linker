#!/usr/bin/env python3

import csv
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any


INPUT = Path(
    "output/medknowledge_pack_matching/"
    "medk_2360_pack_content_status.jsonl"
)

OUTPUT = Path(
    "output/medknowledge_pack_matching/"
    "medk_2360_crm_content_actions.jsonl"
)

SUMMARY = Path(
    "output/medknowledge_pack_matching/"
    "medk_2360_crm_content_actions_summary.json"
)

CSV_OUTPUT = Path(
    "output/medknowledge_pack_matching/"
    "medk_2360_crm_content_actions.csv"
)


CONFIRMED_GENERIC_STATUSES = {
    "GENERIC_CONCEPT_IDENTIFIED",
}

PROVISIONAL_GENERIC_STATUSES = {
    "GENERIC_CONCEPT_PROPOSED_UNVALIDATED",
    "GENERIC_CONCEPT_LIKELY_REVIEW_LIGHT",
    "GENERIC_CONCEPT_POSSIBLE_SUBSTANTIVE_REVIEW",
}


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    with path.open(encoding="utf-8") as handle:
        return [
            json.loads(line)
            for line in handle
            if line.strip()
        ]


def generic_evidence_level(
    record: dict[str, Any],
) -> str:
    status = record.get("generic_content_status")

    if status in CONFIRMED_GENERIC_STATUSES:
        return "IDENTIFIED"

    if status in PROVISIONAL_GENERIC_STATUSES:
        return "PROVISIONAL"

    if status == "NO_GENERIC_TARGET_IDENTIFIED":
        return "NOT_IDENTIFIED"

    return "UNRESOLVED"


def brand_exists(
    record: dict[str, Any],
) -> bool:
    return record.get("brand_entity_status") in {
        "EXISTING_BRAND_ENTITY_FOUND",
        "MULTIPLE_EXISTING_BRAND_ENTITIES_FOUND",
    }


def derive_crm_action(
    record: dict[str, Any],
) -> dict[str, Any]:
    generic_level = generic_evidence_level(record)

    generic_status = record.get(
        "generic_content_status"
    )
    brand_status = record.get(
        "brand_entity_status"
    )
    pack_status = record.get(
        "pack_content_status"
    )

    existing_brand = brand_exists(record)

    result = {
        "crm_content_state": None,
        "recommended_crm_action": None,
        "crm_action_confidence": None,
        "crm_action_basis": [],
        "generic_evidence_level": generic_level,
        "existing_generic_reuse_candidate": False,
        "existing_brand_reuse_candidate": False,
        "existing_pack_reuse_candidate": False,
        "new_generic_required": None,
        "new_brand_required": None,
        "new_pack_required": None,
    }

    if generic_level == "NOT_IDENTIFIED":
        result.update({
            "crm_content_state": (
                "GENERIC_NOT_IDENTIFIED"
            ),
            "recommended_crm_action": (
                "INVESTIGATE_OR_CREATE_FULL_CONTENT_HIERARCHY"
            ),
            "crm_action_confidence": "PROVISIONAL",
            "new_generic_required": None,
            "new_brand_required": None,
            "new_pack_required": None,
        })

        result["crm_action_basis"].append(
            "No suitable existing generic target was "
            "identified by the current pipeline."
        )

        return result

    if generic_level == "UNRESOLVED":
        result.update({
            "crm_content_state": (
                "CONTENT_STATE_UNRESOLVED"
            ),
            "recommended_crm_action": (
                "INVESTIGATE_PIPELINE_RESULT"
            ),
            "crm_action_confidence": "UNKNOWN",
        })

        return result

    result["existing_generic_reuse_candidate"] = True
    result["new_generic_required"] = False

    confidence = (
        "HIGH"
        if generic_level == "IDENTIFIED"
        else "CONDITIONAL_ON_GENERIC_VALIDATION"
    )

    result["crm_action_confidence"] = confidence

    if pack_status == (
        "SINGLE_MATCHING_BRAND_AND_QUANTITY_PACK"
    ):
        result.update({
            "crm_content_state": (
                "GENERIC_BRAND_AND_EQUIVALENT_PACK_EXIST"
            ),
            "recommended_crm_action": (
                "REUSE_GENERIC_BRAND_AND_PACK_CANDIDATE"
            ),
            "existing_brand_reuse_candidate": True,
            "existing_pack_reuse_candidate": True,
            "new_brand_required": False,
            "new_pack_required": False,
        })

    elif pack_status == (
        "MULTIPLE_MATCHING_BRAND_AND_QUANTITY_PACKS"
    ):
        result.update({
            "crm_content_state": (
                "GENERIC_BRAND_AND_MULTIPLE_EQUIVALENT_PACKS_EXIST"
            ),
            "recommended_crm_action": (
                "REUSE_GENERIC_AND_BRAND_SELECT_OR_CREATE_PACK"
            ),
            "existing_brand_reuse_candidate": True,
            "existing_pack_reuse_candidate": True,
            "new_brand_required": False,
            "new_pack_required": None,
        })

    elif pack_status == (
        "EQUIVALENT_QUANTITY_PACK_OTHER_OR_UNKNOWN_BRAND"
    ):
        if existing_brand:
            result.update({
                "crm_content_state": (
                    "GENERIC_AND_BRAND_EXIST_"
                    "GERMAN_BRAND_PACK_NOT_FOUND"
                ),
                "recommended_crm_action": (
                    "REUSE_GENERIC_AND_BRAND_CREATE_PACK"
                ),
                "existing_brand_reuse_candidate": True,
                "existing_pack_reuse_candidate": False,
                "new_brand_required": False,
                "new_pack_required": True,
            })
        else:
            result.update({
                "crm_content_state": (
                    "GENERIC_AND_EQUIVALENT_OTHER_BRAND_PACK_EXIST"
                ),
                "recommended_crm_action": (
                    "REUSE_GENERIC_CREATE_BRAND_AND_PACK"
                ),
                "existing_brand_reuse_candidate": False,
                "existing_pack_reuse_candidate": False,
                "new_brand_required": True,
                "new_pack_required": True,
            })

    elif pack_status == (
        "MEDK_PRODUCTS_EXIST_GERMAN_QUANTITY_ABSENT"
    ):
        if existing_brand:
            result.update({
                "crm_content_state": (
                    "GENERIC_AND_BRAND_EXIST_PACK_MISSING"
                ),
                "recommended_crm_action": (
                    "REUSE_GENERIC_AND_BRAND_CREATE_PACK"
                ),
                "existing_brand_reuse_candidate": True,
                "existing_pack_reuse_candidate": False,
                "new_brand_required": False,
                "new_pack_required": True,
            })
        else:
            result.update({
                "crm_content_state": (
                    "GENERIC_EXISTS_BRAND_AND_PACK_MISSING"
                ),
                "recommended_crm_action": (
                    "REUSE_GENERIC_CREATE_BRAND_AND_PACK"
                ),
                "existing_brand_reuse_candidate": False,
                "existing_pack_reuse_candidate": False,
                "new_brand_required": True,
                "new_pack_required": True,
            })

    elif pack_status == (
        "NO_MEDK_PACKAGED_PRODUCT_CONTENT"
    ):
        result.update({
            "crm_content_state": (
                "GENERIC_EXISTS_NO_COMMERCIAL_CONTENT"
            ),
            "recommended_crm_action": (
                "REUSE_GENERIC_CREATE_BRAND_AND_PACK"
            ),
            "existing_brand_reuse_candidate": False,
            "existing_pack_reuse_candidate": False,
            "new_brand_required": True,
            "new_pack_required": True,
        })

    elif pack_status == "GERMAN_PACK_DATA_UNAVAILABLE":
        if existing_brand:
            result.update({
                "crm_content_state": (
                    "GENERIC_AND_BRAND_EXIST_PACK_UNASSESSED"
                ),
                "recommended_crm_action": (
                    "REUSE_GENERIC_AND_BRAND_RESOLVE_PACK_DATA"
                ),
                "existing_brand_reuse_candidate": True,
                "existing_pack_reuse_candidate": False,
                "new_brand_required": False,
                "new_pack_required": None,
            })
        elif brand_status == (
            "NO_EXISTING_COMMERCIAL_CONTENT"
        ):
            result.update({
                "crm_content_state": (
                    "GENERIC_EXISTS_NO_COMMERCIAL_CONTENT_"
                    "PACK_UNASSESSED"
                ),
                "recommended_crm_action": (
                    "REUSE_GENERIC_CREATE_BRAND_"
                    "AND_RESOLVE_PACK"
                ),
                "existing_brand_reuse_candidate": False,
                "existing_pack_reuse_candidate": False,
                "new_brand_required": True,
                "new_pack_required": None,
            })
        else:
            result.update({
                "crm_content_state": (
                    "GENERIC_EXISTS_BRAND_NOT_FOUND_"
                    "PACK_UNASSESSED"
                ),
                "recommended_crm_action": (
                    "REUSE_GENERIC_CREATE_BRAND_"
                    "AND_RESOLVE_PACK"
                ),
                "existing_brand_reuse_candidate": False,
                "existing_pack_reuse_candidate": False,
                "new_brand_required": True,
                "new_pack_required": None,
            })

    elif pack_status == (
        "PACK_MEASUREMENT_NOT_YET_SUPPORTED"
    ):
        result.update({
            "crm_content_state": (
                "GENERIC_EXISTS_PACK_TYPE_NOT_YET_ASSESSED"
            ),
            "recommended_crm_action": (
                "RESOLVE_NON_DISCRETE_PACK_MAPPING"
            ),
            "existing_brand_reuse_candidate": existing_brand,
            "existing_pack_reuse_candidate": False,
            "new_brand_required": (
                False if existing_brand else True
            ),
            "new_pack_required": None,
        })

    elif pack_status == (
        "NO_COMPARABLE_MEDK_PACK_QUANTITY"
    ):
        result.update({
            "crm_content_state": (
                "GENERIC_EXISTS_MEDK_PACK_NOT_COMPARABLE"
            ),
            "recommended_crm_action": (
                "RESOLVE_MEDK_PACK_UNIT_MAPPING"
            ),
            "existing_brand_reuse_candidate": existing_brand,
            "existing_pack_reuse_candidate": False,
            "new_brand_required": (
                False if existing_brand else True
            ),
            "new_pack_required": None,
        })

    else:
        result.update({
            "crm_content_state": (
                "CONTENT_STATE_REQUIRES_INVESTIGATION"
            ),
            "recommended_crm_action": (
                "INVESTIGATE_COMBINED_CONTENT_STATE"
            ),
            "new_brand_required": None,
            "new_pack_required": None,
        })

    result["crm_action_basis"].extend([
        f"Generic status: {generic_status}",
        f"Brand status: {brand_status}",
        f"Pack status: {pack_status}",
    ])

    if generic_level == "PROVISIONAL":
        result["crm_action_basis"].append(
            "The CRM action is conditional on validation "
            "of the selected generic concept."
        )

    if result["existing_pack_reuse_candidate"]:
        result["crm_action_basis"].append(
            "Equivalent pack evidence is based on matching "
            "brand entity and discrete-unit quantity; exact "
            "German commercial pack identity is not proven."
        )

    return result


def selected_brand_details(
    record: dict[str, Any],
) -> tuple[Any, Any]:
    entity = record.get(
        "best_brand_entity_candidate"
    ) or {}

    return (
        entity.get("brand_medid"),
        entity.get("brand_name"),
    )


def selected_pack_details(
    record: dict[str, Any],
) -> tuple[Any, Any, Any]:
    products = (
        record.get(
            "same_quantity_matching_brand_products"
        )
        or record.get("same_quantity_products")
        or []
    )

    if not products:
        return None, None, None

    product = products[0]

    return (
        product.get("product_id"),
        product.get("product_label_name"),
        product.get("package_description"),
    )


def main() -> None:
    records = load_jsonl(INPUT)
    output_records = []

    for record in records:
        brand_medid, brand_name = (
            selected_brand_details(record)
        )

        (
            product_id,
            product_label,
            package_description,
        ) = selected_pack_details(record)

        output_records.append({
            **record,
            **derive_crm_action(record),
            "candidate_existing_brand_medid": brand_medid,
            "candidate_existing_brand_name": brand_name,
            "candidate_existing_product_id": product_id,
            "candidate_existing_product_label": (
                product_label
            ),
            "candidate_existing_package_description": (
                package_description
            ),
        })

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

    state_counts = Counter(
        record["crm_content_state"]
        for record in output_records
    )

    action_counts = Counter(
        record["recommended_crm_action"]
        for record in output_records
    )

    generic_level_counts = Counter(
        record["generic_evidence_level"]
        for record in output_records
    )

    by_generic_level = defaultdict(Counter)

    for record in output_records:
        by_generic_level[
            record["generic_evidence_level"]
        ][
            record["recommended_crm_action"]
        ] += 1

    summary = {
        "record_count": len(output_records),
        "generic_evidence_level_counts": dict(
            generic_level_counts.most_common()
        ),
        "crm_content_state_counts": dict(
            state_counts.most_common()
        ),
        "recommended_crm_action_counts": dict(
            action_counts.most_common()
        ),
        "recommended_actions_by_generic_evidence": {
            level: dict(counts.most_common())
            for level, counts
            in by_generic_level.items()
        },
        "records_with_existing_generic_candidate": sum(
            record[
                "existing_generic_reuse_candidate"
            ]
            for record in output_records
        ),
        "records_with_existing_brand_candidate": sum(
            record[
                "existing_brand_reuse_candidate"
            ]
            for record in output_records
        ),
        "records_with_existing_pack_candidate": sum(
            record[
                "existing_pack_reuse_candidate"
            ]
            for record in output_records
        ),
        "interpretation": (
            "CRM actions describe likely reuse and creation "
            "requirements. Actions based on provisional GCNs "
            "remain conditional on validation. Equivalent pack "
            "evidence does not prove exact German commercial "
            "pack identity."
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

    csv_fields = [
        "pzn",
        "product_name",
        "assessment_cohort",
        "operational_tier",
        "generic_content_status",
        "generic_evidence_level",
        "selected_gcn",
        "medk_generic_name",
        "brand_entity_status",
        "candidate_existing_brand_medid",
        "candidate_existing_brand_name",
        "pack_content_status",
        "german_pack_quantity",
        "german_pack_quantity_unit",
        "candidate_existing_product_id",
        "candidate_existing_product_label",
        "candidate_existing_package_description",
        "crm_content_state",
        "recommended_crm_action",
        "crm_action_confidence",
        "existing_generic_reuse_candidate",
        "existing_brand_reuse_candidate",
        "existing_pack_reuse_candidate",
        "new_generic_required",
        "new_brand_required",
        "new_pack_required",
    ]

    with CSV_OUTPUT.open(
        "w",
        encoding="utf-8",
        newline="",
    ) as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=csv_fields,
            extrasaction="ignore",
        )

        writer.writeheader()
        writer.writerows(output_records)

    print(f"Records written: {len(output_records):,}")
    print(f"JSONL: {OUTPUT}")
    print(f"CSV: {CSV_OUTPUT}")
    print(f"Summary: {SUMMARY}")

    print("\nRECOMMENDED CRM ACTIONS")

    for action, count in action_counts.most_common():
        print(f"{count:5d}  {action}")


if __name__ == "__main__":
    main()
