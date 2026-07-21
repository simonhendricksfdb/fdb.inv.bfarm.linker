from __future__ import annotations

import json
from pathlib import Path

from bfarm_linker.document_parser import (
    parse_document_tables,
)
from bfarm_linker.pack_matching import (
    match_source_pack,
    normalise_pack_unit,
)


FIXTURE_PATH = Path(
    "fixtures/bfarm/19844539/document_tables.json"
)


def bfarm_packs() -> list[dict]:
    tables = json.loads(
        FIXTURE_PATH.read_text(
            encoding="utf-8"
        )
    )

    document = parse_document_tables(
        tables
    )

    return document["pack_presentations"]


def test_normalises_pack_units() -> None:
    assert normalise_pack_unit("Milliliter") == "ml"
    assert normalise_pack_unit("ML") == "ml"
    assert normalise_pack_unit("Kapseln") == "capsule"
    assert normalise_pack_unit("Tabletten") == "tablet"


def test_matches_unique_250_ml_pack() -> None:
    result = match_source_pack(
        {
            "source_pack_size": 250,
            "source_pack_unit": "ml",
        },
        bfarm_packs(),
    )

    assert (
        result["status"]
        == "UNIQUE_PRESENTATION_MATCH"
    )
    assert result["candidate_count"] == 1
    assert result["matching_pack_ids"] == [
        "2202372_1"
    ]
    assert result["matched_pack"][
        "total_quantity"
    ] == 250


def test_matches_unique_500_ml_pack() -> None:
    result = match_source_pack(
        {
            "source_pack_quantity": 500,
            "source_pack_unit": "Milliliter",
        },
        bfarm_packs(),
    )

    assert (
        result["status"]
        == "UNIQUE_PRESENTATION_MATCH"
    )
    assert result["matching_pack_ids"] == [
        "2202372_2"
    ]
    assert result["matched_pack"][
        "inner_container_count"
    ] == 2


def test_returns_conflict_for_unknown_pack() -> None:
    result = match_source_pack(
        {
            "source_pack_quantity": 100,
            "source_pack_unit": "ml",
        },
        bfarm_packs(),
    )

    assert result["status"] == "PACK_CONFLICT"
    assert result["matched_pack"] is None


def test_does_not_validate_without_unit() -> None:
    result = match_source_pack(
        {
            "source_pack_size": 250,
        },
        bfarm_packs(),
    )

    assert (
        result["status"]
        == "PACK_NOT_VALIDATED"
    )
    assert result["matched_pack"] is None


def test_returns_ambiguous_when_two_packs_match() -> None:
    packs = [
        {
            "bfarm_pack_id": "TEST_1",
            "total_quantity": 500,
            "quantity_unit": "ml",
            "inner_container_count": 1,
            "quantity_per_inner_container": 500,
            "inner_quantity_unit": "ml",
        },
        {
            "bfarm_pack_id": "TEST_2",
            "total_quantity": 500,
            "quantity_unit": "ml",
            "inner_container_count": 2,
            "quantity_per_inner_container": 250,
            "inner_quantity_unit": "ml",
        },
    ]

    result = match_source_pack(
        {
            "source_pack_quantity": 500,
            "source_pack_unit": "ml",
        },
        packs,
    )

    assert (
        result["status"]
        == "AMBIGUOUS_PRESENTATION_MATCH"
    )
    assert result["candidate_count"] == 2


def test_container_count_resolves_ambiguity() -> None:
    packs = [
        {
            "bfarm_pack_id": "TEST_1",
            "total_quantity": 500,
            "quantity_unit": "ml",
            "inner_container_count": 1,
            "quantity_per_inner_container": 500,
            "inner_quantity_unit": "ml",
        },
        {
            "bfarm_pack_id": "TEST_2",
            "total_quantity": 500,
            "quantity_unit": "ml",
            "inner_container_count": 2,
            "quantity_per_inner_container": 250,
            "inner_quantity_unit": "ml",
        },
    ]

    result = match_source_pack(
        {
            "source_pack": {
                "quantity": 500,
                "unit": "ml",
                "inner_container_count": 2,
                "quantity_per_inner_container": 250,
                "inner_quantity_unit": "ml",
            }
        },
        packs,
    )

    assert (
        result["status"]
        == "UNIQUE_PRESENTATION_MATCH"
    )
    assert result["matching_pack_ids"] == [
        "TEST_2"
    ]
