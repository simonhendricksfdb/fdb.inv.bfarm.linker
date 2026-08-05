#!/usr/bin/env python3

from __future__ import annotations

import argparse
import json
import math
import re
from collections import Counter
from pathlib import Path
from typing import Any


MEDIZINFUCHS_FILE = Path(
    "output/shop_apotheke_pack_lookup/"
    "medizinfuchs_pilot_results.jsonl"
)

AMICE_FILE = Path(
    "output/medknowledge_pack_matching/"
    "medk_2360_amice_pack_association_experiment.jsonl"
)

OUTPUT_FILE = Path(
    "output/shop_apotheke_pack_lookup/"
    "medizinfuchs_pilot_amice_matches.jsonl"
)

SUMMARY_FILE = Path(
    "output/shop_apotheke_pack_lookup/"
    "medizinfuchs_pilot_amice_match_summary.json"
)


UNIT_ALIASES = {
    "st": "unit",
    "stk": "unit",
    "stück": "unit",
    "stueck": "unit",
    "unit": "unit",
    "pack": "pack",
    "pck": "pack",
    "packung": "pack",
    "packungen": "pack",
    "ml": "ml",
    "l": "l",
    "µl": "µl",
    "ul": "µl",
    "mg": "mg",
    "g": "g",
    "kg": "kg",
    "µg": "µg",
    "ug": "µg",
    "dose": "dose",
    "dosen": "dose",
}


def normalise_number(value: str) -> float:
    return float(value.replace(",", "."))


def same_number(
    left: Any,
    right: Any,
    *,
    tolerance: float = 1e-9,
) -> bool:
    try:
        return math.isclose(
            float(left),
            float(right),
            rel_tol=tolerance,
            abs_tol=tolerance,
        )
    except (TypeError, ValueError):
        return False


def normalise_unit(value: str | None) -> str | None:
    if value is None:
        return None

    cleaned = (
        str(value)
        .strip()
        .lower()
        .rstrip(".")
    )

    return UNIT_ALIASES.get(cleaned, cleaned)


def parse_medizinfuchs_pack(
    raw_text: str | None,
) -> dict[str, Any]:
    result = {
        "raw_text": raw_text,
        "parse_status": "UNPARSED",
        "container_count": None,
        "quantity_per_container": None,
        "total_quantity": None,
        "quantity_unit": None,
        "saleable_pack_count": None,
        "outer_pack_multiplier": None,
        "containers_per_outer": None,
        "structure_depth": None,
    }

    if not raw_text:
        return result

    text = (
        str(raw_text)
        .strip()
        .replace("×", "x")
    )

    unit_pattern = (
        r"St(?:k)?\.?|Stück|Pack\.?|Pck\.?|"
        r"Packung(?:en)?|ml|l|µl|ul|mg|g|kg|"
        r"µg|ug|Dose(?:n)?"
    )

    nested_structured = re.fullmatch(
        rf"\s*(\d+(?:[.,]\d+)?)\s*x\s*"
        rf"(\d+(?:[.,]\d+)?)\s*x\s*"
        rf"(\d+(?:[.,]\d+)?)\s*"
        rf"({unit_pattern})\s*",
        text,
        flags=re.IGNORECASE,
    )

    if nested_structured:
        outer_multiplier = normalise_number(
            nested_structured.group(1)
        )
        containers_per_outer = normalise_number(
            nested_structured.group(2)
        )
        per_container = normalise_number(
            nested_structured.group(3)
        )
        unit = normalise_unit(
            nested_structured.group(4)
        )

        container_count = (
            outer_multiplier
            * containers_per_outer
        )

        result.update({
            "parse_status": "PARSED_STRUCTURE",
            "outer_pack_multiplier": outer_multiplier,
            "containers_per_outer": containers_per_outer,
            "container_count": container_count,
            "quantity_per_container": per_container,
            "total_quantity": (
                container_count
                * per_container
            ),
            "quantity_unit": unit,
            "structure_depth": 3,
        })

        return result

    structured = re.fullmatch(
        rf"\s*(\d+(?:[.,]\d+)?)\s*x\s*"
        rf"(\d+(?:[.,]\d+)?)\s*"
        rf"({unit_pattern})\s*",
        text,
        flags=re.IGNORECASE,
    )

    if structured:
        count = normalise_number(structured.group(1))
        per_container = normalise_number(
            structured.group(2)
        )
        unit = normalise_unit(structured.group(3))

        result.update({
            "parse_status": "PARSED_STRUCTURE",
            "container_count": count,
            "quantity_per_container": per_container,
            "total_quantity": count * per_container,
            "quantity_unit": unit,
            "structure_depth": 2,
        })

        return result

    simple = re.fullmatch(
        rf"\s*(\d+(?:[.,]\d+)?)\s*"
        rf"({unit_pattern})\s*",
        text,
        flags=re.IGNORECASE,
    )

    if simple:
        quantity = normalise_number(simple.group(1))
        unit = normalise_unit(simple.group(2))

        if unit == "pack":
            result.update({
                "parse_status": "PARSED_SALEABLE_PACK_COUNT",
                "saleable_pack_count": quantity,
                "quantity_unit": unit,
            })
        else:
            result.update({
                "parse_status": "PARSED_QUANTITY",
                "total_quantity": quantity,
                "quantity_unit": unit,
            })

        return result

    return result


def extract_counts_from_raw_text(
    value: str | None,
) -> list[float]:
    if not value:
        return []

    return [
        normalise_number(match)
        for match in re.findall(
            r"(?<![\d.,])(\d+(?:[.,]\d+)?)\s*x\b",
            str(value),
            flags=re.IGNORECASE,
        )
    ]


def presentation_container_counts(
    presentation: dict[str, Any],
) -> set[float]:
    counts: set[float] = set()

    for field in (
        "inner_container_count",
        "outer_container_count",
    ):
        value = presentation.get(field)

        if value is not None:
            try:
                counts.add(float(value))
            except (TypeError, ValueError):
                pass

    for field in (
        "raw_inner_container",
        "raw_outer_container",
    ):
        counts.update(
            extract_counts_from_raw_text(
                presentation.get(field)
            )
        )

    return counts



def extract_pack_size_quantities(
    pack_size_text: str | None,
) -> list[tuple[float, str]]:
    """
    Extract all physical quantities from an AMIce pack-size string.

    Example:
        Originalpackung 1192 ml, 2000 ml, 752 ml
        -> [(1192, "ml"), (2000, "ml"), (752, "ml")]
    """

    if not pack_size_text:
        return []

    matches = re.findall(
        r"(\d+(?:[.,]\d+)?)\s*"
        r"(Stück|St|ml|l|µl|mg|g|kg|µg|Dosen?)\b",
        str(pack_size_text),
        flags=re.IGNORECASE,
    )

    return [
        (
            normalise_number(number),
            normalise_unit(unit) or "",
        )
        for number, unit in matches
    ]


def multipart_aggregate(
    presentation: dict[str, Any],
) -> tuple[float | None, str | None]:
    quantities = extract_pack_size_quantities(
        presentation.get("pack_size_text")
    )

    if len(quantities) < 2:
        return None, None

    units = {
        unit
        for _, unit in quantities
    }

    if len(units) != 1:
        return None, None

    return (
        sum(value for value, _ in quantities),
        next(iter(units)),
    )


def nested_unit_structure_matches(
    *,
    source_count: float | None,
    source_per: float | None,
    source_unit: str | None,
    presentation: dict[str, Any],
) -> bool:
    """
    Match retail structures such as 3 x 30 St against AMIce:
        inner_container_count = 30
        outer packaging multiplier = 3
    """

    if (
        source_unit != "unit"
        or source_count is None
        or source_per is None
    ):
        return False

    candidate_counts = presentation_saleable_unit_counts(
        presentation
    )


    inner_count = presentation.get(
        "inner_container_count"
    )

    source_count_found = any(
        same_number(source_count, value)
        for value in candidate_counts
    )

    source_per_found = (
        inner_count is not None
        and same_number(source_per, inner_count)
    )

    return source_count_found and source_per_found



def presentation_saleable_unit_counts(
    presentation: dict[str, Any],
) -> set[float]:
    """
    Counts which may plausibly represent the number of saleable units.

    Inner-container multipliers are retained. Outer multipliers greater
    than one are retained because AMIce sometimes models a retail count
    through multiple cartons.

    A generic outer '1 x Faltschachtel' is deliberately ignored.
    """

    counts: set[float] = set()

    inner_count = presentation.get("inner_container_count")

    if inner_count is not None:
        try:
            counts.add(float(inner_count))
        except (TypeError, ValueError):
            pass

    raw_inner = presentation.get("raw_inner_container")

    counts.update(
        extract_counts_from_raw_text(raw_inner)
    )

    outer_count = presentation.get("outer_container_count")

    if outer_count is not None:
        try:
            value = float(outer_count)

            if value > 1:
                counts.add(value)
        except (TypeError, ValueError):
            pass

    raw_outer = presentation.get("raw_outer_container")

    for value in extract_counts_from_raw_text(raw_outer):
        if value > 1:
            counts.add(value)

    return counts


def supports_discrete_container_count_mapping(
    source_form: str | None,
) -> bool:
    """
    Return True where a Medizinfuchs physical structure such as
    "5 x 0.5 ml" can safely be compared with an AMIce count of
    five discrete containers or dosage units.

    This deliberately excludes general oral/topical liquids and
    combination packs.
    """

    text = str(source_form or "").casefold()

    return bool(re.search(
        r"augentropfen|"
        r"einzeldosenbehältnis|"
        r"einzeldosisbehältnis|"
        r"zäpfchen|suppositor|"
        r"injektions|"
        r"fertigspritze|"
        r"flüssige verdünnung zur injektion|"
        r"suspension für einen vernebler",
        text,
    ))


def match_candidate(
    parsed: dict[str, Any],
    presentation: dict[str, Any],
    source_form: str | None = None,
) -> dict[str, Any]:
    matched: list[str] = []
    conflicts: list[str] = []
    unavailable: list[str] = []

    source_unit = parsed.get("quantity_unit")
    source_total = parsed.get("total_quantity")
    source_count = parsed.get("container_count")
    source_per = parsed.get("quantity_per_container")
    source_pack_count = parsed.get("saleable_pack_count")

    candidate_unit = normalise_unit(
        presentation.get("quantity_unit")
    )
    candidate_inner_unit = normalise_unit(
        presentation.get("inner_quantity_unit")
    )

    candidate_total = presentation.get(
        "total_quantity"
    )
    candidate_per = presentation.get(
        "quantity_per_inner_container"
    )

    candidate_counts = presentation_saleable_unit_counts(
        presentation
    )

    # Medizinfuchs may describe a discrete single-dose presentation
    # using its physical container structure, while AMIce may express
    # the same presentation either physically or as a count of units.
    #
    # Use direct AMIce fields here rather than the broader inferred
    # candidate-count set. This prevents outer-carton counts from
    # creating false presentation matches.
    candidate_inner_count = presentation.get(
        "inner_container_count"
    )

    candidate_is_unit_model = (
        candidate_unit == "unit"
        or candidate_inner_unit == "unit"
    )

    direct_inner_count_matches = (
        source_count is not None
        and candidate_inner_count is not None
        and same_number(
            source_count,
            candidate_inner_count,
        )
    )

    candidate_unit_total_matches = (
        source_count is not None
        and candidate_is_unit_model
        and candidate_total is not None
        and same_number(
            source_count,
            candidate_total,
        )
    )

    physical_per_container_matches = (
        source_per is not None
        and source_unit is not None
        and source_unit != "unit"
        and candidate_per is not None
        and candidate_inner_unit == source_unit
        and same_number(
            source_per,
            candidate_per,
        )
    )

    physical_aggregate_total_matches = (
        source_total is not None
        and source_unit is not None
        and source_unit != "unit"
        and candidate_total is not None
        and candidate_unit == source_unit
        and same_number(
            source_total,
            candidate_total,
        )
    )

    source_explicitly_counts_units = (
        source_unit == "unit"
        and source_per is not None
    )

    structured_container_count_match = (
        parsed.get("parse_status") == "PARSED_STRUCTURE"
        and source_count is not None
        and source_count > 1
        and supports_discrete_container_count_mapping(
            source_form
        )
        and (
            candidate_unit_total_matches
            or (
                direct_inner_count_matches
                and physical_per_container_matches
                and physical_aggregate_total_matches
            )
            or (
                direct_inner_count_matches
                and source_explicitly_counts_units
            )
        )
    )

    if structured_container_count_match:
        return {
            "matched_fields": [
                "structured_container_count_to_amice_unit_count"
            ],
            "conflicting_fields": [],
            "unavailable_fields": [
                "physical_quantity_vs_discrete_unit_representation"
            ],
            "match_strength": "STRONG",
        }

    active_ingredients = (
        parsed.get("active_ingredients")
        or []
    )

    # Ingredient quantity can distinguish presentations where the
    # retail source reports only a container count, for example:
    #
    #   10 St + Ifosfamid 3 g
    #   -> 10 x 3 g injection vials
    #
    # Restrict this to exactly one structured ingredient quantity.
    if (
        source_unit == "unit"
        and source_total is not None
        and source_count is None
        and len(active_ingredients) == 1
    ):
        ingredient = active_ingredients[0]

        ingredient_quantity = ingredient.get(
            "quantity"
        )
        ingredient_unit = normalise_unit(
            ingredient.get("quantity_unit")
        )

        candidate_per_unit = normalise_unit(
            presentation.get("inner_quantity_unit")
            or presentation.get("quantity_unit")
        )

        count_matches = any(
            same_number(source_total, value)
            for value in candidate_counts
        )

        quantity_matches = (
            ingredient_quantity is not None
            and candidate_per is not None
            and same_number(
                ingredient_quantity,
                candidate_per,
            )
        )

        unit_matches = (
            ingredient_unit is not None
            and ingredient_unit == candidate_per_unit
        )

        if (
            count_matches
            and quantity_matches
            and unit_matches
        ):
            matched.append(
                "active_ingredient_quantity_per_container"
            )

    aggregate_total, aggregate_unit = multipart_aggregate(
        presentation
    )

    if (
        source_total is not None
        and source_unit is not None
        and aggregate_total is not None
        and aggregate_unit == source_unit
        and same_number(source_total, aggregate_total)
    ):
        matched.append("multipart_aggregate_total")

    if nested_unit_structure_matches(
        source_count=source_count,
        source_per=source_per,
        source_unit=source_unit,
        presentation=presentation,
    ):
        matched.append("nested_unit_structure")

    # A single saleable combination pack is weak evidence.
    if source_pack_count is not None:
        if same_number(source_pack_count, 1):
            matched.append("single_saleable_pack")
        else:
            unavailable.append(
                "saleable_pack_count_not_modelled_in_amice"
            )

        return {
            "matched_fields": matched,
            "conflicting_fields": conflicts,
            "unavailable_fields": unavailable,
            "match_strength": (
                "WEAK"
                if matched
                else "NONE"
            ),
        }

    # A Medizinfuchs value such as "8 St" normally describes
    # the number of saleable units, syringes, pens or containers.
    # AMIce may express the presentation total in ml or mg while
    # retaining the unit count in an inner/outer multiplier.
    source_is_unit_count = (
        source_unit == "unit"
        and source_total is not None
        and source_count is None
    )

    if source_is_unit_count:
        candidate_is_unit_quantity = (
            candidate_unit == "unit"
            or candidate_inner_unit == "unit"
        )

        if (
            candidate_is_unit_quantity
            and candidate_total is not None
            and same_number(source_total, candidate_total)
        ):
            matched.append("total_quantity")
        elif any(
            same_number(source_total, value)
            for value in candidate_counts
        ):
            matched.append(
                "source_unit_count_matches_container_count"
            )
        else:
            conflicts.append("unit_count")
    elif source_total is not None:
        if candidate_total is None:
            unavailable.append("total_quantity")
        elif same_number(source_total, candidate_total):
            matched.append("total_quantity")
        else:
            conflicts.append("total_quantity")

    if source_unit is not None:
        candidate_units = {
            value
            for value in (
                candidate_unit,
                candidate_inner_unit,
            )
            if value is not None
        }

        if not candidate_units:
            unavailable.append("quantity_unit")
        elif source_unit in candidate_units:
            matched.append("quantity_unit")
        elif source_unit == "unit":
            # Unit counts can be represented by AMIce as counts of
            # syringes, pens, cartons or other containers while its
            # total quantity is recorded in ml, mg or another physical
            # unit.
            unavailable.append(
                "unit_count_vs_physical_quantity_model"
            )
        else:
            conflicts.append("quantity_unit")

    if source_count is not None:
        if any(
            same_number(source_count, value)
            for value in candidate_counts
        ):
            matched.append("container_count")
        else:
            conflicts.append("container_count")

    if source_per is not None:
        if candidate_per is None:
            unavailable.append(
                "quantity_per_container"
            )
        elif same_number(source_per, candidate_per):
            matched.append(
                "quantity_per_container"
            )
        else:
            conflicts.append(
                "quantity_per_container"
            )

    strong_fields = {
        "total_quantity",
        "quantity_unit",
        "container_count",
        "quantity_per_container",
        "source_unit_count_matches_container_count",
        "multipart_aggregate_total",
        "nested_unit_structure",
        "active_ingredient_quantity_per_container",
    }

    strong_match_count = len(
        strong_fields.intersection(matched)
    )

    representation_match = any(
        field in matched
        for field in (
            "multipart_aggregate_total",
            "nested_unit_structure",
            "active_ingredient_quantity_per_container",
        )
    )

    if representation_match:
        strength = "STRONG"
    elif conflicts:
        strength = "CONFLICT"
    elif strong_match_count >= 3:
        strength = "STRONG"
    elif strong_match_count >= 2:
        strength = "MODERATE"
    elif strong_match_count == 1:
        strength = "WEAK"
    else:
        strength = "NONE"

    return {
        "matched_fields": matched,
        "conflicting_fields": conflicts,
        "unavailable_fields": unavailable,
        "match_strength": strength,
    }


def classify_record(
    parsed: dict[str, Any],
    candidate_matches: list[dict[str, Any]],
) -> tuple[str, list[str]]:
    if parsed["parse_status"] == "UNPARSED":
        return "MEDIZINFUCHS_PACK_UNPARSED", []

    if (
        parsed["parse_status"]
        == "PARSED_SALEABLE_PACK_COUNT"
    ):
        return "SALEABLE_PACK_LEVEL_REVIEW", []

    strong = [
        row
        for row in candidate_matches
        if row["match"]["match_strength"]
        in {"STRONG", "MODERATE"}
    ]

    matching_ids = [
        row["bfarm_pack_id"]
        for row in strong
    ]

    if len(strong) == 1:
        return (
            "UNIQUE_AMICE_PRESENTATION_MATCH",
            matching_ids,
        )

    if len(strong) > 1:
        # More than one AMIce row can have exactly the same pack size
        # but differ by container, material or historical presentation.
        return (
            "AMBIGUOUS_AMICE_PRESENTATION_MATCH",
            matching_ids,
        )

    weak = [
        row
        for row in candidate_matches
        if row["match"]["match_strength"] == "WEAK"
    ]

    unit_count_matches = [
        row
        for row in weak
        if (
            "source_unit_count_matches_container_count"
            in row["match"]["matched_fields"]
            and not row["match"]["conflicting_fields"]
        )
    ]

    if len(unit_count_matches) == 1:
        return (
            "UNIQUE_AMICE_PRESENTATION_UNIT_COUNT_MATCH",
            [
                unit_count_matches[0]["bfarm_pack_id"]
            ],
        )

    if len(unit_count_matches) > 1:
        return (
            "AMBIGUOUS_AMICE_PRESENTATION_UNIT_COUNT_MATCH",
            [
                row["bfarm_pack_id"]
                for row in unit_count_matches
            ],
        )

    if weak:
        return "WEAK_OR_REPRESENTATION_REVIEW", [
            row["bfarm_pack_id"]
            for row in weak
        ]

    return "NO_AMICE_PRESENTATION_MATCH", []


def load_medizinfuchs(
    input_path: Path,
) -> dict[str, dict[str, Any]]:
    results = {}

    with input_path.open(
        encoding="utf-8"
    ) as handle:
        for line in handle:
            if not line.strip():
                continue

            row = json.loads(line)
            pzn = str(row.get("pzn") or "").zfill(8)

            results[pzn] = row

    return results


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Match Medizinfuchs PZN pack evidence to AMIce "
            "pack presentations."
        )
    )
    parser.add_argument(
        "--input",
        type=Path,
        default=MEDIZINFUCHS_FILE,
        help="Medizinfuchs result JSONL file.",
    )
    parser.add_argument(
        "--amice-input",
        type=Path,
        default=AMICE_FILE,
        help="MedKnowledge/AMIce association JSONL file.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=OUTPUT_FILE,
        help="Output match JSONL file.",
    )
    parser.add_argument(
        "--summary-output",
        type=Path,
        default=None,
        help=(
            "Optional summary JSON path. By default it is "
            "derived from --output."
        ),
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()

    input_file = args.input
    amice_file = args.amice_input
    output_file = args.output
    summary_file = (
        args.summary_output
        if args.summary_output is not None
        else output_file.with_name(
            f"{output_file.stem}_summary.json"
        )
    )
    med_by_pzn = load_medizinfuchs(input_file)
    status_counts: Counter[str] = Counter()
    output_rows: list[dict[str, Any]] = []

    with amice_file.open(encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue

            amice_row = json.loads(line)
            pzn = str(
                amice_row.get("pzn") or ""
            ).zfill(8)

            med_row = med_by_pzn.get(pzn)

            if med_row is None:
                continue

            lookup = (
                med_row.get("medizinfuchs")
                or {}
            )

            raw_pack = lookup.get(
                "package_size_text"
            )

            parsed = parse_medizinfuchs_pack(
                raw_pack
            )

            parsed["active_ingredients"] = (
                lookup.get("active_ingredients")
                or []
            )

            presentations = (
                amice_row.get(
                    "bfarm_pack_presentations"
                )
                or []
            )

            candidate_matches = []

            for presentation in presentations:
                candidate_matches.append({
                    "bfarm_pack_id": (
                        presentation.get(
                            "bfarm_pack_id"
                        )
                    ),
                    "pack_size_text": (
                        presentation.get(
                            "pack_size_text"
                        )
                    ),
                    "total_quantity": (
                        presentation.get(
                            "total_quantity"
                        )
                    ),
                    "quantity_unit": (
                        presentation.get(
                            "quantity_unit"
                        )
                    ),
                    "inner_container_count": (
                        presentation.get(
                            "inner_container_count"
                        )
                    ),
                    "outer_container_count": (
                        presentation.get(
                            "outer_container_count"
                        )
                    ),
                    "quantity_per_inner_container": (
                        presentation.get(
                            "quantity_per_inner_container"
                        )
                    ),
                    "inner_quantity_unit": (
                        presentation.get(
                            "inner_quantity_unit"
                        )
                    ),
                    "raw_inner_container": (
                        presentation.get(
                            "raw_inner_container"
                        )
                    ),
                    "raw_outer_container": (
                        presentation.get(
                            "raw_outer_container"
                        )
                    ),
                    "inner_container_type": (
                        presentation.get(
                            "inner_container_type"
                        )
                    ),
                    "inner_container_material": (
                        presentation.get(
                            "inner_container_material"
                        )
                    ),
                    "outer_container_type": (
                        presentation.get(
                            "outer_container_type"
                        )
                    ),
                    "sales_status": (
                        presentation.get(
                            "sales_status"
                        )
                    ),
                    "included_device": (
                        presentation.get(
                            "included_device"
                        )
                    ),
                    "match": match_candidate(
                        parsed,
                        presentation,
                        source_form=amice_row.get(
                            "source_form"
                        ),
                    ),
                })

            status, matching_ids = classify_record(
                parsed,
                candidate_matches,
            )

            status_counts[status] += 1

            output_rows.append({
                "pzn": pzn,
                "source_name": amice_row.get(
                    "source_name"
                ),
                "source_form": amice_row.get(
                    "source_form"
                ),
                "amice_presentation_count": len(
                    presentations
                ),
                "medizinfuchs": lookup,
                "parsed_medizinfuchs_pack": parsed,
                "match_status": status,
                "matching_pack_ids": matching_ids,
                "candidate_matches": candidate_matches,
            })

    output_file.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    with output_file.open(
        "w",
        encoding="utf-8",
    ) as handle:
        for row in output_rows:
            handle.write(
                json.dumps(
                    row,
                    ensure_ascii=False,
                )
                + "\n"
            )

    summary = {
        "record_count": len(output_rows),
        "status_counts": dict(status_counts),
    }

    summary_file.write_text(
        json.dumps(
            summary,
            indent=2,
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )

    print("Medizinfuchs to AMIce matching:")
    print()

    for status, count in status_counts.most_common():
        print(f"{count:4d}  {status}")

    print()
    print(f"Wrote: {output_file}")
    print(f"Wrote: {summary_file}")


if __name__ == "__main__":
    main()
