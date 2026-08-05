from __future__ import annotations

from typing import Any

from bfarm_linker.reference_data import (
    load_dosage_forms,
)


# These forms are supplied as a count of discrete medicinal units.
# We deliberately use the generic unit code because BfArM may describe
# the pack as "Stück" rather than repeating the pharmaceutical form.
GENERIC_UNIT_COUNT_FORMS = {
    "FTBL",
    "TABL",
    "TABR",
    "TBLM",
    "STABL",
    "TABMD",
    "UTBL",
    "KTAB",
    "TABB",
    "DRAG",
    "KAPS",
    "KAPR",
    "KAPM",
    "INHK",
    "SUPP",
    "PFLA",
}


# These form codes provide a sufficiently specific count unit.
EXPLICIT_COUNT_UNIT_FORMS = {
    "AMP": "ampoule",
    "AMPD": "ampoule",
    "AMPT": "ampoule",
    "BTL": "sachet",
}


def _form_descriptions(
    dosage_forms: dict[str, list[str]],
    form_code: str,
) -> list[str]:
    return dosage_forms.get(
        form_code.upper(),
        [],
    )


def classify_festbetrag_pack(
    record: dict[str, Any],
    *,
    dosage_forms: dict[str, list[str]] | None = None,
) -> dict[str, Any]:
    """
    Convert one Festbeträge record into pack evidence.

    source_pack is populated only when Packungsgröße and the relevant
    unit can be interpreted deterministically.
    """

    if dosage_forms is None:
        dosage_forms = load_dosage_forms()

    pzn = str(record.get("pzn") or "").strip()
    form_code = str(
        record.get("dosage_form_code") or ""
    ).strip().upper()

    pack_size = record.get("pack_size_value")

    form_descriptions = _form_descriptions(
        dosage_forms,
        form_code,
    )

    evidence = {
        "source": "FESTBETRAEGE",
        "source_snapshot": record.get(
            "source_snapshot"
        ),
        "source_file": record.get(
            "source_file"
        ),
        "source_line": record.get(
            "source_line"
        ),
        "pzn": pzn,
        "product_name": record.get(
            "product_name"
        ),
        "pack_size_raw": record.get(
            "pack_size_raw"
        ),
        "pack_size_value": pack_size,
        "dosage_form_code": form_code,
        "dosage_form_descriptions": (
            form_descriptions
        ),
        "fixed_amount_group": record.get(
            "fixed_amount_group"
        ),
        "stufe": record.get("stufe"),
    }

    if pack_size is None:
        return {
            "classification": "CONTEXT_ONLY",
            "reason": "PACK_SIZE_NOT_AVAILABLE",
            "source_pack": None,
            "evidence": evidence,
        }

    if form_code in GENERIC_UNIT_COUNT_FORMS:
        return {
            "classification": "DETERMINISTIC",
            "reason": "DISCRETE_UNIT_COUNT_FORM",
            "source_pack": {
                "total_quantity": pack_size,
                "quantity_unit": "unit",
                "raw_text": (
                    f"Festbeträge Packungsgröße "
                    f"{record.get('pack_size_raw')}; "
                    f"Form {form_code}"
                ),
                "source": "FESTBETRAEGE",
                "source_snapshot": record.get(
                    "source_snapshot"
                ),
                "confidence": "high",
                "derivation_method": (
                    "PACK_SIZE_AND_DISCRETE_FORM"
                ),
            },
            "evidence": evidence,
        }

    explicit_unit = EXPLICIT_COUNT_UNIT_FORMS.get(
        form_code
    )

    if explicit_unit is not None:
        return {
            "classification": "DETERMINISTIC",
            "reason": "EXPLICIT_CONTAINER_UNIT_FORM",
            "source_pack": {
                "total_quantity": pack_size,
                "quantity_unit": explicit_unit,
                "raw_text": (
                    f"Festbeträge Packungsgröße "
                    f"{record.get('pack_size_raw')}; "
                    f"Form {form_code}"
                ),
                "source": "FESTBETRAEGE",
                "source_snapshot": record.get(
                    "source_snapshot"
                ),
                "confidence": "high",
                "derivation_method": (
                    "PACK_SIZE_AND_CONTAINER_FORM"
                ),
            },
            "evidence": evidence,
        }

    # For Druckgasinhalationen, Festbeträge Packungsgröße may
    # represent dose count while BfArM presentation data is often
    # expressed as physical container volume. These dimensions are
    # not directly comparable, so the value is retained as context.
    if form_code == "DA":
        return {
            "classification": "CONTEXT_ONLY",
            "reason": (
                "INHALATION_PACK_DIMENSION_NOT_COMPARABLE"
            ),
            "source_pack": None,
            "evidence": evidence,
        }

    return {
        "classification": "CONTEXT_ONLY",
        "reason": "PACK_UNIT_NOT_DETERMINISTIC",
        "source_pack": None,
        "evidence": evidence,
    }


def add_festbetrag_context(
    source_record: dict[str, Any],
    festbetrag_record: dict[str, Any] | None,
    *,
    dosage_forms: dict[str, list[str]] | None = None,
) -> dict[str, Any]:
    """
    Return an Orkes source record with optional Festbeträge context.
    """

    enriched = dict(source_record)

    if festbetrag_record is None:
        enriched["festbetrag_pack_context"] = {
            "classification": "NOT_COVERED",
            "reason": "PZN_NOT_IN_FESTBETRAEGE",
            "source_pack": None,
            "evidence": None,
        }
        return enriched

    context = classify_festbetrag_pack(
        festbetrag_record,
        dosage_forms=dosage_forms,
    )

    enriched["festbetrag_pack_context"] = context

    if context["source_pack"] is not None:
        enriched["source_pack"] = context[
            "source_pack"
        ]

    return enriched
