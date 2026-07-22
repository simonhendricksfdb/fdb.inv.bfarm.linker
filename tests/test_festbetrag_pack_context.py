from __future__ import annotations

from bfarm_linker.festbetrag_pack_context import (
    add_festbetrag_context,
    classify_festbetrag_pack,
)


DOSAGE_FORMS = {
    "FTBL": ["Filmtabletten"],
    "DA": ["Druckgasinhalation"],
    "IJLG": ["Injektionslösung"],
}


def fest_record(
    *,
    pzn: str = "10931099",
    pack_size: int = 30,
    form_code: str = "FTBL",
) -> dict:
    return {
        "source_snapshot": "20260701",
        "source_file": (
            "stufe-3/example.md"
        ),
        "source_line": 10,
        "stufe": 3,
        "fixed_amount_group": "Example group",
        "product_name": "EXAMPLE PRODUCT",
        "pzn": pzn,
        "pack_size_raw": str(pack_size),
        "pack_size_value": pack_size,
        "dosage_form_code": form_code,
    }


def test_tablet_pack_is_deterministic() -> None:
    result = classify_festbetrag_pack(
        fest_record(),
        dosage_forms=DOSAGE_FORMS,
    )

    assert result["classification"] == (
        "DETERMINISTIC"
    )

    assert result["source_pack"] == {
        "total_quantity": 30,
        "quantity_unit": "unit",
        "raw_text": (
            "Festbeträge Packungsgröße 30; "
            "Form FTBL"
        ),
        "source": "FESTBETRAEGE",
        "source_snapshot": "20260701",
        "confidence": "high",
        "derivation_method": (
            "PACK_SIZE_AND_DISCRETE_FORM"
        ),
    }


def test_pressurised_inhalation_dose_count() -> None:
    result = classify_festbetrag_pack(
        fest_record(
            pack_size=200,
            form_code="DA",
        ),
        dosage_forms=DOSAGE_FORMS,
    )

    assert result["classification"] == (
        "DETERMINISTIC"
    )
    assert result["source_pack"][
        "total_quantity"
    ] == 200
    assert result["source_pack"][
        "quantity_unit"
    ] == "dose"


def test_single_inhaler_is_context_only() -> None:
    result = classify_festbetrag_pack(
        fest_record(
            pack_size=1,
            form_code="DA",
        ),
        dosage_forms=DOSAGE_FORMS,
    )

    assert result["classification"] == (
        "CONTEXT_ONLY"
    )
    assert result["source_pack"] is None


def test_injection_solution_is_context_only() -> None:
    result = classify_festbetrag_pack(
        fest_record(
            pack_size=1,
            form_code="IJLG",
        ),
        dosage_forms=DOSAGE_FORMS,
    )

    assert result["classification"] == (
        "CONTEXT_ONLY"
    )
    assert result["source_pack"] is None


def test_adds_source_pack_only_when_safe() -> None:
    source_record = {
        "pzn": "10931099",
        "source_name": "Example",
    }

    result = add_festbetrag_context(
        source_record,
        fest_record(),
        dosage_forms=DOSAGE_FORMS,
    )

    assert result["source_pack"][
        "total_quantity"
    ] == 30

    assert result["festbetrag_pack_context"][
        "classification"
    ] == "DETERMINISTIC"


def test_marks_uncovered_pzn() -> None:
    source_record = {
        "pzn": "19844539",
        "source_name": "Zonisamid",
    }

    result = add_festbetrag_context(
        source_record,
        None,
        dosage_forms=DOSAGE_FORMS,
    )

    assert result["festbetrag_pack_context"][
        "classification"
    ] == "NOT_COVERED"

    assert "source_pack" not in result
