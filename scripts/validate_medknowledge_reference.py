from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path

import pandas as pd


REFERENCE_DIR = Path("data/medknowledge/reference")
OUTPUT_DIR = Path("output/medknowledge_validation")

FILES = {
    "medications": "medk_medications.csv",
    "formulations": "medk_clinical_formulations.csv",
    "ingredients": "medk_clinical_formulation_ingredients.csv",
    "strengths": "medk_clinical_formulation_strengths.csv",
    "medid_gcn_links": "medk_medid_gcn_links.csv",
    "products": "medk_current_product_medication_links.csv",
}


def read_csv(path: Path) -> pd.DataFrame:
    """
    Read an SSMS-exported CSV safely.

    Handles:
    - UTF-8 BOM
    - literal SQL NULL values
    - identifiers without converting them to floats unnecessarily
    """
    return pd.read_csv(
        path,
        encoding="utf-8-sig",
        na_values=["NULL", "null", ""],
        keep_default_na=True,
        low_memory=False,
    )


def normalise_text(value: object) -> str:
    if pd.isna(value):
        return ""

    text = str(value).strip().lower()
    text = re.sub(r"\s+", " ", text)
    return text


def identifier_set(series: pd.Series) -> set[int]:
    values = pd.to_numeric(series, errors="coerce")
    return set(values.dropna().astype("int64").tolist())


def write_csv(frame: pd.DataFrame, filename: str) -> None:
    path = OUTPUT_DIR / filename
    frame.to_csv(path, index=False, encoding="utf-8")


def count_nulls(frame: pd.DataFrame) -> dict[str, int]:
    return {
        column: int(frame[column].isna().sum())
        for column in frame.columns
    }


def require_columns(
    frame: pd.DataFrame,
    frame_name: str,
    required_columns: list[str],
) -> None:
    missing = [
        column
        for column in required_columns
        if column not in frame.columns
    ]

    if missing:
        raise SystemExit(
            f"{frame_name} is missing required columns: "
            f"{', '.join(missing)}"
        )


def main() -> int:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    missing_files = [
        str(REFERENCE_DIR / filename)
        for filename in FILES.values()
        if not (REFERENCE_DIR / filename).exists()
    ]

    if missing_files:
        print("Missing reference files:")
        for filename in missing_files:
            print(f"  {filename}")
        return 1

    data = {
        name: read_csv(REFERENCE_DIR / filename)
        for name, filename in FILES.items()
    }

    medications = data["medications"]
    formulations = data["formulations"]
    ingredients = data["ingredients"]
    strengths = data["strengths"]
    medid_gcn_links = data["medid_gcn_links"]
    products = data["products"]

    require_columns(
        medications,
        "medications",
        [
            "MEDID",
            "MED_MEDID_DESC",
            "GENERIC_MEDID",
            "GCN_SEQNO",
            "MED_DOSAGE_FORM_DESC",
            "MED_ROUTE_DESC",
        ],
    )

    require_columns(
        formulations,
        "formulations",
        [
            "GCN_SEQNO",
            "GNN60",
            "GCDF_DESC",
            "GCRT_DESC",
            "STR60",
        ],
    )

    require_columns(
        ingredients,
        "ingredients",
        [
            "GCN_SEQNO",
            "HIC_SEQN",
            "HIC_DESC",
            "INGREDIENT_SEQUENCE",
        ],
    )

    require_columns(
        strengths,
        "strengths",
        [
            "GCN_SEQNO",
            "HIC_SEQN",
            "STRENGTH",
            "STRENGTH_UOM_DESC",
        ],
    )

    require_columns(
        medid_gcn_links,
        "medid_gcn_links",
        [
            "MEDID",
            "GENERIC_MEDID",
            "GCN_SEQNO",
        ],
    )

    require_columns(
        products,
        "products",
        [
            "PRODUCT_ID",
            "GCN_SEQNO",
            "BRAND_MEDID",
            "GENERIC_MEDID",
        ],
    )

    medids = identifier_set(medications["MEDID"])
    formulation_gcns = identifier_set(formulations["GCN_SEQNO"])
    ingredient_gcns = identifier_set(ingredients["GCN_SEQNO"])
    strength_gcns = identifier_set(strengths["GCN_SEQNO"])

    # ---------------------------------------------------------
    # 1. Ingredient and strength GCN resolution
    # ---------------------------------------------------------

    ingredient_missing_gcn = ingredients[
        ~pd.to_numeric(
            ingredients["GCN_SEQNO"],
            errors="coerce",
        ).isin(formulation_gcns)
    ].copy()

    strength_missing_gcn = strengths[
        ~pd.to_numeric(
            strengths["GCN_SEQNO"],
            errors="coerce",
        ).isin(formulation_gcns)
    ].copy()

    write_csv(
        ingredient_missing_gcn,
        "ingredient_rows_without_formulation.csv",
    )

    write_csv(
        strength_missing_gcn,
        "strength_rows_without_formulation.csv",
    )

    # ---------------------------------------------------------
    # 2. Ingredient/strength alignment by GCN_SEQNO + HIC_SEQN
    # ---------------------------------------------------------

    ingredient_pairs = ingredients[
        ["GCN_SEQNO", "HIC_SEQN"]
    ].dropna().drop_duplicates()

    strength_pairs = strengths[
        ["GCN_SEQNO", "HIC_SEQN"]
    ].dropna().drop_duplicates()

    ingredient_pairs["_pair"] = list(
        zip(
            pd.to_numeric(
                ingredient_pairs["GCN_SEQNO"],
                errors="coerce",
            ),
            pd.to_numeric(
                ingredient_pairs["HIC_SEQN"],
                errors="coerce",
            ),
        )
    )

    strength_pairs["_pair"] = list(
        zip(
            pd.to_numeric(
                strength_pairs["GCN_SEQNO"],
                errors="coerce",
            ),
            pd.to_numeric(
                strength_pairs["HIC_SEQN"],
                errors="coerce",
            ),
        )
    )

    ingredient_pair_set = set(ingredient_pairs["_pair"])
    strength_pair_set = set(strength_pairs["_pair"])

    ingredients_without_strength = ingredient_pairs[
        ~ingredient_pairs["_pair"].isin(strength_pair_set)
    ].drop(columns=["_pair"])

    strengths_without_ingredient = strength_pairs[
        ~strength_pairs["_pair"].isin(ingredient_pair_set)
    ].drop(columns=["_pair"])

    write_csv(
        ingredients_without_strength,
        "ingredient_pairs_without_strength.csv",
    )

    write_csv(
        strengths_without_ingredient,
        "strength_pairs_without_ingredient.csv",
    )

    # ---------------------------------------------------------
    # 3. Generic-parent MEDID integrity
    # ---------------------------------------------------------

    medication_generic_ids = pd.to_numeric(
        medications["GENERIC_MEDID"],
        errors="coerce",
    )

    missing_generic_parents = medications[
        medication_generic_ids.notna()
        & medication_generic_ids.ne(0)
        & ~medication_generic_ids.isin(medids)
    ].copy()

    write_csv(
        missing_generic_parents,
        "medications_with_missing_generic_parent.csv",
    )

    # ---------------------------------------------------------
    # 4. MEDID-to-GCN link integrity
    # ---------------------------------------------------------

    link_medids = pd.to_numeric(
        medid_gcn_links["MEDID"],
        errors="coerce",
    )

    link_gcns = pd.to_numeric(
        medid_gcn_links["GCN_SEQNO"],
        errors="coerce",
    )

    medid_links_without_medication = medid_gcn_links[
        ~link_medids.isin(medids)
    ].copy()

    medid_links_without_formulation = medid_gcn_links[
        ~link_gcns.isin(formulation_gcns)
    ].copy()

    write_csv(
        medid_links_without_medication,
        "medid_gcn_links_without_medication.csv",
    )

    write_csv(
        medid_links_without_formulation,
        "medid_gcn_links_without_formulation.csv",
    )

    # ---------------------------------------------------------
    # 5. Current-product link integrity
    # ---------------------------------------------------------

    product_brand_medids = pd.to_numeric(
        products["BRAND_MEDID"],
        errors="coerce",
    )

    product_generic_medids = pd.to_numeric(
        products["GENERIC_MEDID"],
        errors="coerce",
    )

    product_gcns = pd.to_numeric(
        products["GCN_SEQNO"],
        errors="coerce",
    )

    products_missing_brand_medid = products[
        ~product_brand_medids.isin(medids)
    ].copy()

    products_missing_generic_medid = products[
        ~product_generic_medids.isin(medids)
    ].copy()

    products_missing_formulation = products[
        ~product_gcns.isin(formulation_gcns)
    ].copy()

    write_csv(
        products_missing_brand_medid,
        "products_with_missing_brand_medid.csv",
    )

    write_csv(
        products_missing_generic_medid,
        "products_with_missing_generic_medid.csv",
    )

    write_csv(
        products_missing_formulation,
        "products_without_formulation.csv",
    )

    # ---------------------------------------------------------
    # 6. Duplicate primary identifiers
    # ---------------------------------------------------------

    duplicate_medids = medications[
        medications.duplicated(
            subset=["MEDID"],
            keep=False,
        )
    ].sort_values("MEDID")

    duplicate_formulation_gcns = formulations[
        formulations.duplicated(
            subset=["GCN_SEQNO"],
            keep=False,
        )
    ].sort_values("GCN_SEQNO")

    duplicate_product_ids = products[
        products.duplicated(
            subset=["PRODUCT_ID"],
            keep=False,
        )
    ].sort_values("PRODUCT_ID")

    duplicate_ingredient_rows = ingredients[
        ingredients.duplicated(
            subset=[
                "GCN_SEQNO",
                "HIC_SEQN",
                "INGREDIENT_SEQUENCE",
            ],
            keep=False,
        )
    ].sort_values(
        [
            "GCN_SEQNO",
            "INGREDIENT_SEQUENCE",
            "HIC_SEQN",
        ]
    )

    duplicate_strength_rows = strengths[
        strengths.duplicated(
            subset=[
                "GCN_SEQNO",
                "HIC_SEQN",
            ],
            keep=False,
        )
    ].sort_values(
        [
            "GCN_SEQNO",
            "HIC_SEQN",
        ]
    )

    write_csv(
        duplicate_medids,
        "duplicate_medids.csv",
    )

    write_csv(
        duplicate_formulation_gcns,
        "duplicate_formulation_gcns.csv",
    )

    write_csv(
        duplicate_product_ids,
        "duplicate_product_ids.csv",
    )

    write_csv(
        duplicate_ingredient_rows,
        "duplicate_ingredient_rows.csv",
    )

    write_csv(
        duplicate_strength_rows,
        "duplicate_strength_rows.csv",
    )

    # ---------------------------------------------------------
    # 7. Ambiguous descriptions and formulation signatures
    # ---------------------------------------------------------

    medications["_normalised_description"] = medications[
        "MED_MEDID_DESC"
    ].map(normalise_text)

    description_counts = (
        medications[
            medications["_normalised_description"].ne("")
        ]
        .groupby("_normalised_description")["MEDID"]
        .nunique()
        .reset_index(name="MEDID_COUNT")
    )

    ambiguous_medication_descriptions = description_counts[
        description_counts["MEDID_COUNT"] > 1
    ].merge(
        medications[
            [
                "MEDID",
                "MED_MEDID_DESC",
                "GENERIC_MEDID",
                "GCN_SEQNO",
                "_normalised_description",
            ]
        ],
        on="_normalised_description",
        how="left",
    ).sort_values(
        [
            "MEDID_COUNT",
            "_normalised_description",
            "MEDID",
        ],
        ascending=[False, True, True],
    )

    write_csv(
        ambiguous_medication_descriptions,
        "ambiguous_medication_descriptions.csv",
    )

    for column in [
        "GNN60",
        "GCDF_DESC",
        "GCRT_DESC",
        "STR60",
    ]:
        formulations[f"_norm_{column}"] = formulations[
            column
        ].map(normalise_text)

    formulations["_target_signature"] = (
        formulations["_norm_GNN60"]
        + " | "
        + formulations["_norm_GCDF_DESC"]
        + " | "
        + formulations["_norm_GCRT_DESC"]
        + " | "
        + formulations["_norm_STR60"]
    )

    signature_counts = (
        formulations.groupby("_target_signature")["GCN_SEQNO"]
        .nunique()
        .reset_index(name="GCN_COUNT")
    )

    ambiguous_formulation_signatures = signature_counts[
        signature_counts["GCN_COUNT"] > 1
    ].merge(
        formulations[
            [
                "GCN_SEQNO",
                "GNN60",
                "GCDF_DESC",
                "GCRT_DESC",
                "STR60",
                "_target_signature",
            ]
        ],
        on="_target_signature",
        how="left",
    ).sort_values(
        [
            "GCN_COUNT",
            "_target_signature",
            "GCN_SEQNO",
        ],
        ascending=[False, True, True],
    )

    write_csv(
        ambiguous_formulation_signatures,
        "ambiguous_formulation_signatures.csv",
    )

    # ---------------------------------------------------------
    # 8. Vocabulary profiles
    # ---------------------------------------------------------

    form_profile = (
        formulations["GCDF_DESC"]
        .fillna("<NULL>")
        .astype(str)
        .value_counts(dropna=False)
        .rename_axis("GCDF_DESC")
        .reset_index(name="ROW_COUNT")
    )

    route_profile = (
        formulations["GCRT_DESC"]
        .fillna("<NULL>")
        .astype(str)
        .value_counts(dropna=False)
        .rename_axis("GCRT_DESC")
        .reset_index(name="ROW_COUNT")
    )

    strength_unit_profile = (
        strengths["STRENGTH_UOM_DESC"]
        .fillna("<NULL>")
        .astype(str)
        .value_counts(dropna=False)
        .rename_axis("STRENGTH_UOM_DESC")
        .reset_index(name="ROW_COUNT")
    )

    volume_unit_profile = (
        strengths["VOLUME_UOM_DESC"]
        .fillna("<NULL>")
        .astype(str)
        .value_counts(dropna=False)
        .rename_axis("VOLUME_UOM_DESC")
        .reset_index(name="ROW_COUNT")
    )

    alternate_strength_unit_profile = (
        strengths["ALT_STRENGTH_UOM_DESC"]
        .fillna("<NULL>")
        .astype(str)
        .value_counts(dropna=False)
        .rename_axis("ALT_STRENGTH_UOM_DESC")
        .reset_index(name="ROW_COUNT")
    )

    write_csv(
        form_profile,
        "dose_form_vocabulary_profile.csv",
    )

    write_csv(
        route_profile,
        "route_vocabulary_profile.csv",
    )

    write_csv(
        strength_unit_profile,
        "strength_unit_vocabulary_profile.csv",
    )

    write_csv(
        volume_unit_profile,
        "volume_unit_vocabulary_profile.csv",
    )

    write_csv(
        alternate_strength_unit_profile,
        "alternate_strength_unit_vocabulary_profile.csv",
    )

    # ---------------------------------------------------------
    # 9. Report
    # ---------------------------------------------------------

    checks = {
        "ingredient_rows_without_formulation": len(
            ingredient_missing_gcn
        ),
        "strength_rows_without_formulation": len(
            strength_missing_gcn
        ),
        "ingredient_pairs_without_strength": len(
            ingredients_without_strength
        ),
        "strength_pairs_without_ingredient": len(
            strengths_without_ingredient
        ),
        "medications_with_missing_generic_parent": len(
            missing_generic_parents
        ),
        "medid_gcn_links_without_medication": len(
            medid_links_without_medication
        ),
        "medid_gcn_links_without_formulation": len(
            medid_links_without_formulation
        ),
        "products_with_missing_brand_medid": len(
            products_missing_brand_medid
        ),
        "products_with_missing_generic_medid": len(
            products_missing_generic_medid
        ),
        "products_without_formulation": len(
            products_missing_formulation
        ),
        "duplicate_medids": len(duplicate_medids),
        "duplicate_formulation_gcns": len(
            duplicate_formulation_gcns
        ),
        "duplicate_product_ids": len(
            duplicate_product_ids
        ),
        "duplicate_ingredient_rows": len(
            duplicate_ingredient_rows
        ),
        "duplicate_strength_rows": len(
            duplicate_strength_rows
        ),
        "ambiguous_medication_descriptions": int(
            ambiguous_medication_descriptions[
                "_normalised_description"
            ].nunique()
        )
        if not ambiguous_medication_descriptions.empty
        else 0,
        "ambiguous_formulation_signatures": int(
            ambiguous_formulation_signatures[
                "_target_signature"
            ].nunique()
        )
        if not ambiguous_formulation_signatures.empty
        else 0,
    }

    blocking_checks = [
        "ingredient_rows_without_formulation",
        "strength_rows_without_formulation",
        "medications_with_missing_generic_parent",
        "medid_gcn_links_without_medication",
        "medid_gcn_links_without_formulation",
        "products_with_missing_brand_medid",
        "products_with_missing_generic_medid",
        "products_without_formulation",
        "duplicate_medids",
        "duplicate_formulation_gcns",
        "duplicate_product_ids",
    ]

    warnings = [
        key
        for key, value in checks.items()
        if value > 0 and key not in blocking_checks
    ]

    failures = [
        key
        for key in blocking_checks
        if checks[key] > 0
    ]

    report = {
        "reference_directory": str(REFERENCE_DIR),
        "row_counts": {
            name: int(len(frame))
            for name, frame in data.items()
        },
        "unique_counts": {
            "MEDID": len(medids),
            "formulation_GCN_SEQNO": len(formulation_gcns),
            "ingredient_GCN_SEQNO": len(ingredient_gcns),
            "strength_GCN_SEQNO": len(strength_gcns),
            "product_ID": int(
                products["PRODUCT_ID"].nunique(
                    dropna=True
                )
            ),
        },
        "checks": checks,
        "blocking_failures": failures,
        "warnings": warnings,
        "vocabulary_counts": {
            "dose_forms": int(
                formulations["GCDF_DESC"].nunique(
                    dropna=True
                )
            ),
            "routes": int(
                formulations["GCRT_DESC"].nunique(
                    dropna=True
                )
            ),
            "strength_units": int(
                strengths[
                    "STRENGTH_UOM_DESC"
                ].nunique(dropna=True)
            ),
            "volume_units": int(
                strengths[
                    "VOLUME_UOM_DESC"
                ].nunique(dropna=True)
            ),
        },
        "null_counts": {
            name: count_nulls(frame)
            for name, frame in data.items()
        },
        "verdict": (
            "PASS"
            if not failures
            else "FAIL"
        ),
    }

    report_path = (
        OUTPUT_DIR
        / "medknowledge_structural_validation.json"
    )

    report_path.write_text(
        json.dumps(
            report,
            indent=2,
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )

    print("=== MEDKNOWLEDGE REFERENCE VALIDATION ===")
    print()

    for name, frame in data.items():
        print(f"{name:<22} {len(frame):>10,} rows")

    print()
    print("=== REFERENTIAL INTEGRITY ===")

    for key in blocking_checks:
        print(f"{key:<46} {checks[key]:>8,}")

    print()
    print("=== ALIGNMENT / AMBIGUITY REVIEW ===")

    for key in [
        "ingredient_pairs_without_strength",
        "strength_pairs_without_ingredient",
        "duplicate_ingredient_rows",
        "duplicate_strength_rows",
        "ambiguous_medication_descriptions",
        "ambiguous_formulation_signatures",
    ]:
        print(f"{key:<46} {checks[key]:>8,}")

    print()
    print("=== VOCABULARIES ===")
    print(
        f"{'Dose forms':<46} "
        f"{report['vocabulary_counts']['dose_forms']:>8,}"
    )
    print(
        f"{'Routes':<46} "
        f"{report['vocabulary_counts']['routes']:>8,}"
    )
    print(
        f"{'Strength units':<46} "
        f"{report['vocabulary_counts']['strength_units']:>8,}"
    )
    print(
        f"{'Volume units':<46} "
        f"{report['vocabulary_counts']['volume_units']:>8,}"
    )

    print()
    print("=== VERDICT ===")

    if failures:
        print("FAIL — blocking structural issues were found.")
        print()
        print("Blocking checks:")
        for failure in failures:
            print(f"  - {failure}: {checks[failure]:,}")
    else:
        print(
            "PASS — no blocking referential-integrity "
            "issues were found."
        )

    if warnings:
        print()
        print(
            "Review warnings were written to "
            "output/medknowledge_validation/."
        )

    print()
    print(f"Report: {report_path}")

    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
