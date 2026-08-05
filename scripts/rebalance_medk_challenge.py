from __future__ import annotations

import argparse
import csv
import json
import random
import shutil
from collections import Counter
from pathlib import Path
from typing import Any

from create_medk_mapping_cohorts import (
    audit_row,
    challenge_categories,
    challenge_score,
    form_family,
    load_all_records,
    load_existing_records,
    record_pzn,
    write_batches,
    write_jsonl,
)


DEFAULT_RANDOM_SEED = 20260723

FORM_TARGETS = {
    "PARENTERAL": 80,
    "ORAL_SOLID": 50,
    "HOMEOPATHIC_OR_DILUTION": 40,
    "INHALATION": 35,
    "ORAL_LIQUID": 35,
    "TOPICAL": 35,
    "OTHER": 35,
    "OPHTHALMIC": 25,
    "TRANSDERMAL": 20,
    "RECTAL_OR_VAGINAL": 20,
    "NASAL": 15,
    "OTIC": 10,
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Rebalance the MedKnowledge challenge cohort while "
            "leaving the locked evaluation cohort unchanged."
        )
    )

    parser.add_argument(
        "--input-dir",
        type=Path,
        required=True,
    )

    parser.add_argument(
        "--existing-manifest",
        type=Path,
        required=True,
    )

    parser.add_argument(
        "--cohort-dir",
        type=Path,
        required=True,
    )

    parser.add_argument(
        "--batch-size",
        type=int,
        default=5,
    )

    parser.add_argument(
        "--random-seed",
        type=int,
        default=DEFAULT_RANDOM_SEED,
    )

    return parser.parse_args()


def read_jsonl(
    path: Path,
) -> list[dict[str, Any]]:
    with path.open(
        encoding="utf-8",
    ) as handle:
        return [
            json.loads(line)
            for line in handle
            if line.strip()
        ]


def select_rebalanced_challenge(
    candidates: list[dict[str, Any]],
    *,
    random_seed: int,
) -> list[dict[str, Any]]:
    rng = random.Random(random_seed)

    selected: list[dict[str, Any]] = []
    selected_pzns: set[str] = set()

    for family, target in FORM_TARGETS.items():
        family_candidates = [
            record
            for record in candidates
            if form_family(record) == family
        ]

        rng.shuffle(family_candidates)

        family_candidates.sort(
            key=lambda record: (
                challenge_score(record),
                len(
                    challenge_categories(record)
                ),
            ),
            reverse=True,
        )

        chosen = []

        for record in family_candidates:
            pzn = record_pzn(record)

            if pzn in selected_pzns:
                continue

            chosen.append(record)
            selected.append(record)
            selected_pzns.add(pzn)

            if len(chosen) >= target:
                break

        if len(chosen) != target:
            raise RuntimeError(
                f"Could only select {len(chosen)} records "
                f"for {family}; required {target}."
            )

    expected_size = sum(
        FORM_TARGETS.values()
    )

    if len(selected) != expected_size:
        raise RuntimeError(
            f"Selected {len(selected)} records; "
            f"expected {expected_size}."
        )

    rng.shuffle(selected)

    return selected


def main() -> int:
    args = parse_args()

    (
        all_records,
        source_snapshot,
        festbetraege_snapshot,
    ) = load_all_records(
        args.input_dir
    )

    existing_records = load_existing_records(
        args.existing_manifest
    )

    locked_records = read_jsonl(
        args.cohort_dir
        / "locked_evaluation_1600.jsonl"
    )

    existing_pzns = {
        record_pzn(record)
        for record in existing_records
    }

    locked_pzns = {
        record_pzn(record)
        for record in locked_records
    }

    eligible = [
        record
        for record in all_records
        if record_pzn(record)
        not in existing_pzns
        and record_pzn(record)
        not in locked_pzns
    ]

    challenge_records = (
        select_rebalanced_challenge(
            eligible,
            random_seed=args.random_seed,
        )
    )

    challenge_pzns = {
        record_pzn(record)
        for record in challenge_records
    }

    if challenge_pzns & existing_pzns:
        raise RuntimeError(
            "Challenge cohort overlaps existing development."
        )

    if challenge_pzns & locked_pzns:
        raise RuntimeError(
            "Challenge cohort overlaps locked evaluation."
        )

    challenge_path = (
        args.cohort_dir
        / "challenge_400.jsonl"
    )

    write_jsonl(
        challenge_path,
        challenge_records,
    )

    challenge_batch_dir = (
        args.cohort_dir
        / "challenge_batches"
    )

    if challenge_batch_dir.exists():
        shutil.rmtree(
            challenge_batch_dir
        )

    batch_count = write_batches(
        challenge_batch_dir,
        challenge_records,
        cohort_code="CHALLENGE",
        source_snapshot=source_snapshot,
        festbetraege_snapshot=(
            festbetraege_snapshot
        ),
        batch_size=args.batch_size,
    )

    combined_records = [
        {
            "cohort": "EXISTING_DEVELOPMENT",
            "record": record,
        }
        for record in existing_records
    ] + [
        {
            "cohort": "CHALLENGE",
            "record": record,
        }
        for record in challenge_records
    ] + [
        {
            "cohort": "LOCKED_EVALUATION",
            "record": record,
        }
        for record in locked_records
    ]

    write_jsonl(
        args.cohort_dir
        / "cohort_manifest.jsonl",
        combined_records,
    )

    current_audit_path = (
        args.cohort_dir
        / "cohort_manifest.csv"
    )

    with current_audit_path.open(
        encoding="utf-8",
        newline="",
    ) as handle:
        current_rows = list(
            csv.DictReader(handle)
        )

    locked_metadata = {}

    for row in current_rows:
        if row.get("cohort") != (
            "LOCKED_EVALUATION"
        ):
            continue

        stratum = row.get(
            "locked_stratum",
            "",
        )

        if not stratum:
            continue

        locked_metadata[stratum] = {
            "population_count": int(
                row[
                    "stratum_population_count"
                ]
            ),
            "sample_count": int(
                row[
                    "stratum_sample_count"
                ]
            ),
            "sampling_fraction": float(
                row["sampling_fraction"]
            ),
            "sampling_weight": float(
                row["sampling_weight"]
            ),
        }

    audit_rows = [
        audit_row(
            record,
            cohort="EXISTING_DEVELOPMENT",
            already_enriched=True,
            random_seed=args.random_seed,
        )
        for record in existing_records
    ] + [
        audit_row(
            record,
            cohort="CHALLENGE",
            already_enriched=False,
            random_seed=args.random_seed,
        )
        for record in challenge_records
    ] + [
        audit_row(
            record,
            cohort="LOCKED_EVALUATION",
            already_enriched=False,
            random_seed=args.random_seed,
            locked_metadata=locked_metadata,
        )
        for record in locked_records
    ]

    with current_audit_path.open(
        "w",
        encoding="utf-8",
        newline="",
    ) as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=list(
                audit_rows[0]
            ),
        )

        writer.writeheader()
        writer.writerows(audit_rows)

    summary_path = (
        args.cohort_dir
        / "cohort_summary.json"
    )

    summary = json.loads(
        summary_path.read_text(
            encoding="utf-8"
        )
    )

    summary[
        "challenge_count"
    ] = len(challenge_records)

    summary[
        "challenge_batch_count"
    ] = batch_count

    summary[
        "challenge_selection_method"
    ] = (
        "EXPLICIT_FORM_FAMILY_TARGETS_"
        "WITHIN_FAMILY_CHALLENGE_SCORE"
    )

    summary[
        "challenge_form_family_targets"
    ] = FORM_TARGETS

    summary[
        "challenge_form_family_counts"
    ] = dict(
        Counter(
            form_family(record)
            for record in challenge_records
        )
    )

    summary[
        "challenge_category_counts"
    ] = dict(
        Counter(
            category
            for record in challenge_records
            for category in challenge_categories(
                record
            )
        )
    )

    summary[
        "cohort_overlap_count"
    ] = len(
        (existing_pzns & challenge_pzns)
        | (existing_pzns & locked_pzns)
        | (challenge_pzns & locked_pzns)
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

    print(
        f"Challenge records:      "
        f"{len(challenge_records):,}"
    )

    print(
        f"Challenge batches:      "
        f"{batch_count:,}"
    )

    print(
        f"Overlap with existing:  "
        f"{len(challenge_pzns & existing_pzns)}"
    )

    print(
        f"Overlap with locked:    "
        f"{len(challenge_pzns & locked_pzns)}"
    )

    print("\nForm-family distribution")

    counts = Counter(
        form_family(record)
        for record in challenge_records
    )

    for family, target in (
        FORM_TARGETS.items()
    ):
        print(
            f"{family:<32}"
            f"{counts[family]:>4}"
            f" / {target}"
        )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
