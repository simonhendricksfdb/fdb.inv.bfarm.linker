from __future__ import annotations

from pathlib import Path

from bfarm_linker.festbetrag_parser import (
    build_quality_report,
    parse_festbetraege_directory,
    parse_german_number,
    parse_integer_count,
)


SAMPLE_GROUP = """# ACE-Hemmer, Gruppe 1

**Stufe:** 2
**Stand:** 01.07.2026
**Pack-level records:** 2
**Source PDF pages:** 4–5

| Wirkstoff | Wirkstoffmenge | w | Packungsgröße | Form | Preis | Festbetrag | Differenz | Arzneimittelname | PZN | PDF page |
|---|---:|---:|---:|---|---:|---:|---:|---|---|---:|
| Enalapril | 1,91 | 0,2 | 30 | TABL | 12,77 | 12,86 | -0,09 | ENALAPRIL BASICS 2.5MG | 02235977 | 4 |
| Enalapril | 15,29 | 1,7 | 100 | TABL | 17,80 | 17,81 | -0,01 | ENALAPRIL RATIO 20MG | 00638317 | 5 |
"""


def test_parse_integer_counts() -> None:
    assert parse_integer_count("1,069") == 1069
    assert parse_integer_count("1.069") == 1069
    assert parse_integer_count("1069") == 1069


def test_parse_german_numbers() -> None:
    assert parse_german_number(
        "1.000"
    ) == 1000

    assert parse_german_number(
        "10.000"
    ) == 10000

    assert parse_german_number(
        "4,6"
    ) == 4.6

    assert parse_german_number(
        "-0,14"
    ) == -0.14


def test_parse_festbetraege_directory(
    tmp_path: Path,
) -> None:
    source_root = (
        tmp_path
        / "festbetraege"
        / "20260701"
    )

    group_directory = (
        source_root
        / "stufe-2"
    )

    group_directory.mkdir(
        parents=True
    )

    group_path = (
        group_directory
        / "0001-ace-hemmer-gruppe-1.md"
    )

    group_path.write_text(
        SAMPLE_GROUP,
        encoding="utf-8",
    )

    records, file_summaries = (
        parse_festbetraege_directory(
            source_root
        )
    )

    assert len(records) == 2
    assert len(file_summaries) == 1

    first = records[0]

    assert first["pzn"] == "02235977"
    assert first["stufe"] == 2
    assert first["pack_size_value"] == 30
    assert first["dosage_form_code"] == "TABL"
    assert first["active_substance"] == (
        "Enalapril"
    )
    assert first["active_substance_amount_value"] == (
        1.91
    )
    assert first["price_value"] == 12.77
    assert first["source_snapshot"] == (
        "20260701"
    )

    report = build_quality_report(
        records,
        file_summaries,
        source_directory=source_root,
    )

    assert report["group_file_count"] == 1
    assert report["record_count"] == 2
    assert report["unique_pzn_count"] == 2
    assert report["duplicate_pzn_count"] == 0
    assert report[
        "record_counts_by_stufe"
    ] == {
        "2": 2,
    }
