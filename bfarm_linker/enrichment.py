from __future__ import annotations

from typing import Any

from bfarm_linker.pack_matching import (
    match_source_pack,
)


def _pzn_membership_status(
    pzn: str,
    document_pzns: list[str],
) -> str:
    if not document_pzns:
        return "NOT_AVAILABLE"

    if pzn in document_pzns:
        return "CONFIRMED"

    return "CONFLICT"


def _mapping_readiness(
    *,
    pzn_membership_status: str,
    pack_match_status: str,
) -> str:
    if pzn_membership_status != "CONFIRMED":
        return "REVIEW_REQUIRED"

    if pack_match_status == "UNIQUE_PRESENTATION_MATCH":
        return "READY_FOR_PRODUCT_AND_PACK_MAPPING"

    if pack_match_status == "PACK_NOT_VALIDATED":
        return "READY_FOR_PRODUCT_MAPPING"

    return "REVIEW_REQUIRED"


def enrich_match_result(
    source_record: dict[str, Any],
    match_result: dict[str, Any],
    document: dict[str, Any],
) -> dict[str, Any]:
    """
    Combine an exact-PZN match with its structured BfArM record.

    This is pure deterministic logic and performs no browser work.
    """

    result = dict(match_result)

    pzn = str(result.get("pzn") or "")
    product = document.get("product") or {}
    pack_presentations = (
        document.get("pack_presentations") or []
    )

    document_pzns = [
        str(value)
        for value in product.get("all_pzns", [])
        if value
    ]

    pzn_membership_status = (
        _pzn_membership_status(
            pzn,
            document_pzns,
        )
    )

    pack_match = match_source_pack(
        source_record,
        pack_presentations,
    )

    pack_match_status = pack_match["status"]

    validation = result.get("validation") or {}

    mapping_readiness = _mapping_readiness(
        pzn_membership_status=(
            pzn_membership_status
        ),
        pack_match_status=pack_match_status,
    )

    if pzn_membership_status == "CONFIRMED":
        enrichment_status = "ENRICHED"
    elif pzn_membership_status == "NOT_AVAILABLE":
        enrichment_status = (
            "ENRICHED_WITHOUT_DOCUMENT_PZN_LIST"
        )
    else:
        enrichment_status = "DOCUMENT_PZN_CONFLICT"

    result.update(
        {
            "enrichment_status": enrichment_status,
            "mapping_readiness": mapping_readiness,
            "bfarm_product": product,
            "bfarm_pack_presentations": (
                pack_presentations
            ),
            "bfarm_pack_match": pack_match,
            "bfarm_regulatory": (
                document.get("regulatory") or {}
            ),
            "bfarm_historical_names": (
                document.get("historical_names")
                or []
            ),
            "bfarm_provenance": (
                document.get("provenance") or {}
            ),
            "mapping_evidence": {
                "exact_pzn_search_verified": (
                    result.get("status")
                    == "VERIFIED_PZN_MATCH"
                ),
                "pzn_document_membership": (
                    pzn_membership_status
                ),
                "name_compatible": validation.get(
                    "name_compatible"
                ),
                "strength_compatible": validation.get(
                    "strength_compatible"
                ),
                "form_compatible": validation.get(
                    "form_compatible"
                ),
                "route_available": bool(
                    product.get("routes")
                ),
                "atc_available": bool(
                    product.get("atc_codes")
                ),
                "unique_pack_match": (
                    pack_match_status
                    == "UNIQUE_PRESENTATION_MATCH"
                ),
            },
        }
    )

    return result
