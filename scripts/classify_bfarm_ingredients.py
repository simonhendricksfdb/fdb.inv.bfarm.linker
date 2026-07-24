from __future__ import annotations

import argparse
import csv
import re
from collections import Counter
from pathlib import Path
from typing import Any


PHARMACOPOEIAL_PATTERN = re.compile(
    r"\(\s*Ph\.?\s*Eur\.?\s*\)",
    flags=re.IGNORECASE,
)

POTENCY_PATTERN = re.compile(
    r"\(\s*Pot\.-Angaben\s*\)",
    flags=re.IGNORECASE,
)

COMPOSITION_QUALIFIER_PATTERN = re.compile(
    r"\(\(\s*mit(?:\s+weiteren)?\s+Angab(?:e|en).*?\)\)",
    flags=re.IGNORECASE,
)

MOLECULAR_WEIGHT_PATTERN = re.compile(
    r"\(\(\s*MW\s*:[^)]*\)\)",
    flags=re.IGNORECASE,
)

BRACKET_QUALIFIER_PATTERN = re.compile(
    r"\s*\[[^\]]+\]\s*"
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Classify BfArM ingredient terms before "
            "English and MedKnowledge normalisation."
        )
    )
    parser.add_argument(
        "--ingredients",
        type=Path,
        required=True,
    )
    parser.add_argument(
        "--output",
        type=Path,
        required=True,
    )
    return parser.parse_args()


def normalise_spaces(value: str) -> str:
    return " ".join(value.strip().split())


def strip_qualifiers(term: str) -> tuple[str, list[str]]:
    qualifiers: list[str] = []
    cleaned = term

    patterns = (
        ("PHARMACOPOEIAL", PHARMACOPOEIAL_PATTERN),
        ("POTENCY", POTENCY_PATTERN),
        (
            "COMPOSITION_OR_ORIGIN",
            COMPOSITION_QUALIFIER_PATTERN,
        ),
        ("MOLECULAR_WEIGHT", MOLECULAR_WEIGHT_PATTERN),
        ("BRACKETED_QUALIFIER", BRACKET_QUALIFIER_PATTERN),
    )

    for label, pattern in patterns:
        if pattern.search(cleaned):
            qualifiers.append(label)
            cleaned = pattern.sub(" ", cleaned)

    return normalise_spaces(cleaned), qualifiers


def classify_term(
    original_term: str,
    cleaned_term: str,
    qualifiers: list[str],
) -> tuple[str, str, str]:
    original = original_term.casefold()
    cleaned = cleaned_term.casefold()

    if cleaned in {
        "hilfsstoffe",
        "hilfsstoffe (ohne angabe)",
    } or original.startswith("hilfsstoffe"):
        return (
            "NON_ACTIVE_PLACEHOLDER",
            "EXCLUDE_FROM_SUBSTANCE_MAPPING",
            "Generic excipient placeholder rather than a named substance.",
        )

    if "POTENCY" in qualifiers:
        return (
            "HOMEOPATHIC_POTENCY_SUBSTANCE",
            "SPECIALIST_NORMALISATION",
            (
                "Preserve the source substance name and potency context; "
                "do not reduce automatically to a conventional INN."
            ),
        )

    if cleaned in {
        "wasser für injektionszwecke",
    }:
        return (
            "PREPARATION_VEHICLE_OR_COMPONENT",
            "SPECIALIST_NORMALISATION",
            (
                "Preparation vehicle rather than a conventional "
                "active-moiety substance."
            ),
        )

    if any(
        token in original
        for token in (
            "allergen",
            "pollen",
        )
    ):
        return (
            "ALLERGEN_COMPONENT",
            "SPECIALIST_NORMALISATION",
            (
                "Allergen source or preparation requiring "
                "source-specific substance modelling."
            ),
        )

    if any(
        token in original
        for token in (
            "impfstoff",
            "antigen",
            "virus",
            "bakter",
            "immunglobulin",
            "toxoid",
            "organismen",
            "insulin",
        )
    ):
        return (
            "BIOLOGICAL_OR_VACCINE_COMPONENT",
            "SPECIALIST_NORMALISATION",
            "Biological component requiring source-specific modelling.",
        )

    if any(
        token in original
        for token in (
            "extrakt",
            "auszug",
            "tinktur",
            "öl",
            "phospholipide",
            "triglyceride",
            "fischöl",
        )
    ):
        return (
            "MIXTURE_EXTRACT_OR_COMPLEX_MATERIAL",
            "SPECIALIST_NORMALISATION",
            (
                "Complex material, extract, oil or mixture; "
                "not safely reducible to one simple INN."
            ),
        )

    has_hydrate = any(
        token in cleaned
        for token in (
            "monohydrat",
            "dihydrat",
            "trihydrat",
            "tetrahydrat",
            "pentahydrat",
            "hexahydrat",
            "heptahydrat",
            "hemihydrat",
            "wasserhaltig",
        )
    )

    has_salt_or_ester = any(
        token in cleaned
        for token in (
            "hydrochlorid",
            "dihydrochlorid",
            "natrium",
            "kalium",
            "calcium",
            "magnesium",
            "acetat",
            "sulfat",
            "phosphat",
            "bromid",
            "furoat",
            "fumarat",
            "valerat",
            "succinat",
            "tartrat",
            "trifenatat",
            "maleat",
            "mesilat",
            "besilat",
            "citrat",
            "oleat",
            "ascorbat",
        )
    )

    if has_hydrate and has_salt_or_ester:
        return (
            "SALT_OR_ESTER_WITH_HYDRATE",
            "STANDARD_SUBSTANCE_NORMALISATION",
            (
                "Map the precise substance and separately identify "
                "the active moiety where supported."
            ),
        )

    if has_hydrate:
        return (
            "HYDRATE_OR_SOLVATE",
            "STANDARD_SUBSTANCE_NORMALISATION",
            (
                "Preserve the hydrate/solvate form and derive an "
                "anhydrous or active-moiety relationship separately."
            ),
        )

    if has_salt_or_ester:
        return (
            "SALT_OR_ESTER",
            "STANDARD_SUBSTANCE_NORMALISATION",
            (
                "Preserve the precise salt or ester and derive the "
                "active moiety separately where appropriate."
            ),
        )

    if "PHARMACOPOEIAL" in qualifiers:
        return (
            "PLAIN_SUBSTANCE_WITH_PHARMACOPOEIAL_QUALIFIER",
            "STANDARD_SUBSTANCE_NORMALISATION",
            (
                "Map the cleaned substance term; retain the "
                "pharmacopoeial qualifier as provenance."
            ),
        )

    return (
        "PLAIN_OR_UNCLASSIFIED_SUBSTANCE",
        "STANDARD_SUBSTANCE_NORMALISATION",
        "Candidate for direct synonym or canonical-name mapping.",
    )


def main() -> int:
    args = parse_args()

    with args.ingredients.open(
        encoding="utf-8",
        newline="",
    ) as handle:
        source_rows = list(csv.DictReader(handle))

    output_rows: list[dict[str, Any]] = []
    category_counts: Counter[str] = Counter()
    weighted_counts: Counter[str] = Counter()
    action_counts: Counter[str] = Counter()

    for row in source_rows:
        original_term = row["german_term"]

        cleaned_term, qualifiers = strip_qualifiers(
            original_term
        )

        category, action, notes = classify_term(
            original_term,
            cleaned_term,
            qualifiers,
        )

        occurrence_count = int(
            row["occurrence_count"]
        )

        category_counts[category] += 1
        weighted_counts[category] += occurrence_count
        action_counts[action] += 1

        output_rows.append(
            {
                "german_term": original_term,
                "cleaned_source_term": cleaned_term,
                "ingredient_category": category,
                "normalisation_action": action,
                "source_qualifiers": " | ".join(
                    qualifiers
                ),
                "canonical_english_term": "",
                "precise_substance_name": "",
                "active_moiety_name": "",
                "terminology_system": "",
                "terminology_code": "",
                "mapping_status": "UNMAPPED",
                "classification_notes": notes,
                "occurrence_count": row[
                    "occurrence_count"
                ],
                "unique_pzn_count": row[
                    "unique_pzn_count"
                ],
                "exact_pzn_occurrences": row[
                    "exact_pzn_occurrences"
                ],
                "name_fallback_occurrences": row[
                    "name_fallback_occurrences"
                ],
                "example_pzns": row[
                    "example_pzns"
                ],
                "example_products": row[
                    "example_products"
                ],
            }
        )

    output_rows.sort(
        key=lambda row: (
            row["normalisation_action"],
            row["ingredient_category"],
            -int(row["occurrence_count"]),
            row["german_term"].casefold(),
        )
    )

    args.output.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    fieldnames = list(output_rows[0])

    with args.output.open(
        "w",
        encoding="utf-8",
        newline="",
    ) as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=fieldnames,
        )
        writer.writeheader()
        writer.writerows(output_rows)

    print(
        f"Ingredient terms: {len(output_rows):,}"
    )

    print("\n=== CATEGORIES ===")
    for category in sorted(category_counts):
        print(
            f"{category:<48}"
            f"{category_counts[category]:>4} terms  "
            f"{weighted_counts[category]:>6,} occurrences"
        )

    print("\n=== NORMALISATION ACTIONS ===")
    for action, count in action_counts.most_common():
        print(f"{action:<40} {count:>4}")

    print(f"\nOutput: {args.output}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
