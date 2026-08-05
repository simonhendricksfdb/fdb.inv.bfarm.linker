#!/usr/bin/env python3

import json
import re
from collections import Counter
from pathlib import Path


INPUT_FILE = Path(
    "output/medknowledge_pack_matching/"
    "medk_2360_amice_pack_association_experiment.jsonl"
)

OUTPUT_FILE = Path(
    "output/medknowledge_pack_matching/"
    "medk_2360_pack_evidence_cohorts.jsonl"
)

SUMMARY_FILE = Path(
    "output/medknowledge_pack_matching/"
    "medk_2360_pack_evidence_cohorts_summary.json"
)


PACK_PATTERNS = {
    "explicit_multiplication": re.compile(
        r"\b\d+\s*[x×]\s*\(?\d+(?:[.,]\d+)?\s*"
        r"(?:ml|milliliter|g|gramm|mg|µg|mikrogramm|"
        r"stück|tabletten|kapseln|ampullen|dosen)\b",
        re.I,
    ),
    "original_pack": re.compile(
        r"\bOP\s*\(?\s*\d+",
        re.I,
    ),
    "explicit_piece_count": re.compile(
        r"\b\d+\s*(?:stück|st\.|tabletten|kapseln|"
        r"ampullen|fertigspritzen|beutel|pflaster)\b",
        re.I,
    ),
    "container_term": re.compile(
        r"\b(?:blister|durchstechflasche|flasche|ampulle|"
        r"fertigspritze|fertigpen|patrone|zylinderampulle|"
        r"beutel|tube|inhalator|injektor)\b",
        re.I,
    ),
    "dose_count": re.compile(
        r"\b\d+\s*(?:hübe|dosen|einzeldosen)\b",
        re.I,
    ),
    "starter_or_multipart": re.compile(
        r"\b(?:starterpackung|startpackung|kombipackung|"
        r"combi-set|set|kit)\b|"
        r"\(\s*\d+\s*\+\s*\d+(?:\s*\+\s*\d+)*\s*\)",
        re.I,
    ),
}


def has_structured_source_pack(record):
    source_pack = record.get("source_pack")

    if not isinstance(source_pack, dict):
        return False

    return any(
        source_pack.get(key) not in (None, "", [], {})
        for key in (
            "total_quantity",
            "quantity_unit",
            "inner_container_count",
            "quantity_per_inner_container",
            "inner_quantity_unit",
            "inner_container_type",
            "raw_text",
            "raw_pack_text",
        )
    )


rows = []
counts = Counter()

with INPUT_FILE.open(encoding="utf-8") as handle:
    for line in handle:
        if not line.strip():
            continue

        record = json.loads(line)
        source_name = str(record.get("source_name") or "")

        matched_patterns = [
            label
            for label, pattern in PACK_PATTERNS.items()
            if pattern.search(source_name)
        ]

        structured = has_structured_source_pack(record)
        text_signal = bool(matched_patterns)

        if structured and text_signal:
            cohort = "STRUCTURED_AND_DESCRIPTION_EVIDENCE"
        elif structured:
            cohort = "STRUCTURED_EVIDENCE_ONLY"
        elif text_signal:
            cohort = "DESCRIPTION_EVIDENCE_ONLY"
        else:
            cohort = "NO_PZN_SPECIFIC_PACK_EVIDENCE"

        output = {
            **record,
            "pack_evidence_cohort": cohort,
            "description_pack_signal": text_signal,
            "description_pack_signal_types": matched_patterns,
        }

        rows.append(output)
        counts[cohort] += 1

        for label in matched_patterns:
            counts[f"pattern::{label}"] += 1


with OUTPUT_FILE.open("w", encoding="utf-8") as handle:
    for row in rows:
        handle.write(json.dumps(row, ensure_ascii=False) + "\n")


summary = {
    "record_count": len(rows),
    "cohort_counts": {
        key: value
        for key, value in counts.items()
        if not key.startswith("pattern::")
    },
    "pattern_counts": {
        key.removeprefix("pattern::"): value
        for key, value in counts.items()
        if key.startswith("pattern::")
    },
    "output": str(OUTPUT_FILE),
}

SUMMARY_FILE.write_text(
    json.dumps(summary, indent=2, ensure_ascii=False) + "\n",
    encoding="utf-8",
)

print("Records:", len(rows))
print()

for cohort in (
    "STRUCTURED_AND_DESCRIPTION_EVIDENCE",
    "STRUCTURED_EVIDENCE_ONLY",
    "DESCRIPTION_EVIDENCE_ONLY",
    "NO_PZN_SPECIFIC_PACK_EVIDENCE",
):
    count = counts[cohort]
    percentage = count / len(rows) if rows else 0

    print(f"{count:4d}  {percentage:6.1%}  {cohort}")

print()
print(
    "Any usable PZN-specific evidence:",
    len(rows) - counts["NO_PZN_SPECIFIC_PACK_EVIDENCE"],
    f"({(len(rows) - counts['NO_PZN_SPECIFIC_PACK_EVIDENCE']) / len(rows):.1%})",
)

print()
print("Wrote:")
print(OUTPUT_FILE)
print(SUMMARY_FILE)
