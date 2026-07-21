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
            "pzn": "19844539",
            "source_name": (
                "ZONISAMID DESITIN 20MG/ML"
            ),
            "source_form": "SUSP",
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
    )

    assert result["write_status"] == "WRITTEN"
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
    assert rows[0]["pzn"] == "19844539"
    assert (
        rows[0]["bfarm_atc_codes"]
        == "N03AX15"
    )
    assert (
        rows[0]["matched_bfarm_pack_id"]
        == "2202372_1"
    )
