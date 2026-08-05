from __future__ import annotations

import json
from pathlib import Path

from bfarm_linker.document_parser import (
    parse_document_tables,
)


FIXTURE_PATH = Path(
    "fixtures/bfarm/19844539/document_tables.json"
)

DOCUMENT_URL = (
    "https://portal.bfarm.de/amguifree/am/docoutput/"
    "jpadocdisplay.xhtml?"
    "globalDocId=07E4D235C2C74FF4B3BBEF48EB241969"
    "&directdisplay=true&docid=1"
)

GLOBAL_DOCUMENT_ID = (
    "07E4D235C2C74FF4B3BBEF48EB241969"
)


def parsed_document() -> dict:
    tables = json.loads(
        FIXTURE_PATH.read_text(
            encoding="utf-8"
        )
    )

    return parse_document_tables(
        tables,
        document_url=DOCUMENT_URL,
        global_document_id=GLOBAL_DOCUMENT_ID,
    )


def test_parses_core_product_identity() -> None:
    result = parsed_document()
    product = result["product"]

    assert product["entry_number"] == "2202372"
    assert (
        product["approval_number"]
        == "2202372.00.00"
    )
    assert product["product_name"] == (
        "Zonisamid Desitin 20 mg/ml "
        "Suspension zum Einnehmen"
    )
    assert (
        product["dosage_form"]
        == "Suspension zum Einnehmen"
    )
    assert product["record_status"] == "CURRENT"


def test_parses_active_ingredient_and_strength() -> None:
    result = parsed_document()
    ingredients = result[
        "product"
    ]["active_ingredients"]

    assert len(ingredients) == 1

    ingredient = ingredients[0]

    assert (
        ingredient["bfarm_ingredient_id"]
        == "23052"
    )
    assert ingredient["name"] == "Zonisamid"
    assert ingredient["amount"] == 20
    assert ingredient["amount_unit"] == "mg"
    assert (
        ingredient["reference_quantity"]
        == 1
    )
    assert (
        ingredient["reference_unit"]
        == "ml"
    )


def test_parses_route_and_dosage_form() -> None:
    result = parsed_document()
    product = result["product"]

    assert product["route"] == "zum Einnehmen"

    part = product[
        "pharmaceutical_parts"
    ][0]

    assert (
        part["dosage_form"]
        == "Suspension zum Einnehmen"
    )
    assert part["route"] == "zum Einnehmen"


def test_parses_atc_code() -> None:
    result = parsed_document()
    atc_codes = result[
        "product"
    ]["atc_codes"]

    assert len(atc_codes) == 1
    assert atc_codes[0]["code"] == "N03AX15"
    assert atc_codes[0]["name"] == "Zonisamid"


def test_parses_all_pzns() -> None:
    result = parsed_document()
    pzns = set(
        result["product"]["all_pzns"]
    )

    assert pzns == {
        "15432171",
        "15785805",
        "19844539",
    }


def test_parses_250_ml_pack() -> None:
    result = parsed_document()

    packs = {
        pack["bfarm_pack_id"]: pack
        for pack in result[
            "pack_presentations"
        ]
    }

    pack = packs["2202372_1"]

    assert pack["total_quantity"] == 250
    assert pack["quantity_unit"] == "ml"
    assert pack["outer_container_count"] == 1
    assert (
        pack["outer_container_type"]
        == "Faltschachtel"
    )
    assert pack["inner_container_count"] == 1
    assert (
        pack["quantity_per_inner_container"]
        == 250
    )
    assert pack["inner_quantity_unit"] == "ml"
    assert (
        pack["inner_container_type"]
        == "Flasche"
    )
    assert (
        pack["inner_container_material"]
        == "Braunglas"
    )


def test_parses_500_ml_multipack() -> None:
    result = parsed_document()

    packs = {
        pack["bfarm_pack_id"]: pack
        for pack in result[
            "pack_presentations"
        ]
    }

    pack = packs["2202372_2"]

    assert pack["total_quantity"] == 500
    assert pack["quantity_unit"] == "ml"
    assert pack["inner_container_count"] == 2
    assert (
        pack["quantity_per_inner_container"]
        == 250
    )
    assert pack["inner_quantity_unit"] == "ml"


def test_parses_regulatory_provenance() -> None:
    result = parsed_document()

    assert result["regulatory"][
        "approval_effective_date"
    ] == "13.09.2019"

    assert result["regulatory"][
        "renewal_effective_date"
    ] == "10.10.2023"

    assert result["provenance"][
        "global_document_id"
    ] == GLOBAL_DOCUMENT_ID
