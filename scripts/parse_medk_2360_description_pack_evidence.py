#!/usr/bin/env python3

import json
import re
from collections import Counter
from pathlib import Path
from typing import Any


INPUT_FILE = Path(
    "output/medknowledge_pack_matching/"
    "medk_2360_pack_evidence_cohorts.jsonl"
)

OUTPUT_FILE = Path(
    "output/medknowledge_pack_matching/"
    "medk_2360_description_pack_evidence_parsed.jsonl"
)

SUMMARY_FILE = Path(
    "output/medknowledge_pack_matching/"
    "medk_2360_description_pack_evidence_parsed_summary.json"
)


PLACEHOLDER_VALUES = {
    "",
    "-",
    "information nicht vorhanden",
    "- keine angabe",
}


CONTAINER_PATTERNS = [
    (
        "Durchstechflasche",
        re.compile(
            r"\b(?:durchstechflasche|dstfl\.?)\b",
            re.I,
        ),
    ),
    (
        "Fertigspritze",
        re.compile(
            r"\b(?:fertigspritze|fertigspritzen)\b",
            re.I,
        ),
    ),
    (
        "Fertigpen",
        re.compile(
            r"\b(?:fertigpen|pen)\b",
            re.I,
        ),
    ),
    (
        "Patrone",
        re.compile(
            r"\b(?:patrone|patronen|zylinderampulle)\b",
            re.I,
        ),
    ),
    (
        "Blisterpackung",
        re.compile(
            r"\b(?:blister|pvc-bl|alu-bl)\b",
            re.I,
        ),
    ),
    (
        "Ampulle",
        re.compile(
            r"\b(?:ampulle|ampullen)\b",
            re.I,
        ),
    ),
    (
        "Flasche",
        re.compile(
            r"\b(?:flasche|flaschen|fl\.?)\b",
            re.I,
        ),
    ),
    (
        "Beutel",
        re.compile(
            r"\b(?:beutel|btl\.?|sachet)\b",
            re.I,
        ),
    ),
    (
        "Tube",
        re.compile(
            r"\b(?:tube|tuben)\b",
            re.I,
        ),
    ),
    (
        "Inhalator",
        re.compile(
            r"\b(?:inhalator|breezhaler)\b",
            re.I,
        ),
    ),
]


UNIT_MAP = {
    "ml": "ml",
    "milliliter": "ml",
    "l": "l",
    "liter": "l",
    "g": "g",
    "gramm": "g",
    "mg": "mg",
    "µg": "µg",
    "μg": "µg",
    "mikrogramm": "µg",
    "dosen": "dose",
    "dose": "dose",
    "hübe": "dose",
    "hube": "dose",
    "stück": "unit",
    "stueck": "unit",
    "tabletten": "unit",
    "kapseln": "unit",
    "ampullen": "unit",
}


def parse_number(value: str) -> float | int:
    number = float(value.replace(",", "."))

    if number.is_integer():
        return int(number)

    return number


def normalise_unit(value: str | None) -> str | None:
    if not value:
        return None

    return UNIT_MAP.get(value.lower())


def extract_container_type(text: str) -> str | None:
    for container_type, pattern in CONTAINER_PATTERNS:
        if pattern.search(text):
            return container_type

    return None


def parse_description(text: str) -> dict[str, Any]:
    result: dict[str, Any] = {
        "parse_status": "NO_EXPLICIT_PACK_EXPRESSION",
        "evidence_text": None,
        "total_quantity": None,
        "quantity_unit": None,
        "inner_container_count": None,
        "quantity_per_inner_container": None,
        "inner_quantity_unit": None,
        "inner_container_type": extract_container_type(text),
        "dose_count": None,
        "multipart_quantities": [],
        "multipart_components": [],
        "multipart_pack": False,
        "warnings": [],
    }

    multipart_match = re.search(
        r"\bOP\s*\(?\s*(\d+)\s*\)?"
        r"\s*\(\s*(\d+(?:\s*\+\s*\d+)+)\s*\)",
        text,
        re.I,
    )

    if multipart_match:
        total = int(multipart_match.group(1))
        parts = [
            int(value.strip())
            for value in multipart_match.group(2).split("+")
        ]

        result.update({
            "parse_status": "PARSED_MULTIPART",
            "evidence_text": multipart_match.group(0),
            "total_quantity": total,
            "quantity_unit": "unit",
            "multipart_quantities": parts,
            "multipart_pack": True,
        })

        if sum(parts) != total:
            result["warnings"].append(
                "Multipart quantities do not sum to OP total."
            )

        return result

    plus_only_match = re.search(
        r"\bOP\s*\(\s*(\d+(?:\s*\+\s*\d+)+)\s*\)",
        text,
        re.I,
    )

    if plus_only_match:
        parts = [
            int(value.strip())
            for value in plus_only_match.group(1).split("+")
        ]

        result.update({
            "parse_status": "PARSED_MULTIPART",
            "evidence_text": plus_only_match.group(0),
            "total_quantity": sum(parts),
            "quantity_unit": "unit",
            "multipart_quantities": parts,
            "multipart_pack": True,
        })

        return result

    dose_match = re.search(
        r"\bOP\s*(\d+)"
        r"\s*\(\s*(\d+)\s*(Dosen|Hübe)\s*\)",
        text,
        re.I,
    )

    if dose_match:
        result.update({
            "parse_status": "PARSED_DOSE_PACK",
            "evidence_text": dose_match.group(0),
            "inner_container_count": int(dose_match.group(1)),
            "dose_count": int(dose_match.group(2)),
            "total_quantity": int(dose_match.group(2)),
            "quantity_unit": "dose",
        })

        return result

    multiplication_match = re.search(
        r"\bOP\s*\(\s*"
        r"(\d+)\s*[x×]\s*"
        r"\(?\s*(\d+(?:[.,]\d+)?)\s*"
        r"(ml|milliliter|l|liter|g|gramm|mg|µg|μg|mikrogramm)"
        r"\s*\)?\s*\)",
        text,
        re.I,
    )

    if multiplication_match:
        count = int(multiplication_match.group(1))
        per_container = parse_number(
            multiplication_match.group(2)
        )
        unit = normalise_unit(
            multiplication_match.group(3)
        )

        result.update({
            "parse_status": "PARSED_EXPLICIT_STRUCTURE",
            "evidence_text": multiplication_match.group(0),
            "total_quantity": count * per_container,
            "quantity_unit": unit,
            "inner_container_count": count,
            "quantity_per_inner_container": per_container,
            "inner_quantity_unit": unit,
        })

        return result

    op_with_structure_match = re.search(
        r"\bOP\s*(\d+)"
        r"\s*\(\s*(\d+)\s*[x×]\s*(\d+)\s*\)",
        text,
        re.I,
    )

    if op_with_structure_match:
        total = int(op_with_structure_match.group(1))
        count = int(op_with_structure_match.group(2))
        per_container = int(op_with_structure_match.group(3))

        result.update({
            "parse_status": "PARSED_UNIT_STRUCTURE",
            "evidence_text": op_with_structure_match.group(0),
            "total_quantity": total,
            "quantity_unit": "unit",
            "inner_container_count": count,
            "quantity_per_inner_container": per_container,
            "inner_quantity_unit": "unit",
        })

        if count * per_container != total:
            result["warnings"].append(
                "Container structure does not equal OP total."
            )

        return result

    mixed_quantity_match = re.search(
        r"\bOP\s*\(\s*"
        r"(\d+(?:[.,]\d+)?)\s*"
        r"(qcm|cm²|cm2|ml|g|mg|µg)"
        r"\s*\+\s*"
        r"(\d+(?:[.,]\d+)?)\s*"
        r"(qcm|cm²|cm2|ml|g|mg|µg)"
        r"\s*\)",
        text,
        re.I,
    )

    if mixed_quantity_match:
        first_unit = mixed_quantity_match.group(2).lower()
        second_unit = mixed_quantity_match.group(4).lower()

        unit_aliases = {
            "qcm": "quadratzentimeter",
            "cm²": "quadratzentimeter",
            "cm2": "quadratzentimeter",
        }

        result.update({
            "parse_status": "PARSED_MIXED_MULTIPART",
            "evidence_text": mixed_quantity_match.group(0),
            "total_quantity": None,
            "quantity_unit": None,
            "multipart_pack": True,
            "multipart_components": [
                {
                    "quantity": parse_number(
                        mixed_quantity_match.group(1)
                    ),
                    "unit": unit_aliases.get(
                        first_unit,
                        normalise_unit(first_unit),
                    ),
                },
                {
                    "quantity": parse_number(
                        mixed_quantity_match.group(3)
                    ),
                    "unit": unit_aliases.get(
                        second_unit,
                        normalise_unit(second_unit),
                    ),
                },
            ],
        })

        return result

    op_quantity_with_unit_match = re.search(
        r"\bOP\s*\(?\s*"
        r"(\d+(?:[.,]\d+)?)\s*"
        r"(ml|milliliter|l|liter|g|gramm|mg|µg|μg|mikrogramm)"
        r"\s*\)?",
        text,
        re.I,
    )

    if op_quantity_with_unit_match:
        result.update({
            "parse_status": "PARSED_QUANTITY_ONLY",
            "evidence_text": op_quantity_with_unit_match.group(0),
            "total_quantity": parse_number(
                op_quantity_with_unit_match.group(1)
            ),
            "quantity_unit": normalise_unit(
                op_quantity_with_unit_match.group(2)
            ),
        })

        return result

    op_match = re.search(
        r"\bOP\s*\(?\s*(\d+)\s*\)?",
        text,
        re.I,
    )

    if op_match:
        result.update({
            "parse_status": "PARSED_QUANTITY_ONLY",
            "evidence_text": op_match.group(0),
            "total_quantity": int(op_match.group(1)),
            "quantity_unit": "unit",
        })

        return result

    explicit_piece_match = re.search(
        r"\b(\d+)\s*"
        r"(Stück|Tabletten|Kapseln|Ampullen)\b",
        text,
        re.I,
    )

    if explicit_piece_match:
        result.update({
            "parse_status": "PARSED_QUANTITY_ONLY",
            "evidence_text": explicit_piece_match.group(0),
            "total_quantity": int(explicit_piece_match.group(1)),
            "quantity_unit": "unit",
        })

        result["warnings"].append(
            "Quantity was not inside an explicit OP expression."
        )

        return result

    if result["inner_container_type"]:
        result["parse_status"] = "CONTAINER_TYPE_ONLY"

    return result


counts = Counter()
rows = []

with INPUT_FILE.open(encoding="utf-8") as handle:
    for line in handle:
        if not line.strip():
            continue

        record = json.loads(line)

        if not record.get("description_pack_signal"):
            continue

        parsed = parse_description(
            str(record.get("source_name") or "")
        )

        row = {
            "pzn": record.get("pzn"),
            "source_name": record.get("source_name"),
            "pack_evidence_cohort": record.get(
                "pack_evidence_cohort"
            ),
            "description_pack_signal_types": record.get(
                "description_pack_signal_types"
            ),
            "amice_presentation_count": record.get(
                "amice_presentation_count"
            ),
            "parsed_description_pack": parsed,
            "source_pack": record.get("source_pack"),
            "bfarm_pack_match": record.get(
                "bfarm_pack_match"
            ),
            "bfarm_pack_presentations": record.get(
                "bfarm_pack_presentations"
            ),
        }

        rows.append(row)
        counts[parsed["parse_status"]] += 1


with OUTPUT_FILE.open("w", encoding="utf-8") as handle:
    for row in rows:
        handle.write(
            json.dumps(row, ensure_ascii=False) + "\n"
        )


summary = {
    "record_count": len(rows),
    "parse_status_counts": dict(counts.most_common()),
    "output": str(OUTPUT_FILE),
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

print("Description-signal records:", len(rows))
print()

for status, count in counts.most_common():
    print(
        f"{count:4d}  "
        f"{count / len(rows):6.1%}  "
        f"{status}"
    )

print()
print("Wrote:")
print(OUTPUT_FILE)
print(SUMMARY_FILE)
