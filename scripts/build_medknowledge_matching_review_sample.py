from __future__ import annotations

import json
import random
import re
from collections import Counter
from pathlib import Path
from typing import Any


SOURCE = Path(
    "output/medknowledge_mapping/development/"
    "medk_development_1161_source_features.jsonl"
)

OUTPUT_DIR = Path(
    "output/medknowledge_mapping/development/review_sample"
)

OUTPUT_JSONL = (
    OUTPUT_DIR
    / "medk_matching_review_sample_100.jsonl"
)

OUTPUT_SUMMARY = (
    OUTPUT_DIR
    / "medk_matching_review_sample_100_summary.json"
)

RANDOM_SEED = 20260724


BOTANICAL_TERMS = {
    "wurzel",
    "wurzelstock",
    "blatt",
    "blätter",
    "kraut",
    "frucht",
    "früchte",
    "samen",
    "rinde",
    "blüte",
    "blüten",
    "extrakt",
    "extract",
    "tinktur",
    "destillat",
    "pflanze",
    "öl",
    "oil",
}

HOMOEOPATHIC_TERMS = {
    "pot.-angaben",
    "potenz",
    "homöopath",
    "homoeopath",
    "d1",
    "d2",
    "d3",
    "d4",
    "d6",
    "d12",
    "c30",
    "urtinktur",
}

UNUSUAL_FORM_TERMS = {
    "implantat",
    "implant",
    "intrauterin",
    "inhalation",
    "transdermal",
    "pflaster",
    "suppositor",
    "zäpfchen",
    "vaginal",
    "ophthalm",
    "augentropfen",
    "ohrentropfen",
    "nasal",
    "infusion",
    "injektion",
    "injection",
    "depot",
    "retard",
    "modified release",
    "extended release",
    "prolonged release",
}


def normalise(value: Any) -> str:
    if value is None:
        return ""

    text = str(value).casefold()
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def contains_term(
    values: list[str],
    terms: set[str],
) -> bool:
    text = " | ".join(
        normalise(value)
        for value in values
    )

    return any(
        term in text
        for term in terms
    )


def classify(record: dict[str, Any]) -> set[str]:
    categories: set[str] = set()

    ingredient_count = int(
        record.get("ingredient_count")
        or 0
    )

    all_strengths = bool(
        record.get("all_strengths_available")
    )

    any_strength = bool(
        record.get("any_strength_available")
    )

    ingredient_names = (
        record.get("ingredient_names")
        or []
    )

    declared_strength_texts = [
        item.get("strength_text") or ""
        for item in (
            record.get("declared_strengths")
            or []
        )
    ]

    dose_forms = (
        record.get("dose_forms")
        or []
    )

    routes = (
        record.get("routes")
        or []
    )

    product_name = (
        record.get("product_name")
        or ""
    )

    if ingredient_count == 1 and all_strengths:
        categories.add(
            "SINGLE_INGREDIENT_WITH_STRENGTH"
        )

    if ingredient_count > 1 and all_strengths:
        categories.add(
            "MULTI_INGREDIENT_WITH_STRENGTH"
        )

    if not any_strength:
        categories.add(
            "NO_STRUCTURED_STRENGTH"
        )

    botanical_values = (
        ingredient_names
        + declared_strength_texts
        + [product_name]
    )

    if contains_term(
        botanical_values,
        BOTANICAL_TERMS,
    ):
        categories.add(
            "BOTANICAL_OR_HERBAL"
        )

    homoeopathic_values = (
        ingredient_names
        + declared_strength_texts
        + [product_name]
    )

    if contains_term(
        homoeopathic_values,
        HOMOEOPATHIC_TERMS,
    ):
        categories.add(
            "HOMOEOPATHIC_OR_POTENTISED"
        )

    form_route_values = (
        dose_forms
        + routes
        + [product_name]
    )

    if contains_term(
        form_route_values,
        UNUSUAL_FORM_TERMS,
    ):
        categories.add(
            "UNUSUAL_FORM_OR_ROUTE"
        )

    if ingredient_count >= 5:
        categories.add(
            "COMPLEX_MIXTURE"
        )

    return categories


def select_from_bucket(
    bucket_name: str,
    requested: int,
    records: list[dict[str, Any]],
    selected_pzns: set[str],
    rng: random.Random,
) -> list[dict[str, Any]]:
    available = [
        record
        for record in records
        if bucket_name
        in record["_review_categories"]
        and record["pzn"]
        not in selected_pzns
    ]

    rng.shuffle(available)

    chosen = available[:requested]

    for record in chosen:
        selected_pzns.add(
            record["pzn"]
        )

    return chosen


def main() -> int:
    if not SOURCE.exists():
        raise SystemExit(
            f"Missing source file: {SOURCE}"
        )

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    records = [
        json.loads(line)
        for line in SOURCE.read_text(
            encoding="utf-8"
        ).splitlines()
        if line.strip()
    ]

    if len(records) != 1161:
        raise SystemExit(
            f"Expected 1,161 records, "
            f"found {len(records):,}."
        )

    for record in records:
        record["_review_categories"] = sorted(
            classify(record)
        )

    rng = random.Random(
        RANDOM_SEED
    )

    selected: list[dict[str, Any]] = []
    selected_pzns: set[str] = set()

    plan = [
        (
            "SINGLE_INGREDIENT_WITH_STRENGTH",
            40,
        ),
        (
            "MULTI_INGREDIENT_WITH_STRENGTH",
            20,
        ),
        (
            "NO_STRUCTURED_STRENGTH",
            15,
        ),
        (
            "BOTANICAL_OR_HERBAL",
            10,
        ),
        (
            "HOMOEOPATHIC_OR_POTENTISED",
            5,
        ),
        (
            "UNUSUAL_FORM_OR_ROUTE",
            10,
        ),
    ]

    actual_by_primary_bucket: Counter[str] = (
        Counter()
    )

    for bucket_name, requested in plan:
        chosen = select_from_bucket(
            bucket_name=bucket_name,
            requested=requested,
            records=records,
            selected_pzns=selected_pzns,
            rng=rng,
        )

        for record in chosen:
            record[
                "_review_primary_bucket"
            ] = bucket_name

        selected.extend(chosen)

        actual_by_primary_bucket[
            bucket_name
        ] += len(chosen)

    if len(selected) < 100:
        remaining = [
            record
            for record in records
            if record["pzn"]
            not in selected_pzns
        ]

        rng.shuffle(remaining)

        needed = 100 - len(selected)

        for record in remaining[:needed]:
            record[
                "_review_primary_bucket"
            ] = "GENERAL_FALLBACK"

        selected.extend(
            remaining[:needed]
        )

        actual_by_primary_bucket[
            "GENERAL_FALLBACK"
        ] += needed

    if len(selected) != 100:
        raise SystemExit(
            f"Expected 100 selected records, "
            f"found {len(selected):,}."
        )

    if len(
        {
            record["pzn"]
            for record in selected
        }
    ) != 100:
        raise SystemExit(
            "Selected PZNs are not unique."
        )

    selected = sorted(
        selected,
        key=lambda record: (
            record[
                "_review_primary_bucket"
            ],
            record["pzn"],
        ),
    )

    with OUTPUT_JSONL.open(
        "w",
        encoding="utf-8",
    ) as handle:
        for record in selected:
            handle.write(
                json.dumps(
                    record,
                    ensure_ascii=False,
                )
                + "\n"
            )

    all_category_counts = Counter()

    for record in selected:
        all_category_counts.update(
            record[
                "_review_categories"
            ]
        )

    summary = {
        "random_seed": RANDOM_SEED,
        "source_records": len(records),
        "selected_records": len(selected),
        "unique_pzns": len(
            {
                record["pzn"]
                for record in selected
            }
        ),
        "requested_plan": {
            key: value
            for key, value in plan
        },
        "actual_primary_buckets": dict(
            actual_by_primary_bucket
        ),
        "all_category_counts": dict(
            sorted(
                all_category_counts.items()
            )
        ),
        "output": str(
            OUTPUT_JSONL
        ),
    }

    OUTPUT_SUMMARY.write_text(
        json.dumps(
            summary,
            indent=2,
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )

    print(
        "=== MEDKNOWLEDGE MATCHING "
        "REVIEW SAMPLE ==="
    )
    print(
        f"Source records:       "
        f"{len(records):,}"
    )
    print(
        f"Selected records:     "
        f"{len(selected):,}"
    )
    print(
        f"Unique PZNs:          "
        f"{summary['unique_pzns']:,}"
    )

    print()
    print("=== PRIMARY BUCKETS ===")

    for bucket, count in (
        actual_by_primary_bucket.items()
    ):
        print(
            f"{bucket:<42} "
            f"{count:>4,}"
        )

    print()
    print("=== ALL CATEGORY FLAGS ===")

    for category, count in sorted(
        all_category_counts.items()
    ):
        print(
            f"{category:<42} "
            f"{count:>4,}"
        )

    print()
    print(f"Sample:  {OUTPUT_JSONL}")
    print(f"Summary: {OUTPUT_SUMMARY}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
