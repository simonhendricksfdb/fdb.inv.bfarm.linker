#!/usr/bin/env python3

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


INPUT_FILE = Path(
    "output/medknowledge_pack_matching/"
    "medk_2360_pack_evidence_cohorts.jsonl"
)

OUTPUT_FILE = Path(
    "output/shop_apotheke_pack_lookup/"
    "shop_apotheke_pilot_48.jsonl"
)

NO_EVIDENCE_SAMPLE_SIZE = 30


def presentation_count(row: dict[str, Any]) -> int:
    return int(row.get("amice_presentation_count") or 0)


def main() -> None:
    description_only: list[dict[str, Any]] = []
    no_evidence: list[dict[str, Any]] = []

    with INPUT_FILE.open(encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue

            row = json.loads(line)

            if presentation_count(row) <= 1:
                continue

            cohort = row.get("pack_evidence_cohort")

            item = {
                "pzn": str(row.get("pzn") or "").zfill(8),
                "source_name": row.get("source_name"),
                "source_form": row.get("source_form"),
                "amice_presentation_count": presentation_count(row),
                "pack_evidence_cohort": cohort,
            }

            if cohort == "DESCRIPTION_EVIDENCE_ONLY":
                description_only.append(item)

            elif cohort == "NO_PZN_SPECIFIC_PACK_EVIDENCE":
                no_evidence.append(item)

    description_only.sort(key=lambda item: item["pzn"])

    # Prefer cases with more possible AMIce presentations, because these
    # provide a stronger test of whether the external pack size helps.
    no_evidence.sort(
        key=lambda item: (
            -item["amice_presentation_count"],
            item["pzn"],
        )
    )

    selected = (
        description_only
        + no_evidence[:NO_EVIDENCE_SAMPLE_SIZE]
    )

    OUTPUT_FILE.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    with OUTPUT_FILE.open("w", encoding="utf-8") as handle:
        for item in selected:
            handle.write(
                json.dumps(
                    item,
                    ensure_ascii=False,
                )
                + "\n"
            )

    print(f"Description-only cases: {len(description_only)}")
    print(
        "No-evidence cases selected:",
        min(NO_EVIDENCE_SAMPLE_SIZE, len(no_evidence)),
    )
    print(f"Total pilot records: {len(selected)}")
    print()
    print(f"Wrote: {OUTPUT_FILE}")


if __name__ == "__main__":
    main()
