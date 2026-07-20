from bfarm_linker.reference_data import (
    load_dosage_forms,
    load_ingredients,
)


def test_load_dosage_forms() -> None:
    forms = load_dosage_forms()

    assert "KAPS" in forms
    assert "Hartkapseln" in forms["KAPS"]
    assert forms["SUSP"] == ["Suspension zum Einnehmen"]
    assert forms["TABL"] == ["Tabletten"]


def test_load_ingredients() -> None:
    ingredients = load_ingredients()

    assert ingredients["AVSN"] == "Atorvastatin"
    assert (
        ingredients["AVEZ"]
        == "Atorvastatin + Ezetimib"
    )
