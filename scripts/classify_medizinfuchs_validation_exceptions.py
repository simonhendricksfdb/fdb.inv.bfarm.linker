#!/usr/bin/env python3

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any


INPUT_FILE = Path(
    "output/shop_apotheke_pack_lookup/"
    "medizinfuchs_validation_250_amice_classified.jsonl"
)

OUTPUT_FILE = Path(
    "output/shop_apotheke_pack_lookup/"
    "medizinfuchs_validation_250_exception_classification.jsonl"
)

SUMMARY_FILE = Path(
    "output/shop_apotheke_pack_lookup/"
    "medizinfuchs_validation_250_exception_summary.json"
)


def classify_exception(
    row: dict[str, Any],
) -> tuple[str, str]:
    resolution = row.get("resolution") or {}
    parsed = row.get("parsed_medizinfuchs_pack") or {}
    source_name = str(row.get("source_name") or "")
    source_form = str(row.get("source_form") or "").casefold()
    pack_text = str(
        (row.get("medizinfuchs") or {}).get(
            "package_size_text"
        )
        or ""
    )

    detail = resolution.get("resolution_detail")
    parse_status = parsed.get("parse_status")
    parsed_unit = parsed.get("quantity_unit")

    if (
        detail
        == "SALEABLE_COMBINATION_PACK_CONTENTS_UNRESOLVED"
    ):
        return (
            "COMBINATION_PACK_REVIEW",
            "Medizinfuchs identifies a saleable pack, but not "
            "the internal multipart contents needed to select "
            "an AMIce presentation.",
        )

    if parse_status == "UNPARSED":
        return (
            "PARSER_GAP",
            f"The Medizinfuchs pack text could not be parsed: "
            f"{pack_text!r}.",
        )

    # A physical strength reported as the package size is likely
    # extraction ambiguity rather than a genuine saleable-pack value.
    if (
        parsed_unit in {"mg", "g", "µg"}
        and (
            "injektions" in source_form
            or "infusions" in source_form
        )
        and " x " not in pack_text.casefold()
    ):
        return (
            "MEDIZINFUCHS_PACK_EXTRACTION_AMBIGUITY",
            "The extracted Medizinfuchs package value appears to "
            "be a medicinal strength rather than a saleable pack "
            "quantity.",
        )

    if (
        "pulver zur herstellung einer lösung"
        in source_form
        or "pulver zur herstellung einer suspension"
        in source_form
    ):
        return (
            "RECONSTITUTION_OR_MULTIPART_REPRESENTATION_GAP",
            "Medizinfuchs and AMIce describe different levels "
            "of the reconstituted or multipart pack structure.",
        )

    if (
        "inhalation" in source_form
        and parsed_unit == "unit"
    ):
        return (
            "DEVICE_OR_DOSE_COUNT_AMBIGUITY",
            "The retail pack count identifies a device but does "
            "not identify the AMIce dose-count presentation.",
        )

    candidates = row.get("candidate_matches") or []

    # Record arithmetic inconsistencies as the primary cause only
    # where a candidate otherwise agrees with the retrieved pack.
    relevant_arithmetic_conflicts = []

    for candidate in candidates:
        match = candidate.get("match") or {}
        matched_fields = set(
            match.get("matched_fields") or []
        )

        total = candidate.get("total_quantity")
        count = candidate.get("inner_container_count")
        per = candidate.get("quantity_per_inner_container")
        total_unit = candidate.get("quantity_unit")
        inner_unit = candidate.get("inner_quantity_unit")

        if (
            not matched_fields
            or total is None
            or count is None
            or per is None
            or total_unit != inner_unit
        ):
            continue

        try:
            expected = float(count) * float(per)
            actual = float(total)
        except (TypeError, ValueError):
            continue

        if abs(expected - actual) > 1e-6:
            relevant_arithmetic_conflicts.append(
                candidate.get("bfarm_pack_id")
            )

    if relevant_arithmetic_conflicts:
        return (
            "AMICE_SOURCE_DATA_CONFLICT",
            "A candidate that otherwise shares pack evidence "
            "contains inconsistent AMIce aggregate arithmetic: "
            + ", ".join(
                str(value)
                for value in relevant_arithmetic_conflicts
            ),
        )

    if candidates:
        return (
            "SOURCE_TO_AMICE_REPRESENTATION_GAP",
            "The Medizinfuchs pack was retrieved and parsed, but "
            "its quantity model does not reconcile with any AMIce "
            "presentation.",
        )

    return (
        "UNCLASSIFIED_EXCEPTION",
        "No more specific exception category was identified.",
    )


def main() -> None:
    rows = []

    with INPUT_FILE.open(encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue

            row = json.loads(line)
            resolution = row.get("resolution") or {}

            if (
                resolution.get("pack_resolution_status")
                == "PACK_RESOLVED"
            ):
                continue

            category, reason = classify_exception(row)

            rows.append({
                "pzn": row.get("pzn"),
                "source_name": row.get("source_name"),
                "source_form": row.get("source_form"),
                "medizinfuchs_pack": (
                    row.get("medizinfuchs") or {}
                ).get("package_size_text"),
                "match_status": row.get("match_status"),
                "resolution_status": resolution.get(
                    "classification_status"
                ),
                "resolution_detail": resolution.get(
                    "resolution_detail"
                ),
                "exception_category": category,
                "exception_reason": reason,
            })

    OUTPUT_FILE.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    with OUTPUT_FILE.open(
        "w",
        encoding="utf-8",
    ) as handle:
        for row in rows:
            handle.write(
                json.dumps(
                    row,
                    ensure_ascii=False,
                )
                + "\n"
            )

    counts = Counter(
        row["exception_category"]
        for row in rows
    )

    summary = {
        "exception_count": len(rows),
        "categories": dict(counts),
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

    print("Exception classification:")

    for category, count in counts.most_common():
        print(f"{count:4d}  {category}")

    print()
    print(f"Wrote: {OUTPUT_FILE}")
    print(f"Wrote: {SUMMARY_FILE}")


if __name__ == "__main__":
    main()
