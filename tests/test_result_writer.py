from __future__ import annotations

import csv
import json

from bfarm_linker.result_writer import (
    write_result_files,
)


def sample_results() -> list[dict]:
    return [
        {
            "source_row": 1,
            "pzn": "19844539",
            "status": "VERIFIED_PZN_MATCH",
            "enrichment_status": "ENRICHED",
            "mapping_readiness": (
                "READY_FOR_PRODUCT_AND_PACK_MAPPING"
            ),
            "bfarm_product": {
                "entry_number": "2202372",
                "approval_number": "2202372.00.00",
                "product_name": (
                    "Zonisamid Desitin 20 mg/ml "
                    "Suspension zum Einnehmen"
                ),
                "dosage_form": (
                    "Suspension zum Einnehmen"
                ),
                "route": "zum Einnehmen",
                "active_ingredients": [
                    {
                        "name": "Zonisamid",
                        "amount": 20,
                        "amount_unit": "mg",
                        "reference_quantity": 1,
                        "reference_unit": "ml",
                    }
                ],
                "atc_codes": [
                    {
                        "code": "N03AX15",
                    }
                ],
                "all_pzns": [
                    "15432171",
                    "15785805",
                    "19844539",
                ],
            },
            "bfarm_pack_match": {
                "status": (
                    "UNIQUE_PRESENTATION_MATCH"
                ),
                "matching_pack_ids": [
                    "2202372_1",
                ],
                "matched_pack": {
                    "bfarm_pack_id": "2202372_1",
                    "pack_size_text": (
                        "Originalpackung 250 ml"
                    ),
                    "total_quantity": 250,
                    "quantity_unit": "ml",
                },
            },
            "bfarm_provenance": {
                "global_document_id": "TEST_DOCUMENT",
                "document_url": "https://example.test",
            },
        }
    ]


def sample_source_records() -> list[dict]:
    return [
        {
            "source_row": 1,
            "source_snapshot": "20260715",
            "source_type": "BFARM_REFERENCE_DSV",
            "rmp_key": "19844539",
            "pzn": "19844539",
            "source_name": (
                "ZONISAMID DESITIN 20MG/ML"
            ),
            "source_form": "SUSP",
            "source_form_id": "form-123",
            "source_pack_size": 250,
            "source_pack_unit": "ml",
        }
    ]


def test_writes_json_and_csv(tmp_path) -> None:
    result = write_result_files(
        results=sample_results(),
        summary={
            "requested": 1,
            "processed": 1,
        },
        source_records=(
            sample_source_records()
        ),
        output_directory=tmp_path,
        output_format="both",
        file_prefix="test_bfarm",
        workflow_instance_id="workflow-123",
        batch_id="20260715-000001",
        source_snapshot="20260715",
        festbetraege_snapshot="20260701",
    )

    assert result["write_status"] == "WRITTEN"
    assert result["batch_id"] == (
        "20260715-000001"
    )
    assert result["source_snapshot"] == (
        "20260715"
    )
    assert result["festbetraege_snapshot"] == (
        "20260701"
    )
    assert len(result["files"]) == 2

    json_path = (
        tmp_path
        / "test_bfarm_workflow-123.json"
    )

    csv_path = (
        tmp_path
        / "test_bfarm_workflow-123.csv"
    )

    assert json_path.exists()
    assert csv_path.exists()

    json_payload = json.loads(
        json_path.read_text(
            encoding="utf-8"
        )
    )

    assert json_payload["batch_id"] == (
        "20260715-000001"
    )
    assert json_payload["source_snapshot"] == (
        "20260715"
    )
    assert json_payload[
        "festbetraege_snapshot"
    ] == "20260701"
    assert json_payload["results"][0][
        "pzn"
    ] == "19844539"

    with csv_path.open(
        encoding="utf-8-sig",
        newline="",
    ) as csv_file:
        rows = list(
            csv.DictReader(csv_file)
        )

    assert len(rows) == 1

    row = rows[0]

    assert row["batch_id"] == (
        "20260715-000001"
    )
    assert row["batch_source_snapshot"] == (
        "20260715"
    )
    assert row["festbetraege_snapshot"] == (
        "20260701"
    )
    assert row["pzn"] == "19844539"
    assert row["source_snapshot"] == (
        "20260715"
    )
    assert row["source_type"] == (
        "BFARM_REFERENCE_DSV"
    )
    assert row["rmp_key"] == "19844539"
    assert row["source_form_id"] == (
        "form-123"
    )
    assert row["bfarm_atc_codes"] == (
        "N03AX15"
    )
    assert row["matched_bfarm_pack_id"] == (
        "2202372_1"
    )


def test_name_fallback_candidates_expand_to_csv_rows(
    tmp_path,
) -> None:
    fallback_result = {
        "source_row": 1,
        "pzn": "00003458",
        "status": (
            "NAME_FALLBACK_CANDIDATES_FOUND"
        ),
        "enrichment_status": (
            "ENRICHED_NAME_FALLBACK_CANDIDATES"
        ),
        "mapping_readiness": (
            "CANDIDATE_REVIEW_REQUIRED"
        ),
        "product_mapping_ready": False,
        "pack_mapping_ready": False,
        "lookup_method": (
            "PZN_THEN_ARZNEIMITTELNAME"
        ),
        "name_search_term": (
            "Insuman Rapid 100 I.E./ml "
            "Injektionslösung in Patrone "
            "- OP(10x3ml)"
        ),
        "name_search_result_count": 2,
        "review_reason": (
            "Two name-search candidates require "
            "later comparison."
        ),
        "match_notes": (
            "All candidates were retained."
        ),
        "name_fallback_candidates": [
            {
                "candidate_index": 1,
                "drug_name": "Insuman Rapid",
                "drug_form": (
                    "Injektionslösung"
                ),
                "licence_holder": "Holder One",
                "entry_number": "ENTRY-1",
                "approval_number": (
                    "EU/1/97/030/056"
                ),
                "version": "1.0.0",
                "enrichment_status": "ENRICHED",
                "bfarm_product": {
                    "product_name": (
                        "Insuman Rapid"
                    ),
                    "dosage_form": (
                        "Injektionslösung"
                    ),
                    "approval_number": (
                        "EU/1/97/030/056"
                    ),
                    "all_pzns": [
                        "03088426",
                    ],
                    "active_ingredients": [],
                    "atc_codes": [],
                },
                "bfarm_pack_match": {
                    "status": (
                        "PACK_NOT_VALIDATED"
                    ),
                },
                "bfarm_provenance": {
                    "global_document_id": "DOC-1",
                    "document_url": (
                        "https://example.test/1"
                    ),
                },
            },
            {
                "candidate_index": 2,
                "drug_name": "Insuman Rapid",
                "drug_form": (
                    "Injektionslösung"
                ),
                "licence_holder": "Holder Two",
                "entry_number": "ENTRY-2",
                "approval_number": (
                    "EU/1/97/030/056"
                ),
                "version": "2.0.0",
                "enrichment_status": (
                    "DOCUMENT_ENRICHMENT_FAILED"
                ),
                "bfarm_product": {},
                "bfarm_pack_match": {},
                "bfarm_provenance": {},
                "global_document_id": "DOC-2",
                "document_url": (
                    "https://example.test/2"
                ),
            },
        ],
    }

    source_record = {
        "source_row": 1,
        "pzn": "00003458",
        "source_snapshot": "20260715",
        "source_type": "BFARM_REFERENCE_DSV",
        "rmp_key": "00003458",
        "source_name": (
            "Insuman Rapid 100 I.E./ml "
            "Injektionslösung in Patrone "
            "- OP(10x3ml)"
        ),
        "source_form": "Injektionslösung",
    }

    write_result_files(
        results=[fallback_result],
        summary={
            "requested": 1,
            "processed": 1,
        },
        source_records=[source_record],
        output_directory=tmp_path,
        output_format="both",
        file_prefix="fallback_test",
        workflow_instance_id="workflow-fallback",
        batch_id="fallback-batch",
        source_snapshot="20260715",
        festbetraege_snapshot="20260701",
    )

    json_path = (
        tmp_path
        / "fallback_test_workflow-fallback.json"
    )

    csv_path = (
        tmp_path
        / "fallback_test_workflow-fallback.csv"
    )

    json_payload = json.loads(
        json_path.read_text(
            encoding="utf-8"
        )
    )

    assert len(
        json_payload["results"]
    ) == 1

    assert len(
        json_payload["results"][0][
            "name_fallback_candidates"
        ]
    ) == 2

    with csv_path.open(
        encoding="utf-8-sig",
        newline="",
    ) as csv_file:
        rows = list(
            csv.DictReader(csv_file)
        )

    assert len(rows) == 2

    assert [
        row["fallback_candidate_index"]
        for row in rows
    ] == ["1", "2"]

    assert all(
        row["fallback_candidate_count"] == "2"
        for row in rows
    )

    assert all(
        row["status"]
        == "NAME_FALLBACK_CANDIDATES_FOUND"
        for row in rows
    )

    assert all(
        row["mapping_readiness"]
        == "CANDIDATE_REVIEW_REQUIRED"
        for row in rows
    )

    assert all(
        row["product_mapping_ready"] == "false"
        for row in rows
    )

    assert [
        row["fallback_candidate_enrichment_status"]
        for row in rows
    ] == [
        "ENRICHED",
        "DOCUMENT_ENRICHMENT_FAILED",
    ]

    assert [
        row["bfarm_licence_holder"]
        for row in rows
    ] == [
        "Holder One",
        "Holder Two",
    ]

    assert rows[0]["bfarm_related_pzns"] == (
        "03088426"
    )

    assert rows[0]["global_document_id"] == (
        "DOC-1"
    )

    assert rows[1]["global_document_id"] == (
        "DOC-2"
    )

    assert all(
        row["lookup_method"]
        == "PZN_THEN_ARZNEIMITTELNAME"
        for row in rows
    )

    assert all(
        row["name_search_result_count"] == "2"
        for row in rows
    )
