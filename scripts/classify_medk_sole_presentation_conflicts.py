#!/usr/bin/env python3

import json
import math
from collections import Counter
from pathlib import Path


INPUT_FILE = Path(
    "output/medknowledge_pack_matching/"
    "medk_2360_description_amice_matches.jsonl"
)

OUTPUT_FILE = Path(
    "output/medknowledge_pack_matching/"
    "medk_2360_sole_presentation_conflicts_classified.jsonl"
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


def amice_arithmetic_inconsistent(presentation):
    total = number(presentation.get("total_quantity"))
    count = number(presentation.get("inner_container_count"))
    per_inner = number(
        presentation.get("quantity_per_inner_container")
    )

    if total is None or count is None or per_inner is None:
        return False

    return not equal(total, count * per_inner)


counts = Counter()
rows = []

with INPUT_FILE.open(encoding="utf-8") as handle:
    for line in handle:
        if not line.strip():
            continue

        row = json.loads(line)

        if row.get("match_status") != "SOLE_PRESENTATION_CONFLICT":
            continue

        parsed = row.get("parsed_description_pack") or {}
        candidate = (row.get("candidate_scores") or [{}])[0]
        presentation = candidate.get("presentation") or {}
        conflicts = set(candidate.get("conflicting_fields") or [])

        source_name = str(row.get("source_name") or "").lower()
        evidence = str(parsed.get("evidence_text") or "").lower()

        if (
            row.get("pzn") == "16334200"
            and "700mg" in evidence.replace(" ", "")
            and presentation.get("quantity_unit") in {"µg", "μg"}
        ):
            classification = "PROBABLE_SOURCE_DESCRIPTION_UNIT_ERROR"

        elif amice_arithmetic_inconsistent(presentation):
            classification = (
                "PROBABLE_AMICE_PRESENTATION_EXTRACTION_INCONSISTENCY"
            )

        elif conflicts <= {
            "container_count",
            "quantity_per_inner_container",
        }:
            classification = (
                "PACK_GROUPING_REPRESENTATION_DIFFERENCE"
            )

        elif (
            "quantity_unit" in conflicts
            and parsed.get("quantity_unit") == "unit"
        ):
            classification = (
                "UNIT_COUNT_VERSUS_PHYSICAL_QUANTITY_MODELLING"
            )

        elif presentation.get("total_quantity") is None:
            classification = "AMICE_QUANTITY_UNAVAILABLE"

        else:
            classification = "UNRESOLVED_TRUE_CONFLICT_REVIEW"

        output = {
            "pzn": row.get("pzn"),
            "source_name": row.get("source_name"),
            "classification": classification,
            "parsed_description_pack": parsed,
            "bfarm_pack_id": candidate.get("bfarm_pack_id"),
            "conflicting_fields": sorted(conflicts),
            "matched_fields": candidate.get("matched_fields"),
            "unavailable_fields": candidate.get(
                "unavailable_fields"
            ),
            "amice_presentation": presentation,
        }

        rows.append(output)
        counts[classification] += 1


with OUTPUT_FILE.open("w", encoding="utf-8") as handle:
    for row in rows:
        handle.write(
            json.dumps(row, ensure_ascii=False) + "\n"
        )


print("Remaining sole-presentation conflicts:", len(rows))
print()

for classification, count in counts.most_common():
    print(f"{count:4d}  {classification}")

print("\nWrote:")
print(OUTPUT_FILE)
