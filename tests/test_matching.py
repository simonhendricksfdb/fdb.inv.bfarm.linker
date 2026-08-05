import pytest

from bfarm_linker.matching import (
    classify_lookup,
    clean_pzn,
    explicit_pack_compatible,
    extract_strengths,
    form_compatible,
    name_compatible,
    strength_compatible,
)


def test_clean_pzn_preserves_leading_zeroes() -> None:
    assert clean_pzn("03-772 217") == "03772217"


def test_clean_pzn_rejects_invalid_value() -> None:
    with pytest.raises(ValueError):
        clean_pzn("1234")


def test_extract_strength_mg() -> None:
    assert extract_strengths(
        "ZONISAMID ARISTO 25MG"
    ) == {"25MG"}


def test_extract_strength_mg_per_ml() -> None:
    assert extract_strengths(
        "ZONISAMID DESITIN 20MG/ML"
    ) == {"20MG/ML"}


def test_capsule_form_is_compatible() -> None:
    assert form_compatible(
        "KAPS",
        "Hartkapsel",
    ) is True


def test_tablet_form_is_not_capsule() -> None:
    assert form_compatible(
        "TABL",
        "Hartkapsel",
    ) is False


def test_missing_form_is_not_comparable() -> None:
    assert form_compatible(
        "",
        "Globuli",
    ) is None


def test_name_check_accepts_extended_name() -> None:
    compatible, _ = name_compatible(
        "ZONISAMID NEURAX 25MG TAB",
        "Zonisamid-neuraxpharm 25 mg Tabletten",
    )

    assert compatible is True


def test_missing_conventional_strength_is_not_comparable() -> None:
    compatible, details = strength_compatible(
        "Acidum nitricum C6",
        "Acidum nitricum C6 Globuli",
    )

    assert compatible is None
    assert details == {
        "source": [],
        "result": [],
    }


def test_missing_source_pack_is_not_a_conflict() -> None:
    compatible, result_pack_size = (
        explicit_pack_compatible(
            None,
            "Example product OP (28)",
        )
    )

    assert compatible is None
    assert result_pack_size == 28


def test_single_result_requires_document_verification() -> None:
    source_record = {
        "source_row": 1,
        "pzn": "19844539",
        "source_name": "ZONISAMID DESITIN 20MG/ML",
        "source_form": "SUSP",
        "source_pack_size": 250,
    }

    lookup = {
        "pzn": "19844539",
        "search_verified": True,
        "result_count": 1,
        "records": [
            {
                "drug_name": (
                    "Zonisamid Desitin 20 mg/ml "
                    "Suspension zum Einnehmen"
                ),
                "drug_form": "Suspension zum Einnehmen",
                "licence_holder": "Desitin Arzneimittel GmbH",
                "entry_number": "2202372",
                "approval_number": "2202372.00.00",
                "version": "19.0.2",
            }
        ],
    }

    result = classify_lookup(
        source_record,
        lookup,
    )

    assert result["status"] == "EXACT_PZN_RESULT"
    assert result["entry_number"] == "2202372"

    assert (
        result["pre_document_conflicting_fields"]
        == []
    )

    assert (
        result["pre_document_non_comparable_fields"]
        == ["pack"]
    )


def test_non_comparable_fields_do_not_reject_result() -> None:
    source_record = {
        "source_row": 2,
        "pzn": "00000135",
        "source_name": "Acidum nitricum C6",
        "source_form": "",
    }

    lookup = {
        "pzn": "00000135",
        "search_verified": True,
        "result_count": 1,
        "records": [
            {
                "drug_name": (
                    "Acidum nitricum C6 Globuli OP (10)"
                ),
                "drug_form": "Globuli",
                "entry_number": "example",
            }
        ],
    }

    result = classify_lookup(
        source_record,
        lookup,
    )

    assert result["status"] == "EXACT_PZN_RESULT"

    assert result["validation"][
        "strength_compatible"
    ] is None

    assert result["validation"][
        "form_compatible"
    ] is None

    assert result["validation"][
        "pack_compatible"
    ] is None

    assert (
        result["pre_document_conflicting_fields"]
        == []
    )


def test_real_conflicts_are_retained_as_evidence() -> None:
    source_record = {
        "source_row": 3,
        "pzn": "19844539",
        "source_name": "Metformin 500MG",
        "source_form": "TABL",
        "source_pack_size": 30,
    }

    lookup = {
        "pzn": "19844539",
        "search_verified": True,
        "result_count": 1,
        "records": [
            {
                "drug_name": (
                    "Zonisamid Desitin 20 mg/ml "
                    "Suspension zum Einnehmen OP (250)"
                ),
                "drug_form": "Suspension zum Einnehmen",
                "entry_number": "2202372",
            }
        ],
    }

    result = classify_lookup(
        source_record,
        lookup,
    )

    assert result["status"] == "EXACT_PZN_RESULT"

    assert result[
        "pre_document_conflicting_fields"
    ] == [
        "name",
        "strength",
        "form",
        "pack",
    ]


def test_no_result_classification() -> None:
    source_record = {
        "source_row": 20,
        "pzn": "14016393",
        "source_name": "ZONEGRAN 50MG B",
        "source_form": "KAPS",
        "source_pack_size": 28,
    }

    lookup = {
        "pzn": "14016393",
        "search_verified": True,
        "result_count": 0,
        "records": [],
    }

    result = classify_lookup(
        source_record,
        lookup,
    )

    assert result["status"] == "NO_PZN_RESULT"
