from __future__ import annotations

import json
from pathlib import Path

from bfarm_linker.document_parser import (
    parse_document_tables,
)
from bfarm_linker.enrichment import (
    enrich_match_result,
    enrich_name_fallback_candidate,
)


FIXTURE_PATH = Path(
    "fixtures/bfarm/19844539/document_tables.json"
)


def parsed_document() -> dict:
    tables = json.loads(
        FIXTURE_PATH.read_text(
            encoding="utf-8"
        )
    )

    return parse_document_tables(tables)


def base_match_result(
    pzn: str = "19844539",
) -> dict:
    return {
        "source_row": 1,
        "pzn": pzn,
        "status": "EXACT_PZN_RESULT",
        "validation": {
            "name_compatible": True,
            "strength_compatible": True,
            "form_compatible": True,
        },
    }


def test_ready_for_product_and_pack_mapping() -> None:
    result = enrich_match_result(
        {
            "source_pack_size": 250,
            "source_pack_unit": "ml",
        },
        base_match_result(),
        parsed_document(),
    )

    assert result["status"] == "VERIFIED_PZN_MATCH"
    assert result["enrichment_status"] == "ENRICHED"
    assert result["mapping_readiness"] == (
        "READY_FOR_PRODUCT_AND_PACK_MAPPING"
    )

    assert result["mapping_evidence"][
        "pzn_document_membership"
    ] == "CONFIRMED"

    assert result["mapping_evidence"][
        "exact_pzn_search_verified"
    ] is True

    assert result["mapping_evidence"][
        "atc_available"
    ] is True

    assert result["bfarm_pack_match"][
        "matching_pack_ids"
    ] == ["2202372_1"]


def test_ready_for_product_only_without_pack_unit() -> None:
    result = enrich_match_result(
        {
            "source_pack_size": 250,
        },
        base_match_result(),
        parsed_document(),
    )

    assert result["enrichment_status"] == "ENRICHED"
    assert result["mapping_readiness"] == (
        "READY_FOR_PRODUCT_MAPPING"
    )

    assert result["bfarm_pack_match"][
        "status"
    ] == "PACK_NOT_VALIDATED"


def test_document_pzn_conflict_requires_review() -> None:
    result = enrich_match_result(
        {
            "source_pack_size": 250,
            "source_pack_unit": "ml",
        },
        base_match_result(
            pzn="99999999",
        ),
        parsed_document(),
    )

    assert result["status"] == (
        "DOCUMENT_PZN_CONFLICT"
    )

    assert result["enrichment_status"] == (
        "DOCUMENT_PZN_CONFLICT"
    )

    assert result["mapping_readiness"] == (
        "REVIEW_REQUIRED"
    )

    assert result["mapping_evidence"][
        "pzn_document_membership"
    ] == "CONFLICT"


def test_ambiguous_pack_is_ready_for_product_mapping() -> None:
    document = parsed_document()

    document["pack_presentations"].append(
        {
            **document["pack_presentations"][0],
            "bfarm_pack_id": "SECOND_250_ML_PACK",
        }
    )

    result = enrich_match_result(
        {
            "source_pack_size": 250,
            "source_pack_unit": "ml",
        },
        base_match_result(),
        document,
    )

    assert result["bfarm_pack_match"]["status"] == (
        "AMBIGUOUS_PRESENTATION_MATCH"
    )

    assert result["mapping_readiness"] == (
        "READY_FOR_PRODUCT_MAPPING_PACK_REVIEW_REQUIRED"
    )


def test_missing_document_pzn_list_requires_review() -> None:
    document = parsed_document()
    document["product"]["all_pzns"] = []

    result = enrich_match_result(
        {},
        base_match_result(),
        document,
    )

    assert result["status"] == (
        "PZN_MATCH_REVIEW_REQUIRED"
    )

    assert result["enrichment_status"] == (
        "ENRICHED_WITHOUT_DOCUMENT_PZN_LIST"
    )

    assert result["mapping_readiness"] == (
        "REVIEW_REQUIRED"
    )

    assert result["mapping_evidence"][
        "pzn_document_membership"
    ] == "NOT_AVAILABLE"

    assert result["review_reason"] is not None


def test_name_fallback_candidate_does_not_verify_pzn() -> None:
    document = parsed_document()

    candidate = enrich_name_fallback_candidate(
        {
            "pzn": "00003458",
            "source_name": "Example product",
        },
        {
            "drug_name": "Example product",
            "drug_form": "Lösung",
            "licence_holder": "Example holder",
            "entry_number": "123",
            "approval_number": "ABC",
            "version": "1.0.0",
            "document_url": "https://example.test/doc",
            "global_document_id": "DOC-1",
        },
        document,
        candidate_index=1,
    )

    assert candidate["candidate_index"] == 1
    assert candidate["enrichment_status"] == "ENRICHED"

    assert candidate["mapping_evidence"][
        "lookup_method"
    ] == "ARZNEIMITTELNAME_FALLBACK"

    assert candidate["mapping_evidence"][
        "exact_pzn_search_verified"
    ] is False

    assert candidate["mapping_evidence"][
        "pzn_document_membership"
    ] == "NOT_CONFIRMED"


def test_classifies_single_name_fallback_candidate() -> None:
    from bfarm_linker.enrichment import (
        classify_name_fallback_candidates,
    )

    result = classify_name_fallback_candidates(
        [
            {
                "drug_name": "Example",
                "drug_form": "Tablette",
                "approval_number": "A-1",
                "licence_holder": "Holder One",
            }
        ]
    )

    assert result["classification"] == (
        "SINGLE_CANDIDATE"
    )
    assert result["candidate_count"] == 1
    assert result["unique_product_names"] == 1
    assert result["unique_approval_numbers"] == 1
    assert result["unique_licence_holders"] == 1


def test_classifies_same_product_multiple_holders() -> None:
    from bfarm_linker.enrichment import (
        classify_name_fallback_candidates,
    )

    result = classify_name_fallback_candidates(
        [
            {
                "drug_name": "Example",
                "drug_form": "Tablette",
                "approval_number": "A-1",
                "licence_holder": "Holder One",
            },
            {
                "drug_name": "Example",
                "drug_form": "Tablette",
                "approval_number": "A-1",
                "licence_holder": "Holder Two",
            },
        ]
    )

    assert result["classification"] == (
        "SAME_PRODUCT_MULTIPLE_HOLDERS"
    )
    assert result["candidate_count"] == 2
    assert result["unique_product_names"] == 1
    assert result["unique_dosage_forms"] == 1
    assert result["unique_approval_numbers"] == 1
    assert result["unique_licence_holders"] == 2


def test_classifies_multiple_regulatory_products() -> None:
    from bfarm_linker.enrichment import (
        classify_name_fallback_candidates,
    )

    result = classify_name_fallback_candidates(
        [
            {
                "drug_name": "Example",
                "drug_form": "Tablette",
                "approval_number": "A-1",
                "licence_holder": "Holder One",
            },
            {
                "drug_name": "Example Forte",
                "drug_form": "Tablette",
                "approval_number": "A-2",
                "licence_holder": "Holder Two",
            },
        ]
    )

    assert result["classification"] == (
        "MULTIPLE_REGULATORY_PRODUCTS"
    )
    assert result["candidate_count"] == 2
    assert result["unique_product_names"] == 2
    assert result["unique_approval_numbers"] == 2
