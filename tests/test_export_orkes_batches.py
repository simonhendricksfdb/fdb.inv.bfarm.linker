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


def test_exports_festbetraege_pack_context(
    tmp_path: Path,
) -> None:
    input_path = tmp_path / "input.jsonl"
    fest_path = tmp_path / "festbetraege.jsonl"
    output_dir = tmp_path / "batches"

    product = {
        "rmp_key": "10931099",
        "pzn": "10931099",
        "medicinal_product_name": (
            "Abacavir Lamivudin 600/300 mg"
        ),
        "medicinal_product_form": {
            "name": "Filmtablette",
            "term_id": "form-1",
        },
        "pharmaceutical_products": [],
    }

    fest_record = {
        "source_type": "FESTBETRAEGE",
        "source_snapshot": "20260701",
        "source_file": "stufe-3/example.md",
        "source_line": 10,
        "stufe": 3,
        "fixed_amount_group": "Example group",
        "product_name": "ABACA/LAMIV RATIO 600/300",
        "pzn": "10931099",
        "pack_size_raw": "30",
        "pack_size_value": 30,
        "dosage_form_code": "FTBL",
    }

    input_path.write_text(
        json.dumps(product) + "\n",
        encoding="utf-8",
    )

    fest_path.write_text(
        json.dumps(fest_record) + "\n",
        encoding="utf-8",
    )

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
            "1",
            "--festbetraege-jsonl",
            str(fest_path),
        ],
        cwd=REPOSITORY_ROOT,
        check=False,
        capture_output=True,
        text=True,
    )

    assert completed.returncode == 0, (
        completed.stderr
    )

    payload = json.loads(
        (
            output_dir
            / "bfarm_batch_20260715_000001.json"
        ).read_text(encoding="utf-8")
    )

    record = payload["records"][0]

    assert record["source_pack"][
        "total_quantity"
    ] == 30

    assert record["source_pack"][
        "quantity_unit"
    ] == "unit"

    assert record["festbetrag_pack_context"][
        "classification"
    ] == "DETERMINISTIC"

    manifest = json.loads(
        (
            output_dir
            / "manifest.json"
        ).read_text(encoding="utf-8")
    )

    assert manifest[
        "festbetraege_match_count"
    ] == 1

    assert manifest[
        "festbetraege_deterministic_count"
    ] == 1

    assert manifest[
        "festbetraege_context_only_count"
    ] == 0
