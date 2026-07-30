#!/usr/bin/env python3
"""Create a stratified manual-validation sample from the 2,360 assessment."""

from __future__ import annotations

import argparse
import csv
import json
import random
from collections import defaultdict
from pathlib import Path
from typing import Any


DEFAULT_INPUT = Path(
    "output/medknowledge_mapping/assessment/"
    "representative_2360_analysis/"
    "medk_representative_2360_joined_assessment.jsonl"
)

DEFAULT_OUTPUT_DIR = Path(
    "output/medknowledge_mapping/assessment/"
    "representative_2360_validation"
)

TARGETS = {
    "UNVALIDATED_BASELINE_HIGH": 150,
    "PROVISIONAL_STRAIGHT_THROUGH": 150,
    "PROVISIONAL_CONFIDENT_NO_LINK": 150,
    "SUBSTANTIVE_REVIEW": 75,
    "REVIEW_LIGHT": 27,
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--input",
        type=Path,
        default=DEFAULT_INPUT,
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
    )
    parser.add_argument(
        "--seed",
        default="medknowledge-representative-2360-validation-v1",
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
                    f"{path}: invalid JSON at line "
                    f"{line_number}: {exc}"
                ) from exc

            rows.append(row)

    return rows


def stratum(row: dict[str, Any]) -> tuple[str, ...]:
    return (
        str(row.get("assessment_cohort") or "<blank>"),
        str(row.get("baseline_top_decision") or "<blank>"),
        str(row.get("hybrid_top_decision") or "<blank>"),
        (
            "HYBRID_CHANGED_TOP"
            if row.get("hybrid_changed_top")
            else "HYBRID_SAME_TOP"
        ),
        str(
            row.get("llm_selected_candidate_origin")
            or "NO_SELECTED_ORIGIN"
        ),
    )


def proportional_allocation(
    groups: dict[tuple[str, ...], list[dict[str, Any]]],
    target: int,
) -> dict[tuple[str, ...], int]:
    total = sum(len(rows) for rows in groups.values())

    if target >= total:
        return {
            key: len(rows)
            for key, rows in groups.items()
        }

    exact = {
        key: target * len(rows) / total
        for key, rows in groups.items()
    }

    allocation = {
        key: min(len(groups[key]), int(value))
        for key, value in exact.items()
    }

    remaining = target - sum(allocation.values())

    order = sorted(
        groups,
        key=lambda key: (
            exact[key] - int(exact[key]),
            len(groups[key]),
            key,
        ),
        reverse=True,
    )

    while remaining:
        progressed = False

        for key in order:
            if allocation[key] >= len(groups[key]):
                continue

            allocation[key] += 1
            remaining -= 1
            progressed = True

            if remaining == 0:
                break

        if not progressed:
            raise RuntimeError(
                "Unable to complete proportional allocation"
            )

    return allocation


def main() -> int:
    args = parse_args()
    rows = load_jsonl(args.input)

    if len(rows) != 2360:
        raise SystemExit(
            f"Expected 2,360 rows, found {len(rows):,}"
        )

    random_generator = random.Random(args.seed)
    sampled = []

    for tier, target in TARGETS.items():
        population = [
            row for row in rows
            if row.get("operational_tier") == tier
        ]

        if not population:
            raise SystemExit(
                f"No rows found for tier {tier}"
            )

        groups: dict[
            tuple[str, ...],
            list[dict[str, Any]],
        ] = defaultdict(list)

        for row in population:
            groups[stratum(row)].append(row)

        allocation = proportional_allocation(
            groups,
            min(target, len(population)),
        )

        tier_sample = []

        for key, group_rows in groups.items():
            ordered = list(group_rows)
            random_generator.shuffle(ordered)

            tier_sample.extend(
                ordered[:allocation[key]]
            )

        random_generator.shuffle(tier_sample)

        if len(tier_sample) != min(
            target,
            len(population),
        ):
            raise SystemExit(
                f"Tier {tier}: expected "
                f"{min(target, len(population))} sampled rows, "
                f"found {len(tier_sample)}"
            )

        for position, row in enumerate(
            tier_sample,
            start=1,
        ):
            output = dict(row)
            output["validation_sample_tier_position"] = position
            output["validation_sample_stratum"] = "|".join(
                stratum(row)
            )
            sampled.append(output)

    expected = sum(
        min(
            target,
            sum(
                row.get("operational_tier") == tier
                for row in rows
            ),
        )
        for tier, target in TARGETS.items()
    )

    if len(sampled) != expected:
        raise SystemExit(
            f"Expected {expected} sampled rows, "
            f"found {len(sampled)}"
        )

    sampled.sort(
        key=lambda row: (
            row["operational_tier"],
            row["validation_sample_tier_position"],
        )
    )

    args.output_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    jsonl_path = (
        args.output_dir
        / "medk_representative_2360_validation_sample.jsonl"
    )

    csv_path = (
        args.output_dir
        / "medk_representative_2360_validation_sample.csv"
    )

    with jsonl_path.open("w", encoding="utf-8") as handle:
        for row in sampled:
            handle.write(
                json.dumps(
                    row,
                    ensure_ascii=False,
                    separators=(",", ":"),
                )
                + "\n"
            )

    fieldnames = [
        "pzn",
        "product_name",
        "assessment_cohort",
        "operational_tier",
        "baseline_top_decision",
        "baseline_top_gcn",
        "hybrid_top_decision",
        "hybrid_top_gcn",
        "hybrid_changed_top",
        "llm_review_id",
        "llm_judgement",
        "llm_confidence",
        "llm_requires_human_review",
        "llm_selected_gcn",
        "llm_selected_candidate_origin",
        "llm_agrees_with_baseline_top",
        "llm_agrees_with_hybrid_top",
        "validation_sample_stratum",
        "reviewer_ingredient_check",
        "reviewer_strength_check",
        "reviewer_dose_form_check",
        "reviewer_route_check",
        "reviewer_overall_conclusion",
        "reviewer_confidence",
        "reviewer_notes",
    ]

    with csv_path.open(
        "w",
        encoding="utf-8-sig",
        newline="",
    ) as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=fieldnames,
            extrasaction="ignore",
        )
        writer.writeheader()

        for row in sampled:
            writer.writerow(row)

    print(f"Population: {len(rows):,}")
    print(f"Sample:     {len(sampled):,}")

    print("\nSample by tier:")
    for tier, target in TARGETS.items():
        count = sum(
            row["operational_tier"] == tier
            for row in sampled
        )
        print(f"  {tier}: {count:,}")

    print(f"\nJSONL: {jsonl_path}")
    print(f"CSV:   {csv_path}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
