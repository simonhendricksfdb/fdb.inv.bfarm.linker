from __future__ import annotations

from typing import Any

from bfarm_linker.pack_matching import (
    match_source_pack,
)


PRODUCT_MAPPING_READY_STATES = {
    "READY_FOR_PRODUCT_MAPPING",
    "READY_FOR_PRODUCT_AND_PACK_MAPPING",
    "READY_FOR_PRODUCT_MAPPING_PACK_REVIEW_REQUIRED",
}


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

    if pack_match_status in {
        "AMBIGUOUS_PRESENTATION_MATCH",
        "PACK_CONFLICT",
    }:
        return (
            "READY_FOR_PRODUCT_MAPPING_"
            "PACK_REVIEW_REQUIRED"
        )

    return "REVIEW_REQUIRED"


def _review_reason(
    result: dict[str, Any],
) -> str | None:
    status = result.get("status")
    enrichment_status = result.get(
        "enrichment_status"
    )
    mapping_readiness = result.get(
        "mapping_readiness"
    )

    pack_match = result.get(
        "bfarm_pack_match"
    )

    if not isinstance(pack_match, dict):
        pack_match = {}

    pack_match_status = pack_match.get(
        "status"
    )

    pack_notes = pack_match.get("notes")
    match_notes = result.get("match_notes")

    if (
        mapping_readiness
        == "READY_FOR_PRODUCT_AND_PACK_MAPPING"
    ):
        return None

    if status == "NO_PZN_RESULT":
        return (
            match_notes
            or (
                "Exact PZN search completed but "
                "returned no BfArM record."
            )
        )

    if status == "NO_MATCH_AFTER_NAME_FALLBACK":
        return (
            match_notes
            or (
                "Neither the exact PZN search nor the "
                "full Arzneimittelname fallback search "
                "returned a BfArM record."
            )
        )

    if status == "NAME_FALLBACK_CANDIDATES_FOUND":
        candidate_count = int(
            result.get(
                "name_search_result_count"
            )
            or 0
        )

        return (
            f"The exact PZN was not found. "
            f"The full Arzneimittelname search returned "
            f"{candidate_count} candidate record(s) for "
            f"later comparison."
        )

    if status == "INVALID_OR_MISSING_PZN":
        return (
            match_notes
            or "The source PZN was invalid or missing."
        )

    if status == "INVALID_SOURCE_RECORD":
        return (
            match_notes
            or "The source record was invalid."
        )

    if status == "SEARCH_FAILED":
        return (
            match_notes
            or "The BfArM PZN search failed."
        )

    if status == "AMBIGUOUS_PZN_RESULT":
        return (
            match_notes
            or (
                "The exact PZN search returned "
                "multiple product records."
            )
        )

    if status == "PZN_MATCH_REVIEW_REQUIRED":
        if enrichment_status == "DOCUMENT_ENRICHMENT_FAILED":
            return (
                result.get("enrichment_error")
                or (
                    "The exact PZN was found, but the "
                    "BfArM product record could not be enriched."
                )
            )

        if enrichment_status == "DOCUMENT_REFERENCE_MISSING":
            return (
                "The exact PZN was found, but the search result "
                "did not contain a BfArM document reference."
            )

        if enrichment_status == "ENRICHMENT_SKIPPED":
            return (
                "Document enrichment was skipped, so the exact "
                "PZN result could not be confirmed against the "
                "structured BfArM product record."
            )

        return (
            "The exact PZN search returned one record, but the "
            "structured BfArM product record did not provide a "
            "PZN list for confirmation."
        )

    if status == "DOCUMENT_PZN_CONFLICT":
        return (
            "The searched PZN was not present in the "
            "PZN list extracted from the BfArM product record."
        )

    if status == "CONFLICTING_PZN_RESULT":
        return (
            match_notes
            or (
                "The exact PZN record conflicted with "
                "one or more source product attributes."
            )
        )

    if enrichment_status == "DOCUMENT_ENRICHMENT_FAILED":
        return (
            result.get("enrichment_error")
            or (
                "The exact PZN was found, but the "
                "BfArM product record could not be enriched."
            )
        )

    if enrichment_status == "DOCUMENT_REFERENCE_MISSING":
        return (
            "The exact PZN was found, but the search result "
            "did not contain a BfArM document reference."
        )

    evidence = result.get(
        "mapping_evidence"
    )

    if not isinstance(evidence, dict):
        evidence = {}

    if (
        evidence.get("pzn_document_membership")
        == "CONFLICT"
    ):
        return (
            "The searched PZN was not present in the "
            "PZN list extracted from the BfArM product record."
        )

    if pack_match_status in {
        "AMBIGUOUS_PRESENTATION_MATCH",
        "PACK_CONFLICT",
        "PACK_NOT_VALIDATED",
    }:
        return (
            pack_notes
            or (
                "Product mapping is ready, but the "
                "pack could not be uniquely confirmed."
            )
        )

    if enrichment_status == "ENRICHMENT_SKIPPED":
        return (
            "Document enrichment was skipped, so pack "
            "mapping was not performed."
        )

    if mapping_readiness == "READY_FOR_PRODUCT_MAPPING":
        return (
            "Product mapping is ready, but pack mapping "
            "has not been confirmed."
        )

    if (
        mapping_readiness
        == (
            "READY_FOR_PRODUCT_MAPPING_"
            "PACK_REVIEW_REQUIRED"
        )
    ):
        return (
            pack_notes
            or (
                "Product mapping is ready, but the "
                "pack result requires review."
            )
        )

    if mapping_readiness == "REVIEW_REQUIRED":
        return (
            match_notes
            or (
                "The available evidence was insufficient "
                "for automatic onward mapping."
            )
        )

    return None


def apply_mapping_decision_fields(
    result: dict[str, Any],
) -> dict[str, Any]:
    """
    Add explicit product/pack readiness fields to any result.

    This is applied to enriched matches, no-result records,
    invalid inputs and failed searches so JSON and CSV use the
    same decision rules.
    """

    updated_result = dict(result)

    mapping_readiness = updated_result.get(
        "mapping_readiness"
    )

    updated_result["product_mapping_ready"] = (
        mapping_readiness
        in PRODUCT_MAPPING_READY_STATES
    )

    updated_result["pack_mapping_ready"] = (
        mapping_readiness
        == "READY_FOR_PRODUCT_AND_PACK_MAPPING"
    )

    updated_result["review_reason"] = (
        _review_reason(updated_result)
    )

    return updated_result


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
        document.get("pack_presentations")
        or []
    )

    document_pzns = [
        str(value)
        for value in product.get(
            "all_pzns",
            [],
        )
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

    validation = result.get(
        "validation"
    ) or {}

    mapping_readiness = _mapping_readiness(
        pzn_membership_status=(
            pzn_membership_status
        ),
        pack_match_status=pack_match_status,
    )

    if pzn_membership_status == "CONFIRMED":
        final_status = "VERIFIED_PZN_MATCH"
        enrichment_status = "ENRICHED"

    elif pzn_membership_status == "NOT_AVAILABLE":
        final_status = "PZN_MATCH_REVIEW_REQUIRED"
        enrichment_status = (
            "ENRICHED_WITHOUT_DOCUMENT_PZN_LIST"
        )

    else:
        final_status = "DOCUMENT_PZN_CONFLICT"
        enrichment_status = (
            "DOCUMENT_PZN_CONFLICT"
        )

    exact_pzn_search_verified = (
        match_result.get("status")
        in {
            "EXACT_PZN_RESULT",
            "VERIFIED_PZN_MATCH",
        }
    )

    result.update(
        {
            "status": final_status,
            "enrichment_status": enrichment_status,
            "mapping_readiness": mapping_readiness,
            "bfarm_product": product,
            "bfarm_pack_presentations": (
                pack_presentations
            ),
            "bfarm_pack_match": pack_match,
            "bfarm_regulatory": (
                document.get("regulatory")
                or {}
            ),
            "bfarm_historical_names": (
                document.get(
                    "historical_names"
                )
                or []
            ),
            "bfarm_provenance": (
                document.get("provenance")
                or {}
            ),
            "mapping_evidence": {
                "exact_pzn_search_verified": (
                    exact_pzn_search_verified
                ),
                "pzn_document_membership": (
                    pzn_membership_status
                ),
                "name_compatible": (
                    validation.get(
                        "name_compatible"
                    )
                ),
                "strength_compatible": (
                    validation.get(
                        "strength_compatible"
                    )
                ),
                "form_compatible": (
                    validation.get(
                        "form_compatible"
                    )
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

    return apply_mapping_decision_fields(
        result
    )

def _normalised_candidate_value(
    value: Any,
) -> str:
    """
    Normalise a candidate value for deterministic grouping only.
    """

    return " ".join(
        str(value or "")
        .strip()
        .casefold()
        .split()
    )


def classify_name_fallback_candidates(
    candidates: list[dict[str, Any]],
) -> dict[str, Any]:
    """
    Classify a retained Arzneimittelname candidate set.

    This groups evidence only. It does not select or discard a
    candidate and does not imply that the source PZN is verified.
    """

    valid_candidates = [
        candidate
        for candidate in candidates
        if isinstance(candidate, dict)
    ]

    product_names: set[str] = set()
    dosage_forms: set[str] = set()
    approval_numbers: set[str] = set()
    licence_holders: set[str] = set()

    for candidate in valid_candidates:
        product = (
            candidate.get("bfarm_product")
            or {}
        )

        product_name = (
            product.get("product_name")
            or candidate.get("drug_name")
        )

        dosage_form = (
            product.get("dosage_form")
            or candidate.get("drug_form")
        )

        approval_number = (
            product.get("approval_number")
            or candidate.get(
                "approval_number"
            )
        )

        licence_holder = candidate.get(
            "licence_holder"
        )

        for value, target in (
            (product_name, product_names),
            (dosage_form, dosage_forms),
            (
                approval_number,
                approval_numbers,
            ),
            (
                licence_holder,
                licence_holders,
            ),
        ):
            normalised = (
                _normalised_candidate_value(
                    value
                )
            )

            if normalised:
                target.add(normalised)

    candidate_count = len(valid_candidates)

    if candidate_count == 1:
        classification = "SINGLE_CANDIDATE"

    elif (
        len(product_names) == 1
        and len(dosage_forms) <= 1
        and len(approval_numbers) == 1
        and len(licence_holders) > 1
    ):
        classification = (
            "SAME_PRODUCT_MULTIPLE_HOLDERS"
        )

    else:
        classification = (
            "MULTIPLE_REGULATORY_PRODUCTS"
        )

    return {
        "classification": classification,
        "candidate_count": candidate_count,
        "unique_product_names": len(
            product_names
        ),
        "unique_dosage_forms": len(
            dosage_forms
        ),
        "unique_approval_numbers": len(
            approval_numbers
        ),
        "unique_licence_holders": len(
            licence_holders
        ),
    }


def enrich_name_fallback_candidate(
    source_record: dict[str, Any],
    candidate_record: dict[str, Any],
    document: dict[str, Any],
    *,
    candidate_index: int,
) -> dict[str, Any]:
    """
    Enrich one Arzneimittelname-search candidate.

    The original DSV PZN is not treated as verified because the
    candidate was found by product name rather than exact PZN.
    """

    product = document.get("product") or {}

    pack_presentations = (
        document.get("pack_presentations")
        or []
    )

    pack_match = match_source_pack(
        source_record,
        pack_presentations,
    )

    return {
        "candidate_index": candidate_index,
        **candidate_record,
        "enrichment_status": "ENRICHED",
        "bfarm_product": product,
        "bfarm_pack_presentations": (
            pack_presentations
        ),
        "bfarm_pack_match": pack_match,
        "bfarm_regulatory": (
            document.get("regulatory")
            or {}
        ),
        "bfarm_historical_names": (
            document.get(
                "historical_names"
            )
            or []
        ),
        "bfarm_provenance": (
            document.get("provenance")
            or {}
        ),
        "mapping_evidence": {
            "lookup_method": (
                "ARZNEIMITTELNAME_FALLBACK"
            ),
            "exact_pzn_search_verified": False,
            "pzn_document_membership": (
                "NOT_CONFIRMED"
            ),
            "route_available": bool(
                product.get("routes")
            ),
            "atc_available": bool(
                product.get("atc_codes")
            ),
            "unique_pack_match": (
                pack_match.get("status")
                == "UNIQUE_PRESENTATION_MATCH"
            ),
        },
    }
