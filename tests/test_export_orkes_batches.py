from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_PATH = (
    REPOSITORY_ROOT
    / "scripts"
    / "export_orkes_batches.py"
)


def test_exports_orkes_batches(
    tmp_path: Path,
) -> None:
    input_path = tmp_path / "input.jsonl"
    output_dir = tmp_path / "batches"

    products = [
        {
            "rmp_key": "00000001",
            "pzn": "00000001",
            "medicinal_product_name": "Product one",
            "medicinal_product_form": {
                "name": "Tablette",
                "term_id": "form-1",
            },
            "pharmaceutical_products": [],
        },
        {
            "rmp_key": "00000002",
            "pzn": "00000002",
            "medicinal_product_name": "Product two",
            "medicinal_product_form": {
                "name": "Kapsel",
                "term_id": "form-2",
            },
            "pharmaceutical_products": [],
        },
        {
            "rmp_key": "00000003",
            "pzn": "00000003",
            "medicinal_product_name": "Product three",
            "medicinal_product_form": {
                "name": "Lösung",
                "term_id": "form-3",
            },
            "pharmaceutical_products": [],
        },
    ]

    with input_path.open(
        "w",
        encoding="utf-8",
    ) as input_file:
        for product in products:
            input_file.write(
                json.dumps(
                    product,
                    ensure_ascii=False,
                )
            )
            input_file.write("\n")

    completed = subprocess.run(
        [
            sys.executable,
            str(SCRIPT_PATH),
            "--input",
            str(input_path),
            "--output-dir",
            str(output_dir),
            "--snapshot-date",
            "20260715",
            "--batch-size",
            "2",
        ],
        cwd=REPOSITORY_ROOT,
        check=False,
        capture_output=True,
        text=True,
    )

    assert completed.returncode == 0, (
        completed.stderr
    )

    first_batch = json.loads(
        (
            output_dir
            / "bfarm_batch_20260715_000001.json"
        ).read_text(encoding="utf-8")
    )

    second_batch = json.loads(
        (
            output_dir
            / "bfarm_batch_20260715_000002.json"
        ).read_text(encoding="utf-8")
    )

    manifest = json.loads(
        (
            output_dir
            / "manifest.json"
        ).read_text(encoding="utf-8")
    )

    assert first_batch["batch_id"] == (
        "20260715-000001"
    )
    assert len(first_batch["records"]) == 2
    assert len(second_batch["records"]) == 1

    assert first_batch["records"][0][
        "source_type"
    ] == "BFARM_REFERENCE_DSV"

    assert first_batch["records"][0][
        "source_name"
    ] == "Product one"

    assert manifest["record_count"] == 3
    assert manifest["batch_count"] == 2
    assert manifest["batch_size"] == 2
