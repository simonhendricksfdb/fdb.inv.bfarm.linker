from __future__ import annotations

import re
import unicodedata
from difflib import SequenceMatcher
from typing import Any


PZN_PATTERN = re.compile(r"^\d{8}$")

STRENGTH_PATTERN = re.compile(
    r"""
    (?P<amount>\d+(?:[.,]\d+)?)
    \s*
    (?P<unit>MG|G|MCG|UG|µG)
    (?:
        \s*/\s*
        (?:(?P<denominator_amount>\d+(?:[.,]\d+)?)\s*)?
        (?P<denominator_unit>ML|G)
    )?
    (?![A-Z])
    """,
    flags=re.IGNORECASE | re.VERBOSE,
)

EXPLICIT_PACK_PATTERN = re.compile(
    r"\bOP\s*\(?\s*(\d+)",
    flags=re.IGNORECASE,
)

FORM_EQUIVALENTS = {
    "KAPS": {
        "KAPSEL",
        "KAPSELN",
        "HARTKAPSEL",
        "HARTKAPSELN",
    },
    "HARTKAPS": {
        "HARTKAPSEL",
        "HARTKAPSELN",
    },
    "HKP": {
        "KAPSEL",
        "KAPSELN",
        "HARTKAPSEL",
        "HARTKAPSELN",
    },
    "TAB": {
        "TABLETTE",
        "TABLETTEN",
    },
    "TABL": {
        "TABLETTE",
        "TABLETTEN",
    },
    "SUSP": {
        "SUSPENSION",
        "SUSPENSION ZUM EINNEHMEN",
    },
}

FORM_WORDS = {
    "KAPS",
    "KAPSEL",
    "KAPSELN",
    "HARTKAPS",
    "HARTKAPSEL",
    "HARTKAPSELN",
    "HKP",
    "TAB",
    "TABL",
    "TABLETTE",
    "TABLETTEN",
    "SUSP",
    "SUSPENSION",
    "ZUM",
    "EINNEHMEN",
}


def clean_pzn(value: Any) -> str:
    """
    Preserve leading zeroes while removing spaces and hyphens.
    """

    cleaned = re.sub(r"[\s-]", "", str(value or ""))

    if not PZN_PATTERN.fullmatch(cleaned):
        raise ValueError(
            f"PZN must contain exactly eight digits: {value!r}"
        )

    return cleaned


def normalise_text(value: Any) -> str:
    text = unicodedata.normalize("NFKC", str(value or ""))
    text = text.upper().replace("ß", "SS")
    text = re.sub(r"[-_/(),.]", " ", text)
    text = re.sub(r"\s+", " ", text)

    return text.strip()


def extract_strengths(value: Any) -> set[str]:
    """
    Convert strengths to comparable values.

    Examples:
        25MG       -> 25MG
        20MG/ML    -> 20MG/ML
        1.5 g      -> 1.5G
    """

    text = unicodedata.normalize(
        "NFKC",
        str(value or ""),
    ).upper()

    strengths: set[str] = set()

    for match in STRENGTH_PATTERN.finditer(text):
        amount = match.group("amount").replace(",", ".")
        unit = match.group("unit").replace("µ", "U")

        denominator_amount = match.group(
            "denominator_amount"
        )
        denominator_unit = match.group(
            "denominator_unit"
        )

        strength = f"{amount}{unit}"

        if denominator_unit:
            strength += "/"

            if denominator_amount:
                strength += denominator_amount.replace(",", ".")

            strength += denominator_unit.upper()

        strengths.add(strength)

    return strengths


def strength_compatible(
    source_name: str,
    result_name: str,
) -> tuple[bool | None, dict[str, list[str]]]:
    source_strengths = extract_strengths(source_name)
    result_strengths = extract_strengths(result_name)

    if not source_strengths or not result_strengths:
        compatible = None
    else:
        compatible = bool(
            source_strengths.intersection(
                result_strengths
            )
        )

    return compatible, {
        "source": sorted(source_strengths),
        "result": sorted(result_strengths),
    }


def form_compatible(
    source_form: str,
    result_form: str,
) -> bool | None:
    source = normalise_text(source_form)
    result = normalise_text(result_form)

    if not source or not result:
        return None

    accepted_forms = FORM_EQUIVALENTS.get(source)

    if accepted_forms is None:
        return source in result or result in source

    return any(
        accepted_form in result
        for accepted_form in accepted_forms
    )


def _name_core(value: str) -> str:
    text = unicodedata.normalize(
        "NFKC",
        str(value or ""),
    ).upper()

    text = STRENGTH_PATTERN.sub(" ", text)
    text = normalise_text(text)

    tokens = [
        token
        for token in text.split()
        if token not in FORM_WORDS
        and not token.startswith("OP")
        and not token.isdigit()
    ]

    return "".join(tokens)


def name_compatible(
    source_name: str,
    result_name: str,
) -> tuple[bool | None, float]:
    """
    Check for obvious name conflicts.

    Exact PZN remains the primary identifier. This is a sanity check,
    not a replacement for PZN matching.
    """

    source_core = _name_core(source_name)
    result_core = _name_core(result_name)

    if not source_core or not result_core:
        return None, 0.0

    similarity = SequenceMatcher(
        None,
        source_core,
        result_core,
    ).ratio()

    if (
        source_core in result_core
        or result_core in source_core
    ):
        return True, similarity

    return similarity >= 0.60, similarity


def explicit_pack_compatible(
    source_pack_size: Any,
    result_name: str,
) -> tuple[bool | None, int | None]:
    """
    Compare pack size only when both records provide a value.
    """

    match = EXPLICIT_PACK_PATTERN.search(result_name)

    if match is None:
        return None, None

    result_pack_size = int(match.group(1))

    if source_pack_size in {None, ""}:
        return None, result_pack_size

    try:
        source_pack_size_integer = int(
            source_pack_size
        )
    except (TypeError, ValueError):
        return None, result_pack_size

    return (
        source_pack_size_integer == result_pack_size,
        result_pack_size,
    )


def classify_lookup(
    source_record: dict[str, Any],
    lookup: dict[str, Any],
) -> dict[str, Any]:
    """
    Apply fixed status rules to one exact-PZN lookup.
    """

    source_row = source_record.get("source_row")
    pzn = lookup["pzn"]
    result_count = lookup["result_count"]

    if not lookup["search_verified"]:
        return {
            "source_row": source_row,
            "pzn": pzn,
            "status": "SEARCH_FAILED",
            "match_notes": (
                "The result page did not confirm the exact current PZN."
            ),
        }

    if result_count == 0:
        return {
            "source_row": source_row,
            "pzn": pzn,
            "status": "NO_PZN_RESULT",
            "match_notes": (
                "Exact PZN search completed but returned no record."
            ),
        }

    if result_count != 1:
        return {
            "source_row": source_row,
            "pzn": pzn,
            "status": "AMBIGUOUS_PZN_RESULT",
            "match_notes": (
                f"Exact PZN search returned {result_count} records."
            ),
        }

    record = lookup["records"][0]

    name_ok, name_similarity = name_compatible(
        source_record.get("source_name", ""),
        record["drug_name"],
    )

    strength_ok, strength_details = strength_compatible(
        source_record.get("source_name", ""),
        record["drug_name"],
    )

    form_ok = form_compatible(
        source_record.get("source_form", ""),
        record["drug_form"],
    )

    pack_ok, explicit_result_pack_size = (
        explicit_pack_compatible(
            source_record.get("source_pack_size"),
            record["drug_name"],
        )
    )

    validation = {
        "name_compatible": name_ok,
        "name_similarity": round(name_similarity, 3),
        "strength_compatible": strength_ok,
        "strengths": strength_details,
        "form_compatible": form_ok,
        "pack_compatible": pack_ok,
        "explicit_result_pack_size": explicit_result_pack_size,
    }

    checks = {
        "name": name_ok,
        "strength": strength_ok,
        "form": form_ok,
        "pack": pack_ok,
    }

    conflicting_fields = [
        field
        for field, value in checks.items()
        if value is False
    ]

    non_comparable_fields = [
        field
        for field, value in checks.items()
        if value is None
    ]

    if conflicting_fields:
        match_notes = (
            "Exact PZN search returned one record. "
            "Secondary source checks found potential conflicts; "
            "the structured product document must be checked."
        )
    else:
        match_notes = (
            "Exact PZN search returned one record. "
            "The structured product document must be checked "
            "before final verification."
        )

    return {
        "source_row": source_row,
        "pzn": pzn,
        **record,
        "status": "EXACT_PZN_RESULT",
        "match_notes": match_notes,
        "validation": validation,
        "pre_document_conflicting_fields": (
            conflicting_fields
        ),
        "pre_document_non_comparable_fields": (
            non_comparable_fields
        ),
    }
