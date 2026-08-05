#!/usr/bin/env python3

from __future__ import annotations

import csv
import json
from collections import Counter
from pathlib import Path


BASE = Path(
    "output/medknowledge_mapping/assessment/vector_retrieval/"
    "conventional_300/analysis"
)

SOURCES = [
    (
        "DECISION_IMPROVED",
        BASE / "medk_conventional_300_improved_94_reviewed.csv",
        94,
    ),
    (
        "SAME_DECISION_NEW_GCN",
        BASE / "medk_conventional_300_same_decision_new_gcn_37.csv",
        37,
    ),
]

OUTPUT = BASE / "medk_conventional_300_changed_131_reviewed.csv"
SUMMARY = BASE / "medk_conventional_300_changed_131_review_summary.json"


EXPECTED_CONCLUSIONS = {
    "CONFIRMED_CORRECT_IMPROVEMENT": 46,
    "CORRECT_INGREDIENT_REVIEW_PRESENTATION": 21,
    "BETTER_BUT_INCOMPLETE_COMBINATION": 8,
    "RELATED_NOT_EQUIVALENT": 46,
    "INCORRECT_VECTOR_CANDIDATE": 8,
    "INSUFFICIENT_INFORMATION": 2,
}


def normalise_pzn(value: object) -> str:
    text = str(value or "").strip()
    return text.zfill(8) if text.isdigit() else text


def main() -> int:
    combined = []
    seen_pzns = set()
    source_counts = Counter()

    for review_group, path, expected_count in SOURCES:
        if not path.exists():
            raise SystemExit(f"File not found: {path}")

        with path.open(encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle))

        if len(rows) != expected_count:
            raise SystemExit(
                f"{path.name}: expected {expected_count} rows, "
                f"found {len(rows)}"
            )

        for row in rows:
            pzn = normalise_pzn(row.get("pzn"))
            row["pzn"] = pzn

            if not pzn.isdigit() or len(pzn) != 8:
                raise SystemExit(
                    f"Invalid PZN in {path.name}: {pzn!r}"
                )

            if pzn in seen_pzns:
                raise SystemExit(
                    f"Duplicate PZN across review files: {pzn}"
                )

            conclusion = row.get(
                "overall_conclusion",
                "",
            ).strip()

            if not conclusion:
                raise SystemExit(
                    f"Missing conclusion for PZN {pzn}"
                )

            seen_pzns.add(pzn)
            source_counts[review_group] += 1

            row["changed_review_group"] = review_group
            combined.append(row)

    if len(combined) != 131:
        raise SystemExit(
            f"Expected 131 combined rows, found {len(combined)}"
        )

    conclusion_counts = Counter(
        row["overall_conclusion"]
        for row in combined
    )

    if conclusion_counts != EXPECTED_CONCLUSIONS:
        raise SystemExit(
            "Unexpected combined conclusion counts.\n"
            f"Expected: {EXPECTED_CONCLUSIONS}\n"
            f"Actual:   {dict(conclusion_counts)}"
        )

    fieldnames = ["changed_review_group"]

    for row in combined:
        for field in row:
            if field not in fieldnames:
                fieldnames.append(field)

    combined.sort(
        key=lambda row: (
            row["changed_review_group"],
            row["pzn"],
        )
    )

    with OUTPUT.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=fieldnames,
            extrasaction="ignore",
        )
        writer.writeheader()
        writer.writerows(combined)

    useful_conclusions = {
        "CONFIRMED_CORRECT_IMPROVEMENT",
        "CORRECT_INGREDIENT_REVIEW_PRESENTATION",
        "BETTER_BUT_INCOMPLETE_COMBINATION",
    }

    useful_count = sum(
        conclusion_counts[conclusion]
        for conclusion in useful_conclusions
    )

    summary = {
        "full_conventional_cohort_records": 300,
        "changed_top_candidate_records": len(combined),
        "unchanged_records": 169,
        "source_counts": dict(source_counts),
        "conclusion_counts": dict(conclusion_counts),
        "confirmed_correct_matches": conclusion_counts[
            "CONFIRMED_CORRECT_IMPROVEMENT"
        ],
        "useful_candidate_recoveries": useful_count,
        "changed_candidate_rate": round(131 / 300, 4),
        "confirmed_correct_rate_within_changed": round(
            conclusion_counts[
                "CONFIRMED_CORRECT_IMPROVEMENT"
            ]
            / 131,
            4,
        ),
        "useful_recovery_rate_within_changed": round(
            useful_count / 131,
            4,
        ),
        "confirmed_correct_rate_full_cohort": round(
            conclusion_counts[
                "CONFIRMED_CORRECT_IMPROVEMENT"
            ]
            / 300,
            4,
        ),
        "useful_recovery_rate_full_cohort": round(
            useful_count / 300,
            4,
        ),
        "output": str(OUTPUT),
    }

    SUMMARY.write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    print("=== CHANGED 131 REVIEW CONSOLIDATION ===")
    print(f"Records:       {len(combined)}")
    print(f"Unique PZNs:   {len(seen_pzns)}")
    print()

    for conclusion, count in conclusion_counts.most_common():
        percentage = count / len(combined) * 100
        print(
            f"{conclusion:<42} "
            f"{count:>3}  ({percentage:>5.1f}%)"
        )

    print()
    print(
        f"Useful recoveries: {useful_count}/131 "
        f"({useful_count / 131:.1%})"
    )
    print(
        "Confirmed correct: "
        f"{conclusion_counts['CONFIRMED_CORRECT_IMPROVEMENT']}/131 "
        f"({conclusion_counts['CONFIRMED_CORRECT_IMPROVEMENT'] / 131:.1%})"
    )
    print()
    print(
        "Full-cohort useful recovery rate: "
        f"{useful_count}/300 ({useful_count / 300:.1%})"
    )
    print(
        "Full-cohort confirmed-correct rate: "
        f"{conclusion_counts['CONFIRMED_CORRECT_IMPROVEMENT']}/300 "
        f"({conclusion_counts['CONFIRMED_CORRECT_IMPROVEMENT'] / 300:.1%})"
    )
    print()
    print(f"Combined CSV: {OUTPUT}")
    print(f"Summary:      {SUMMARY}")
    print("\nValidation passed.")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
