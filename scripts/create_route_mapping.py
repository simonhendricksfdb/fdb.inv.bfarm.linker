from __future__ import annotations

import argparse
import csv
from pathlib import Path
from typing import Any


DRAFT_MAPPINGS: dict[str, dict[str, str]] = {
    "zum einnehmen": {
        "canonical_english_term": "oral use",
        "route_group": "ORAL",
        "mapping_status": "MAPPED",
        "mapping_notes": "",
    },
    "einnehmen nach auflösen": {
        "canonical_english_term": "oral use",
        "route_group": "ORAL",
        "mapping_status": "MAPPED_WITH_METHOD",
        "mapping_notes": (
            "Oral administration after dissolution; retain the "
            "preparation method separately."
        ),
    },
    "trinken nach bereitung eines teeaufgusses": {
        "canonical_english_term": "oral use",
        "route_group": "ORAL",
        "mapping_status": "MAPPED_WITH_METHOD",
        "mapping_notes": (
            "Oral administration after preparation as an infusion."
        ),
    },
    "zergehenlassen unter der zunge": {
        "canonical_english_term": "sublingual use",
        "route_group": "SUBLINGUAL",
        "mapping_status": "MAPPED",
        "mapping_notes": "",
    },
    "zergehenlassen im mund": {
        "canonical_english_term": "oromucosal use",
        "route_group": "OROMUCOSAL",
        "mapping_status": "MAPPED",
        "mapping_notes": (
            "The source wording does not specify sublingual or buccal use."
        ),
    },
    "injektion subkutan": {
        "canonical_english_term": "subcutaneous use",
        "route_group": "SUBCUTANEOUS",
        "mapping_status": "MAPPED",
        "mapping_notes": "",
    },
    "subkutane anwendung": {
        "canonical_english_term": "subcutaneous use",
        "route_group": "SUBCUTANEOUS",
        "mapping_status": "MAPPED",
        "mapping_notes": "",
    },
    "infusion subkutan": {
        "canonical_english_term": "subcutaneous use",
        "route_group": "SUBCUTANEOUS",
        "mapping_status": "MAPPED_WITH_METHOD",
        "mapping_notes": (
            "Subcutaneous route with infusion as the administration method."
        ),
    },
    "injektion intramuskulär": {
        "canonical_english_term": "intramuscular use",
        "route_group": "INTRAMUSCULAR",
        "mapping_status": "MAPPED",
        "mapping_notes": "",
    },
    "injektion tief intramuskulär": {
        "canonical_english_term": "intramuscular use",
        "route_group": "INTRAMUSCULAR",
        "mapping_status": "MAPPED_WITH_METHOD",
        "mapping_notes": (
            "Deep intramuscular injection; retain depth as a qualifier."
        ),
    },
    "intramuskuläre anwendung": {
        "canonical_english_term": "intramuscular use",
        "route_group": "INTRAMUSCULAR",
        "mapping_status": "MAPPED",
        "mapping_notes": "",
    },
    "injektion intravenös": {
        "canonical_english_term": "intravenous use",
        "route_group": "INTRAVENOUS",
        "mapping_status": "MAPPED",
        "mapping_notes": "",
    },
    "infusion intravenös": {
        "canonical_english_term": "intravenous use",
        "route_group": "INTRAVENOUS",
        "mapping_status": "MAPPED_WITH_METHOD",
        "mapping_notes": (
            "Intravenous route with infusion as the administration method."
        ),
    },
    "intravenöse anwendung": {
        "canonical_english_term": "intravenous use",
        "route_group": "INTRAVENOUS",
        "mapping_status": "MAPPED",
        "mapping_notes": "",
    },
    "injektion intrakutan": {
        "canonical_english_term": "intradermal use",
        "route_group": "INTRADERMAL",
        "mapping_status": "MAPPED",
        "mapping_notes": "",
    },
    "injektion peridural": {
        "canonical_english_term": "epidural use",
        "route_group": "EPIDURAL",
        "mapping_status": "MAPPED",
        "mapping_notes": "",
    },
    "intraartikuläre anwendung": {
        "canonical_english_term": "intra-articular use",
        "route_group": "INTRA_ARTICULAR",
        "mapping_status": "MAPPED",
        "mapping_notes": "",
    },
    "infiltrative anwendung": {
        "canonical_english_term": "infiltration use",
        "route_group": "INFILTRATION",
        "mapping_status": "REVIEW_REQUIRED",
        "mapping_notes": (
            "Confirm the exact target route representation in EDQM "
            "and MedKnowledge."
        ),
    },
    "transdermale anwendung": {
        "canonical_english_term": "transdermal use",
        "route_group": "TRANSDERMAL",
        "mapping_status": "MAPPED",
        "mapping_notes": "",
    },
    "aufkleben auf die haut (systemisch)": {
        "canonical_english_term": "transdermal use",
        "route_group": "TRANSDERMAL",
        "mapping_status": "MAPPED_WITH_METHOD",
        "mapping_notes": (
            "Systemic application by adhesion to the skin."
        ),
    },
    "auftragen auf die haut": {
        "canonical_english_term": "cutaneous use",
        "route_group": "CUTANEOUS",
        "mapping_status": "MAPPED",
        "mapping_notes": "",
    },
    "anwendung auf der haut": {
        "canonical_english_term": "cutaneous use",
        "route_group": "CUTANEOUS",
        "mapping_status": "MAPPED",
        "mapping_notes": "",
    },
    "einreiben in die haut": {
        "canonical_english_term": "cutaneous use",
        "route_group": "CUTANEOUS",
        "mapping_status": "MAPPED_WITH_METHOD",
        "mapping_notes": (
            "Cutaneous use with rubbing in as the administration method."
        ),
    },
    "auftragen auf die kopfhaut": {
        "canonical_english_term": "cutaneous use",
        "route_group": "CUTANEOUS",
        "mapping_status": "MAPPED_WITH_SITE",
        "mapping_notes": (
            "Cutaneous use with scalp as the application site."
        ),
    },
    "auftragen im äusseren genitalbereich": {
        "canonical_english_term": "cutaneous use",
        "route_group": "CUTANEOUS",
        "mapping_status": "MAPPED_WITH_SITE",
        "mapping_notes": (
            "External cutaneous use with genital area as the application site."
        ),
    },
    "bereitung von umschlägen": {
        "canonical_english_term": "",
        "route_group": "",
        "mapping_status": "NOT_A_ROUTE_REVIEW_REQUIRED",
        "mapping_notes": (
            "Describes preparation of a compress rather than an "
            "administration route."
        ),
    },
    "zur inhalation": {
        "canonical_english_term": "inhalation use",
        "route_group": "INHALATION",
        "mapping_status": "MAPPED",
        "mapping_notes": "",
    },
    "endotracheopulmonale anwendung": {
        "canonical_english_term": "endotracheopulmonary use",
        "route_group": "ENDOTRACHEOPULMONARY",
        "mapping_status": "MAPPED",
        "mapping_notes": "",
    },
    "eintropfen in den bindehautsack": {
        "canonical_english_term": "ocular use",
        "route_group": "OCULAR",
        "mapping_status": "MAPPED_WITH_METHOD",
        "mapping_notes": (
            "Instillation into the conjunctival sac."
        ),
    },
    "in den bindehautsack träufeln": {
        "canonical_english_term": "ocular use",
        "route_group": "OCULAR",
        "mapping_status": "MAPPED_WITH_METHOD",
        "mapping_notes": (
            "Instillation into the conjunctival sac."
        ),
    },
    "anwendung am auge": {
        "canonical_english_term": "ocular use",
        "route_group": "OCULAR",
        "mapping_status": "MAPPED",
        "mapping_notes": "",
    },
    "subkonjunktivale anwendung": {
        "canonical_english_term": "subconjunctival use",
        "route_group": "SUBCONJUNCTIVAL",
        "mapping_status": "MAPPED",
        "mapping_notes": "",
    },
    "rektale anwendung": {
        "canonical_english_term": "rectal use",
        "route_group": "RECTAL",
        "mapping_status": "MAPPED",
        "mapping_notes": "",
    },
    "einlauf in den darm": {
        "canonical_english_term": "rectal use",
        "route_group": "RECTAL",
        "mapping_status": "MAPPED_WITH_METHOD",
        "mapping_notes": (
            "Rectal administration by enema."
        ),
    },
    "einbringen in den after": {
        "canonical_english_term": "rectal use",
        "route_group": "RECTAL",
        "mapping_status": "MAPPED_WITH_METHOD",
        "mapping_notes": (
            "Insertion into the anus."
        ),
    },
    "vaginale anwendung": {
        "canonical_english_term": "vaginal use",
        "route_group": "VAGINAL",
        "mapping_status": "MAPPED",
        "mapping_notes": "",
    },
    "nasale anwendung": {
        "canonical_english_term": "nasal use",
        "route_group": "NASAL",
        "mapping_status": "MAPPED",
        "mapping_notes": "",
    },
    "rekonstitution/verdünnung von parenteralia": {
        "canonical_english_term": "",
        "route_group": "",
        "mapping_status": "NOT_A_ROUTE_REVIEW_REQUIRED",
        "mapping_notes": (
            "Describes preparation or dilution of a parenteral product, "
            "not the administration route."
        ),
    },
    "zum auftragen auf die wunde": {
        "canonical_english_term": "cutaneous use",
        "route_group": "CUTANEOUS",
        "mapping_status": "MAPPED_WITH_SITE",
        "mapping_notes": (
            "Cutaneous application with the wound retained as the "
            "application site."
        ),
    },
    "anwendung am ohr": {
        "canonical_english_term": "auricular use",
        "route_group": "AURICULAR",
        "mapping_status": "MAPPED",
        "mapping_notes": "",
    },
    "zum einnehmen nach herstellung einer suspension": {
        "canonical_english_term": "oral use",
        "route_group": "ORAL",
        "mapping_status": "MAPPED_WITH_METHOD",
        "mapping_notes": (
            "Oral administration after preparation of a suspension."
        ),
    },
    "einführen in den after": {
        "canonical_english_term": "rectal use",
        "route_group": "RECTAL",
        "mapping_status": "MAPPED_WITH_METHOD",
        "mapping_notes": (
            "Rectal administration by insertion into the anus."
        ),
    },
    "einführen in den darm": {
        "canonical_english_term": "rectal use",
        "route_group": "RECTAL",
        "mapping_status": "MAPPED_WITH_METHOD",
        "mapping_notes": (
            "Administration into the bowel by rectal insertion."
        ),
    },
    "eintropfen in das ohr": {
        "canonical_english_term": "auricular use",
        "route_group": "AURICULAR",
        "mapping_status": "MAPPED_WITH_METHOD",
        "mapping_notes": (
            "Auricular administration by instillation."
        ),
    },
    "sublingual": {
        "canonical_english_term": "sublingual use",
        "route_group": "SUBLINGUAL",
        "mapping_status": "MAPPED",
        "mapping_notes": "",
    },
    "einführen in die scheide": {
        "canonical_english_term": "vaginal use",
        "route_group": "VAGINAL",
        "mapping_status": "MAPPED_WITH_METHOD",
        "mapping_notes": (
            "Vaginal administration by insertion."
        ),
    },
    "einsprühen in die nase": {
        "canonical_english_term": "nasal use",
        "route_group": "NASAL",
        "mapping_status": "MAPPED_WITH_METHOD",
        "mapping_notes": (
            "Nasal administration by spraying."
        ),
    },
    "infusion in eine zentrale vene": {
        "canonical_english_term": "intravenous use",
        "route_group": "INTRAVENOUS",
        "mapping_status": "MAPPED_WITH_SITE",
        "mapping_notes": (
            "Intravenous infusion with a central vein specified "
            "as the administration site."
        ),
    },
    "einbringen in die nase": {
        "canonical_english_term": "nasal use",
        "route_group": "NASAL",
        "mapping_status": "MAPPED_WITH_METHOD",
        "mapping_notes": (
            "Nasal administration by insertion or placement."
        ),
    },
    "einmassieren in das zahnfleisch": {
        "canonical_english_term": "gingival use",
        "route_group": "GINGIVAL",
        "mapping_status": "MAPPED_WITH_METHOD",
        "mapping_notes": (
            "Gingival administration by massaging into the gums."
        ),
    },
    "zum auftragen auf die nägel": {
        "canonical_english_term": "cutaneous use",
        "route_group": "CUTANEOUS",
        "mapping_status": "MAPPED_WITH_SITE",
        "mapping_notes": (
            "Topical application with the nails retained as the "
            "application site."
        ),
    },
    "zur anwendung als salbenverband": {
        "canonical_english_term": "cutaneous use",
        "route_group": "CUTANEOUS",
        "mapping_status": "MAPPED_WITH_METHOD",
        "mapping_notes": (
            "Cutaneous administration using an ointment dressing."
        ),
    },
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Create a draft canonical-English mapping for "
            "German BfArM route terms."
        )
    )

    parser.add_argument(
        "--routes",
        type=Path,
        required=True,
    )

    parser.add_argument(
        "--output",
        type=Path,
        required=True,
    )

    return parser.parse_args()


def main() -> int:
    args = parse_args()

    with args.routes.open(
        encoding="utf-8",
        newline="",
    ) as handle:
        source_rows = list(
            csv.DictReader(handle)
        )

    output_rows: list[dict[str, Any]] = []

    for source_row in source_rows:
        german_term = source_row[
            "german_term"
        ].strip()

        mapping = DRAFT_MAPPINGS.get(
            german_term.casefold(),
            {
                "canonical_english_term": "",
                "route_group": "",
                "mapping_status": "UNMAPPED",
                "mapping_notes": "",
            },
        )

        output_rows.append(
            {
                "german_term": german_term,
                "canonical_english_term": mapping[
                    "canonical_english_term"
                ],
                "route_group": mapping[
                    "route_group"
                ],
                "terminology_system": (
                    "EDQM_STANDARD_TERMS_CANDIDATE"
                    if mapping["canonical_english_term"]
                    else ""
                ),
                "terminology_code": "",
                "mapping_status": mapping[
                    "mapping_status"
                ],
                "mapping_notes": mapping[
                    "mapping_notes"
                ],
                "occurrence_count": source_row[
                    "occurrence_count"
                ],
                "unique_pzn_count": source_row[
                    "unique_pzn_count"
                ],
                "exact_pzn_occurrences": source_row[
                    "exact_pzn_occurrences"
                ],
                "name_fallback_occurrences": source_row[
                    "name_fallback_occurrences"
                ],
                "example_pzns": source_row[
                    "example_pzns"
                ],
                "example_products": source_row[
                    "example_products"
                ],
            }
        )

    args.output.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    fieldnames = [
        "german_term",
        "canonical_english_term",
        "route_group",
        "terminology_system",
        "terminology_code",
        "mapping_status",
        "mapping_notes",
        "occurrence_count",
        "unique_pzn_count",
        "exact_pzn_occurrences",
        "name_fallback_occurrences",
        "example_pzns",
        "example_products",
    ]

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

    status_counts: dict[str, int] = {}

    for row in output_rows:
        status = row["mapping_status"]

        status_counts[status] = (
            status_counts.get(status, 0)
            + 1
        )

    print(
        f"Route terms: {len(output_rows)}"
    )

    for status, count in sorted(
        status_counts.items()
    ):
        print(
            f"{status:<32} {count}"
        )

    unmapped = [
        row["german_term"]
        for row in output_rows
        if row["mapping_status"] == "UNMAPPED"
    ]

    if unmapped:
        print("\nUnmapped terms:")

        for term in unmapped:
            print(f"  {term}")

    print(f"\nOutput: {args.output}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
