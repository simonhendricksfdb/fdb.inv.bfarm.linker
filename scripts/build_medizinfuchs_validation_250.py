#!/usr/bin/env python3

from __future__ import annotations

import json
import random
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any


SOURCE_FILE = Path(
    "output/medknowledge_pack_matching/"
    "medk_2360_pack_evidence_cohorts.jsonl"
)

PILOT_FILE = Path(
    "output/shop_apotheke_pack_lookup/"
    "shop_apotheke_pilot_48.jsonl"
)

OUTPUT_FILE = Path(
    "output/shop_apotheke_pack_lookup/"
    "medizinfuchs_validation_250.jsonl"
)

SUMMARY_FILE = Path(
    "output/shop_apotheke_pack_lookup/"
    "medizinfuchs_validation_250_summary.json"
)

RANDOM_SEED = 20260805
TARGET_SIZE = 250


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    rows = []

    with path.open(encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                rows.append(json.loads(line))

    return rows


def normalise_pzn(value: Any) -> str:
    return str(value or "").zfill(8)


def classify_form(source_form: str | None) -> str:
    text = (source_form or "").lower()

    if re.search(
        r"tablette|kapsel|dragee|schmelztablette|"
        r"lutschtablette|kaudragee",
        text,
    ):
        return "SOLID_ORAL"

    if re.search(
        r"injektion|infusion|parenter|fertigspritze|"
        r"ampulle|patrone|pen",
        text,
    ):
        return "INJECTION_INFUSION"

    if re.search(
        r"lösung zum einnehmen|suspension zum einnehmen|"
        r"saft|sirup|tropfen zum einnehmen|granulat zur "
        r"herstellung einer suspension|pulver zur herstellung "
        r"einer lösung zum einnehmen",
        text,
    ):
        return "ORAL_LIQUID_OR_RECONSTITUTED"

    if re.search(
        r"inhalation|inhalator|dosieraerosol|vernebler",
        text,
    ):
        return "INHALATION_DEVICE"

    if re.search(
        r"pflaster|transdermal",
        text,
    ):
        return "TRANSDERMAL"

    if re.search(
        r"augentropfen|nasenspray|ohrentropfen|"
        r"nasentropfen|ophthalm",
        text,
    ):
        return "EYE_NOSE_EAR"

    if re.search(
        r"\bcreme\b|\bsalbe\b|\bgel\b|\bpaste\b|"
        r"lösung zur anwendung auf der haut|\bschaum\b",
        text,
    ):
        return "TOPICAL"

    if re.search(
        r"zäpfchen|suppositor",
        text,
    ):
        return "RECTAL_VAGINAL"

    if re.search(
        r"mischung|kombipack|kombinationspack",
        text,
    ):
        return "MULTIPART_OR_COMBINATION"

    return "OTHER"


def presentation_band(count: Any) -> str:
    try:
        value = int(count)
    except (TypeError, ValueError):
        return "UNKNOWN"

    if value <= 3:
        return "LOW_2_3"

    if value <= 10:
        return "MEDIUM_4_10"

    return "HIGH_11_PLUS"


def sample_without_replacement(
    rows: list[dict[str, Any]],
    number: int,
    rng: random.Random,
) -> list[dict[str, Any]]:
    if number <= 0:
        return []

    if len(rows) <= number:
        return list(rows)

    return rng.sample(rows, number)


def main() -> None:
    rng = random.Random(RANDOM_SEED)

    rows = read_jsonl(SOURCE_FILE)
    pilot_pzns = {
        normalise_pzn(row.get("pzn"))
        for row in read_jsonl(PILOT_FILE)
    }

    eligible = []

    for row in rows:
        pzn = normalise_pzn(row.get("pzn"))
        presentation_count = int(
            row.get("amice_presentation_count") or 0
        )

        if pzn in pilot_pzns:
            continue

        # The validation is testing selection among multiple AMIce
        # presentations. Sole-presentation cases are handled separately.
        if presentation_count <= 1:
            continue

        enriched = {
            **row,
            "validation_form_group": classify_form(
                row.get("source_form")
            ),
            "validation_presentation_band": (
                presentation_band(presentation_count)
            ),
        }

        eligible.append(enriched)

    # Target form mix. Deliberately oversample difficult non-solid forms.
    form_targets = {
        "SOLID_ORAL": 80,
        "INJECTION_INFUSION": 55,
        "ORAL_LIQUID_OR_RECONSTITUTED": 25,
        "INHALATION_DEVICE": 15,
        "TRANSDERMAL": 10,
        "EYE_NOSE_EAR": 15,
        "TOPICAL": 15,
        "RECTAL_VAGINAL": 5,
        "MULTIPART_OR_COMBINATION": 10,
        "OTHER": 20,
    }

    selected: list[dict[str, Any]] = []
    selected_pzns: set[str] = set()

    by_form: dict[str, list[dict[str, Any]]] = defaultdict(list)

    for row in eligible:
        by_form[row["validation_form_group"]].append(row)

    for form_group, target in form_targets.items():
        candidates = by_form.get(form_group, [])

        chosen = sample_without_replacement(
            candidates,
            target,
            rng,
        )

        for row in chosen:
            pzn = normalise_pzn(row.get("pzn"))

            if pzn not in selected_pzns:
                selected.append(row)
                selected_pzns.add(pzn)

    # Fill any shortfall while balancing evidence cohorts and
    # presentation-count bands.
    remaining = [
        row
        for row in eligible
        if normalise_pzn(row.get("pzn"))
        not in selected_pzns
    ]

    rng.shuffle(remaining)

    cohort_counts = Counter(
        row.get("pack_evidence_cohort")
        for row in selected
    )

    band_counts = Counter(
        row.get("validation_presentation_band")
        for row in selected
    )

    cohort_targets = {
        "NO_PZN_SPECIFIC_PACK_EVIDENCE": 150,
        "STRUCTURED_EVIDENCE_ONLY": 60,
        "DESCRIPTION_EVIDENCE_ONLY": 30,
        "STRUCTURED_AND_DESCRIPTION_EVIDENCE": 10,
    }

    band_targets = {
        "LOW_2_3": 80,
        "MEDIUM_4_10": 100,
        "HIGH_11_PLUS": 70,
    }

    def need_score(row: dict[str, Any]) -> tuple[int, int, int]:
        cohort = row.get("pack_evidence_cohort")
        band = row.get("validation_presentation_band")

        cohort_need = max(
            0,
            cohort_targets.get(cohort, 0)
            - cohort_counts[cohort],
        )

        band_need = max(
            0,
            band_targets.get(band, 0)
            - band_counts[band],
        )

        high_count_bonus = int(
            int(row.get("amice_presentation_count") or 0)
            >= 20
        )

        return (
            cohort_need,
            band_need,
            high_count_bonus,
        )

    remaining.sort(
        key=need_score,
        reverse=True,
    )

    for row in remaining:
        if len(selected) >= TARGET_SIZE:
            break

        pzn = normalise_pzn(row.get("pzn"))

        if pzn in selected_pzns:
            continue

        selected.append(row)
        selected_pzns.add(pzn)

        cohort_counts[
            row.get("pack_evidence_cohort")
        ] += 1

        band_counts[
            row.get("validation_presentation_band")
        ] += 1

    if len(selected) != TARGET_SIZE:
        raise RuntimeError(
            f"Expected {TARGET_SIZE} records, "
            f"selected {len(selected)}."
        )

    # Stable output order.
    selected.sort(
        key=lambda row: normalise_pzn(row.get("pzn"))
    )

    OUTPUT_FILE.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    with OUTPUT_FILE.open(
        "w",
        encoding="utf-8",
    ) as handle:
        for row in selected:
            handle.write(
                json.dumps(
                    row,
                    ensure_ascii=False,
                )
                + "\n"
            )

    summary = {
        "random_seed": RANDOM_SEED,
        "target_size": TARGET_SIZE,
        "eligible_population_size": len(eligible),
        "excluded_pilot_pzn_count": len(pilot_pzns),
        "form_groups": dict(Counter(
            row["validation_form_group"]
            for row in selected
        )),
        "presentation_bands": dict(Counter(
            row["validation_presentation_band"]
            for row in selected
        )),
        "evidence_cohorts": dict(Counter(
            row.get("pack_evidence_cohort")
            for row in selected
        )),
        "presentation_count": {
            "minimum": min(
                int(row["amice_presentation_count"])
                for row in selected
            ),
            "maximum": max(
                int(row["amice_presentation_count"])
                for row in selected
            ),
        },
    }

    SUMMARY_FILE.write_text(
        json.dumps(
            summary,
            indent=2,
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )

    print(f"Eligible population: {len(eligible)}")
    print(f"Selected: {len(selected)}")
    print()

    print("Form groups:")
    for value, count in Counter(
        row["validation_form_group"]
        for row in selected
    ).most_common():
        print(f"{count:4d}  {value}")

    print("\nPresentation bands:")
    for value, count in Counter(
        row["validation_presentation_band"]
        for row in selected
    ).most_common():
        print(f"{count:4d}  {value}")

    print("\nEvidence cohorts:")
    for value, count in Counter(
        row.get("pack_evidence_cohort")
        for row in selected
    ).most_common():
        print(f"{count:4d}  {value}")

    print()
    print(f"Wrote: {OUTPUT_FILE}")
    print(f"Wrote: {SUMMARY_FILE}")


if __name__ == "__main__":
    main()
