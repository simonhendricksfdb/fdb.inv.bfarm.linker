#!/usr/bin/env python3
"""Produce validated population estimates for the representative 2,360 cohort."""

from __future__ import annotations

import argparse
import csv
import json
import math
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any


DEFAULT_POPULATION = Path(
    "output/medknowledge_mapping/assessment/"
    "representative_2360_analysis/"
    "medk_representative_2360_joined_assessment.jsonl"
)

DEFAULT_ADJUDICATION = Path(
    "output/medknowledge_mapping/assessment/"
    "representative_2360_validation/master/"
    "medk_representative_2360_master_adjudication.jsonl"
)

DEFAULT_OUTPUT_DIR = Path(
    "output/medknowledge_mapping/assessment/"
    "representative_2360_validated_analysis"
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--population",
        type=Path,
        default=DEFAULT_POPULATION,
    )
    parser.add_argument(
        "--adjudication",
        type=Path,
        default=DEFAULT_ADJUDICATION,
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
    )
    return parser.parse_args()


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    rows = []

    with path.open(encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            if not line.strip():
                continue

            try:
                row = json.loads(line)
            except json.JSONDecodeError as exc:
                raise SystemExit(
                    f"{path}: invalid JSON on line "
                    f"{line_number}: {exc}"
                ) from exc

            if not isinstance(row, dict):
                raise SystemExit(
                    f"{path}: line {line_number} is not an object"
                )

            rows.append(row)

    return rows


def wilson_interval(
    successes: int,
    total: int,
    z: float = 1.959963984540054,
) -> tuple[float, float]:
    if total == 0:
        return 0.0, 0.0

    proportion = successes / total
    denominator = 1 + z * z / total

    centre = (
        proportion
        + z * z / (2 * total)
    ) / denominator

    margin = (
        z
        * math.sqrt(
            proportion * (1 - proportion) / total
            + z * z / (4 * total * total)
        )
        / denominator
    )

    return max(0.0, centre - margin), min(1.0, centre + margin)


def percent(value: float) -> float:
    return round(value * 100, 2)


def round_count(value: float) -> int:
    return int(round(value))


def main() -> int:
    args = parse_args()

    population = load_jsonl(args.population)
    adjudication = load_jsonl(args.adjudication)

    if len(population) != 2360:
        raise SystemExit(
            f"Expected 2,360 population rows, found "
            f"{len(population):,}"
        )

    if len(adjudication) != 552:
        raise SystemExit(
            f"Expected 552 adjudications, found "
            f"{len(adjudication):,}"
        )

    population_by_pzn = {
        str(row["pzn"]): row
        for row in population
    }

    if len(population_by_pzn) != 2360:
        raise SystemExit(
            "Population contains duplicate PZNs."
        )

    adjudication_by_pzn = {}

    for row in adjudication:
        pzn = str(row.get("pzn") or "").strip()

        if not pzn:
            raise SystemExit(
                "Adjudication row missing PZN."
            )

        if pzn in adjudication_by_pzn:
            raise SystemExit(
                f"Duplicate adjudication PZN: {pzn}"
            )

        if pzn not in population_by_pzn:
            raise SystemExit(
                f"Adjudicated PZN absent from population: {pzn}"
            )

        adjudication_by_pzn[pzn] = row

    population_counts = Counter(
        str(row["operational_tier"])
        for row in population
    )

    sample_by_tier: dict[
        str,
        list[dict[str, Any]],
    ] = defaultdict(list)

    for adjudication_row in adjudication:
        pzn = str(adjudication_row["pzn"])
        population_row = population_by_pzn[pzn]
        tier = str(population_row["operational_tier"])

        sample_by_tier[tier].append(
            adjudication_row
        )

    expected_sample_sizes = {
        "UNVALIDATED_BASELINE_HIGH": 150,
        "PROVISIONAL_STRAIGHT_THROUGH": 150,
        "PROVISIONAL_CONFIDENT_NO_LINK": 150,
        "SUBSTANTIVE_REVIEW": 75,
        "REVIEW_LIGHT": 27,
    }

    for tier, expected in expected_sample_sizes.items():
        actual = len(sample_by_tier.get(tier, []))

        if actual != expected:
            raise SystemExit(
                f"{tier}: expected {expected} reviews, "
                f"found {actual}"
            )

    conclusions = [
        "CONFIRMED_CORRECT_LINK",
        "CONFIRMED_CORRECT_NO_LINK",
        "CORRECT_BUT_REQUIRES_REVIEW",
        "INCORRECT_LINK",
        "INCORRECT_NO_LINK",
        "INSUFFICIENT_EVIDENCE",
        "OUT_OF_SCOPE_NON_CONVENTIONAL",
    ]

    tier_rows = []
    estimated_totals = Counter()

    for tier, population_count in population_counts.items():
        sample = sample_by_tier.get(tier, [])
        sample_count = len(sample)

        conclusion_counts = Counter(
            str(
                row.get("reviewer_overall_conclusion")
                or ""
            )
            for row in sample
        )

        tier_result = {
            "operational_tier": tier,
            "population_count": population_count,
            "sample_count": sample_count,
            "sample_fraction_percent": round(
                sample_count / population_count * 100,
                2,
            ),
        }

        for conclusion in conclusions:
            observed = conclusion_counts.get(
                conclusion,
                0,
            )

            rate = (
                observed / sample_count
                if sample_count
                else 0
            )

            estimate = population_count * rate
            lower, upper = wilson_interval(
                observed,
                sample_count,
            )

            tier_result[
                f"{conclusion.lower()}_sample_count"
            ] = observed

            tier_result[
                f"{conclusion.lower()}_sample_rate_percent"
            ] = percent(rate)

            tier_result[
                f"{conclusion.lower()}_estimated_population"
            ] = round_count(estimate)

            tier_result[
                f"{conclusion.lower()}_ci95_lower_percent"
            ] = percent(lower)

            tier_result[
                f"{conclusion.lower()}_ci95_upper_percent"
            ] = percent(upper)

            estimated_totals[conclusion] += estimate

        tier_rows.append(tier_result)

    final_operational = {
        "straight_through_link": (
            estimated_totals[
                "CONFIRMED_CORRECT_LINK"
            ]
        ),
        "straight_through_no_link": (
            estimated_totals[
                "CONFIRMED_CORRECT_NO_LINK"
            ]
        ),
        "targeted_review": (
            estimated_totals[
                "CORRECT_BUT_REQUIRES_REVIEW"
            ]
        ),
        "substantive_or_unresolved_review": (
            estimated_totals[
                "INSUFFICIENT_EVIDENCE"
            ]
        ),
        "out_of_scope_non_conventional": (
            estimated_totals[
                "OUT_OF_SCOPE_NON_CONVENTIONAL"
            ]
        ),
        "incorrect_link": (
            estimated_totals[
                "INCORRECT_LINK"
            ]
        ),
        "incorrect_no_link": (
            estimated_totals[
                "INCORRECT_NO_LINK"
            ]
        ),
    }

    final_operational_rounded = {
        key: round_count(value)
        for key, value in final_operational.items()
    }

    estimated_accounted = sum(
        final_operational.values()
    )

    summary = {
        "population_records": len(population),
        "manually_adjudicated_records": len(
            adjudication
        ),
        "sample_fraction_percent": round(
            len(adjudication) / len(population) * 100,
            2,
        ),
        "population_by_operational_tier": dict(
            population_counts
        ),
        "estimated_population_outcomes": (
            final_operational_rounded
        ),
        "estimated_population_outcome_percentages": {
            key: round(
                value / len(population) * 100,
                2,
            )
            for key, value in final_operational.items()
        },
        "estimated_accounted_records_before_rounding": (
            round(estimated_accounted, 4)
        ),
        "tier_estimates": tier_rows,
        "interpretation": {
            "potential_straight_through_records": round_count(
                final_operational[
                    "straight_through_link"
                ]
                + final_operational[
                    "straight_through_no_link"
                ]
                + final_operational[
                    "out_of_scope_non_conventional"
                ]
            ),
            "potential_straight_through_percent": round(
                (
                    final_operational[
                        "straight_through_link"
                    ]
                    + final_operational[
                        "straight_through_no_link"
                    ]
                    + final_operational[
                        "out_of_scope_non_conventional"
                    ]
                )
                / len(population)
                * 100,
                2,
            ),
            "human_review_records": round_count(
                final_operational[
                    "targeted_review"
                ]
                + final_operational[
                    "substantive_or_unresolved_review"
                ]
            ),
            "human_review_percent": round(
                (
                    final_operational[
                        "targeted_review"
                    ]
                    + final_operational[
                        "substantive_or_unresolved_review"
                    ]
                )
                / len(population)
                * 100,
                2,
            ),
            "estimated_incorrect_records": round_count(
                final_operational[
                    "incorrect_link"
                ]
                + final_operational[
                    "incorrect_no_link"
                ]
            ),
            "estimated_incorrect_percent": round(
                (
                    final_operational[
                        "incorrect_link"
                    ]
                    + final_operational[
                        "incorrect_no_link"
                    ]
                )
                / len(population)
                * 100,
                2,
            ),
        },
        "caveats": [
            (
                "Population estimates apply observed rates "
                "within each operational-tier sample."
            ),
            (
                "The operational-tier samples were stratified "
                "rather than simple random samples."
            ),
            (
                "OUT_OF_SCOPE_NON_CONVENTIONAL is treated as "
                "automatically routable only if a reliable "
                "scope classifier is implemented."
            ),
            (
                "CORRECT_BUT_REQUIRES_REVIEW is not counted as "
                "straight-through automation."
            ),
            (
                "INSUFFICIENT_EVIDENCE remains unresolved and "
                "requires further source-data review."
            ),
        ],
    }

    args.output_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    summary_path = (
        args.output_dir
        / "medk_representative_2360_validated_summary.json"
    )

    tier_csv_path = (
        args.output_dir
        / "medk_representative_2360_validated_tier_estimates.csv"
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

    fieldnames = []

    for row in tier_rows:
        for key in row:
            if key not in fieldnames:
                fieldnames.append(key)

    with tier_csv_path.open(
        "w",
        encoding="utf-8",
        newline="",
    ) as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=fieldnames,
        )
        writer.writeheader()
        writer.writerows(tier_rows)

    print(f"Population:       {len(population):,}")
    print(f"Adjudicated:      {len(adjudication):,}")
    print(
        "Sample fraction:  "
        f"{summary['sample_fraction_percent']:.2f}%"
    )

    print("\nEstimated population outcomes:")
    for key, value in (
        summary[
            "estimated_population_outcomes"
        ].items()
    ):
        percentage = (
            summary[
                "estimated_population_outcome_percentages"
            ][key]
        )
        print(
            f"  {key}: {value:,} "
            f"({percentage:.2f}%)"
        )

    print("\nOperational interpretation:")
    for key, value in summary[
        "interpretation"
    ].items():
        print(f"  {key}: {value}")

    print(f"\nSummary: {summary_path}")
    print(f"Tiers:   {tier_csv_path}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
