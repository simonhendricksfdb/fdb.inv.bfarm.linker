from __future__ import annotations

import csv
import json

from bfarm_linker.result_writer import (
    write_result_files,
)


def test_mapping_fields_written_to_json_and_csv(
    tmp_path,
) -> None:
    results = [
        {
            "source_row": 1,
            "pzn": "19844539",
            "status": "VERIFIED_PZN_MATCH",
            "mapping_readiness": (
                "READY_FOR_PRODUCT_AND_PACK_MAPPING"
            ),
            "product_mapping_ready": True,
            "pack_mapping_ready": True,
            "review_reason": None,
        },
        {
            "source_row": 2,
            "pzn": "11853384",
            "status": "VERIFIED_PZN_MATCH",
            "mapping_readiness": (
                "READY_FOR_PRODUCT_MAPPING_"
                "PACK_REVIEW_REQUIRED"
            ),
            "product_mapping_ready": True,
            "pack_mapping_ready": False,
            "review_reason": (
                "More than one BfArM presentation "
                "matched."
            ),
        },
    ]

    writer_result = write_result_files(
        results=results,
        summary={
            "requested": 2,
            "processed": 2,
        },
        source_records=[
            {
                "source_row": 1,
                "pzn": "19844539",
            },
            {
                "source_row": 2,
                "pzn": "11853384",
            },
        ],
        output_directory=tmp_path,
        output_format="both",
        file_prefix="mapping_test",
        workflow_instance_id="workflow-1",
    )

    assert writer_result["write_status"] == "WRITTEN"

    json_path = (
        tmp_path
        / "mapping_test_workflow-1.json"
    )

    csv_path = (
        tmp_path
        / "mapping_test_workflow-1.csv"
    )

    payload = json.loads(
        json_path.read_text(
            encoding="utf-8"
        )
    )

    assert payload["results"][0][
        "product_mapping_ready"
    ] is True

    assert payload["results"][0][
        "pack_mapping_ready"
    ] is True

    assert payload["results"][1][
        "pack_mapping_ready"
    ] is False

    assert payload["results"][1][
        "review_reason"
    ] == (
        "More than one BfArM presentation matched."
    )

    with csv_path.open(
        encoding="utf-8-sig",
        newline="",
    ) as csv_file:
        rows = list(
            csv.DictReader(csv_file)
        )

    assert rows[0][
        "product_mapping_ready"
    ] == "true"

    assert rows[0][
        "pack_mapping_ready"
    ] == "true"

    assert rows[0]["review_reason"] == ""

    assert rows[1][
        "product_mapping_ready"
    ] == "true"

    assert rows[1][
        "pack_mapping_ready"
    ] == "false"

    assert rows[1]["review_reason"] == (
        "More than one BfArM presentation matched."
    )
