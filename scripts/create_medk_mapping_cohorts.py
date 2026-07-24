from __future__ import annotations

import argparse
import csv
import json
import math
import random
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Iterable


DEFAULT_RANDOM_SEED = 20260723
DEFAULT_CHALLENGE_SIZE = 400
DEFAULT_LOCKED_SIZE = 1600
DEFAULT_BATCH_SIZE = 5


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Create reproducible MedKnowledge mapping cohorts from "
            "the exported BfArM production batches."
        )
    )

    parser.add_argument(
        "--input-dir",
        type=Path,
        required=True,
        help="Directory containing production bfarm_batch_*.json files.",
    )

    parser.add_argument(
        "--existing-manifest",
        type=Path,
        required=True,
        help=(
            "Submission manifest identifying the existing enriched "
            "development records."
        ),
    )

    parser.add_argument(
        "--output-dir",
        type=Path,
        required=True,
    )

    parser.add_argument(
        "--challenge-size",
        type=int,
        default=DEFAULT_CHALLENGE_SIZE,
    )

    parser.add_argument(
        "--locked-size",
        type=int,
        default=DEFAULT_LOCKED_SIZE,
    )

    parser.add_argument(
        "--batch-size",
        type=int,
        default=DEFAULT_BATCH_SIZE,
    )

    parser.add_argument(
        "--random-seed",
        type=int,
        default=DEFAULT_RANDOM_SEED,
    )

    return parser.parse_args()


def clean_text(value: Any) -> str:
    return " ".join(
        str(value or "").strip().split()
    )


def record_pzn(record: dict[str, Any]) -> str:
    return clean_text(record.get("pzn"))


def pharmaceutical_products(
    record: dict[str, Any],
) -> list[dict[str, Any]]:
    value = record.get(
        "source_pharmaceutical_products",
        [],
    )

    return value if isinstance(value, list) else []


def substances(
    record: dict[str, Any],
) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []

    for product in pharmaceutical_products(record):
        product_substances = product.get(
            "substances",
            [],
        )

        if isinstance(product_substances, list):
            result.extend(
                item
                for item in product_substances
                if isinstance(item, dict)
            )

    return result


def ingredient_names(
    record: dict[str, Any],
) -> list[str]:
    return [
        clean_text(item.get("name"))
        for item in substances(record)
        if clean_text(item.get("name"))
    ]


def strength_values(
    record: dict[str, Any],
) -> list[str]:
    return [
        clean_text(item.get("strength"))
        for item in substances(record)
        if clean_text(item.get("strength"))
    ]


def ingredient_bucket(count: int) -> str:
    if count == 0:
        return "0"
    if count == 1:
        return "1"
    if count == 2:
        return "2"
    return "3_PLUS"


def strength_pattern(
    strengths: list[str],
) -> str:
    if not strengths:
        return "NO_STRENGTH"

    combined = " | ".join(strengths)

    if re.search(
        r"\b(?:C|D|LM|Q)\s*\d+\b",
        combined,
        flags=re.IGNORECASE,
    ):
        return "HOMEOPATHIC_DILUTION"

    if "/" in combined:
        return "RATIO_OR_CONCENTRATION"

    if "%" in combined:
        return "PERCENT"

    if re.search(r"\d", combined):
        return "NUMERIC_STRENGTH"

    return "OTHER_STRENGTH"


def form_family(
    record: dict[str, Any],
) -> str:
    form = clean_text(
        record.get("source_form")
    ).casefold()

    name = clean_text(
        record.get("source_name")
    ).casefold()

    text = f"{form} {name}"

    if any(
        token in text
        for token in (
            "dilution",
            "verdünnung",
            "urtinktur",
            "streukügelchen",
            "globuli",
        )
    ):
        return "HOMEOPATHIC_OR_DILUTION"

    if any(
        token in text
        for token in (
            "injekt",
            "infusion",
            "fertigspritze",
            "fertigpen",
            "durchstechflasche",
        )
    ):
        return "PARENTERAL"

    if any(
        token in text
        for token in (
            "inhal",
            "druckgas",
            "vernebler",
        )
    ):
        return "INHALATION"

    if any(
        token in text
        for token in (
            "transdermal",
            "pflaster",
        )
    ):
        return "TRANSDERMAL"

    if any(
        token in text
        for token in (
            "augentropfen",
            "augen",
            "ophthalm",
        )
    ):
        return "OPHTHALMIC"

    if any(
        token in text
        for token in (
            "ohrentropfen",
            "ohr",
            "otic",
        )
    ):
        return "OTIC"

    if any(
        token in text
        for token in (
            "nasenspray",
            "nasentropfen",
            "nasal",
        )
    ):
        return "NASAL"

    if any(
        token in text
        for token in (
            "creme",
            "salbe",
            "gel",
            "kutane",
            "haut",
            "shampoo",
        )
    ):
        return "TOPICAL"

    if any(
        token in text
        for token in (
            "zäpfchen",
            "rektal",
            "vaginal",
            "ovula",
        )
    ):
        return "RECTAL_OR_VAGINAL"

    if any(
        token in text
        for token in (
            "lösung zum einnehmen",
            "suspension zum einnehmen",
            "sirup",
            "tropfen zum einnehmen",
            "orale lösung",
        )
    ):
        return "ORAL_LIQUID"

    if any(
        token in text
        for token in (
            "tablette",
            "kapsel",
            "dragee",
            "granulat",
            "pulver zum einnehmen",
        )
    ):
        return "ORAL_SOLID"

    return "OTHER"


def challenge_categories(
    record: dict[str, Any],
) -> list[str]:
    categories: list[str] = []

    forms = form_family(record)
    ingredients = ingredient_names(record)
    strengths = strength_values(record)
    pattern = strength_pattern(strengths)

    product_count = len(
        pharmaceutical_products(record)
    )

    ingredient_count = len(ingredients)

    name_text = clean_text(
        record.get("source_name")
    ).casefold()

    form_text = clean_text(
        record.get("source_form")
    ).casefold()

    combined_text = (
        f"{name_text} {form_text} "
        f"{' '.join(ingredients).casefold()}"
    )

    if product_count > 1:
        categories.append(
            "MULTIPLE_PHARMACEUTICAL_PRODUCTS"
        )

    if ingredient_count >= 3:
        categories.append(
            "THREE_OR_MORE_INGREDIENTS"
        )

    if pattern == "RATIO_OR_CONCENTRATION":
        categories.append(
            "RATIO_OR_CONCENTRATION_STRENGTH"
        )

    if forms == "PARENTERAL":
        categories.append("PARENTERAL")

    if forms == "INHALATION":
        categories.append("INHALATION")

    if forms in {
        "TOPICAL",
        "OPHTHALMIC",
        "OTIC",
        "NASAL",
        "TRANSDERMAL",
    }:
        categories.append(
            "NON_ORAL_LOCAL_OR_TRANSDERMAL"
        )

    if any(
        token in combined_text
        for token in (
            "retard",
            "magensaftresistent",
            "verzögerte freisetzung",
            "modified release",
        )
    ):
        categories.append(
            "MODIFIED_OR_DELAYED_RELEASE"
        )

    if any(
        token in combined_text
        for token in (
            "insulin",
            "impfstoff",
            "vakzin",
            "vaccin",
            "immunglobulin",
            "monoklonal",
            "mab ",
        )
    ):
        categories.append(
            "BIOLOGICAL_VACCINE_OR_INSULIN"
        )

    if (
        forms == "HOMEOPATHIC_OR_DILUTION"
        or pattern == "HOMEOPATHIC_DILUTION"
    ):
        categories.append(
            "HOMEOPATHIC_OR_DILUTION"
        )

    if pattern in {
        "NO_STRENGTH",
        "OTHER_STRENGTH",
        "PERCENT",
    }:
        categories.append(
            "MISSING_OR_UNUSUAL_STRENGTH"
        )

    return categories


def challenge_score(
    record: dict[str, Any],
) -> int:
    categories = challenge_categories(record)

    score = len(categories) * 10

    ingredient_count = len(
        ingredient_names(record)
    )

    product_count = len(
        pharmaceutical_products(record)
    )

    score += min(ingredient_count, 10)
    score += min(product_count - 1, 5) * 3

    return score


def load_all_records(
    input_dir: Path,
) -> tuple[
    list[dict[str, Any]],
    str,
    str | None,
]:
    records: list[dict[str, Any]] = []
    source_snapshot: str | None = None
    festbetraege_snapshot: str | None = None

    files = sorted(
        input_dir.glob("bfarm_batch_*.json")
    )

    if not files:
        raise RuntimeError(
            f"No bfarm_batch_*.json files found in {input_dir}."
        )

    for path in files:
        payload = json.loads(
            path.read_text(encoding="utf-8")
        )

        current_source_snapshot = clean_text(
            payload.get("source_snapshot")
        )

        current_festbetraege_snapshot = clean_text(
            payload.get("festbetraege_snapshot")
        )

        if source_snapshot is None:
            source_snapshot = current_source_snapshot

        elif current_source_snapshot != source_snapshot:
            raise RuntimeError(
                "Production batches contain more than one "
                "source snapshot."
            )

        if festbetraege_snapshot is None:
            festbetraege_snapshot = (
                current_festbetraege_snapshot
                or None
            )

        elif (
            current_festbetraege_snapshot
            and current_festbetraege_snapshot
            != festbetraege_snapshot
        ):
            raise RuntimeError(
                "Production batches contain more than one "
                "Festbeträge snapshot."
            )

        batch_records = payload.get("records", [])

        if not isinstance(batch_records, list):
            raise RuntimeError(
                f"Invalid records value in {path}."
            )

        records.extend(
            item
            for item in batch_records
            if isinstance(item, dict)
        )

    pzns = [
        record_pzn(record)
        for record in records
    ]

    if any(not pzn for pzn in pzns):
        raise RuntimeError(
            "At least one production record has no PZN."
        )

    if len(set(pzns)) != len(pzns):
        raise RuntimeError(
            "Production input contains duplicate PZNs."
        )

    return (
        records,
        source_snapshot or "",
        festbetraege_snapshot,
    )


def load_existing_records(
    manifest_path: Path,
) -> list[dict[str, Any]]:
    entries = [
        json.loads(line)
        for line in manifest_path.read_text(
            encoding="utf-8"
        ).splitlines()
        if line.strip()
    ]

    records: list[dict[str, Any]] = []

    for entry in entries:
        batch_file = Path(
            entry["batch_file"]
        )

        payload = json.loads(
            batch_file.read_text(
                encoding="utf-8"
            )
        )

        records.extend(
            item
            for item in payload.get(
                "records",
                [],
            )
            if isinstance(item, dict)
        )

    pzns = [
        record_pzn(record)
        for record in records
    ]

    if len(set(pzns)) != len(pzns):
        raise RuntimeError(
            "Existing development manifest contains "
            "duplicate PZNs."
        )

    return records


def select_challenge_records(
    candidates: list[dict[str, Any]],
    size: int,
    rng: random.Random,
) -> list[dict[str, Any]]:
    category_order = [
        "MULTIPLE_PHARMACEUTICAL_PRODUCTS",
        "THREE_OR_MORE_INGREDIENTS",
        "RATIO_OR_CONCENTRATION_STRENGTH",
        "PARENTERAL",
        "INHALATION",
        "NON_ORAL_LOCAL_OR_TRANSDERMAL",
        "MODIFIED_OR_DELAYED_RELEASE",
        "BIOLOGICAL_VACCINE_OR_INSULIN",
        "HOMEOPATHIC_OR_DILUTION",
        "MISSING_OR_UNUSUAL_STRENGTH",
    ]

    target_per_category = math.ceil(
        size / len(category_order)
    )

    category_candidates: dict[
        str,
        list[dict[str, Any]],
    ] = {}

    for category in category_order:
        values = [
            record
            for record in candidates
            if category in challenge_categories(record)
        ]

        rng.shuffle(values)

        values.sort(
            key=challenge_score,
            reverse=True,
        )

        category_candidates[category] = values

    selected: list[dict[str, Any]] = []
    selected_pzns: set[str] = set()

    for category in category_order:
        selected_for_category = 0

        for record in category_candidates[category]:
            pzn = record_pzn(record)

            if pzn in selected_pzns:
                continue

            selected.append(record)
            selected_pzns.add(pzn)
            selected_for_category += 1

            if selected_for_category >= target_per_category:
                break

    if len(selected) < size:
        remaining = [
            record
            for record in candidates
            if record_pzn(record) not in selected_pzns
            and challenge_categories(record)
        ]

        rng.shuffle(remaining)

        remaining.sort(
            key=challenge_score,
            reverse=True,
        )

        for record in remaining:
            selected.append(record)
            selected_pzns.add(
                record_pzn(record)
            )

            if len(selected) >= size:
                break

    if len(selected) < size:
        raise RuntimeError(
            f"Could only select {len(selected)} challenge "
            f"records; requested {size}."
        )

    return selected[:size]


def locked_stratum(
    record: dict[str, Any],
) -> str:
    ingredient_count = len(
        ingredient_names(record)
    )

    return (
        f"{form_family(record)}"
        f"|INGREDIENTS_{ingredient_bucket(ingredient_count)}"
    )


def allocate_stratified_sample(
    strata: dict[str, list[dict[str, Any]]],
    sample_size: int,
) -> dict[str, int]:
    population_total = sum(
        len(records)
        for records in strata.values()
    )

    raw_allocations: dict[str, float] = {
        stratum: (
            len(records)
            / population_total
            * sample_size
        )
        for stratum, records in strata.items()
    }

    allocations: dict[str, int] = {
        stratum: min(
            len(strata[stratum]),
            math.floor(raw_value),
        )
        for stratum, raw_value in raw_allocations.items()
    }

    remaining = (
        sample_size
        - sum(allocations.values())
    )

    ranked = sorted(
        strata,
        key=lambda stratum: (
            raw_allocations[stratum]
            - allocations[stratum],
            len(strata[stratum]),
            stratum,
        ),
        reverse=True,
    )

    while remaining > 0:
        progressed = False

        for stratum in ranked:
            if allocations[stratum] >= len(
                strata[stratum]
            ):
                continue

            allocations[stratum] += 1
            remaining -= 1
            progressed = True

            if remaining == 0:
                break

        if not progressed:
            raise RuntimeError(
                "Could not complete locked sample allocation."
            )

    return allocations


def select_locked_records(
    candidates: list[dict[str, Any]],
    size: int,
    rng: random.Random,
) -> tuple[
    list[dict[str, Any]],
    dict[str, dict[str, float | int]],
]:
    strata: dict[
        str,
        list[dict[str, Any]],
    ] = defaultdict(list)

    for record in candidates:
        strata[
            locked_stratum(record)
        ].append(record)

    allocations = allocate_stratified_sample(
        strata,
        size,
    )

    selected: list[dict[str, Any]] = []
    metadata: dict[
        str,
        dict[str, float | int],
    ] = {}

    for stratum in sorted(strata):
        values = list(strata[stratum])
        rng.shuffle(values)

        sample_count = allocations[stratum]
        chosen = values[:sample_count]

        selected.extend(chosen)

        population_count = len(values)

        metadata[stratum] = {
            "population_count": population_count,
            "sample_count": sample_count,
            "sampling_fraction": (
                sample_count / population_count
                if population_count
                else 0.0
            ),
            "sampling_weight": (
                population_count / sample_count
                if sample_count
                else 0.0
            ),
        }

    rng.shuffle(selected)

    if len(selected) != size:
        raise RuntimeError(
            f"Locked sample contains {len(selected)} records; "
            f"expected {size}."
        )

    return selected, metadata


def audit_row(
    record: dict[str, Any],
    *,
    cohort: str,
    already_enriched: bool,
    random_seed: int,
    locked_metadata: dict[
        str,
        dict[str, float | int],
    ] | None = None,
) -> dict[str, Any]:
    ingredients = ingredient_names(record)
    strengths = strength_values(record)
    categories = challenge_categories(record)
    stratum = locked_stratum(record)

    stratum_metadata = (
        locked_metadata.get(stratum, {})
        if locked_metadata
        else {}
    )

    return {
        "cohort": cohort,
        "pzn": record_pzn(record),
        "source_row": record.get("source_row"),
        "source_name": clean_text(
            record.get("source_name")
        ),
        "source_form": clean_text(
            record.get("source_form")
        ),
        "source_form_id": clean_text(
            record.get("source_form_id")
        ),
        "form_family": form_family(record),
        "pharmaceutical_product_count": len(
            pharmaceutical_products(record)
        ),
        "ingredient_count": len(ingredients),
        "ingredient_names": " | ".join(ingredients),
        "strength_values": " | ".join(strengths),
        "strength_pattern": strength_pattern(
            strengths
        ),
        "challenge_categories": " | ".join(
            categories
        ),
        "challenge_score": challenge_score(record),
        "locked_stratum": (
            stratum
            if cohort == "LOCKED_EVALUATION"
            else ""
        ),
        "stratum_population_count": stratum_metadata.get(
            "population_count",
            "",
        ),
        "stratum_sample_count": stratum_metadata.get(
            "sample_count",
            "",
        ),
        "sampling_fraction": stratum_metadata.get(
            "sampling_fraction",
            "",
        ),
        "sampling_weight": stratum_metadata.get(
            "sampling_weight",
            "",
        ),
        "already_enriched": already_enriched,
        "random_seed": random_seed,
    }


def write_jsonl(
    path: Path,
    records: Iterable[dict[str, Any]],
) -> None:
    with path.open(
        "w",
        encoding="utf-8",
    ) as handle:
        for record in records:
            handle.write(
                json.dumps(
                    record,
                    ensure_ascii=False,
                    separators=(",", ":"),
                )
            )
            handle.write("\n")


def write_batches(
    output_dir: Path,
    records: list[dict[str, Any]],
    *,
    cohort_code: str,
    source_snapshot: str,
    festbetraege_snapshot: str | None,
    batch_size: int,
) -> int:
    output_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    batch_count = 0

    for offset in range(
        0,
        len(records),
        batch_size,
    ):
        batch_count += 1

        batch_records = records[
            offset : offset + batch_size
        ]

        batch_id = (
            f"{source_snapshot}-MEDK-"
            f"{cohort_code}-{batch_count:06d}"
        )

        payload = {
            "batch_id": batch_id,
            "source_snapshot": source_snapshot,
            "festbetraege_snapshot": (
                festbetraege_snapshot
            ),
            "records": batch_records,
        }

        path = (
            output_dir
            / f"bfarm_batch_{batch_id}.json"
        )

        path.write_text(
            json.dumps(
                payload,
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )

    return batch_count


def main() -> int:
    args = parse_args()

    if args.challenge_size <= 0:
        raise SystemExit(
            "--challenge-size must be greater than zero."
        )

    if args.locked_size <= 0:
        raise SystemExit(
            "--locked-size must be greater than zero."
        )

    if args.batch_size <= 0:
        raise SystemExit(
            "--batch-size must be greater than zero."
        )

    rng = random.Random(
        args.random_seed
    )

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

    all_by_pzn = {
        record_pzn(record): record
        for record in all_records
    }

    existing_pzns = {
        record_pzn(record)
        for record in existing_records
    }

    missing_existing = (
        existing_pzns
        - set(all_by_pzn)
    )

    if missing_existing:
        raise RuntimeError(
            "Existing development PZNs are missing from "
            f"the production population: "
            f"{sorted(missing_existing)[:10]}"
        )

    eligible = [
        record
        for record in all_records
        if record_pzn(record)
        not in existing_pzns
    ]

    challenge_records = (
        select_challenge_records(
            eligible,
            args.challenge_size,
            rng,
        )
    )

    challenge_pzns = {
        record_pzn(record)
        for record in challenge_records
    }

    locked_candidates = [
        record
        for record in eligible
        if record_pzn(record)
        not in challenge_pzns
    ]

    (
        locked_records,
        locked_metadata,
    ) = select_locked_records(
        locked_candidates,
        args.locked_size,
        rng,
    )

    locked_pzns = {
        record_pzn(record)
        for record in locked_records
    }

    if existing_pzns & challenge_pzns:
        raise RuntimeError(
            "Existing and challenge cohorts overlap."
        )

    if existing_pzns & locked_pzns:
        raise RuntimeError(
            "Existing and locked cohorts overlap."
        )

    if challenge_pzns & locked_pzns:
        raise RuntimeError(
            "Challenge and locked cohorts overlap."
        )

    args.output_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    write_jsonl(
        args.output_dir
        / "existing_development_1000.jsonl",
        existing_records,
    )

    write_jsonl(
        args.output_dir
        / "challenge_400.jsonl",
        challenge_records,
    )

    write_jsonl(
        args.output_dir
        / "locked_evaluation_1600.jsonl",
        locked_records,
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
        args.output_dir
        / "cohort_manifest.jsonl",
        combined_records,
    )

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

    csv_path = (
        args.output_dir
        / "cohort_manifest.csv"
    )

    with csv_path.open(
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

    challenge_batch_count = write_batches(
        args.output_dir
        / "challenge_batches",
        challenge_records,
        cohort_code="CHALLENGE",
        source_snapshot=source_snapshot,
        festbetraege_snapshot=(
            festbetraege_snapshot
        ),
        batch_size=args.batch_size,
    )

    locked_batch_count = write_batches(
        args.output_dir
        / "locked_evaluation_batches",
        locked_records,
        cohort_code="LOCKED",
        source_snapshot=source_snapshot,
        festbetraege_snapshot=(
            festbetraege_snapshot
        ),
        batch_size=args.batch_size,
    )

    summary = {
        "random_seed": args.random_seed,
        "source_snapshot": source_snapshot,
        "festbetraege_snapshot": (
            festbetraege_snapshot
        ),
        "source_population_count": len(
            all_records
        ),
        "existing_development_count": len(
            existing_records
        ),
        "challenge_count": len(
            challenge_records
        ),
        "locked_evaluation_count": len(
            locked_records
        ),
        "total_corpus_count": (
            len(existing_records)
            + len(challenge_records)
            + len(locked_records)
        ),
        "challenge_batch_count": (
            challenge_batch_count
        ),
        "locked_evaluation_batch_count": (
            locked_batch_count
        ),
        "challenge_category_counts": dict(
            Counter(
                category
                for record in challenge_records
                for category in challenge_categories(
                    record
                )
            )
        ),
        "challenge_form_family_counts": dict(
            Counter(
                form_family(record)
                for record in challenge_records
            )
        ),
        "locked_form_family_counts": dict(
            Counter(
                form_family(record)
                for record in locked_records
            )
        ),
        "locked_strata": locked_metadata,
        "cohort_overlap_count": len(
            (existing_pzns & challenge_pzns)
            | (existing_pzns & locked_pzns)
            | (challenge_pzns & locked_pzns)
        ),
    }

    (
        args.output_dir
        / "cohort_summary.json"
    ).write_text(
        json.dumps(
            summary,
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    print(
        f"Source population:       "
        f"{len(all_records):,}"
    )
    print(
        f"Existing development:    "
        f"{len(existing_records):,}"
    )
    print(
        f"Challenge:               "
        f"{len(challenge_records):,}"
    )
    print(
        f"Locked evaluation:       "
        f"{len(locked_records):,}"
    )
    print(
        f"Total corpus:            "
        f"{summary['total_corpus_count']:,}"
    )
    print(
        f"Challenge batches:       "
        f"{challenge_batch_count:,}"
    )
    print(
        f"Locked batches:          "
        f"{locked_batch_count:,}"
    )
    print(
        f"Cohort overlap:          "
        f"{summary['cohort_overlap_count']}"
    )
    print(
        f"Output directory:        "
        f"{args.output_dir}"
    )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
