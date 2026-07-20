import pytest

from bfarm_linker.matching import (
    classify_lookup,
    clean_pzn,
    extract_strengths,
    form_compatible,
    name_compatible,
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


def test_name_check_accepts_extended_name() -> None:
    compatible, _ = name_compatible(
        "ZONISAMID NEURAX 25MG TAB",
        "Zonisamid-neuraxpharm 25 mg Tabletten",
    )

    assert compatible is True


def test_verified_match_classification() -> None:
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

    assert result["status"] == "VERIFIED_PZN_MATCH"
    assert result["entry_number"] == "2202372"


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
