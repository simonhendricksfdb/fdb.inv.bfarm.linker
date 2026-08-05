#!/usr/bin/env python3

from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path


SOURCE = Path(
    "output/medknowledge_mapping/assessment/vector_retrieval/documents/"
    "medk_low_and_no_plausibility_vector_queries.jsonl"
)

OUTPUT = Path(
    "output/medknowledge_mapping/assessment/vector_retrieval/"
    "conventional_300/medk_conventional_300_queries.jsonl"
)

SUMMARY = Path(
    "output/medknowledge_mapping/assessment/vector_retrieval/"
    "conventional_300/medk_conventional_300_queries_summary.json"
)


def is_homeopathic(record: dict) -> bool:
    ingredients = " ".join(
        record.get("canonical_ingredient_names") or []
    ).casefold()

    strengths = " ".join(
        record.get("canonical_strengths") or []
    ).casefold()

    forms = " ".join(
        record.get("canonical_dose_forms") or []
    ).casefold()

    product_name = str(
        record.get("product_name") or ""
    ).casefold()

    explicit_qualifier = "pot angaben" in ingredients

    homoeopathic_form = any(
        marker in forms
        for marker in (
            "verdunnung",
            "dilution",
            "urtinktur",
            "streukugelchen",
        )
    )

    explicit_name = any(
        marker in product_name
        for marker in (
            "homöopath",
            "homoeopath",
            "homeopath",
        )
    )

    potency = bool(
        re.search(
            r"\b(?:d|c|lm|q)\s*\d{1,3}\b",
            strengths,
        )
    )

    potency_with_homoeopathic_context = (
        potency
        and any(
            marker in ingredients
            for marker in (
                "pot angaben",
                "hahnemanni",
                "nosode",
                "ferm",
            )
        )
    )

    return (
        explicit_qualifier
        or homoeopathic_form
        or explicit_name
        or potency_with_homoeopathic_context
    )


def main() -> int:
    if not SOURCE.exists():
        raise SystemExit(
            f"Source file not found: {SOURCE}"
        )

    records = []

    with SOURCE.open(encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            if not line.strip():
                continue

            try:
                record = json.loads(line)
            except json.JSONDecodeError as exc:
                raise SystemExit(
                    f"Invalid JSON on line {line_number}: {exc}"
                ) from exc

            if is_homeopathic(record):
                continue

            record["medicine_category"] = "CONVENTIONAL"
            records.append(record)

    records.sort(
        key=lambda record: (
            record.get("baseline_top_decision") or "",
            record.get("pzn") or "",
        )
    )

    counts = Counter(
        record.get("baseline_top_decision")
        for record in records
    )

    unique_pzns = {
        str(record.get("pzn") or "")
        for record in records
    }

    if len(records) != 300:
        raise SystemExit(
            f"Expected 300 conventional records, "
            f"found {len(records)}."
        )

    if len(unique_pzns) != 300:
        raise SystemExit(
            f"Expected 300 unique PZNs, "
            f"found {len(unique_pzns)}."
        )

    if counts["NO_PLAUSIBLE_MATCH"] != 143:
        raise SystemExit(
            "Expected 143 NO_PLAUSIBLE_MATCH records, "
            f"found {counts['NO_PLAUSIBLE_MATCH']}."
        )

    if counts["LOW_PLAUSIBILITY"] != 157:
        raise SystemExit(
            "Expected 157 LOW_PLAUSIBILITY records, "
            f"found {counts['LOW_PLAUSIBILITY']}."
        )

    OUTPUT.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    with OUTPUT.open(
        "w",
        encoding="utf-8",
    ) as handle:
        for position, record in enumerate(
            records,
            start=1,
        ):
            output_record = dict(record)
            output_record["experiment_position"] = position

            handle.write(
                json.dumps(
                    output_record,
                    ensure_ascii=False,
                    separators=(",", ":"),
                )
                + "\n"
            )

    summary = {
        "source": str(SOURCE),
        "output": str(OUTPUT),
        "records": len(records),
        "unique_pzns": len(unique_pzns),
        "decision_counts": dict(counts),
        "records_with_canonical_strengths": sum(
            bool(record.get("canonical_strengths"))
            for record in records
        ),
        "records_with_canonical_routes": sum(
            bool(record.get("canonical_route_groups"))
            for record in records
        ),
    }

    SUMMARY.write_text(
        json.dumps(
            summary,
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    print(
        json.dumps(
            summary,
            ensure_ascii=False,
            indent=2,
        )
    )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
