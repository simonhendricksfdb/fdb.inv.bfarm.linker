from __future__ import annotations

from bfarm_linker.enrichment import (
    apply_mapping_decision_fields,
)


def test_unique_pack_is_ready_for_both() -> None:
    result = apply_mapping_decision_fields(
        {
            "status": "VERIFIED_PZN_MATCH",
            "mapping_readiness": (
                "READY_FOR_PRODUCT_AND_PACK_MAPPING"
            ),
            "bfarm_pack_match": {
                "status": (
                    "UNIQUE_PRESENTATION_MATCH"
                ),
            },
        }
    )

    assert result["product_mapping_ready"] is True
    assert result["pack_mapping_ready"] is True
    assert result["review_reason"] is None


def test_ambiguous_pack_keeps_product_ready() -> None:
    reason = (
        "More than one BfArM presentation matched "
        "the supplied source pack attributes."
    )

    result = apply_mapping_decision_fields(
        {
            "status": "VERIFIED_PZN_MATCH",
            "mapping_readiness": (
                "READY_FOR_PRODUCT_MAPPING_"
                "PACK_REVIEW_REQUIRED"
            ),
            "bfarm_pack_match": {
                "status": (
                    "AMBIGUOUS_PRESENTATION_MATCH"
                ),
                "notes": reason,
            },
        }
    )

    assert result["product_mapping_ready"] is True
    assert result["pack_mapping_ready"] is False
    assert result["review_reason"] == reason


def test_pack_not_validated_keeps_product_ready() -> None:
    result = apply_mapping_decision_fields(
        {
            "status": "VERIFIED_PZN_MATCH",
            "mapping_readiness": (
                "READY_FOR_PRODUCT_MAPPING"
            ),
            "bfarm_pack_match": {
                "status": "PACK_NOT_VALIDATED",
                "notes": (
                    "Source pack quantity and unit "
                    "are both required."
                ),
            },
        }
    )

    assert result["product_mapping_ready"] is True
    assert result["pack_mapping_ready"] is False
    assert result["review_reason"] is not None


def test_no_pzn_result_is_not_ready() -> None:
    reason = (
        "Exact PZN search completed but returned "
        "no record."
    )

    result = apply_mapping_decision_fields(
        {
            "status": "NO_PZN_RESULT",
            "match_notes": reason,
        }
    )

    assert result["product_mapping_ready"] is False
    assert result["pack_mapping_ready"] is False
    assert result["review_reason"] == reason
