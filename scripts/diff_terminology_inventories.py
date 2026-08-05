from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any


FILES = (
    "bfarm_dosage_forms.csv",
    "bfarm_routes.csv",
    "bfarm_ingredient_terms.csv",
    "bfarm_strength_units.csv",
    "bfarm_pack_units.csv",
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Compare two terminology inventory directories and "
            "write terms newly introduced in the larger corpus."
        )
    )
    parser.add_argument(
        "--baseline-dir",
        type=Path,
        required=True,
    )
    parser.add_argument(
        "--comparison-dir",
        type=Path,
        required=True,
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        required=True,
    )
    return parser.parse_args()


def load_rows(path: Path) -> list[dict[str, Any]]:
    with path.open(
        encoding="utf-8",
        newline="",
    ) as handle:
        return list(csv.DictReader(handle))


def normalised_key(value: str) -> str:
    return " ".join(value.strip().split()).casefold()


def main() -> int:
    args = parse_args()

    args.output_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    summary: dict[str, Any] = {}

    for filename in FILES:
        baseline_path = args.baseline_dir / filename
        comparison_path = args.comparison_dir / filename

        baseline_rows = load_rows(baseline_path)
        comparison_rows = load_rows(comparison_path)

        baseline_terms = {
            normalised_key(row["german_term"])
            for row in baseline_rows
        }

        new_rows = [
            row
            for row in comparison_rows
            if normalised_key(row["german_term"])
            not in baseline_terms
        ]

        new_rows.sort(
            key=lambda row: (
                -int(row["occurrence_count"]),
                row["german_term"].casefold(),
            )
        )

        output_name = filename.replace(
            ".csv",
            "_new_terms.csv",
        )

        output_path = (
            args.output_dir / output_name
        )

        fieldnames = (
            list(comparison_rows[0].keys())
            if comparison_rows
            else []
        )

        with output_path.open(
            "w",
            encoding="utf-8",
            newline="",
        ) as handle:
            writer = csv.DictWriter(
                handle,
                fieldnames=fieldnames,
            )
            writer.writeheader()
            writer.writerows(new_rows)

        comparison_occurrences = sum(
            int(row["occurrence_count"])
            for row in comparison_rows
        )

        new_occurrences = sum(
            int(row["occurrence_count"])
            for row in new_rows
        )

        summary[filename] = {
            "baseline_unique_terms": len(
                baseline_rows
            ),
            "comparison_unique_terms": len(
                comparison_rows
            ),
            "new_unique_terms": len(new_rows),
            "new_term_occurrences": (
                new_occurrences
            ),
            "comparison_occurrences": (
                comparison_occurrences
            ),
            "new_occurrence_percentage": (
                round(
                    (
                        new_occurrences
                        / comparison_occurrences
                        * 100
                    ),
                    2,
                )
                if comparison_occurrences
                else 0
            ),
            "output": str(output_path),
        }

    summary_path = (
        args.output_dir
        / "terminology_diff_summary.json"
    )

    summary_path.write_text(
        json.dumps(
            summary,
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    for filename, values in summary.items():
        print(filename)
        print(
            f"  Baseline terms:      "
            f"{values['baseline_unique_terms']:,}"
        )
        print(
            f"  Comparison terms:    "
            f"{values['comparison_unique_terms']:,}"
        )
        print(
            f"  New terms:           "
            f"{values['new_unique_terms']:,}"
        )
        print(
            f"  New occurrences:     "
            f"{values['new_term_occurrences']:,}"
        )
        print(
            f"  Occurrence coverage: "
            f"{values['new_occurrence_percentage']:.2f}%"
        )
        print()

    print(f"Summary: {summary_path}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
