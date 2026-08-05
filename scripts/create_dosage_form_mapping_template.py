from __future__ import annotations

import argparse
import csv
from pathlib import Path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Create a reviewable German-to-English dosage-form "
            "mapping template from the classified BfArM inventory."
        )
    )
    parser.add_argument(
        "--classification",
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

    with args.classification.open(
        encoding="utf-8",
        newline="",
    ) as handle:
        source_rows = list(csv.DictReader(handle))

    output_rows = []

    for row in source_rows:
        output_rows.append(
            {
                "german_term": row["german_term"],
                "canonical_english_term": "",
                "form_family": row["form_family"],
                "form_role": row["form_role"],
                "terminology_system": (
                    "EDQM_STANDARD_TERMS_CANDIDATE"
                ),
                "terminology_code": "",
                "mapping_status": "UNMAPPED",
                "mapping_notes": "",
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
                "family_mapping_notes": row[
                    "family_mapping_notes"
                ],
                "example_pzns": row["example_pzns"],
                "example_products": row[
                    "example_products"
                ],
            }
        )

    output_rows.sort(
        key=lambda row: (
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
        f"Dosage-form terms written: "
        f"{len(output_rows)}"
    )
    print(
        f"Total occurrences represented: "
        f"{sum(int(row['occurrence_count']) for row in output_rows):,}"
    )
    print(f"Output: {args.output}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
