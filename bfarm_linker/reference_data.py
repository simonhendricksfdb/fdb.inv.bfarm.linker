from __future__ import annotations

import csv
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent

DOSAGE_FORM_PATH = (
    PROJECT_ROOT
    / "reference_data"
    / "darreichungsformen-20260101.txt"
)

INGREDIENT_PATH = (
    PROJECT_ROOT
    / "reference_data"
    / "wirkstoffkuerzel-20260101.txt"
)


def load_tab_mapping(path: Path) -> dict[str, str]:
    if not path.exists():
        raise FileNotFoundError(
            f"Reference-data file does not exist: {path}"
        )

    mapping: dict[str, str] = {}

    with path.open(
        mode="r",
        encoding="cp1252",
        newline="",
    ) as file:
        reader = csv.DictReader(
            file,
            delimiter="\t",
        )

        expected_columns = {"Kürzel", "Langform"}

        if not expected_columns.issubset(
            reader.fieldnames or []
        ):
            raise ValueError(
                f"Unexpected columns in {path}: "
                f"{reader.fieldnames}"
            )

        for row_number, row in enumerate(reader, start=2):
            abbreviation = (row.get("Kürzel") or "").strip()
            long_form = (row.get("Langform") or "").strip()

            if not abbreviation or not long_form:
                raise ValueError(
                    f"Incomplete reference-data row "
                    f"{row_number} in {path}"
                )

            if abbreviation in mapping:
                raise ValueError(
                    f"Duplicate abbreviation "
                    f"{abbreviation!r} in {path}"
                )

            mapping[abbreviation.upper()] = long_form

    return mapping


def load_dosage_forms() -> dict[str, list[str]]:
    raw_mapping = load_tab_mapping(DOSAGE_FORM_PATH)

    return {
        abbreviation: [
            alternative.strip()
            for alternative in long_form.split(",")
            if alternative.strip()
        ]
        for abbreviation, long_form in raw_mapping.items()
    }


def load_ingredients() -> dict[str, str]:
    return load_tab_mapping(INGREDIENT_PATH)