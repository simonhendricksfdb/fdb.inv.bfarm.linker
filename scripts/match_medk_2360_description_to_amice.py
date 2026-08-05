#!/usr/bin/env python3

import json
import math
import re
from collections import Counter
from pathlib import Path
from typing import Any


INPUT_FILE = Path(
    "output/medknowledge_pack_matching/"
    "medk_2360_description_pack_evidence_parsed.jsonl"
)

OUTPUT_FILE = Path(
    "output/medknowledge_pack_matching/"
    "medk_2360_description_amice_matches.jsonl"
)

SUMMARY_FILE = Path(
    "output/medknowledge_pack_matching/"
    "medk_2360_description_amice_matches_summary.json"
)


MISSING_TEXT = {
    "",
    "-",
    "information nicht vorhanden",
    "keine angabe",
    "- keine angabe",
}


CONTAINER_ALIASES = {
    "ampulle": {
        "ampulle",
    },
    "beutel": {
        "beutel",
        "sachet",
    },
    "blisterpackung": {
        "blisterpackung",
        "einzeldosis-blisterpackung",
        "blister",
    },
    "durchstechflasche": {
        "durchstechflasche",
        "vial",
    },
    "fertigpen": {
        "fertigpen",
        "pen",
        "vorgefüllter injektor",
    },
    "fertigspritze": {
        "fertigspritze",
        "vorgefüllte spritze",
    },
    "flasche": {
        "flasche",
    },
    "inhalator": {
        "inhalator",
    },
    "patrone": {
        "patrone",
        "zylinderampulle",
    },
    "tube": {
        "tube",
    },
}


def normalise_text(value: Any) -> str | None:
    if value is None:
        return None

    text = str(value).strip().lower()

    if text in MISSING_TEXT:
        return None

    return text


def normalise_unit(value: Any) -> str | None:
    text = normalise_text(value)

    if text is None:
        return None

    mapping = {
        "st": "unit",
        "stück": "unit",
        "stueck": "unit",
        "unit": "unit",
        "units": "unit",
        "dose": "dose",
        "dosen": "dose",
        "ml": "ml",
        "milliliter": "ml",
        "l": "l",
        "liter": "l",
        "mg": "mg",
        "milligramm": "mg",
        "g": "g",
        "gramm": "g",
        "µg": "µg",
        "μg": "µg",
        "mikrogramm": "µg",
    }

    return mapping.get(text, text)


def as_number(value: Any) -> float | None:
    if value in (None, ""):
        return None

    try:
        return float(str(value).replace(",", "."))
    except (TypeError, ValueError):
        return None


def numbers_equal(
    left: Any,
    right: Any,
    tolerance: float = 1e-6,
) -> bool:
    left_number = as_number(left)
    right_number = as_number(right)

    if left_number is None or right_number is None:
        return False

    return math.isclose(
        left_number,
        right_number,
        rel_tol=tolerance,
        abs_tol=tolerance,
    )


def canonical_container(value: Any) -> str | None:
    text = normalise_text(value)

    if text is None:
        return None

    for canonical, aliases in CONTAINER_ALIASES.items():
        for alias in aliases:
            if alias in text:
                return canonical

    return text


def container_compatible(
    source_value: Any,
    candidate_value: Any,
) -> bool | None:
    source = canonical_container(source_value)
    candidate = canonical_container(candidate_value)

    if source is None:
        return None

    if candidate is None:
        return None

    if source == candidate:
        return True

    # A finished administration device may contain a separately modelled
    # primary container. This relationship is compatible but is not enough
    # to prove a particular presentation.
    indirect_container_relationships = {
        ("fertigpen", "patrone"),
        ("fertigpen", "zylinderampulle"),
        ("fertigpen", "fertigspritze"),
        ("inhalator", "blisterpackung"),
    }

    if (source, candidate) in indirect_container_relationships:
        return None

    return False


def presentation_mentions_original_pack(
    presentation: dict[str, Any],
) -> bool:
    text = normalise_text(
        presentation.get("pack_size_text")
    )

    return bool(text and "originalpackung" in text)


def dose_compatible(
    source: dict[str, Any],
    candidate: dict[str, Any],
) -> bool:
    dose_count = as_number(source.get("dose_count"))

    if dose_count is None:
        return False

    candidate_total = as_number(
        candidate.get("total_quantity")
    )

    if not numbers_equal(dose_count, candidate_total):
        return False

    candidate_unit = normalise_unit(
        candidate.get("quantity_unit")
    )

    if candidate_unit not in {"dose", "unit"}:
        return False

    raw_inner = normalise_text(
        candidate.get("raw_inner_container")
    ) or ""

    pack_size = normalise_text(
        candidate.get("pack_size_text")
    ) or ""

    return (
        candidate_unit == "dose"
        or "einzeldosis" in raw_inner
        or "dosis" in raw_inner
        or "stück" in pack_size
    )


def score_candidate(
    source: dict[str, Any],
    candidate: dict[str, Any],
) -> dict[str, Any]:
    matched = []
    conflicts = []
    unavailable = []
    score = 0

    source_total = source.get("total_quantity")
    source_unit = normalise_unit(
        source.get("quantity_unit")
    )

    candidate_total = candidate.get("total_quantity")
    candidate_unit = normalise_unit(
        candidate.get("quantity_unit")
    )

    parse_status = source.get("parse_status")

    if parse_status == "PARSED_DOSE_PACK":
        if dose_compatible(source, candidate):
            matched.append("dose_count")
            score += 6
        else:
            conflicts.append("dose_count")
    elif source_total is not None:
        candidate_inner_count = candidate.get(
            "inner_container_count"
        )
        candidate_outer_count = candidate.get(
            "outer_container_count"
        )

        unit_count_matches_container_count = (
            source_unit == "unit"
            and candidate_unit not in {None, "unit"}
            and (
                numbers_equal(
                    source_total,
                    candidate_inner_count,
                )
                or numbers_equal(
                    source_total,
                    candidate_outer_count,
                )
            )
        )

        if numbers_equal(source_total, candidate_total):
            matched.append("total_quantity")
            score += 5
        elif unit_count_matches_container_count:
            matched.append(
                "source_unit_count_matches_container_count"
            )
            score += 5
        elif candidate_total is None:
            unavailable.append("total_quantity")
        else:
            conflicts.append("total_quantity")

        if source_unit is not None:
            if source_unit == candidate_unit:
                matched.append("quantity_unit")
                score += 2
            elif unit_count_matches_container_count:
                unavailable.append(
                    "quantity_unit_modelled_as_container_count"
                )
            elif source_unit == "dose" and candidate_unit == "unit":
                unavailable.append(
                    "quantity_unit_dose_to_unit_conversion"
                )
            elif candidate_unit is None:
                unavailable.append("quantity_unit")
            else:
                conflicts.append("quantity_unit")

    source_per_inner = source.get(
        "quantity_per_inner_container"
    )

    if source_per_inner is not None:
        candidate_per_inner = candidate.get(
            "quantity_per_inner_container"
        )

        if candidate_per_inner is None:
            unavailable.append(
                "quantity_per_inner_container"
            )
        elif numbers_equal(
            source_per_inner,
            candidate_per_inner,
        ):
            matched.append(
                "quantity_per_inner_container"
            )
            score += 3
        else:
            conflicts.append(
                "quantity_per_inner_container"
            )

    source_inner_unit = normalise_unit(
        source.get("inner_quantity_unit")
    )

    if source_inner_unit is not None:
        candidate_inner_unit = normalise_unit(
            candidate.get("inner_quantity_unit")
        )

        if candidate_inner_unit is None:
            unavailable.append("inner_quantity_unit")
        elif source_inner_unit == candidate_inner_unit:
            matched.append("inner_quantity_unit")
            score += 1
        else:
            conflicts.append("inner_quantity_unit")

    source_count = as_number(
        source.get("inner_container_count")
    )

    if source_count is not None:
        candidate_inner_count = as_number(
            candidate.get("inner_container_count")
        )
        candidate_outer_count = as_number(
            candidate.get("outer_container_count")
        )

        if (
            candidate_inner_count is not None
            and numbers_equal(
                source_count,
                candidate_inner_count,
            )
        ):
            matched.append("inner_container_count")
            score += 3
        elif (
            candidate_outer_count is not None
            and numbers_equal(
                source_count,
                candidate_outer_count,
            )
        ):
            matched.append(
                "source_count_matches_outer_container_count"
            )
            score += 2
        elif (
            candidate_inner_count is None
            and candidate_outer_count is None
        ):
            unavailable.append("container_count")
        else:
            conflicts.append("container_count")

    source_container = source.get(
        "inner_container_type"
    )

    compatibility = container_compatible(
        source_container,
        candidate.get("inner_container_type"),
    )

    if compatibility is True:
        matched.append("inner_container_type")
        score += 2
    elif compatibility is False:
        conflicts.append("inner_container_type")
    elif source_container is not None:
        unavailable.append("inner_container_type")

    if presentation_mentions_original_pack(candidate):
        matched.append("original_pack_presentation")
        score += 1

    return {
        "bfarm_pack_id": candidate.get("bfarm_pack_id"),
        "score": score,
        "matched_fields": matched,
        "conflicting_fields": conflicts,
        "unavailable_fields": unavailable,
        "compatible": not conflicts,
        "presentation": candidate,
    }


def determine_status(
    source: dict[str, Any],
    scored: list[dict[str, Any]],
    presentation_count: int,
) -> tuple[str, list[dict[str, Any]]]:
    parse_status = source.get("parse_status")

    if parse_status in {
        "PARSED_MULTIPART",
        "PARSED_MIXED_MULTIPART",
    }:
        return "MULTIPART_PRESENTATION_REVIEW", []

    if parse_status == "NO_EXPLICIT_PACK_EXPRESSION":
        return "INSUFFICIENT_DESCRIPTION_PACK_EVIDENCE", []

    compatible = [
        item
        for item in scored
        if item["compatible"]
    ]

    if not compatible:
        if presentation_count == 1:
            return "SOLE_PRESENTATION_CONFLICT", []

        return "NO_COMPATIBLE_PRESENTATION", []

    highest_score = max(
        item["score"]
        for item in compatible
    )

    top = [
        item
        for item in compatible
        if item["score"] == highest_score
    ]

    if presentation_count == 1:
        if parse_status == "CONTAINER_TYPE_ONLY":
            return "SOLE_PRESENTATION_CONTAINER_CONFIRMED", top

        return "SOLE_PRESENTATION_CONFIRMED", top

    if len(top) > 1:
        return "AMBIGUOUS_DESCRIPTION_MATCH", top

    winner = top[0]

    matched = set(winner["matched_fields"])

    if parse_status == "CONTAINER_TYPE_ONLY":
        return "UNIQUE_CONTAINER_TYPE_MATCH", top

    structural_fields = {
        "quantity_per_inner_container",
        "inner_container_count",
        "source_count_matches_outer_container_count",
        "source_unit_count_matches_container_count",
        "inner_container_type",
    }

    if matched & structural_fields:
        return "UNIQUE_DESCRIPTION_STRUCTURAL_MATCH", top

    return "UNIQUE_DESCRIPTION_QUANTITY_MATCH", top


counts = Counter()
selection_counts = Counter()
confirmation_counts = Counter()
rows = []

with INPUT_FILE.open(encoding="utf-8") as handle:
    for line in handle:
        if not line.strip():
            continue

        row = json.loads(line)

        source = row.get(
            "parsed_description_pack"
        ) or {}

        presentations = [
            item
            for item in (
                row.get("bfarm_pack_presentations") or []
            )
            if isinstance(item, dict)
        ]

        scored = [
            score_candidate(source, candidate)
            for candidate in presentations
        ]

        status, top_candidates = determine_status(
            source,
            scored,
            len(presentations),
        )

        selected_pack_ids = [
            item.get("bfarm_pack_id")
            for item in top_candidates
            if item.get("bfarm_pack_id")
        ]

        output = {
            "pzn": row.get("pzn"),
            "source_name": row.get("source_name"),
            "pack_evidence_cohort": row.get(
                "pack_evidence_cohort"
            ),
            "parsed_description_pack": source,
            "amice_presentation_count": len(presentations),
            "match_status": status,
            "selected_pack_ids": selected_pack_ids,
            "top_candidate_count": len(top_candidates),
            "candidate_scores": scored,
        }

        rows.append(output)
        counts[status] += 1

        if len(presentations) == 1:
            confirmation_counts[status] += 1
        elif len(presentations) > 1:
            selection_counts[status] += 1


OUTPUT_FILE.parent.mkdir(
    parents=True,
    exist_ok=True,
)

with OUTPUT_FILE.open("w", encoding="utf-8") as handle:
    for row in rows:
        handle.write(
            json.dumps(row, ensure_ascii=False)
            + "\n"
        )


summary = {
    "record_count": len(rows),
    "overall_status_counts": dict(
        counts.most_common()
    ),
    "sole_presentation_confirmation_counts": dict(
        confirmation_counts.most_common()
    ),
    "multi_presentation_selection_counts": dict(
        selection_counts.most_common()
    ),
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


print("Records:", len(rows))

print("\nOverall:")
for status, count in counts.most_common():
    print(f"{count:4d}  {status}")

print("\nSole-presentation confirmation:")
for status, count in confirmation_counts.most_common():
    print(f"{count:4d}  {status}")

print("\nMulti-presentation selection:")
for status, count in selection_counts.most_common():
    print(f"{count:4d}  {status}")

print("\nWrote:")
print(OUTPUT_FILE)
print(SUMMARY_FILE)
