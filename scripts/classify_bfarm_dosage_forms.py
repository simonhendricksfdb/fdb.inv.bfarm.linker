from __future__ import annotations

import argparse
import csv
from collections import Counter
from pathlib import Path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Classify BfArM dosage forms into broad mapping families."
    )
    parser.add_argument("--forms", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    return parser.parse_args()


def classify_form(
    value: str,
) -> tuple[str, str, str]:
    term = value.casefold().strip()

    # Source-specific homoeopathic and dilution preparations.
    if any(
        token in term
        for token in (
            "verdünnung",
            "dilution",
            "urtinktur",
            "globuli",
            "streukügelchen",
            "trituration",
            "verreibung",
        )
    ):
        return (
            "HOMEOPATHIC_OR_DILUTION",
            "FINISHED_FORM",
            "Source-specific homoeopathic/dilution form; exact target modelling requires review.",
        )

    # Transdermal must be checked before general topical patches.
    if "transdermal" in term or "wirkstoffhaltiges pflaster" in term:
        return (
            "TRANSDERMAL",
            "FINISHED_FORM",
            "Systemic delivery through the skin.",
        )

    if any(
        token in term
        for token in (
            "injekt",
            "infusion",
            "parenteral",
            "fertigspritze",
            "implantat",
        )
    ):
        return (
            "PARENTERAL",
            "FINISHED_FORM",
            "Injection, infusion, implant or parenteral preparation form.",
        )

    if any(
        token in term
        for token in (
            "inhalation",
            "vernebler",
        )
    ):
        return (
            "INHALATION",
            "FINISHED_FORM",
            "Inhaled or nebulised pharmaceutical form.",
        )

    if any(
        token in term
        for token in (
            "augentropfen",
            "augentropfensuspension",
            "augengel",
            "augensalbe",
        )
    ):
        return (
            "OPHTHALMIC",
            "FINISHED_FORM",
            "Ophthalmic pharmaceutical form.",
        )

    if any(
        token in term
        for token in (
            "ohrentropfen",
            "ohrensalbe",
        )
    ):
        return (
            "OTIC",
            "FINISHED_FORM",
            "Otic pharmaceutical form.",
        )

    if any(
        token in term
        for token in (
            "nasenspray",
            "nasentropfen",
            "nasal",
        )
    ):
        return (
            "NASAL",
            "FINISHED_FORM",
            "Nasal pharmaceutical form.",
        )

    if any(
        token in term
        for token in (
            "vaginal",
            "rektal",
            "einlauf",
            "zäpfchen",
        )
    ):
        return (
            "RECTAL_OR_VAGINAL",
            "FINISHED_FORM",
            "Rectal or vaginal pharmaceutical form.",
        )

    if any(
        token in term
        for token in (
            "creme",
            "salbe",
            "gel",
            "kutanes pflaster",
            "emulsion zur anwendung auf der haut",
            "lösung zur anwendung auf der haut",
            "tinktur",
            "etherisches öl",
        )
    ):
        return (
            "TOPICAL",
            "FINISHED_FORM",
            "Locally applied cutaneous pharmaceutical form.",
        )

    if any(
        token in term
        for token in (
            "tablette",
            "kapsel",
            "pellets",
            "granulat",
        )
    ):
        return (
            "ORAL_SOLID",
            "FINISHED_FORM",
            "Solid oral pharmaceutical form or oral solid preparation.",
        )

    if any(
        token in term
        for token in (
            "lösung zum einnehmen",
            "suspension zum einnehmen",
            "tropfen zum einnehmen",
            "sirup",
            "arzneitee",
        )
    ):
        return (
            "ORAL_LIQUID",
            "FINISHED_FORM",
            "Liquid oral form or preparation intended for oral administration.",
        )

    if term in {
        "lösungsmittel",
        "verdünnungsmittel",
        "suspensionsmittel",
        "zumischlösung",
    }:
        return (
            "OTHER",
            "PREPARATION_COMPONENT",
            "Preparation component rather than a finished administrable dosage form.",
        )

    if "gewebekleber" in term:
        return (
            "OTHER",
            "PROCEDURAL_PRODUCT_OR_COMPONENT",
            "Tissue-adhesive product or preparation component; not safely assignable to a conventional administration family.",
        )

    if "provokationstestlösung" in term:
        return (
            "OTHER",
            "DIAGNOSTIC_TEST_PREPARATION",
            "Preparation used for a diagnostic provocation test rather than routine medicinal administration.",
        )

    if term == "pflaster":
        return (
            "OTHER",
            "GENERIC_UNSPECIFIED_PATCH",
            "Generic patch; source wording does not distinguish cutaneous from transdermal use.",
        )

    if term == "konzentrat zur herstellung einer suspension":
        return (
            "OTHER",
            "PREPARATION_INTERMEDIATE",
            "Intermediate preparation form; the final administration route is unspecified.",
        )

    if term in {
        "mischung",
        "lösung",
        "emulsion",
        "flüssigkeit",
        "suspension",
        "pulver",
    }:
        return (
            "OTHER",
            "GENERIC_UNSPECIFIED_FORM",
            "Physical dosage form is stated, but the administration family is unspecified.",
        )

    return (
        "OTHER",
        "UNCLASSIFIED",
        "No deterministic broad-family rule matched; review required.",
    )


def main() -> int:
    args = parse_args()

    with args.forms.open(
        encoding="utf-8",
        newline="",
    ) as handle:
        source_rows = list(csv.DictReader(handle))

    output_rows = []
    family_counts: Counter[str] = Counter()
    weighted_counts: Counter[str] = Counter()

    for source_row in source_rows:
        family, form_role, notes = classify_form(
            source_row["german_term"]
        )

        occurrence_count = int(
            source_row["occurrence_count"]
        )

        family_counts[family] += 1
        weighted_counts[family] += occurrence_count

        output_rows.append(
            {
                **source_row,
                "form_family": family,
                "form_role": form_role,
                "family_mapping_notes": notes,
                "canonical_english_form": "",
                "terminology_system": "",
                "terminology_code": "",
                "mapping_status": "UNMAPPED",
                "mapping_notes": "",
            }
        )

    output_rows.sort(
        key=lambda row: (
            row["form_family"],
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

    print(f"Dosage-form terms: {len(output_rows)}")
    print()

    for family in sorted(family_counts):
        print(
            f"{family:<28}"
            f"{family_counts[family]:>3} terms  "
            f"{weighted_counts[family]:>5,} occurrences"
        )

    print(f"\nOutput: {args.output}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
