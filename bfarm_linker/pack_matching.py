from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation
from typing import Any


UNIT_ALIASES = {
    "ML": "ml",
    "MILLILITER": "ml",
    "MILLILITRE": "ml",
    "L": "l",
    "LITER": "l",
    "LITRE": "l",
    "MG": "mg",
    "MILLIGRAMM": "mg",
    "MILLIGRAM": "mg",
    "G": "g",
    "GRAMM": "g",
    "GRAM": "g",
    "UG": "µg",
    "µG": "µg",
    "MCG": "µg",
    "MIKROGRAMM": "µg",
    "MICROGRAM": "µg",
    "ST": "unit",
    "STUECK": "unit",
    "STÜCK": "unit",
    "UNIT": "unit",
    "UNITS": "unit",
    "TABLET": "tablet",
    "TABLETS": "tablet",
    "TABLETTE": "tablet",
    "TABLETTEN": "tablet",
    "CAPSULE": "capsule",
    "CAPSULES": "capsule",
    "KAPSEL": "capsule",
    "KAPSELN": "capsule",
    "DOSE": "dose",
    "DOSES": "dose",
    "DOSEN": "dose",
    "AMPOULE": "ampoule",
    "AMPOULES": "ampoule",
    "AMPULLE": "ampoule",
    "AMPULLEN": "ampoule",
    "SACHET": "sachet",
    "SACHETS": "sachet",
    "BEUTEL": "sachet",
}


def normalise_pack_unit(value: Any) -> str | None:
    text = str(value or "").strip()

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


def _decimal(value: Any) -> Decimal | None:
    if value is None:
        return None

    text = str(value).strip().replace(",", ".")

    if not text:
        return None

    try:
        return Decimal(text)
    except InvalidOperation:
        return None


def _output_number(
    value: Decimal | None,
) -> int | float | None:
    if value is None:
        return None

    if value == value.to_integral():
        return int(value)

    return float(value)


def _normalise_text(value: Any) -> str | None:
    text = str(value or "").strip()

    if not text:
        return None

    return re.sub(
        r"\s+",
        " ",
        text,
    ).casefold()


def _source_pack(
    source_record: dict[str, Any],
) -> dict[str, Any]:
    nested_pack = source_record.get("source_pack")

    if not isinstance(nested_pack, dict):
        nested_pack = {}

    quantity = (
        nested_pack.get("total_quantity")
        if nested_pack.get("total_quantity") is not None
        else nested_pack.get("quantity")
    )

    if quantity is None:
        quantity = source_record.get(
            "source_pack_quantity"
        )

    if quantity is None:
        # Temporary backwards compatibility with the existing input.
        quantity = source_record.get(
            "source_pack_size"
        )

    unit = (
        nested_pack.get("quantity_unit")
        or nested_pack.get("unit")
        or source_record.get("source_pack_unit")
    )

    inner_container_count = (
        nested_pack.get("inner_container_count")
    )

    if inner_container_count is None:
        inner_container_count = source_record.get(
            "source_inner_container_count"
        )

    quantity_per_inner_container = (
        nested_pack.get(
            "quantity_per_inner_container"
        )
    )

    if quantity_per_inner_container is None:
        quantity_per_inner_container = (
            source_record.get(
                "source_quantity_per_inner_container"
            )
        )

    inner_quantity_unit = (
        nested_pack.get("inner_quantity_unit")
        or source_record.get(
            "source_inner_quantity_unit"
        )
    )

    inner_container_type = (
        nested_pack.get("inner_container_type")
        or source_record.get(
            "source_inner_container_type"
        )
    )

    quantity_value = _decimal(quantity)
    inner_count_value = _decimal(
        inner_container_count
    )
    per_container_value = _decimal(
        quantity_per_inner_container
    )

    return {
        "total_quantity": _output_number(
            quantity_value
        ),
        "quantity_unit": normalise_pack_unit(
            unit
        ),
        "inner_container_count": _output_number(
            inner_count_value
        ),
        "quantity_per_inner_container": (
            _output_number(
                per_container_value
            )
        ),
        "inner_quantity_unit": normalise_pack_unit(
            inner_quantity_unit
        ),
        "inner_container_type": (
            inner_container_type
        ),
        "raw_pack_text": (
            nested_pack.get("raw_text")
            or source_record.get(
                "source_pack_text"
            )
        ),
    }


def _number_equal(
    left: Any,
    right: Any,
) -> bool:
    left_value = _decimal(left)
    right_value = _decimal(right)

    return (
        left_value is not None
        and right_value is not None
        and left_value == right_value
    )


def _unit_equal(
    left: Any,
    right: Any,
) -> bool:
    left_unit = normalise_pack_unit(left)
    right_unit = normalise_pack_unit(right)

    return (
        left_unit is not None
        and right_unit is not None
        and left_unit == right_unit
    )


def _container_type_equal(
    left: Any,
    right: Any,
) -> bool:
    left_text = _normalise_text(left)
    right_text = _normalise_text(right)

    if left_text is None or right_text is None:
        return False

    return (
        left_text == right_text
        or left_text in right_text
        or right_text in left_text
    )


def match_source_pack(
    source_record: dict[str, Any],
    pack_presentations: list[dict[str, Any]],
) -> dict[str, Any]:
    """
    Match source pack attributes to BfArM pack presentations.

    Total quantity and unit are mandatory. More detailed container
    attributes are applied only when supplied by the source.
    """

    source = _source_pack(source_record)

    if (
        source["total_quantity"] is None
        or source["quantity_unit"] is None
    ):
        return {
            "status": "PACK_NOT_VALIDATED",
            "method": None,
            "source_pack": source,
            "candidate_count": 0,
            "matching_pack_ids": [],
            "matched_pack": None,
            "notes": (
                "Source pack quantity and unit are both "
                "required for deterministic pack matching."
            ),
        }

    quantity_candidates = [
        pack
        for pack in pack_presentations
        if _number_equal(
            source["total_quantity"],
            pack.get("total_quantity"),
        )
        and _unit_equal(
            source["quantity_unit"],
            pack.get("quantity_unit"),
        )
    ]

    if not quantity_candidates:
        return {
            "status": "PACK_CONFLICT",
            "method": (
                "TOTAL_QUANTITY_AND_UNIT"
            ),
            "source_pack": source,
            "candidate_count": 0,
            "matching_pack_ids": [],
            "matched_pack": None,
            "notes": (
                "No BfArM presentation matched the "
                "source total quantity and unit."
            ),
        }

    candidates = quantity_candidates
    applied_attributes = [
        "total_quantity",
        "quantity_unit",
    ]

    optional_constraints = (
        (
            "inner_container_count",
            "inner_container_count",
            _number_equal,
        ),
        (
            "quantity_per_inner_container",
            "quantity_per_inner_container",
            _number_equal,
        ),
        (
            "inner_quantity_unit",
            "inner_quantity_unit",
            _unit_equal,
        ),
        (
            "inner_container_type",
            "inner_container_type",
            _container_type_equal,
        ),
    )

    for (
        source_key,
        presentation_key,
        comparison,
    ) in optional_constraints:
        source_value = source.get(source_key)

        if source_value is None:
            continue

        filtered = [
            pack
            for pack in candidates
            if comparison(
                source_value,
                pack.get(presentation_key),
            )
        ]

        if not filtered:
            return {
                "status": "PACK_CONFLICT",
                "method": (
                    "TOTAL_QUANTITY_UNIT_AND_"
                    "CONTAINER_CONFIGURATION"
                ),
                "source_pack": source,
                "candidate_count": 0,
                "matching_pack_ids": [],
                "matched_pack": None,
                "notes": (
                    "The total quantity and unit matched, "
                    f"but source attribute {source_key!r} "
                    "conflicted with every candidate."
                ),
            }

        candidates = filtered
        applied_attributes.append(source_key)

    matching_pack_ids = sorted(
        pack.get("bfarm_pack_id")
        for pack in candidates
        if pack.get("bfarm_pack_id")
    )

    if len(candidates) == 1:
        return {
            "status": "UNIQUE_PRESENTATION_MATCH",
            "method": "+".join(
                applied_attributes
            ).upper(),
            "source_pack": source,
            "candidate_count": 1,
            "matching_pack_ids": (
                matching_pack_ids
            ),
            "matched_pack": candidates[0],
            "notes": (
                "The source pack matched exactly one "
                "BfArM presentation."
            ),
        }

    return {
        "status": "AMBIGUOUS_PRESENTATION_MATCH",
        "method": "+".join(
            applied_attributes
        ).upper(),
        "source_pack": source,
        "candidate_count": len(candidates),
        "matching_pack_ids": matching_pack_ids,
        "matched_pack": None,
        "candidate_packs": candidates,
        "notes": (
            "More than one BfArM presentation matched "
            "the supplied source pack attributes."
        ),
    }
