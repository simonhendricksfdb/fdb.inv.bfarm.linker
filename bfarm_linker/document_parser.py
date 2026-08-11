from __future__ import annotations

import re
from typing import Any


NUMBER_PATTERN = re.compile(
    r"^\s*(\d+(?:[.,]\d+)?)\s*$"
)

QUANTITY_PATTERN = re.compile(
    r"""
    (?P<quantity>\d+(?:[.,]\d+)?)
    \s*
    (?P<unit>
        Milligramm|
        Mikrogramm|
        Gramm|
        Milliliter|
        Liter|
        mg|
        µg|
        ug|
        g|
        ml|
        l|
        Stück|
        Stueck|
        St\.|
        Tabletten?|
        Kapseln?|
        Ampullen?|
        Fertigspritzen?|
        Dosen?|
        Beutel
    )
    \b
    """,
    flags=re.IGNORECASE | re.VERBOSE,
)

CONTAINER_PATTERN = re.compile(
    r"""
    ^\s*
    (?P<count>\d+)
    \s*[x×]\s*
    (?:
        (?P<quantity>\d+(?:[.,]\d+)?)
        \s*
        (?P<unit>[A-Za-zÄÖÜäöüßµ.]+)
        \s*,\s*
    )?
    (?P<description>.+?)
    \s*$
    """,
    flags=re.IGNORECASE | re.VERBOSE,
)


UNIT_ALIASES = {
    "MILLIGRAMM": "mg",
    "MG": "mg",
    "MIKROGRAMM": "µg",
    "UG": "µg",
    "µG": "µg",
    "GRAMM": "g",
    "G": "g",
    "MILLILITER": "ml",
    "ML": "ml",
    "LITER": "l",
    "L": "l",
    "STÜCK": "unit",
    "STUECK": "unit",
    "ST": "unit",
    "TABLETTE": "tablet",
    "TABLETTEN": "tablet",
    "KAPSEL": "capsule",
    "KAPSELN": "capsule",
    "AMPULLE": "ampoule",
    "AMPULLEN": "ampoule",
    "FERTIGSPRITZE": "pre-filled syringe",
    "FERTIGSPRITZEN": "pre-filled syringe",
    "DOSE": "dose",
    "DOSEN": "dose",
    "BEUTEL": "sachet",
}


def _clean_text(value: Any) -> str:
    return re.sub(
        r"\s+",
        " ",
        str(value or ""),
    ).strip()


def _empty_to_none(value: Any) -> str | None:
    cleaned = _clean_text(value)

    if not cleaned or cleaned in {"-", "n/a"}:
        return None

    return cleaned


def _parse_number(value: Any) -> int | float | None:
    text = _clean_text(value).replace(",", ".")

    match = NUMBER_PATTERN.fullmatch(text)

    if not match:
        return None

    number = float(match.group(1).replace(",", "."))

    if number.is_integer():
        return int(number)

    return number


def _canonical_unit(value: Any) -> str | None:
    text = _clean_text(value)

    if not text:
        return None

    key = (
        text.upper()
        .replace(".", "")
        .replace("ß", "SS")
    )

    return UNIT_ALIASES.get(
        key,
        text.lower(),
    )


def _cell_texts(row: dict[str, Any]) -> list[str]:
    return [
        _clean_text(cell.get("text"))
        for cell in row.get("cells", [])
    ]


def _table_matrix(
    table: dict[str, Any],
) -> list[list[str]]:
    return [
        _cell_texts(row)
        for row in table.get("rows", [])
    ]


def _key_value_table(
    table: dict[str, Any],
) -> dict[str, str]:
    values: dict[str, str] = {}

    for cells in _table_matrix(table):
        if len(cells) < 2:
            continue

        key = cells[0]
        value = cells[1]

        if not key:
            continue

        values.setdefault(key, value)

    return values


def _header_records(
    table: dict[str, Any],
) -> list[dict[str, str]]:
    matrix = _table_matrix(table)

    if len(matrix) < 2:
        return []

    headers = matrix[0]

    if not headers:
        return []

    records: list[dict[str, str]] = []

    for row in matrix[1:]:
        record = {
            header: row[index] if index < len(row) else ""
            for index, header in enumerate(headers)
            if header
        }

        if any(record.values()):
            records.append(record)

    return records


def _find_kv_table(
    tables: list[dict[str, Any]],
    *required_labels: str,
) -> dict[str, str] | None:
    for table in tables:
        values = _key_value_table(table)

        if all(
            label in values
            for label in required_labels
        ):
            return values

    return None


def _find_all_kv_tables(
    tables: list[dict[str, Any]],
    *required_labels: str,
) -> list[dict[str, str]]:
    matches: list[dict[str, str]] = []

    for table in tables:
        values = _key_value_table(table)

        if all(
            label in values
            for label in required_labels
        ):
            matches.append(values)

    return matches


def _find_header_table(
    tables: list[dict[str, Any]],
    *required_headers: str,
    start_index: int = 0,
    end_index: int | None = None,
) -> tuple[int, dict[str, Any]] | None:
    if end_index is None:
        end_index = len(tables)

    for index in range(start_index, end_index):
        matrix = _table_matrix(tables[index])

        if not matrix:
            continue

        headers = matrix[0]

        if all(
            header in headers
            for header in required_headers
        ):
            return index, tables[index]

    return None


def _parse_quantity(
    value: Any,
) -> dict[str, Any]:
    text = _clean_text(value)
    match = QUANTITY_PATTERN.search(text)

    if not match:
        return {
            "quantity": None,
            "unit": None,
            "raw_text": text,
        }

    return {
        "quantity": _parse_number(
            match.group("quantity")
        ),
        "unit": _canonical_unit(
            match.group("unit")
        ),
        "raw_text": text,
    }


def _parse_container(
    value: Any,
) -> dict[str, Any]:
    text = _clean_text(value)
    match = CONTAINER_PATTERN.fullmatch(text)

    if not match:
        return {
            "count": None,
            "quantity_per_container": None,
            "quantity_unit": None,
            "container_type": None,
            "container_material": None,
            "raw_text": text,
        }

    description_parts = [
        part.strip()
        for part in match.group(
            "description"
        ).split(",")
        if part.strip()
    ]

    container_type = (
        description_parts[0]
        if description_parts
        else None
    )

    container_material = (
        ", ".join(description_parts[1:])
        if len(description_parts) > 1
        else None
    )

    return {
        "count": int(match.group("count")),
        "quantity_per_container": _parse_number(
            match.group("quantity")
        ),
        "quantity_unit": _canonical_unit(
            match.group("unit")
        ),
        "container_type": container_type,
        "container_material": container_material,
        "raw_text": text,
    }


def _parse_active_ingredients(
    table: dict[str, Any],
    *,
    reference_quantity: int | float | None,
    reference_unit: str | None,
    part_number: int | None,
) -> list[dict[str, Any]]:
    ingredients: list[dict[str, Any]] = []

    for record in _header_records(table):
        ingredients.append(
            {
                "bfarm_ingredient_id": (
                    _empty_to_none(
                        record.get("ASK-Nr.")
                    )
                ),
                "name": _empty_to_none(
                    record.get("Stoffname")
                ),
                "amount": _parse_number(
                    record.get("Stoffmenge")
                ),
                "amount_unit": _canonical_unit(
                    record.get("Maßeinheit")
                ),
                "reference_quantity": (
                    reference_quantity
                ),
                "reference_unit": reference_unit,
                "pharmaceutical_part_number": (
                    part_number
                ),
            }
        )

    return ingredients


def _parse_pharmaceutical_parts(
    tables: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    part_table_indexes: list[int] = []

    for index, table in enumerate(tables):
        values = _key_value_table(table)

        if "Laufende Nummer des PPT" in values:
            part_table_indexes.append(index)

    parts: list[dict[str, Any]] = []

    for position, table_index in enumerate(
        part_table_indexes
    ):
        values = _key_value_table(
            tables[table_index]
        )

        next_part_index = (
            part_table_indexes[position + 1]
            if position + 1 < len(part_table_indexes)
            else len(tables)
        )

        reference = _parse_quantity(
            values.get(
                "Mengenangabe Bezugsmenge",
                "",
            )
        )

        part_number_value = _parse_number(
            values.get(
                "Laufende Nummer des PPT"
            )
        )

        part_number = (
            int(part_number_value)
            if isinstance(
                part_number_value,
                (int, float),
            )
            else None
        )

        active_table_match = _find_header_table(
            tables,
            "ASK-Nr.",
            "Stoffname",
            "Stoffmenge",
            "Maßeinheit",
            start_index=table_index + 1,
            end_index=next_part_index,
        )

        active_ingredients: list[
            dict[str, Any]
        ] = []

        if active_table_match is not None:
            _, active_table = active_table_match

            active_ingredients = (
                _parse_active_ingredients(
                    active_table,
                    reference_quantity=(
                        reference["quantity"]
                    ),
                    reference_unit=(
                        reference["unit"]
                    ),
                    part_number=part_number,
                )
            )

        parts.append(
            {
                "part_number": part_number,
                "part_order": _parse_number(
                    values.get(
                        "Reihenfolge des PPT"
                    )
                ),
                "name": _empty_to_none(
                    values.get("Name")
                ),
                "dosage_form": _empty_to_none(
                    values.get(
                        "Darreichungsform des PPT"
                    )
                ),
                "route": _empty_to_none(
                    values.get("Anwendungsart")
                ),
                "reference_quantity": (
                    reference["quantity"]
                ),
                "reference_unit": (
                    reference["unit"]
                ),
                "active_ingredient_count": (
                    _parse_number(
                        values.get(
                            "Anzahl der Wirkstoffe im PPT"
                        )
                    )
                ),
                "active_ingredients": (
                    active_ingredients
                ),
            }
        )

    return parts


def _parse_atc_codes(
    tables: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    atc_codes: list[dict[str, Any]] = []

    for values in _find_all_kv_tables(
        tables,
        "Indikation/ATC-Code",
        "Indikation/ATC-Bedeutung",
    ):
        atc_codes.append(
            {
                "code": _empty_to_none(
                    values.get(
                        "Indikation/ATC-Code"
                    )
                ),
                "name": _empty_to_none(
                    values.get(
                        "Indikation/ATC-Bedeutung"
                    )
                ),
                "hierarchy": _empty_to_none(
                    values.get(
                        "Indikation/ATC-Hierarchie"
                    )
                ),
            }
        )

    return atc_codes


def _parse_pzns(
    tables: list[dict[str, Any]],
) -> list[str]:
    values = _find_kv_table(
        tables,
        "Pharmazentralnummern (PZN)",
    )

    if values is None:
        return []

    raw_value = values.get(
        "Pharmazentralnummern (PZN)",
        "",
    )

    return sorted(
        pzn.strip()
        for pzn in raw_value.split(",")
        if re.fullmatch(
            r"\d{8}",
            pzn.strip(),
        )
    )


def _parse_declared_strengths(
    tables: list[dict[str, Any]],
) -> list[dict[str, str]]:
    match = _find_header_table(
        tables,
        "Wirkstoffbezeichnung",
        "Wirkstärke",
    )

    if match is None:
        return []

    _, table = match

    return [
        {
            "ingredient_name": record[
                "Wirkstoffbezeichnung"
            ],
            "strength_text": record[
                "Wirkstärke"
            ],
        }
        for record in _header_records(table)
    ]


def _parse_pack_presentations(
    tables: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    presentations: list[dict[str, Any]] = []

    for values in _find_all_kv_tables(
        tables,
        "Packungsgrößen-ID",
        "Packungsgröße",
    ):
        total_quantity = _parse_quantity(
            values.get("Packungsgröße")
        )

        outer_container = _parse_container(
            values.get(
                "Äußere Behältnisse"
            )
        )

        inner_container = _parse_container(
            values.get(
                "Innere Behältnisse"
            )
        )

        presentations.append(
            {
                "bfarm_pack_id": (
                    _empty_to_none(
                        values.get(
                            "Packungsgrößen-ID"
                        )
                    )
                ),
                "pack_size_text": (
                    _empty_to_none(
                        values.get(
                            "Packungsgröße"
                        )
                    )
                ),
                "total_quantity": (
                    total_quantity["quantity"]
                ),
                "quantity_unit": (
                    total_quantity["unit"]
                ),
                "outer_container_count": (
                    outer_container["count"]
                ),
                "outer_container_type": (
                    outer_container[
                        "container_type"
                    ]
                ),
                "inner_container_count": (
                    inner_container["count"]
                ),
                "quantity_per_inner_container": (
                    inner_container[
                        "quantity_per_container"
                    ]
                ),
                "inner_quantity_unit": (
                    inner_container[
                        "quantity_unit"
                    ]
                ),
                "inner_container_type": (
                    inner_container[
                        "container_type"
                    ]
                ),
                "inner_container_material": (
                    inner_container[
                        "container_material"
                    ]
                ),
                "closure": _empty_to_none(
                    values.get("Verschluss")
                ),
                "included_device": (
                    _empty_to_none(
                        values.get(
                            "Beigefügtes Medizinprodukt"
                        )
                    )
                ),
                "sales_status": (
                    _empty_to_none(
                        values.get(
                            "Verkaufsabgrenzung"
                        )
                    )
                ),
                "raw_outer_container": (
                    outer_container["raw_text"]
                ),
                "raw_inner_container": (
                    inner_container["raw_text"]
                ),
            }
        )

    return presentations


def _parse_historical_names(
    tables: list[dict[str, Any]],
) -> list[dict[str, str]]:
    match = _find_header_table(
        tables,
        "Historische Arzneimittelbezeichnung",
        "Gültig ab",
    )

    if match is None:
        return []

    _, table = match

    return [
        {
            "name": record[
                "Historische Arzneimittelbezeichnung"
            ],
            "valid_from": record["Gültig ab"],
        }
        for record in _header_records(table)
    ]


def _parse_pharmaceutical_organisations(
    tables: list[dict[str, Any]],
) -> dict[str, Any]:
    role_key_map = {
        "Zulassungsinhaber*": "authorisation_holders",
        "Zulassungsinhaber": "authorisation_holders",
        "Hersteller Endfreigabe": (
            "batch_release_manufacturers"
        ),
        "Wirkstoffherstellung": (
            "active_substance_manufacturers"
        ),
    }

    result: dict[str, Any] = {
        "organisations_by_role": {},
        "authorisation_holders": [],
        "batch_release_manufacturers": [],
        "active_substance_manufacturers": [],
    }

    for table in tables:
        preceding_heading = (
            table.get("preceding_heading") or {}
        )

        role_label = _clean_text(
            preceding_heading.get("text")
        )

        if role_label not in role_key_map:
            continue

        values = _key_value_table(table)

        if not values:
            continue

        name = _empty_to_none(
            values.get("Name")
        )

        if not name:
            continue

        record = {
            "role_label": role_label,
            "pu_number": _empty_to_none(
                values.get("PU-Nummer")
            ),
            "name": name,
            "street_address": _empty_to_none(
                values.get("Straße Hausnummer")
            ),
            "postal_code_and_city": _empty_to_none(
                values.get("PLZ Ort")
            ),
            "administrative_region": _empty_to_none(
                values.get("Regierungsbezirk")
            ),
            "federal_state": _empty_to_none(
                values.get("Bundesland")
            ),
            "country": _empty_to_none(
                values.get("Land")
            ),
            "raw_fields": {
                key: _empty_to_none(value)
                for key, value in values.items()
            },
        }

        result["organisations_by_role"].setdefault(
            role_label,
            [],
        ).append(record)

        result[
            role_key_map[role_label]
        ].append(record)

    def unique_names(
        records: list[dict[str, Any]],
    ) -> list[str]:
        return list(
            dict.fromkeys(
                record["name"]
                for record in records
                if record.get("name")
            )
        )

    result["authorisation_holder_names"] = (
        unique_names(
            result["authorisation_holders"]
        )
    )

    result[
        "batch_release_manufacturer_names"
    ] = unique_names(
        result["batch_release_manufacturers"]
    )

    result[
        "active_substance_manufacturer_names"
    ] = unique_names(
        result["active_substance_manufacturers"]
    )

    return result


def parse_document_tables(
    tables: list[dict[str, Any]],
    *,
    document_url: str | None = None,
    global_document_id: str | None = None,
) -> dict[str, Any]:
    """
    Convert BfArM document-output tables to canonical fields.

    The parser locates tables by their original German labels rather
    than relying on fixed table positions.
    """

    product_values = _find_kv_table(
        tables,
        "Eingangsnummer",
        "Arzneimittelbezeichnung",
        "Darreichungsform",
    )

    if product_values is None:
        raise ValueError(
            "Could not locate the BfArM product identity table."
        )

    authorisation_values = _find_kv_table(
        tables,
        "Zulassungsnummer/ Registrierungsnummer",
    ) or {}

    part_count_values = _find_kv_table(
        tables,
        "Anzahl der Teile (Pharmazeutische Produkte, PPT)",
    ) or {}

    pharmaceutical_parts = (
        _parse_pharmaceutical_parts(tables)
    )

    active_ingredients = [
        ingredient
        for part in pharmaceutical_parts
        for ingredient in part[
            "active_ingredients"
        ]
    ]

    routes = sorted(
        {
            part["route"]
            for part in pharmaceutical_parts
            if part.get("route")
        }
    )

    product = {
        "entry_number": _empty_to_none(
            product_values.get(
                "Eingangsnummer"
            )
        ),
        "approval_number": _empty_to_none(
            authorisation_values.get(
                "Zulassungsnummer/ Registrierungsnummer"
            )
        ),
        "product_name": _empty_to_none(
            product_values.get(
                "Arzneimittelbezeichnung"
            )
        ),
        "dosage_form": _empty_to_none(
            product_values.get(
                "Darreichungsform"
            )
        ),
        "target_domain": _empty_to_none(
            product_values.get(
                "Zielgruppe (Domain)"
            )
        ),
        "record_status": _empty_to_none(
            product_values.get(
                "Status der Version"
            )
        ),
        "active_ingredient_count": (
            _parse_number(
                product_values.get(
                    "Anzahl der Wirkstoffe im AM"
                )
            )
        ),
        "pharmaceutical_part_count": (
            _parse_number(
                part_count_values.get(
                    "Anzahl der Teile "
                    "(Pharmazeutische Produkte, PPT)"
                )
            )
        ),
        "routes": routes,
        "route": (
            routes[0]
            if len(routes) == 1
            else None
        ),
        "active_ingredients": (
            active_ingredients
        ),
        "pharmaceutical_parts": (
            pharmaceutical_parts
        ),
        "declared_strengths": (
            _parse_declared_strengths(tables)
        ),
        "atc_codes": _parse_atc_codes(
            tables
        ),
        "all_pzns": _parse_pzns(tables),
    }

    organisations = (
        _parse_pharmaceutical_organisations(
            tables
        )
    )

    regulatory = {
        "approval_effective_date": (
            _empty_to_none(
                authorisation_values.get(
                    "Datum der Zulassung/Registrierung "
                    "(Wirksamkeitsdatum)"
                )
            )
        ),
        "procedure_type": _empty_to_none(
            authorisation_values.get(
                "Verfahrenstyp"
            )
        ),
        "authorisation_status": (
            _empty_to_none(
                authorisation_values.get(
                    "Status"
                )
            )
        ),
        "renewal_effective_date": (
            _empty_to_none(
                authorisation_values.get(
                    "Datum der Verlängerung "
                    "(Wirksamkeitsdatum)"
                )
            )
        ),
    }

    provenance = {
        "global_document_id": (
            global_document_id
        ),
        "document_url": document_url,
    }

    return {
        "product": product,
        "pack_presentations": (
            _parse_pack_presentations(tables)
        ),
        "regulatory": regulatory,
        "historical_names": (
            _parse_historical_names(tables)
        ),
        "organisations": organisations,
        "provenance": provenance,
    }
