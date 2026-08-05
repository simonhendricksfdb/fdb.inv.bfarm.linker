from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pandas as pd


REFERENCE_DIR = Path("data/medknowledge/reference")
VALIDATION_DIR = Path("output/medknowledge_validation")
OUTPUT_DIR = Path("output/medknowledge_index")

OUTPUT_JSONL = OUTPUT_DIR / "medknowledge_gcn_candidate_index.jsonl"
OUTPUT_CSV = OUTPUT_DIR / "medknowledge_gcn_candidate_index.csv"
SUMMARY_JSON = OUTPUT_DIR / "medknowledge_gcn_candidate_index_summary.json"


def read_csv(filename: str) -> pd.DataFrame:
    return pd.read_csv(
        REFERENCE_DIR / filename,
        encoding="utf-8-sig",
        na_values=["NULL", "null", ""],
        keep_default_na=True,
        low_memory=False,
    )


def clean_text(value: object) -> str | None:
    if pd.isna(value):
        return None

    text = re.sub(r"\s+", " ", str(value).strip())

    if not text:
        return None

    return text


def normalise_text(value: object) -> str:
    text = clean_text(value)

    if text is None:
        return ""

    return text.casefold()


def to_int(value: object) -> int | None:
    if pd.isna(value):
        return None

    number = pd.to_numeric(
        pd.Series([value]),
        errors="coerce",
    ).iloc[0]

    if pd.isna(number):
        return None

    return int(number)


def to_float(value: object) -> float | None:
    if pd.isna(value):
        return None

    number = pd.to_numeric(
        pd.Series([value]),
        errors="coerce",
    ).iloc[0]

    if pd.isna(number):
        return None

    return float(number)


def non_zero_float(value: object) -> float | None:
    number = to_float(value)

    if number is None or number == 0:
        return None

    return number


def unique_sorted(values: list[object]) -> list[int]:
    resolved = {
        integer
        for value in values
        if (integer := to_int(value)) is not None
    }

    return sorted(resolved)


def main() -> int:
    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    formulations = read_csv(
        "medk_clinical_formulations.csv"
    )

    ingredients = read_csv(
        "medk_clinical_formulation_ingredients.csv"
    )

    strengths = read_csv(
        "medk_clinical_formulation_strengths.csv"
    )

    medications = read_csv(
        "medk_medications.csv"
    )

    medid_gcn_links = read_csv(
        "medk_medid_gcn_links.csv"
    )

    products = read_csv(
        "medk_current_product_medication_links.csv"
    )

    manual_review = pd.read_csv(
        VALIDATION_DIR
        / "ingredient_strength_manual_review.csv"
    )

    for frame in (
        formulations,
        ingredients,
        strengths,
        medications,
        medid_gcn_links,
        products,
        manual_review,
    ):
        if "GCN_SEQNO" in frame.columns:
            frame["GCN_SEQNO"] = pd.to_numeric(
                frame["GCN_SEQNO"],
                errors="coerce",
            ).astype("Int64")

    ingredients["HIC_SEQN"] = pd.to_numeric(
        ingredients["HIC_SEQN"],
        errors="coerce",
    ).astype("Int64")

    ingredients["HIC4_SEQN"] = pd.to_numeric(
        ingredients["HIC4_SEQN"],
        errors="coerce",
    ).astype("Int64")

    ingredients["INGREDIENT_SEQUENCE"] = pd.to_numeric(
        ingredients["INGREDIENT_SEQUENCE"],
        errors="coerce",
    ).astype("Int64")

    strengths["HIC_SEQN"] = pd.to_numeric(
        strengths["HIC_SEQN"],
        errors="coerce",
    ).astype("Int64")

    exact_strength_keys = {
        (
            to_int(row.GCN_SEQNO),
            to_int(row.HIC_SEQN),
        )
        for row in strengths.itertuples()
    }

    strength_rows_by_key: dict[
        tuple[int | None, int | None],
        list[dict[str, object]],
    ] = {}

    for row in strengths.to_dict("records"):
        key = (
            to_int(row.get("GCN_SEQNO")),
            to_int(row.get("HIC_SEQN")),
        )

        strength_rows_by_key.setdefault(
            key,
            [],
        ).append(row)

    ingredient_records_by_gcn: dict[
        int,
        list[dict[str, object]],
    ] = {}

    matched_strength_keys: set[
        tuple[int | None, int | None]
    ] = set()

    for row in ingredients.to_dict("records"):
        gcn = to_int(row.get("GCN_SEQNO"))
        hic = to_int(row.get("HIC_SEQN"))
        hic4 = to_int(row.get("HIC4_SEQN"))

        exact_key = (gcn, hic)
        fallback_key = (gcn, hic4)

        linked_strengths: list[dict[str, object]] = []
        join_method = "UNMATCHED"

        if exact_key in strength_rows_by_key:
            linked_strengths = strength_rows_by_key[
                exact_key
            ]
            matched_strength_keys.add(exact_key)
            join_method = "EXACT_HIC_SEQN"

        elif fallback_key in strength_rows_by_key:
            linked_strengths = strength_rows_by_key[
                fallback_key
            ]
            matched_strength_keys.add(fallback_key)
            join_method = "HIC4_FALLBACK"

        ingredient_record = {
            "ingredient_sequence": to_int(
                row.get("INGREDIENT_SEQUENCE")
            ),
            "hic_seqn": hic,
            "hic": clean_text(row.get("HIC")),
            "hic_description": clean_text(
                row.get("HIC_DESC")
            ),
            "hic4_seqn": hic4,
            "hic4": clean_text(row.get("HIC4")),
            "hic4_description": clean_text(
                row.get("HIC4_DESC")
            ),
            "ingredient_status": clean_text(
                row.get("ING_STATUS_CD_DESC")
            ),
            "strength_join_method": join_method,
            "strengths": [],
        }

        for strength in linked_strengths:
            ingredient_record["strengths"].append(
                {
                    "strength_hic_seqn": to_int(
                        strength.get("HIC_SEQN")
                    ),
                    "strength_hic_description": clean_text(
                        strength.get("HIC_DESC")
                    ),
                    "strength": non_zero_float(
                        strength.get("STRENGTH")
                    ),
                    "strength_unit": clean_text(
                        strength.get(
                            "STRENGTH_UOM_DESC"
                        )
                    ),
                    "strength_unit_abbreviation": clean_text(
                        strength.get(
                            "STRENGTH_UOM_ABBR"
                        )
                    ),
                    "strength_type": clean_text(
                        strength.get(
                            "STRENGTH_TYP_DESC"
                        )
                    ),
                    "volume": non_zero_float(
                        strength.get("VOLUME")
                    ),
                    "volume_unit": clean_text(
                        strength.get(
                            "VOLUME_UOM_DESC"
                        )
                    ),
                    "alternate_strength": non_zero_float(
                        strength.get(
                            "ALT_STRENGTH"
                        )
                    ),
                    "alternate_strength_unit": clean_text(
                        strength.get(
                            "ALT_STRENGTH_UOM_DESC"
                        )
                    ),
                    "alternate_strength_type": clean_text(
                        strength.get(
                            "ALT_STRENGTH_TYP_DESC"
                        )
                    ),
                    "time_value": non_zero_float(
                        strength.get("TIME_VALUE")
                    ),
                    "time_unit": clean_text(
                        strength.get(
                            "TIME_UOM_DESC"
                        )
                    ),
                    "range_min": non_zero_float(
                        strength.get("RANGE_MIN")
                    ),
                    "range_max": non_zero_float(
                        strength.get("RANGE_MAX")
                    ),
                }
            )

        if gcn is not None:
            ingredient_records_by_gcn.setdefault(
                gcn,
                [],
            ).append(ingredient_record)

    unmatched_strengths_by_gcn: dict[
        int,
        list[dict[str, object]],
    ] = {}

    for row in strengths.to_dict("records"):
        gcn = to_int(row.get("GCN_SEQNO"))
        hic = to_int(row.get("HIC_SEQN"))
        key = (gcn, hic)

        if key in matched_strength_keys:
            continue

        if gcn is None:
            continue

        unmatched_strengths_by_gcn.setdefault(
            gcn,
            [],
        ).append(
            {
                "strength_hic_seqn": hic,
                "strength_hic_description": clean_text(
                    row.get("HIC_DESC")
                ),
                "strength": non_zero_float(
                    row.get("STRENGTH")
                ),
                "strength_unit": clean_text(
                    row.get("STRENGTH_UOM_DESC")
                ),
                "strength_unit_abbreviation": clean_text(
                    row.get("STRENGTH_UOM_ABBR")
                ),
                "strength_type": clean_text(
                    row.get("STRENGTH_TYP_DESC")
                ),
                "volume": non_zero_float(
                    row.get("VOLUME")
                ),
                "volume_unit": clean_text(
                    row.get("VOLUME_UOM_DESC")
                ),
                "alternate_strength": non_zero_float(
                    row.get("ALT_STRENGTH")
                ),
                "alternate_strength_unit": clean_text(
                    row.get(
                        "ALT_STRENGTH_UOM_DESC"
                    )
                ),
                "alternate_strength_type": clean_text(
                    row.get(
                        "ALT_STRENGTH_TYP_DESC"
                    )
                ),
            }
        )

    direct_medids_by_gcn = (
        medid_gcn_links.groupby(
            "GCN_SEQNO",
            dropna=True,
        )
        .agg(
            MEDIDS=("MEDID", list),
            GENERIC_MEDIDS=("GENERIC_MEDID", list),
        )
        .to_dict("index")
    )

    product_links_by_gcn: dict[
        int,
        list[dict[str, object]],
    ] = {}

    for row in products.to_dict("records"):
        gcn = to_int(row.get("GCN_SEQNO"))

        if gcn is None:
            continue

        product_links_by_gcn.setdefault(
            gcn,
            [],
        ).append(
            {
                "product_id": clean_text(
                    row.get("PRODUCT_ID")
                ),
                "product_brand_name": clean_text(
                    row.get("PRODUCT_BRAND_NAME")
                ),
                "product_label_name": clean_text(
                    row.get("PRODUCT_LABEL_NAME")
                ),
                "brand_medid": to_int(
                    row.get("BRAND_MEDID")
                ),
                "brand_medid_description": clean_text(
                    row.get("BRAND_MEDID_DESC")
                ),
                "generic_medid": to_int(
                    row.get("GENERIC_MEDID")
                ),
                "generic_medid_description": clean_text(
                    row.get("GENERIC_MEDID_DESC")
                ),
                "package_description": clean_text(
                    row.get(
                        "PRODUCT_PACKAGE_DESC"
                    )
                ),
                "package_size": clean_text(
                    row.get(
                        "PRODUCT_PACKAGE_SIZE"
                    )
                ),
                "package_unit": clean_text(
                    row.get(
                        "PRODUCT_PACKAGE_UNIT"
                    )
                ),
                "package_count": clean_text(
                    row.get(
                        "PRODUCT_PACKAGE_COUNT"
                    )
                ),
                "labeler_id": clean_text(
                    row.get("LABELER_ID")
                ),
                "labeler_description": clean_text(
                    row.get("LABELER_DESC")
                ),
                "agent_id": clean_text(
                    row.get("AGENT_ID")
                ),
            }
        )

    generic_parent_by_medid = {
        to_int(row.get("MEDID")): to_int(
            row.get("GENERIC_MEDID")
        )
        for row in medications.to_dict("records")
        if to_int(row.get("MEDID")) is not None
    }

    def resolve_root_generic_medid(
        medid: int | None,
    ) -> int | None:
        if medid is None or medid == 0:
            return None

        current = medid
        visited: set[int] = set()

        while current not in visited:
            visited.add(current)

            parent = generic_parent_by_medid.get(
                current
            )

            if parent in (None, 0):
                return current

            current = parent

        raise ValueError(
            f"Generic MEDID cycle detected from "
            f"MEDID {medid}: {sorted(visited)}"
        )

    medication_lookup = {
        to_int(row.get("MEDID")): {
            "medid": to_int(row.get("MEDID")),
            "description": clean_text(
                row.get("MED_MEDID_DESC")
            ),
            "generic_medid": to_int(
                row.get("GENERIC_MEDID")
            ),
            "gcn_seqno": to_int(
                row.get("GCN_SEQNO")
            ),
            "dosage_form": clean_text(
                row.get("MED_DOSAGE_FORM_DESC")
            ),
            "route": clean_text(
                row.get("MED_ROUTE_DESC")
            ),
        }
        for row in medications.to_dict("records")
        if to_int(row.get("MEDID")) is not None
    }

    review_reason_by_gcn = {
        to_int(row.GCN_SEQNO): clean_text(row.REASON)
        for row in manual_review.itertuples()
        if to_int(row.GCN_SEQNO) is not None
    }

    records: list[dict[str, object]] = []

    for row in formulations.to_dict("records"):
        gcn = to_int(row.get("GCN_SEQNO"))

        if gcn is None:
            continue

        ingredient_records = sorted(
            ingredient_records_by_gcn.get(
                gcn,
                [],
            ),
            key=lambda item: (
                item["ingredient_sequence"]
                if item["ingredient_sequence"] is not None
                else 999999
            ),
        )

        direct_links = direct_medids_by_gcn.get(
            gcn,
            {},
        )

        direct_medids = unique_sorted(
            direct_links.get("MEDIDS", [])
        )

        linked_generic_parent_medids = [
            medid
            for medid in unique_sorted(
                direct_links.get(
                    "GENERIC_MEDIDS",
                    [],
                )
            )
            if medid != 0
        ]

        products_for_gcn = product_links_by_gcn.get(
            gcn,
            [],
        )

        product_brand_medids = sorted(
            {
                product["brand_medid"]
                for product in products_for_gcn
                if product["brand_medid"] is not None
            }
        )

        product_generic_medids = sorted(
            {
                product["generic_medid"]
                for product in products_for_gcn
                if product["generic_medid"] not in (
                    None,
                    0,
                )
            }
        )

        # A MEDID with GENERIC_MEDID = 0 is itself the generic
        # medication concept. Zero is a sentinel, not a target ID.
        generic_seed_medids = (
            set(direct_medids)
            | set(linked_generic_parent_medids)
            | set(product_generic_medids)
        )

        all_generic_medids = sorted(
            {
                root
                for medid in generic_seed_medids
                if (
                    root := resolve_root_generic_medid(
                        medid
                    )
                )
                is not None
            }
        )

        linked_medication_records = [
            medication_lookup[medid]
            for medid in sorted(
                set(direct_medids)
                | set(product_brand_medids)
                | set(all_generic_medids)
            )
            if medid in medication_lookup
        ]

        ingredient_names = [
            ingredient["hic_description"]
            for ingredient in ingredient_records
            if ingredient["hic_description"]
        ]

        precise_ingredient_names = [
            ingredient["hic4_description"]
            for ingredient in ingredient_records
            if ingredient["hic4_description"]
        ]

        join_methods = sorted(
            {
                ingredient[
                    "strength_join_method"
                ]
                for ingredient in ingredient_records
            }
        )

        record = {
            "gcn_seqno": gcn,
            "generic_name": clean_text(
                row.get("GNN60")
            ),
            "dose_form": clean_text(
                row.get("GCDF_DESC")
            ),
            "route": clean_text(
                row.get("GCRT_DESC")
            ),
            "strength_text": clean_text(
                row.get("STR60")
            ),
            "normalised_generic_name": normalise_text(
                row.get("GNN60")
            ),
            "normalised_dose_form": normalise_text(
                row.get("GCDF_DESC")
            ),
            "normalised_route": normalise_text(
                row.get("GCRT_DESC")
            ),
            "normalised_strength_text": normalise_text(
                row.get("STR60")
            ),
            "ingredient_names": ingredient_names,
            "precise_ingredient_names": (
                precise_ingredient_names
            ),
            "ingredients": ingredient_records,
            "unmatched_strengths": (
                unmatched_strengths_by_gcn.get(
                    gcn,
                    [],
                )
            ),
            "strength_join_methods": join_methods,
            "manual_review_required": (
                gcn in review_reason_by_gcn
            ),
            "manual_review_reason": (
                review_reason_by_gcn.get(gcn)
            ),
            "direct_medids": direct_medids,
            "generic_medids": all_generic_medids,
            "product_brand_medids": (
                product_brand_medids
            ),
            "products": products_for_gcn,
            "linked_medications": (
                linked_medication_records
            ),
            "direct_medid_count": len(
                direct_medids
            ),
            "generic_medid_count": len(
                all_generic_medids
            ),
            "product_count": len(
                products_for_gcn
            ),
            "brand_medid_count": len(
                product_brand_medids
            ),
            "ingredient_count": len(
                ingredient_records
            ),
            "unmatched_strength_count": len(
                unmatched_strengths_by_gcn.get(
                    gcn,
                    [],
                )
            ),
            "generic_target_ambiguous": (
                len(all_generic_medids) > 1
            ),
            "direct_medid_ambiguous": (
                len(direct_medids) > 1
            ),
            "multiple_branded_products": (
                len(products_for_gcn) > 1
            ),
            "multiple_brand_medids": (
                len(product_brand_medids) > 1
            ),
            "ambiguous_target": (
                len(all_generic_medids) > 1
                or len(direct_medids) > 1
            ),
        }

        records.append(record)

    if len(records) != 78981:
        raise SystemExit(
            f"Expected 78,981 GCN records, "
            f"found {len(records):,}."
        )

    with OUTPUT_JSONL.open(
        "w",
        encoding="utf-8",
    ) as handle:
        for record in records:
            handle.write(
                json.dumps(
                    record,
                    ensure_ascii=False,
                )
                + "\n"
            )

    flattened_rows = []

    for record in records:
        flattened_rows.append(
            {
                "GCN_SEQNO": record["gcn_seqno"],
                "GENERIC_NAME": record[
                    "generic_name"
                ],
                "DOSE_FORM": record["dose_form"],
                "ROUTE": record["route"],
                "STRENGTH_TEXT": record[
                    "strength_text"
                ],
                "INGREDIENT_NAMES": " | ".join(
                    record["ingredient_names"]
                ),
                "PRECISE_INGREDIENT_NAMES": (
                    " | ".join(
                        record[
                            "precise_ingredient_names"
                        ]
                    )
                ),
                "INGREDIENT_COUNT": record[
                    "ingredient_count"
                ],
                "DIRECT_MEDID_COUNT": record[
                    "direct_medid_count"
                ],
                "GENERIC_MEDID_COUNT": record[
                    "generic_medid_count"
                ],
                "PRODUCT_COUNT": record[
                    "product_count"
                ],
                "BRAND_MEDID_COUNT": record[
                    "brand_medid_count"
                ],
                "UNMATCHED_STRENGTH_COUNT": record[
                    "unmatched_strength_count"
                ],
                "MANUAL_REVIEW_REQUIRED": record[
                    "manual_review_required"
                ],
                "MANUAL_REVIEW_REASON": record[
                    "manual_review_reason"
                ],
                "AMBIGUOUS_TARGET": record[
                    "ambiguous_target"
                ],
            }
        )

    pd.DataFrame(flattened_rows).to_csv(
        OUTPUT_CSV,
        index=False,
        encoding="utf-8",
    )

    summary = {
        "gcn_records": len(records),
        "records_with_ingredients": sum(
            bool(record["ingredients"])
            for record in records
        ),
        "records_with_direct_medids": sum(
            bool(record["direct_medids"])
            for record in records
        ),
        "records_with_generic_medids": sum(
            bool(record["generic_medids"])
            for record in records
        ),
        "records_with_products": sum(
            bool(record["products"])
            for record in records
        ),
        "records_with_brand_medids": sum(
            bool(record["product_brand_medids"])
            for record in records
        ),
        "records_with_unmatched_strengths": sum(
            bool(record["unmatched_strengths"])
            for record in records
        ),
        "manual_review_records": sum(
            bool(record["manual_review_required"])
            for record in records
        ),
        "ambiguous_targets": sum(
            bool(record["ambiguous_target"])
            for record in records
        ),
        "output_jsonl": str(OUTPUT_JSONL),
        "output_csv": str(OUTPUT_CSV),
    }

    SUMMARY_JSON.write_text(
        json.dumps(
            summary,
            indent=2,
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )

    print("=== MEDKNOWLEDGE CANDIDATE INDEX ===")
    print(
        f"GCN records:                    "
        f"{summary['gcn_records']:,}"
    )
    print(
        f"Records with ingredients:       "
        f"{summary['records_with_ingredients']:,}"
    )
    print(
        f"Records with direct MEDIDs:     "
        f"{summary['records_with_direct_medids']:,}"
    )
    print(
        f"Records with generic MEDIDs:    "
        f"{summary['records_with_generic_medids']:,}"
    )
    print(
        f"Records with products:          "
        f"{summary['records_with_products']:,}"
    )
    print(
        f"Records with brand MEDIDs:      "
        f"{summary['records_with_brand_medids']:,}"
    )
    print(
        f"Records with unmatched strength:"
        f" {summary['records_with_unmatched_strengths']:,}"
    )
    print(
        f"Manual-review GCNs:             "
        f"{summary['manual_review_records']:,}"
    )
    print(
        f"Ambiguous targets:              "
        f"{summary['ambiguous_targets']:,}"
    )
    print()
    print(f"JSONL:   {OUTPUT_JSONL}")
    print(f"CSV:     {OUTPUT_CSV}")
    print(f"Summary: {SUMMARY_JSON}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
