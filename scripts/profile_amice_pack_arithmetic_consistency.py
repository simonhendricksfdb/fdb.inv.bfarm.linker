#!/usr/bin/env python3

import json
import math
from collections import Counter, defaultdict
from pathlib import Path


INPUT_FILE = Path(
    "output/medknowledge_pack_matching/"
    "medk_2360_description_amice_matches.jsonl"
)

OUTPUT_FILE = Path(
    "output/medknowledge_pack_matching/"
    "medk_2360_amice_pack_arithmetic_issues.jsonl"
)


def number(value):
    if value in (None, ""):
        return None

    try:
        return float(str(value).replace(",", "."))
    except (TypeError, ValueError):
        return None


def equal(left, right):
    left = number(left)
    right = number(right)

    if left is None or right is None:
        return False

    return math.isclose(
        left,
        right,
        rel_tol=1e-6,
        abs_tol=1e-6,
    )


counts = Counter()
examples = defaultdict(list)
issues = []

with INPUT_FILE.open(encoding="utf-8") as handle:
    for line in handle:
        if not line.strip():
            continue

        row = json.loads(line)

        for candidate in row.get("candidate_scores") or []:
            presentation = candidate.get("presentation") or {}

            total = number(presentation.get("total_quantity"))
            count = number(
                presentation.get("inner_container_count")
            )
            per_inner = number(
                presentation.get("quantity_per_inner_container")
            )

            if total is None or count is None or per_inner is None:
                counts["INSUFFICIENT_ARITHMETIC_FIELDS"] += 1
                continue

            calculated = count * per_inner

            if equal(total, calculated):
                counts["ARITHMETICALLY_CONSISTENT"] += 1
                continue

            counts["ARITHMETICALLY_INCONSISTENT"] += 1

            issue = {
                "pzn": row.get("pzn"),
                "source_name": row.get("source_name"),
                "match_status": row.get("match_status"),
                "bfarm_pack_id": candidate.get("bfarm_pack_id"),
                "total_quantity": total,
                "inner_container_count": count,
                "quantity_per_inner_container": per_inner,
                "calculated_inner_total": calculated,
                "quantity_unit": presentation.get("quantity_unit"),
                "inner_quantity_unit": presentation.get(
                    "inner_quantity_unit"
                ),
                "pack_size_text": presentation.get("pack_size_text"),
                "raw_inner_container": presentation.get(
                    "raw_inner_container"
                ),
                "raw_outer_container": presentation.get(
                    "raw_outer_container"
                ),
                "outer_container_count": presentation.get(
                    "outer_container_count"
                ),
                "conflicting_fields": candidate.get(
                    "conflicting_fields"
                ),
            }

            issues.append(issue)

            status = row.get("match_status") or "UNKNOWN"
            counts[f"INCONSISTENT::{status}"] += 1

            if len(examples[status]) < 10:
                examples[status].append(issue)


with OUTPUT_FILE.open("w", encoding="utf-8") as handle:
    for issue in issues:
        handle.write(
            json.dumps(issue, ensure_ascii=False) + "\n"
        )


print("Candidate arithmetic profile:\n")

for label, count in counts.most_common():
    print(f"{count:5d}  {label}")

for status, rows in examples.items():
    print("\n" + "=" * 120)
    print(status)

    for row in rows:
        print(json.dumps(
            row,
            indent=2,
            ensure_ascii=False,
        ))

print("\nWrote:")
print(OUTPUT_FILE)
