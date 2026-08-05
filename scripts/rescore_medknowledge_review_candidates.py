from __future__ import annotations

import argparse
import json
import math
import re
from collections import Counter
from pathlib import Path
from typing import Any

from rapidfuzz import fuzz


SOURCE = Path(
    "output/medknowledge_mapping/development/review_sample/"
    "medk_matching_review_sample_100_candidates.jsonl"
)

OUTPUT = Path(
    "output/medknowledge_mapping/development/review_sample/"
    "medk_matching_review_sample_100_rescored.jsonl"
)

SUMMARY = Path(
    "output/medknowledge_mapping/development/review_sample/"
    "medk_matching_review_sample_100_rescored_summary.json"
)


FORM_MAP = {
    "filmtablette": "TABLET",
    "tablette": "TABLET",
    "tablet": "TABLET",
    "tablets": "TABLET",
    "capsule": "CAPSULE",
    "kapsel": "CAPSULE",
    "hartkapsel": "CAPSULE",
    "soft capsule": "CAPSULE",
    "syrup": "ORAL_LIQUID",
    "sirup": "ORAL_LIQUID",
    "solution oral": "ORAL_LIQUID",
    "losung zum einnehmen": "ORAL_LIQUID",
    "liquid": "LIQUID",
    "flussigkeit": "LIQUID",
    "drops": "DROPS",
    "tropfen": "DROPS",
    "ointment": "TOPICAL_SEMISOLID",
    "salbe": "TOPICAL_SEMISOLID",
    "cream": "TOPICAL_SEMISOLID",
    "creme": "TOPICAL_SEMISOLID",
    "gel": "TOPICAL_SEMISOLID",
    "emulsion": "EMULSION",
    "injektionslosung": "INJECTION",
    "injektionssuspension": "INJECTION",
    "flussige verdunnung zur injektion": "INJECTION",
    "ampul": "INJECTION",
    "syringe": "INJECTION",
    "vial": "INJECTION",
    "solution non oral": "NON_ORAL_SOLUTION",
    "emulsion zur infusion": "INFUSION",
    "infusionslosung": "INFUSION",
    "powder": "POWDER",
    "pulver": "POWDER",
    "suppository": "SUPPOSITORY",
    "zapfchen": "SUPPOSITORY",
    "patch": "PATCH",
    "pflaster": "PATCH",
}


ROUTE_MAP = {
    "zum einnehmen": "ORAL",
    "oral": "ORAL",
    "intravenous": "INTRAVENOUS",
    "intravenose anwendung": "INTRAVENOUS",
    "injektion intravenos": "INTRAVENOUS",
    "infusion in eine zentrale vene": "INTRAVENOUS",
    "intramuscular": "INTRAMUSCULAR",
    "intramuskulare anwendung": "INTRAMUSCULAR",
    "injektion intramuskular": "INTRAMUSCULAR",
    "subcutaneous": "SUBCUTANEOUS",
    "injektion subkutan": "SUBCUTANEOUS",
    "intracutaneous": "INTRACUTANEOUS",
    "injektion intrakutan": "INTRACUTANEOUS",
    "topical": "TOPICAL",
    "transdermal": "TOPICAL",
    "anwendung auf der haut": "TOPICAL",
    "auftragen auf die haut": "TOPICAL",
    "zur anwendung auf der haut": "TOPICAL",
    "ophthalmic": "OPHTHALMIC",
    "anwendung am auge": "OPHTHALMIC",
    "eintropfen in den bindehautsack": "OPHTHALMIC",
    "anwendung im auge": "OPHTHALMIC",
    "am auge": "OPHTHALMIC",
    "otic": "OTIC",
    "eintropfen in das ohr": "OTIC",
    "anwendung am ohr": "OTIC",
    "ohr": "OTIC",
    "rektal": "RECTAL",
    "rectal": "RECTAL",
    "vaginal": "VAGINAL",
    "nasal": "NASAL",
    "inhalation": "INHALATION",
    "hemodialysis": "HAEMODIALYSIS",
    "mucous membrane": "MUCOUS_MEMBRANE",
}


UNIT_FACTORS = {
    "kg": ("MASS", 1_000_000_000.0),
    "g": ("MASS", 1_000_000.0),
    "gram": ("MASS", 1_000_000.0),
    "mg": ("MASS", 1_000.0),
    "milligram": ("MASS", 1_000.0),
    "mcg": ("MASS", 1.0),
    "ug": ("MASS", 1.0),
    "microgram": ("MASS", 1.0),
    "ng": ("MASS", 0.001),
    "ml": ("VOLUME", 1.0),
    "milliliter": ("VOLUME", 1.0),
    "l": ("VOLUME", 1_000.0),
    "liter": ("VOLUME", 1_000.0),
    "%": ("MASS_PER_VOLUME", 10_000.0),
    "unit": ("ACTIVITY", 1.0),
    "units": ("ACTIVITY", 1.0),
    "iu": ("ACTIVITY", 1.0),
    "elisa": ("ELISA", 1.0),
}


def normalise(value: Any) -> str:
    if value is None:
        return ""

    text = str(value).casefold()

    replacements = {
        "ä": "a",
        "ö": "o",
        "ü": "u",
        "ß": "ss",
        "µ": "u",
        "μ": "u",
        "micrograms": "microgram",
        "milligrams": "milligram",
        "grams": "gram",
        "millilitres": "milliliter",
        "milliliters": "milliliter",
        "extended release": "modified release",
        "prolonged release": "modified release",
        "retard": "modified release",
    }

    for source, target in replacements.items():
        text = text.replace(source, target)

    text = re.sub(
        r"[^a-z0-9%]+",
        " ",
        text,
    )

    text = re.sub(
        r"\s+",
        " ",
        text,
    ).strip()

    ingredient_replacements = {
        "harnstoff": "urea",
        "macrogollaurylether": "laureth",
        "weinrebenblatter te mit wasser": (
            "grape leaf extract"
        ),
        "weinrebenblatter": "grape leaf extract",
        (
            "rosskastaniensamen te mit ethanol "
            "ethanol wasser % angaben"
        ): "aescin in horse chestnut",
        "rosskastaniensamen": (
            "aescin in horse chestnut"
        ),
        "triterpenglycoside o w a": "aescin",
    }

    for source, target in (
        ingredient_replacements.items()
    ):
        text = re.sub(
            rf"\b{re.escape(source)}\b",
            target,
            text,
        )

    verbose_macrogol_lauryl_ether = (
        text.startswith("laureth ")
        and "oxyethylen einheiten" in text
        and "zwischen 3 und 23" in text
    )

    if verbose_macrogol_lauryl_ether:
        text = "laureth 9"

    return re.sub(
        r"\s+",
        " ",
        text,
    ).strip()


def meaningful_name_score(
    source_name: str,
    candidate_name: str,
    raw_score: float,
) -> tuple[float, str]:
    source = normalise(source_name)
    target = normalise(candidate_name)

    if not source or not target:
        return 0.0, "MISSING"

    source_tokens = {
        token
        for token in source.split()
        if len(token) >= 3
    }

    target_tokens = {
        token
        for token in target.split()
        if len(token) >= 3
    }

    overlap = source_tokens & target_tokens

    containment = (
        source in target
        or target in source
    )

    if source == target:
        return 1.0, "EXACT"

    if containment and len(min(
        (source, target),
        key=len,
    )) >= 5:
        return max(raw_score, 0.9), "CONTAINMENT"

    if len(overlap) >= 2:
        return min(raw_score, 0.9), "TOKEN_OVERLAP"

    if len(overlap) == 1 and raw_score >= 0.8:
        return min(raw_score, 0.65), "WEAK_TOKEN_OVERLAP"

    return 0.0, "NO_USEFUL_NAME_EVIDENCE"


def best_name_evidence(
    source_name: str,
    candidate_names: list[str],
    raw_score: float,
) -> tuple[float, str, str | None]:
    best_score = 0.0
    best_status = "MISSING"
    best_name = None

    for candidate_name in candidate_names:
        score, status = meaningful_name_score(
            source_name,
            candidate_name,
            raw_score,
        )

        if score > best_score:
            best_score = score
            best_status = status
            best_name = candidate_name

    return (
        best_score,
        best_status,
        best_name,
    )


def map_form(value: Any) -> str | None:
    text = normalise(value)

    if not text:
        return None

    powder_for_solution_patterns = {
        (
            "pulver zur herstellung einer "
            "losung zum einnehmen"
        ),
        (
            "powder for oral solution"
        ),
    }

    if any(
        pattern in text
        for pattern in powder_for_solution_patterns
    ):
        return "POWDER"

    combined_injection_infusion = (
        (
            "injektions" in text
            or "injektion" in text
        )
        and (
            "infusionslosung" in text
            or "infusion" in text
        )
    )

    if combined_injection_infusion:
        return "INJECTION"

    for term, family in FORM_MAP.items():
        if normalise(term) in text:
            return family

    if (
        "solution" in text
        or "losung" in text
    ):
        return "SOLUTION"

    if "suspension" in text:
        return "SUSPENSION"

    return None


def compare_form(
    source_forms: list[str],
    candidate_form: Any,
) -> dict[str, Any]:
    source_families = {
        family
        for value in source_forms
        if (family := map_form(value))
    }

    target_family = map_form(candidate_form)

    source_powder_for_oral_solution = any(
        (
            "pulver zur herstellung einer "
            "losung zum einnehmen"
        )
        in normalise(value)
        or "powder for oral solution"
        in normalise(value)
        for value in source_forms
    )

    target_is_reconstituted_oral_solution = (
        (
            "reconstituted"
            in normalise(candidate_form)
            or "solution oral"
            in normalise(candidate_form)
            or "oral solution"
            in normalise(candidate_form)
        )
        and target_family
        in {
            "SOLUTION",
            "ORAL_LIQUID",
        }
    )

    source_modified_release = any(
        "modified release" in normalise(value)
        for value in source_forms
    )

    target_modified_release = (
        "modified release"
        in normalise(candidate_form)
    )

    if not source_families:
        return {
            "status": "MISSING_SOURCE",
            "score": 0.0,
            "source_families": [],
            "target_family": target_family,
        }

    if target_family is None:
        return {
            "status": "MISSING_TARGET",
            "score": 0.0,
            "source_families": sorted(source_families),
            "target_family": None,
        }

    if (
        source_powder_for_oral_solution
        and target_is_reconstituted_oral_solution
    ):
        return {
            "status": (
                "POWDER_FOR_RECONSTITUTION_"
                "TARGET_SOLUTION"
            ),
            "score": 0.75,
            "source_families": sorted(
                source_families
            ),
            "target_family": target_family,
            "source_powder_for_oral_solution": True,
            "target_reconstituted_oral_solution": True,
        }

    if target_family in source_families:
        if (
            source_modified_release
            and not target_modified_release
        ):
            return {
                "status": (
                    "FAMILY_MATCH_RELEASE_PROFILE_CONFLICT"
                ),
                "score": 0.5,
                "source_families": sorted(
                    source_families
                ),
                "target_family": target_family,
                "source_modified_release": True,
                "target_modified_release": False,
            }

        return {
            "status": "EXACT_OR_FAMILY_MATCH",
            "score": 1.0,
            "source_families": sorted(source_families),
            "target_family": target_family,
            "source_modified_release": (
                source_modified_release
            ),
            "target_modified_release": (
                target_modified_release
            ),
        }

    compatible_pairs = {
        ("TABLET", "TABLET"),
        ("CAPSULE", "CAPSULE"),
        ("INJECTION", "NON_ORAL_SOLUTION"),
        ("INFUSION", "EMULSION"),
        ("INFUSION", "NON_ORAL_SOLUTION"),
        ("ORAL_LIQUID", "LIQUID"),
        ("ORAL_LIQUID", "DROPS"),
        ("TOPICAL_SEMISOLID", "EMULSION"),
    }

    if any(
        (source_family, target_family)
        in compatible_pairs
        for source_family in source_families
    ):
        return {
            "status": "COMPATIBLE",
            "score": 0.75,
            "source_families": sorted(source_families),
            "target_family": target_family,
        }

    return {
        "status": "CONFLICT",
        "score": 0.0,
        "source_families": sorted(source_families),
        "target_family": target_family,
    }


def map_route(value: Any) -> set[str]:
    text = normalise(value)

    if not text:
        return set()

    output: set[str] = set()

    for term, route in ROUTE_MAP.items():
        if normalise(term) in text:
            output.add(route)

    if text in {
        "injection",
        "injektion",
    }:
        output.add("INJECTION")

    return output


def compare_route(
    source_routes: list[str],
    candidate_route: Any,
) -> dict[str, Any]:
    source = set()

    for value in source_routes:
        source.update(map_route(value))

    target = map_route(candidate_route)

    if not source:
        return {
            "status": "MISSING_SOURCE",
            "score": 0.0,
            "source_routes": [],
            "target_routes": sorted(target),
        }

    if not target:
        return {
            "status": "MISSING_TARGET",
            "score": 0.0,
            "source_routes": sorted(source),
            "target_routes": [],
        }

    overlap = source & target

    specific_injection_routes = {
        "INTRAVENOUS",
        "INTRAMUSCULAR",
        "SUBCUTANEOUS",
        "INTRACUTANEOUS",
    }

    generic_injection_compatible = (
        target == {"INJECTION"}
        and bool(
            source
            & specific_injection_routes
        )
    )

    if source == target:
        status = "EXACT"
        score = 1.0
    elif overlap:
        status = "OVERLAP"
        score = 0.8
    elif generic_injection_compatible:
        status = "COMPATIBLE_GENERIC_ROUTE"
        score = 0.8
    else:
        status = "CONFLICT"
        score = 0.0

    return {
        "status": status,
        "score": score,
        "source_routes": sorted(source),
        "target_routes": sorted(target),
    }


def parse_strength_components(
    text: Any,
) -> list[dict[str, Any]]:
    if text is None:
        return []

    value = str(text).casefold().strip()

    strength_replacements = {
        "µ": "u",
        "μ": "u",
        "micrograms": "microgram",
        "milligrams": "milligram",
        "grams": "gram",
        "millilitres": "milliliter",
        "milliliters": "milliliter",
        "litres": "liter",
        "liters": "liter",
        "elisa-e": "elisa",
        "elisa e": "elisa",
    }

    for source, target in (
        strength_replacements.items()
    ):
        value = value.replace(
            source,
            target,
        )

    value = re.sub(
        r"[^a-z0-9.,%/\-]+",
        " ",
        value,
    )

    value = re.sub(
        r"\s+",
        " ",
        value,
    ).strip()

    if not value:
        return []

    concentration_pattern = re.compile(
        r"(?P<number>\d+(?:[.,]\d+)?)"
        r"\s*"
        r"(?P<numerator>"
        r"kg|g|gram|mg|milligram|"
        r"mcg|ug|microgram|ng"
        r")"
        r"\s*/\s*"
        r"(?:(?P<denominator_value>"
        r"\d+(?:[.,]\d+)?)\s*)?"
        r"(?P<denominator_unit>"
        r"ml|milliliter|l|liter|"
        r"kg|g|gram"
        r")"
    )

    components = []
    consumed_spans = []

    for match in concentration_pattern.finditer(
        value
    ):
        number = float(
            match.group("number").replace(
                ",",
                ".",
            )
        )

        numerator_unit = match.group(
            "numerator"
        )

        denominator_value = float(
            (
                match.group(
                    "denominator_value"
                )
                or "1"
            ).replace(
                ",",
                ".",
            )
        )

        denominator_unit = match.group(
            "denominator_unit"
        )

        numerator_dimension, numerator_factor = (
            UNIT_FACTORS[numerator_unit]
        )

        denominator_dimension, denominator_factor = (
            UNIT_FACTORS[denominator_unit]
        )

        if (
            numerator_dimension == "MASS"
            and denominator_dimension == "VOLUME"
        ):
            canonical_value = (
                number
                * numerator_factor
                / (
                    denominator_value
                    * denominator_factor
                )
            )

            components.append(
                {
                    "original_value": number,
                    "original_unit": (
                        f"{numerator_unit}/"
                        f"{denominator_value:g} "
                        f"{denominator_unit}"
                    ),
                    "dimension": (
                        "MASS_PER_VOLUME"
                    ),
                    "canonical_value": (
                        canonical_value
                    ),
                }
            )

            consumed_spans.append(
                match.span()
            )

        elif (
            numerator_dimension == "MASS"
            and denominator_dimension == "MASS"
        ):
            # Canonical mass-per-mass scale:
            # micrograms of numerator per gram
            # of denominator.
            #
            # Examples:
            #   2 mg/g = 2,000
            #   0.2 %  = 2,000
            canonical_value = (
                number
                * numerator_factor
                / (
                    denominator_value
                    * denominator_factor
                )
                * 1_000_000.0
            )

            components.append(
                {
                    "original_value": number,
                    "original_unit": (
                        f"{numerator_unit}/"
                        f"{denominator_value:g} "
                        f"{denominator_unit}"
                    ),
                    # Percentage strengths are currently
                    # represented using this common
                    # concentration dimension.
                    "dimension": (
                        "MASS_PER_VOLUME"
                    ),
                    "canonical_value": (
                        canonical_value
                    ),
                }
            )

            consumed_spans.append(
                match.span()
            )

    simple_pattern = re.compile(
        r"(?P<number>\d+(?:[.,]\d+)?)"
        r"\s*"
        r"(?P<unit>"
        r"kg|g|gram|mg|milligram|"
        r"mcg|ug|microgram|ng|"
        r"%|iu|unit|units|elisa"
        r")"
    )

    for match in simple_pattern.finditer(value):
        start, end = match.span()

        if any(
            start >= consumed_start
            and end <= consumed_end
            for consumed_start, consumed_end
            in consumed_spans
        ):
            continue

        number = float(
            match.group("number").replace(
                ",",
                ".",
            )
        )

        unit = match.group("unit")

        dimension, factor = UNIT_FACTORS[
            unit
        ]

        components.append(
            {
                "original_value": number,
                "original_unit": unit,
                "dimension": dimension,
                "canonical_value": (
                    number * factor
                ),
            }
        )

    return components


def approximately_equal(
    left: float,
    right: float,
    tolerance: float = 0.015,
) -> bool:
    if left == right:
        return True

    denominator = max(
        abs(left),
        abs(right),
        1e-12,
    )

    return (
        abs(left - right)
        / denominator
        <= tolerance
    )


def compare_strengths(
    source_strengths: list[dict[str, Any]],
    candidate_strength_text: Any,
    candidate_strengths: list[str],
) -> dict[str, Any]:
    source_components = []

    for item in source_strengths:
        source_components.extend(
            parse_strength_components(
                item.get("strength_text")
            )
        )

    target_components = []

    target_components.extend(
        parse_strength_components(
            candidate_strength_text
        )
    )

    for value in candidate_strengths:
        target_components.extend(
            parse_strength_components(value)
        )

    def deduplicate(
        items: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        unique = {}

        for item in items:
            key = (
                item["dimension"],
                round(
                    item["canonical_value"],
                    8,
                ),
            )

            unique[key] = item

        return list(unique.values())

    source_components = deduplicate(
        source_components
    )

    target_components = deduplicate(
        target_components
    )

    if not source_components:
        return {
            "status": "MISSING_SOURCE",
            "score": 0.0,
            "source_components": [],
            "target_components": target_components,
            "matched_components": [],
        }

    if not target_components:
        return {
            "status": "MISSING_TARGET",
            "score": 0.0,
            "source_components": source_components,
            "target_components": [],
            "matched_components": [],
        }

    matches = []
    used_target_indexes: set[int] = set()

    for source_component in source_components:
        best_index = None
        best_distance = math.inf

        for index, target_component in enumerate(
            target_components
        ):
            if index in used_target_indexes:
                continue

            if (
                source_component["dimension"]
                != target_component["dimension"]
            ):
                continue

            denominator = max(
                abs(
                    source_component[
                        "canonical_value"
                    ]
                ),
                abs(
                    target_component[
                        "canonical_value"
                    ]
                ),
                1e-12,
            )

            distance = abs(
                source_component[
                    "canonical_value"
                ]
                - target_component[
                    "canonical_value"
                ]
            ) / denominator

            if distance < best_distance:
                best_distance = distance
                best_index = index

        if (
            best_index is not None
            and approximately_equal(
                source_component[
                    "canonical_value"
                ],
                target_components[
                    best_index
                ]["canonical_value"],
            )
        ):
            used_target_indexes.add(
                best_index
            )

            matches.append(
                {
                    "source": source_component,
                    "target": target_components[
                        best_index
                    ],
                }
            )

    source_coverage = (
        len(matches)
        / len(source_components)
    )

    target_coverage = (
        len(matches)
        / len(target_components)
    )

    if (
        source_coverage == 1.0
        and target_coverage == 1.0
    ):
        status = "EXACT_OR_UNIT_EQUIVALENT"
        score = 1.0
    elif source_coverage == 1.0:
        status = "SOURCE_COVERED_TARGET_ADDITIONAL"
        score = 0.65
    elif matches:
        status = "PARTIAL"
        score = 0.4
    else:
        status = "CONFLICT"
        score = 0.0

    return {
        "status": status,
        "score": score,
        "source_components": source_components,
        "target_components": target_components,
        "matched_components": matches,
        "source_coverage": round(
            source_coverage,
            4,
        ),
        "target_coverage": round(
            target_coverage,
            4,
        ),
    }


def build_structured_ingredient_strengths(
    source_ingredients: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    strengths = []

    for ingredient in source_ingredients:
        amount = ingredient.get("amount")
        amount_unit = ingredient.get(
            "amount_unit"
        )

        if amount is None or not amount_unit:
            continue

        reference_quantity = ingredient.get(
            "reference_quantity"
        )

        reference_unit = ingredient.get(
            "reference_unit"
        )

        amount_text = (
            f"{amount:g}"
            if isinstance(amount, float)
            else str(amount)
        )

        strength_text = (
            f"{amount_text} {amount_unit}"
        )

        normalised_reference_unit = (
            normalise(reference_unit)
        )

        if (
            reference_quantity is not None
            and reference_unit
            and not (
                float(reference_quantity) == 1.0
                and normalised_reference_unit
                in {
                    "unit",
                    "each",
                    "ea",
                }
            )
        ):
            reference_text = (
                f"{reference_quantity:g}"
                if isinstance(
                    reference_quantity,
                    float,
                )
                else str(reference_quantity)
            )

            strength_text += (
                f"/{reference_text} "
                f"{reference_unit}"
            )

        strengths.append(
            {
                "position": ingredient.get(
                    "position"
                ),
                "ingredient_name": (
                    ingredient.get("name")
                ),
                "strength_text": strength_text,
            }
        )

    return strengths


def build_product_name_strengths_with_reference(
    record: dict[str, Any],
) -> list[dict[str, Any]]:
    ingredients = record.get("ingredients") or []

    if len(ingredients) != 1:
        return []

    ingredient = ingredients[0]

    reference_quantity = ingredient.get(
        "reference_quantity"
    )
    reference_unit = ingredient.get(
        "reference_unit"
    )

    if (
        reference_quantity is None
        or not reference_unit
        or normalise(reference_unit)
        in {
            "unit",
            "each",
            "ea",
        }
    ):
        return []

    product_name = (
        record.get("product_name")
        or ""
    )

    parsed_name_components = (
        parse_strength_components(
            product_name
        )
    )

    mass_components = [
        component
        for component in parsed_name_components
        if component.get("dimension") == "MASS"
    ]

    if not mass_components:
        return []

    reference_text = (
        f"{reference_quantity:g}"
        if isinstance(
            reference_quantity,
            float,
        )
        else str(reference_quantity)
    )

    output = []

    seen = set()

    for component in mass_components:
        value = component.get(
            "original_value"
        )
        unit = component.get(
            "original_unit"
        )

        if value is None or not unit:
            continue

        value_text = (
            f"{value:g}"
            if isinstance(value, float)
            else str(value)
        )

        strength_text = (
            f"{value_text} {unit}/"
            f"{reference_text} "
            f"{reference_unit}"
        )

        if strength_text in seen:
            continue

        seen.add(strength_text)

        output.append(
            {
                "ingredient_name": (
                    ingredient.get("name")
                ),
                "strength_text": strength_text,
            }
        )

    return output


def compare_strength_evidence_channels(
    record: dict[str, Any],
    candidate_strength_text: Any,
    candidate_strengths: list[str],
) -> dict[str, Any]:
    channels = {
        "DECLARED_PRECISE_INGREDIENT_STRENGTH": (
            record.get(
                "declared_strengths"
            )
            or []
        ),
        "STRUCTURED_INGREDIENT_AMOUNT": (
            build_structured_ingredient_strengths(
                record.get("ingredients")
                or []
            )
        ),
        "PRODUCT_NAME_LABELLED_STRENGTH": [
            {
                "strength_text": (
                    record.get(
                        "product_name"
                    )
                    or ""
                )
            }
        ],
        (
            "PRODUCT_NAME_LABELLED_STRENGTH_"
            "WITH_REFERENCE"
        ): (
            build_product_name_strengths_with_reference(
                record
            )
        ),
    }

    channel_results = {}

    for channel_name, source_strengths in (
        channels.items()
    ):
        channel_results[channel_name] = (
            compare_strengths(
                source_strengths,
                candidate_strength_text,
                candidate_strengths,
            )
        )

    status_priority = {
        "EXACT_OR_UNIT_EQUIVALENT": 6,
        "SOURCE_COVERED_TARGET_ADDITIONAL": 5,
        "PARTIAL": 4,
        "MISSING_TARGET": 3,
        "MISSING_SOURCE": 2,
        "CONFLICT": 1,
    }

    channel_priority = {
        (
            "PRODUCT_NAME_LABELLED_STRENGTH_"
            "WITH_REFERENCE"
        ): 4,
        "STRUCTURED_INGREDIENT_AMOUNT": 3,
        "DECLARED_PRECISE_INGREDIENT_STRENGTH": 2,
        "PRODUCT_NAME_LABELLED_STRENGTH": 1,
    }

    selected_channel, selected_result = max(
        channel_results.items(),
        key=lambda item: (
            float(item[1].get("score") or 0.0),
            status_priority.get(
                item[1].get("status"),
                0,
            ),
            channel_priority.get(
                item[0],
                0,
            ),
        ),
    )

    declared_result = channel_results[
        "DECLARED_PRECISE_INGREDIENT_STRENGTH"
    ]

    declared_conflict_overridden = (
        declared_result.get("status")
        == "CONFLICT"
        and selected_channel
        != "DECLARED_PRECISE_INGREDIENT_STRENGTH"
        and selected_result.get("score", 0.0)
        > 0.0
    )

    output = dict(selected_result)

    output.update(
        {
            "selected_channel": (
                selected_channel
            ),
            "declared_conflict_overridden": (
                declared_conflict_overridden
            ),
            "channel_results": (
                channel_results
            ),
        }
    )

    return output


def ingredient_evidence(
    candidate: dict[str, Any],
) -> dict[str, Any]:
    source_coverage = float(
        candidate.get(
            "ingredient_source_coverage"
        )
        or 0.0
    )

    target_coverage = float(
        candidate.get(
            "ingredient_target_coverage"
        )
        or 0.0
    )

    source_count = len(
        {
            normalise(
                item.get("source")
            )
            for item in (
                candidate.get(
                    "ingredient_matches"
                )
                or []
            )
            if normalise(
                item.get("source")
            )
        }
    )

    target_count = int(
        candidate.get("ingredient_count")
        or 0
    )

    if (
        source_coverage >= 0.95
        and target_coverage >= 0.9
    ):
        status = "STRONG_SET_MATCH"
        score = 1.0
    elif (
        source_coverage >= 0.85
        and target_coverage >= 0.75
    ):
        status = "GOOD_SET_MATCH"
        score = 0.85
    elif (
        source_coverage >= 0.7
        and target_coverage >= 0.65
    ):
        status = "PARTIAL_REVIEW"
        score = 0.55
    else:
        status = "WEAK_OR_CONFLICTING"
        score = 0.0

    return {
        "status": status,
        "score": score,
        "source_coverage": source_coverage,
        "target_coverage": target_coverage,
        "source_count": source_count,
        "target_count": target_count,
    }


def main() -> int:
    global SOURCE
    global OUTPUT
    global SUMMARY

    parser = argparse.ArgumentParser(
        description=(
            "Rescore MedKnowledge candidates."
        )
    )

    parser.add_argument(
        "--source",
        type=Path,
        default=SOURCE,
        help="Candidate JSONL file to rescore.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=OUTPUT.parent,
        help="Directory for rescored outputs.",
    )
    parser.add_argument(
        "--output-prefix",
        default="medk_matching_review_sample_100",
        help="Filename prefix for generated outputs.",
    )
    parser.add_argument(
        "--expected-records",
        type=int,
        default=None,
        help=(
            "Optional expected candidate-record count. "
            "The command fails if it differs."
        ),
    )
    parser.add_argument(
        "--pzn",
        help=(
            "Rescore one PZN using its "
            "PZN-specific candidate file."
        ),
    )

    args = parser.parse_args()

    directory = args.output_dir
    SOURCE = args.source

    OUTPUT = (
        directory
        / f"{args.output_prefix}_rescored.jsonl"
    )
    SUMMARY = (
        directory
        / f"{args.output_prefix}_rescored_summary.json"
    )

    if args.pzn:
        safe_pzn = re.sub(
            r"[^0-9A-Za-z_-]+",
            "_",
            args.pzn,
        )

        base_name = (
            f"{args.output_prefix}_{safe_pzn}"
        )

        SOURCE = (
            directory
            / f"{base_name}_candidates.jsonl"
        )

        OUTPUT = (
            directory
            / f"{base_name}_rescored.jsonl"
        )

        SUMMARY = (
            directory
            / f"{base_name}_rescored_summary.json"
        )

    if not SOURCE.exists():
        raise SystemExit(
            f"Candidate source file does not exist: "
            f"{SOURCE}"
        )

    directory.mkdir(
        parents=True,
        exist_ok=True,
    )

    records = [
        json.loads(line)
        for line in SOURCE.read_text(
            encoding="utf-8"
        ).splitlines()
        if line.strip()
    ]

    if (
        args.expected_records is not None
        and len(records)
        != args.expected_records
    ):
        raise SystemExit(
            "Expected "
            f"{args.expected_records:,} candidate records, "
            f"found {len(records):,}."
        )

    if args.pzn:
        records = [
            record
            for record in records
            if str(
                record.get("pzn") or ""
            )
            == args.pzn
        ]

        if len(records) != 1:
            raise SystemExit(
                f"Expected exactly one record "
                f"for PZN {args.pzn}, "
                f"found {len(records)}."
            )

    output_records = []
    decision_counts = Counter()
    top_candidate_changed = 0

    for record in records:
        categories = set(
            record.get(
                "review_categories"
            )
            or []
        )

        non_conventional_gate = (
            "HOMOEOPATHIC_OR_POTENTISED"
            in categories
        )

        rescored_candidates = []

        original_top_gcn = (
            record["candidates"][0][
                "gcn_seqno"
            ]
            if record.get("candidates")
            else None
        )

        for candidate in (
            record.get("candidates")
            or []
        ):
            candidate_names = [
                candidate.get(
                    "generic_name"
                )
                or "",
                *(
                    candidate.get("names")
                    or []
                ),
            ]

            (
                name_score,
                name_status,
                matched_target_name,
            ) = best_name_evidence(
                record.get(
                    "product_name"
                )
                or "",
                candidate_names,
                float(
                    candidate.get(
                        "name_score"
                    )
                    or 0.0
                ),
            )

            ingredient = ingredient_evidence(
                candidate
            )

            strength = (
                compare_strength_evidence_channels(
                    record,
                    candidate.get(
                        "strength_text"
                    ),
                    candidate.get(
                        "strengths"
                    )
                    or [],
                )
            )

            source_forms = list(
                record.get("dose_forms")
                or []
            )

            source_name_for_presentation = normalise(
                record.get("product_name")
            )

            source_routes_for_presentation = set()

            for source_route_value in (
                record.get("routes")
                or []
            ):
                source_routes_for_presentation.update(
                    map_route(
                        source_route_value
                    )
                )

            if (
                "OTIC"
                in source_routes_for_presentation
                and (
                    "ohrentropfen"
                    in source_name_for_presentation
                    or "ear drops"
                    in source_name_for_presentation
                )
            ):
                source_forms.append(
                    "drops"
                )

            form = compare_form(
                source_forms,
                candidate.get("dose_form"),
            )

            route = compare_route(
                record.get("routes")
                or [],
                candidate.get("route"),
            )

            hard_conflicts = []
            comparison_limitations = []

            source_has_broad_lauryl_ether_grade = any(
                (
                    "macrogollaurylether"
                    in str(
                        ingredient_item.get("name")
                        or ""
                    ).casefold()
                    and "oxyethylen"
                    in str(
                        ingredient_item.get("name")
                        or ""
                    ).casefold()
                    and "zwischen 3 und 23"
                    in str(
                        ingredient_item.get("name")
                        or ""
                    ).casefold()
                )
                for ingredient_item in (
                    record.get("ingredients")
                    or []
                )
            )

            target_specifies_laureth_9 = any(
                normalise(target_ingredient)
                == "laureth 9"
                for target_ingredient in (
                    candidate.get(
                        "ingredient_names"
                    )
                    or []
                )
            )

            specific_ingredient_grade_inferred = (
                source_has_broad_lauryl_ether_grade
                and target_specifies_laureth_9
            )

            if specific_ingredient_grade_inferred:
                comparison_limitations.append(
                    "SPECIFIC_INGREDIENT_GRADE_INFERRED"
                )

            source_has_horse_chestnut_extract = any(
                "rosskastaniensamen"
                in str(
                    ingredient_item.get("name")
                    or ""
                ).casefold()
                for ingredient_item in (
                    record.get("ingredients")
                    or []
                )
            )

            source_has_triterpene_marker = any(
                "triterpenglycoside"
                in str(
                    strength_item.get(
                        "ingredient_name"
                    )
                    or ""
                ).casefold()
                for strength_item in (
                    record.get(
                        "declared_strengths"
                    )
                    or []
                )
            )

            target_represents_aescin_marker = any(
                "aescin"
                in normalise(target_ingredient)
                for target_ingredient in (
                    candidate.get(
                        "ingredient_names"
                    )
                    or []
                )
            )

            standardised_extract_mapped_to_marker = (
                source_has_horse_chestnut_extract
                and source_has_triterpene_marker
                and target_represents_aescin_marker
            )

            if standardised_extract_mapped_to_marker:
                comparison_limitations.append(
                    "STANDARDISED_EXTRACT_MAPPED_TO_"
                    "MARKER_CONSTITUENT"
                )

            is_parenteral_nutrition_candidate = (
                candidate.get(
                    "source_is_parenteral_nutrition"
                )
                is True
                and "PARENTERAL_NUTRITION"
                in (
                    candidate.get(
                        "retrieval_routes"
                    )
                    or []
                )
            )

            if ingredient["status"] == (
                "WEAK_OR_CONFLICTING"
            ):
                if is_parenteral_nutrition_candidate:
                    comparison_limitations.append(
                        "EXPLICIT_SOURCE_INGREDIENTS_VS_"
                        "GROUPED_TARGET_COMPONENTS"
                    )
                else:
                    hard_conflicts.append(
                        "INGREDIENT_EVIDENCE_WEAK"
                    )

            if strength["status"] == "CONFLICT":
                if is_parenteral_nutrition_candidate:
                    comparison_limitations.append(
                        "SOURCE_TOTAL_AMOUNTS_VS_"
                        "TARGET_PERCENT_CONCENTRATIONS"
                    )
                else:
                    hard_conflicts.append(
                        "STRENGTH_CONFLICT"
                    )

            if form["status"] == (
                "POWDER_FOR_RECONSTITUTION_"
                "TARGET_SOLUTION"
            ):
                comparison_limitations.append(
                    "SOURCE_POWDER_VS_TARGET_"
                    "RECONSTITUTED_SOLUTION"
                )

            if form["status"] == (
                "FAMILY_MATCH_RELEASE_PROFILE_CONFLICT"
            ):
                hard_conflicts.append(
                    "RELEASE_PROFILE_CONFLICT"
                )

            if form["status"] == "CONFLICT":
                source_form_families = set(
                    form.get(
                        "source_families"
                    )
                    or []
                )

                target_form_family = form.get(
                    "target_family"
                )

                parenteral_form_representation_gap = (
                    is_parenteral_nutrition_candidate
                    and "EMULSION"
                    in source_form_families
                    and target_form_family
                    in {
                        "SOLUTION",
                        "NON_ORAL_SOLUTION",
                    }
                    and route["score"] >= 0.8
                )

                if parenteral_form_representation_gap:
                    comparison_limitations.append(
                        "SOURCE_INFUSION_EMULSION_VS_"
                        "TARGET_INTRAVENOUS_SOLUTION"
                    )
                else:
                    hard_conflicts.append(
                        "FORM_CONFLICT"
                    )

            if route["status"] == "CONFLICT":
                hard_conflicts.append(
                    "ROUTE_CONFLICT"
                )

            overall_score = (
                0.45 * ingredient["score"]
                + 0.25 * strength["score"]
                + 0.15 * form["score"]
                + 0.10 * route["score"]
                + 0.05 * name_score
            )

            if hard_conflicts:
                overall_score *= 0.35

            if non_conventional_gate:
                decision = (
                    "NON_CONVENTIONAL_REVIEW_ONLY"
                )
            elif (
                is_parenteral_nutrition_candidate
                and not hard_conflicts
                and route["score"] >= 0.8
                and (
                    form["score"] >= 0.75
                    or (
                        "SOURCE_INFUSION_EMULSION_VS_"
                        "TARGET_INTRAVENOUS_SOLUTION"
                    )
                    in comparison_limitations
                )
            ):
                decision = (
                    "REVIEW_COMPLEX_FORMULATION"
                )
            elif hard_conflicts:
                decision = "REJECTED_BY_CONFLICT"
            elif (
                specific_ingredient_grade_inferred
                and ingredient["score"] >= 0.85
                and strength["score"] >= 0.8
                and form["score"] >= 0.75
                and route["score"] >= 0.8
            ):
                decision = "REVIEW_REQUIRED"
            elif (
                standardised_extract_mapped_to_marker
                and ingredient["score"] >= 0.85
                and strength["score"] >= 0.8
                and form["score"] >= 0.75
                and route["score"] >= 0.8
            ):
                decision = "REVIEW_REQUIRED"
            elif (
                ingredient["status"]
                == "PARTIAL_REVIEW"
                and ingredient.get(
                    "source_coverage",
                    0.0,
                )
                >= 0.80
                and ingredient.get(
                    "target_coverage",
                    0.0,
                )
                >= 0.95
                and strength["status"]
                in {
                    "PARTIAL",
                    "SOURCE_COVERED_TARGET_ADDITIONAL",
                    "EXACT_OR_UNIT_EQUIVALENT",
                }
                and form["score"] >= 0.75
                and route["score"] >= 0.8
            ):
                decision = "REVIEW_REQUIRED"

                comparison_limitations.append(
                    "ADDITIONAL_QUANTIFIED_"
                    "SOURCE_COMPONENT"
                )
            elif (
                ingredient["score"] >= 0.85
                and strength["score"] >= 0.8
                and form["score"] >= 0.75
                and route["score"] >= 0.8
                and overall_score >= 0.85
            ):
                decision = "HIGH_CONFIDENCE_CANDIDATE"
            elif (
                ingredient["score"] >= 0.85
                and strength["status"]
                in {
                    "MISSING_SOURCE",
                    "MISSING_TARGET",
                    "PARTIAL",
                    "SOURCE_COVERED_TARGET_ADDITIONAL",
                }
                and form["score"] >= 0.75
                and route["score"] >= 0.8
            ):
                decision = "REVIEW_MISSING_OR_PARTIAL_STRENGTH"
            elif overall_score >= 0.65:
                decision = "REVIEW_REQUIRED"
            else:
                decision = "LOW_PLAUSIBILITY"

            rescored = dict(candidate)

            rescored.update(
                {
                    "adjusted_name_score": round(
                        name_score,
                        4,
                    ),
                    "name_evidence_status": (
                        name_status
                    ),
                    "matched_target_name": (
                        matched_target_name
                    ),
                    "ingredient_evidence": (
                        ingredient
                    ),
                    "strength_evidence": strength,
                    "form_evidence": form,
                    "route_evidence": route,
                    "hard_conflicts": (
                        hard_conflicts
                    ),
                    "comparison_limitations": (
                        comparison_limitations
                    ),
                    "is_parenteral_nutrition_candidate": (
                        is_parenteral_nutrition_candidate
                    ),
                    "non_conventional_gate": (
                        non_conventional_gate
                    ),
                    "overall_score": round(
                        overall_score,
                        4,
                    ),
                    "decision": decision,
                }
            )

            rescored_candidates.append(
                rescored
            )

        rescored_candidates.sort(
            key=lambda item: (
                not bool(
                    item["hard_conflicts"]
                ),
                item["overall_score"],
                item[
                    "ingredient_evidence"
                ]["score"],
                item[
                    "strength_evidence"
                ]["score"],
                item[
                    "form_evidence"
                ]["score"],
                item[
                    "route_evidence"
                ]["score"],
            ),
            reverse=True,
        )

        new_top_gcn = (
            rescored_candidates[0][
                "gcn_seqno"
            ]
            if rescored_candidates
            else None
        )

        if (
            original_top_gcn is not None
            and new_top_gcn
            != original_top_gcn
        ):
            top_candidate_changed += 1

        pharmaceutical_part_numbers = {
            ingredient.get(
                "pharmaceutical_part_number"
            )
            for ingredient in (
                record.get("ingredients")
                or []
            )
            if ingredient.get(
                "pharmaceutical_part_number"
            )
            is not None
        }

        source_is_multipart_formulation = (
            len(pharmaceutical_part_numbers) > 1
        )

        if not rescored_candidates:
            top_decision = "NO_CANDIDATE"
            record_decision_reason = (
                "NO_CANDIDATES_RETRIEVED"
            )
        elif non_conventional_gate:
            top_decision = (
                "NON_CONVENTIONAL_REVIEW_ONLY"
            )
            record_decision_reason = (
                "SOURCE_CLASSIFIED_AS_"
                "NON_CONVENTIONAL"
            )
        else:
            every_candidate_has_hard_conflict = all(
                bool(
                    candidate.get(
                        "hard_conflicts"
                    )
                )
                for candidate
                in rescored_candidates
            )

            if (
                every_candidate_has_hard_conflict
                and source_is_multipart_formulation
            ):
                top_decision = (
                    "REVIEW_MULTIPART_FORMULATION"
                )
                record_decision_reason = (
                    "NO_SINGLE_GCN_COVERS_"
                    "MULTIPART_FORMULATION"
                )
            elif every_candidate_has_hard_conflict:
                top_decision = (
                    "NO_PLAUSIBLE_MATCH"
                )
                record_decision_reason = (
                    "ALL_RETRIEVED_CANDIDATES_"
                    "HAVE_HARD_CONFLICTS"
                )
            else:
                top_decision = (
                    rescored_candidates[0][
                        "decision"
                    ]
                )
                record_decision_reason = (
                    "TOP_RANKED_CANDIDATE_DECISION"
                )

        source_name_normalised = normalise(
            record.get("product_name")
        )

        source_presentation_markers = {
            marker
            for marker in {
                "ampull",
                "fertigspritz",
                "prefilled syringe",
                "syringe",
                "vial",
                "flasch",
            }
            if marker in source_name_normalised
        }

        equivalent_presentation_tie = False

        if (
            len(rescored_candidates) >= 2
            and len(source_presentation_markers) >= 2
        ):
            first = rescored_candidates[0]
            second = rescored_candidates[1]

            first_strength = (
                first.get("strength_evidence")
                or {}
            )
            second_strength = (
                second.get("strength_evidence")
                or {}
            )

            equivalent_presentation_tie = (
                not first.get("hard_conflicts")
                and not second.get("hard_conflicts")
                and first.get("decision")
                == "HIGH_CONFIDENCE_CANDIDATE"
                and second.get("decision")
                == "HIGH_CONFIDENCE_CANDIDATE"
                and normalise(
                    first.get("generic_name")
                )
                == normalise(
                    second.get("generic_name")
                )
                and (
                    first.get("strength_text")
                    == second.get("strength_text")
                )
                and (
                    first.get("dose_form")
                    != second.get("dose_form")
                )
                and abs(
                    float(
                        first.get("overall_score")
                        or 0.0
                    )
                    - float(
                        second.get("overall_score")
                        or 0.0
                    )
                )
                < 1e-9
                and first_strength.get("score")
                == 1.0
                and second_strength.get("score")
                == 1.0
            )

        if equivalent_presentation_tie:
            top_decision = "REVIEW_REQUIRED"
            record_decision_reason = (
                "MULTIPLE_EQUIVALENT_"
                "PRESENTATION_CANDIDATES"
            )

        decision_counts[top_decision] += 1

        output_record = dict(record)

        output_record[
            "non_conventional_gate"
        ] = non_conventional_gate

        output_record[
            "original_top_gcn"
        ] = original_top_gcn

        output_record[
            "rescored_top_gcn"
        ] = new_top_gcn

        output_record[
            "top_decision"
        ] = top_decision

        output_record[
            "record_decision_reason"
        ] = record_decision_reason

        output_record[
            "candidates"
        ] = rescored_candidates

        output_records.append(
            output_record
        )

    with OUTPUT.open(
        "w",
        encoding="utf-8",
    ) as handle:
        for record in output_records:
            handle.write(
                json.dumps(
                    record,
                    ensure_ascii=False,
                )
                + "\n"
            )

    summary = {
        "records": len(output_records),
        "top_candidate_changed": (
            top_candidate_changed
        ),
        "top_decision_counts": dict(
            decision_counts
        ),
        "output": str(OUTPUT),
    }

    SUMMARY.write_text(
        json.dumps(
            summary,
            indent=2,
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )

    print(
        "=== MEDKNOWLEDGE "
        "CANDIDATE RESCORING ==="
    )
    print(
        f"Records:                    "
        f"{len(output_records):,}"
    )
    print(
        f"Top candidate changed:      "
        f"{top_candidate_changed:,}"
    )

    print()
    print("=== TOP DECISIONS ===")

    for decision, count in (
        decision_counts.most_common()
    ):
        print(
            f"{decision:<44} "
            f"{count:>4,}"
        )

    print()
    print(f"Rescored: {OUTPUT}")
    print(f"Summary:  {SUMMARY}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
