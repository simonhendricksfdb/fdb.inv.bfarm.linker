#!/usr/bin/env python3

import json
import re
from collections import Counter
from pathlib import Path


INPUT_FILE = Path(
    "output/medknowledge_pack_matching/"
    "medk_2360_amice_pack_association_experiment.jsonl"
)


PACK_PATTERNS = {
    "explicit_multiplication": re.compile(
        r"\b\d+\s*[x×]\s*\d+(?:[.,]\d+)?\s*"
        r"(?:ml|g|mg|µg|stück|tabletten|kapseln|ampullen)\b",
        re.I,
    ),
    "original_pack": re.compile(
        r"\b(?:op|originalpackung)\s*[-:]?\s*\d+\b",
        re.I,
    ),
    "norm_pack": re.compile(
        r"\bN[123]\b",
        re.I,
    ),
    "explicit_piece_count": re.compile(
        r"\b\d+\s*(?:stück|st\.|tabletten|kapseln|"
        r"ampullen|fertigspritzen|beutel|pflaster)\b",
        re.I,
    ),
    "container_term": re.compile(
        r"\b(?:blister|flasche|ampulle|durchstechflasche|"
        r"fertigspritze|spritze|beutel|tube|patrone|"
        r"inhalator|dosieraerosol)\b",
        re.I,
    ),
    "dose_count": re.compile(
        r"\b\d+\s*(?:hübe|dosen|einzeldosen)\b",
        re.I,
    ),
    "starter_or_multipart": re.compile(
        r"\b(?:starterpackung|startpackung|kombipackung|"
        r"set|kit|\d+\s*\+\s*\d+)\b",
        re.I,
    ),
}


counts = Counter()
examples = {
    key: []
    for key in PACK_PATTERNS
}

with INPUT_FILE.open(encoding="utf-8") as handle:
    for line in handle:
        if not line.strip():
            continue

        record = json.loads(line)
        counts["records"] += 1

        source_name = str(record.get("source_name") or "")
        source_pack = record.get("source_pack")

        if isinstance(source_pack, dict):
            counts["structured_source_pack"] += 1

        matched_any_text_pattern = False

        for label, pattern in PACK_PATTERNS.items():
            if not pattern.search(source_name):
                continue

            counts[label] += 1
            matched_any_text_pattern = True

            if len(examples[label]) < 10:
                examples[label].append({
                    "pzn": record.get("pzn"),
                    "source_name": source_name,
                })

        if matched_any_text_pattern:
            counts["any_name_pack_signal"] += 1


print("Records:", counts["records"])
print(
    "Structured PZN-specific source pack:",
    counts["structured_source_pack"],
    f"({counts['structured_source_pack'] / counts['records']:.1%})",
)
print(
    "Any apparent pack signal in source_name:",
    counts["any_name_pack_signal"],
    f"({counts['any_name_pack_signal'] / counts['records']:.1%})",
)

for label in PACK_PATTERNS:
    print(
        f"{label:28s}",
        f"{counts[label]:5d}",
        f"{counts[label] / counts['records']:6.1%}",
    )

for label, values in examples.items():
    print("\n" + "=" * 100)
    print(label)

    for value in values:
        print(
            value["pzn"],
            "\t",
            value["source_name"],
        )
