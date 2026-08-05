#!/usr/bin/env python3

from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from pathlib import Path
from typing import Any


INPUT_FILE = Path(
    "output/shop_apotheke_pack_lookup/"
    "medizinfuchs_pilot_amice_matches.jsonl"
)

OUTPUT_FILE = Path(
    "output/shop_apotheke_pack_lookup/"
    "medizinfuchs_pilot_amice_resolution_classified.jsonl"
)

SUMMARY_FILE = Path(
    "output/shop_apotheke_pack_lookup/"
    "medizinfuchs_pilot_amice_resolution_summary.json"
)


UNIT_ALIASES = {
    "st": "unit",
    "stk": "unit",
    "stück": "unit",
    "stueck": "unit",
    "unit": "unit",
    "milliliter": "ml",
    "ml": "ml",
    "gramm": "g",
    "g": "g",
    "milligramm": "mg",
    "mg": "mg",
    "mikrogramm": "µg",
    "µg": "µg",
    "ug": "µg",
    "liter": "l",
    "l": "l",
}


def normalise_number(value: Any) -> float | None:
    if value is None:
        return None

    try:
        return round(float(value), 6)
    except (TypeError, ValueError):
        return None


def normalise_text(value: Any) -> str | None:
    if value is None:
        return None

    text = re.sub(
        r"\s+",
        " ",
        str(value).strip().lower(),
    )

    if not text:
        return None

    return text


def normalise_unit(value: Any) -> str | None:
    text = normalise_text(value)

    if text is None:
        return None

    return UNIT_ALIASES.get(text, text)


def extract_pack_quantities(
    value: str | None,
) -> tuple[tuple[float, str], ...]:
    """
    Extract all stated physical quantities from an AMIce pack label.

    Ordering is ignored so multipart values such as:
        1192 ml, 2000 ml, 752 ml
    and:
        752 ml, 1192 ml, 2000 ml
    produce the same signature.
    """

    if not value:
        return ()

    matches = re.findall(
        r"(\d+(?:[.,]\d+)?)\s*"
        r"(Stück|St|Stk|ml|Milliliter|l|Liter|"
        r"mg|Milligramm|g|Gramm|µg|ug|Mikrogramm)\b",
        str(value),
        flags=re.IGNORECASE,
    )

    quantities = []

    for number, unit in matches:
        quantities.append((
            round(float(number.replace(",", ".")), 6),
            normalise_unit(unit) or "",
        ))

    return tuple(sorted(quantities))


def presentation_label_class(
    pack_size_text: str | None,
) -> str:
    text = normalise_text(pack_size_text) or ""

    if "unverkäufliches muster" in text:
        return "SAMPLE"

    if "klinikpackung" in text:
        return "CLINIC_PACK"

    if "originalpackung" in text:
        return "ORIGINAL_PACK"

    return "OTHER"


def core_pack_signature(
    candidate: dict[str, Any],
) -> tuple[Any, ...]:
    """
    Canonical pack identity for this use case.

    Internal subdivisions such as 1 x 100, 2 x 50 and 4 x 25
    are deliberately ignored when they describe the same overall
    pack quantity.

    Multipart component quantities are retained, with ordering ignored.
    """

    quantities = extract_pack_quantities(
        candidate.get("pack_size_text")
    )

    return (
        quantities,
        normalise_unit(candidate.get("quantity_unit")),
    )

def immediate_container_signature(
    candidate: dict[str, Any],
) -> str | None:
    value = normalise_text(
        candidate.get("inner_container_type")
    )

    if value not in {
        None,
        "",
        "information nicht vorhanden",
        "- keine angabe",
        "keine angabe",
    }:
        return value

    raw = normalise_text(
        candidate.get("raw_inner_container")
    ) or ""

    recognised = (
        "blisterpackung",
        "flasche",
        "durchstechflasche",
        "ampulle",
        "fertigspritze",
        "zweikammerfertigspritze",
        "fertigpen",
        "patrone",
        "beutel",
        "sachet",
        "tube",
    )

    found = [
        container
        for container in recognised
        if container in raw
    ]

    if found:
        return "|".join(sorted(set(found)))

    return value


def matching_candidates(
    row: dict[str, Any],
) -> list[dict[str, Any]]:
    matching_ids = set(
        row.get("matching_pack_ids") or []
    )

    return [
        candidate
        for candidate in row.get("candidate_matches") or []
        if candidate.get("bfarm_pack_id") in matching_ids
    ]


def distinct_values(
    candidates: list[dict[str, Any]],
    getter,
) -> list[Any]:
    values = {
        getter(candidate)
        for candidate in candidates
    }

    values.discard(None)
    values.discard("")

    return sorted(values, key=str)


def classify_candidates(
    candidates: list[dict[str, Any]],
) -> dict[str, Any]:
    core_signatures = {
        core_pack_signature(candidate)
        for candidate in candidates
    }

    immediate_containers = distinct_values(
        candidates,
        immediate_container_signature,
    )

    materials = distinct_values(
        candidates,
        lambda candidate: normalise_text(
            candidate.get("inner_container_material")
        ),
    )

    outer_containers = distinct_values(
        candidates,
        lambda candidate: normalise_text(
            candidate.get("outer_container_type")
        ),
    )

    presentation_labels = distinct_values(
        candidates,
        lambda candidate: presentation_label_class(
            candidate.get("pack_size_text")
        ),
    )

    included_devices = distinct_values(
        candidates,
        lambda candidate: normalise_text(
            candidate.get("included_device")
        ),
    )

    differing_attributes = []

    if len(core_signatures) > 1:
        differing_attributes.append(
            "canonical_pack_structure"
        )

    if len(immediate_containers) > 1:
        differing_attributes.append(
            "immediate_container_type"
        )

    if len(materials) > 1:
        differing_attributes.append(
            "immediate_container_material"
        )

    if len(outer_containers) > 1:
        differing_attributes.append(
            "outer_container_type"
        )

    if len(presentation_labels) > 1:
        differing_attributes.append(
            "regulatory_presentation_label"
        )

    if len(included_devices) > 1:
        differing_attributes.append(
            "included_device"
        )

    # Same canonical pack. Differences are only AMIce duplication,
    # material wording or packaging hierarchy noise.
    noise_only = set(differing_attributes).issubset({
        "immediate_container_material",
        "outer_container_type",
        "regulatory_presentation_label",
    })

    if len(core_signatures) == 1 and (
        not differing_attributes or noise_only
    ):
        return {
            "classification_status": "RESOLVED",
            "resolution_detail": (
                "EQUIVALENT_AMICE_ROWS_COLLAPSED"
                if len(candidates) > 1
                else "UNIQUE_AMICE_PRESENTATION"
            ),
            "unresolved_attributes": [],
            "differing_attributes": differing_attributes,
        }

    if (
        len(core_signatures) == 1
        and "immediate_container_type"
        in differing_attributes
        and not {
            "canonical_pack_structure",
            "included_device",
        }.intersection(differing_attributes)
    ):
        return {
            "classification_status": "RESOLVED",
            "resolution_detail": (
                "PACK_CONTENTS_RESOLVED_CONTAINER_VARIANT_RETAINED"
            ),
            "unresolved_attributes": [],
            "retained_variant_attributes": [
                "immediate_container_type",
                *(
                    ["immediate_container_material"]
                    if "immediate_container_material"
                    in differing_attributes
                    else []
                ),
            ],
            "differing_attributes": differing_attributes,
        }

    if (
        len(core_signatures) == 1
        and differing_attributes == [
            "regulatory_presentation_label"
        ]
    ):
        return {
            "classification_status": "PARTIALLY_RESOLVED",
            "resolution_detail": (
                "PACK_RESOLVED_REGULATORY_LABEL_UNRESOLVED"
            ),
            "unresolved_attributes": [
                "regulatory_presentation_label"
            ],
            "differing_attributes": differing_attributes,
        }

    return {
        "classification_status": "PARTIALLY_RESOLVED",
        "resolution_detail": (
            "PACK_RESOLVED_PRESENTATION_STRUCTURE_UNRESOLVED"
        ),
        "unresolved_attributes": differing_attributes,
        "differing_attributes": differing_attributes,
    }


def classify_row(
    row: dict[str, Any],
) -> dict[str, Any]:
    raw_status = row.get("match_status") or "UNKNOWN"
    parsed = row.get("parsed_medizinfuchs_pack") or {}
    candidates = matching_candidates(row)

    provenance = {
        "source_bfarm_pack_ids": [
            candidate.get("bfarm_pack_id")
            for candidate in candidates
        ],
        "source_bfarm_pack_id_count": len(candidates),
        "multiple_amice_rows": len(candidates) > 1,
    }

    resolved_pack = {
        "raw_text": parsed.get("raw_text"),
        "container_count": parsed.get("container_count"),
        "quantity_per_container": parsed.get(
            "quantity_per_container"
        ),
        "total_quantity": parsed.get("total_quantity"),
        "quantity_unit": parsed.get("quantity_unit"),
        "saleable_pack_count": parsed.get(
            "saleable_pack_count"
        ),
        "dosage_form": (
            row.get("source_form")
            or row.get("dosage_form")
        ),
    }

    if raw_status == "SALEABLE_PACK_LEVEL_REVIEW":
        return {
            "classification_status": "REVIEW",
            "resolution_detail": (
                "SALEABLE_COMBINATION_PACK_CONTENTS_UNRESOLVED"
            ),
            "pack_resolution_status": "PACK_LEVEL_REVIEW",
            "resolved_pack": resolved_pack,
            "unresolved_attributes": [
                "combination_pack_contents"
            ],
            "provenance": provenance,
        }

    if not candidates:
        return {
            "classification_status": "UNRESOLVED",
            "resolution_detail": (
                "NO_AMICE_PRESENTATION_RECONCILIATION"
            ),
            "pack_resolution_status": (
                "PACK_RETRIEVED_BUT_NOT_RECONCILED"
            ),
            "resolved_pack": resolved_pack,
            "unresolved_attributes": [
                "amice_presentation"
            ],
            "provenance": provenance,
        }

    candidate_result = classify_candidates(candidates)

    provenance["equivalent_amice_rows_collapsed"] = (
        candidate_result["classification_status"] == "RESOLVED"
        and candidate_result["resolution_detail"]
        == "EQUIVALENT_AMICE_ROWS_COLLAPSED"
    )

    return {
        **candidate_result,
        "pack_resolution_status": "PACK_RESOLVED",
        "resolved_pack": resolved_pack,
        "candidate_immediate_container_types": (
            distinct_values(
                candidates,
                immediate_container_signature,
            )
        ),
        "candidate_presentation_labels": (
            distinct_values(
                candidates,
                lambda candidate: presentation_label_class(
                    candidate.get("pack_size_text")
                ),
            )
        ),
        "provenance": provenance,
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Classify Medizinfuchs-to-AMIce pack "
            "reconciliation outcomes."
        )
    )
    parser.add_argument(
        "--input",
        type=Path,
        default=INPUT_FILE,
        help="Matcher output JSONL file.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=OUTPUT_FILE,
        help="Classified output JSONL file.",
    )
    parser.add_argument(
        "--summary-output",
        type=Path,
        default=None,
        help=(
            "Optional summary JSON path. By default it is "
            "derived from --output."
        ),
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()

    input_file = args.input
    output_file = args.output
    summary_file = (
        args.summary_output
        if args.summary_output is not None
        else output_file.with_name(
            f"{output_file.stem}_summary.json"
        )
    )
    output_rows = []

    classification_counts = Counter()
    detail_counts = Counter()
    pack_status_counts = Counter()

    with input_file.open(encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue

            row = json.loads(line)
            resolution = classify_row(row)

            output_rows.append({
                **row,
                "resolution": resolution,
            })

            classification_counts[
                resolution["classification_status"]
            ] += 1

            detail_counts[
                resolution["resolution_detail"]
            ] += 1

            pack_status_counts[
                resolution["pack_resolution_status"]
            ] += 1

    output_file.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    with output_file.open(
        "w",
        encoding="utf-8",
    ) as handle:
        for row in output_rows:
            handle.write(
                json.dumps(
                    row,
                    ensure_ascii=False,
                )
                + "\n"
            )

    summary = {
        "record_count": len(output_rows),
        "classification_statuses": dict(
            classification_counts
        ),
        "resolution_details": dict(
            detail_counts
        ),
        "pack_resolution_statuses": dict(
            pack_status_counts
        ),
    }

    summary_file.write_text(
        json.dumps(
            summary,
            indent=2,
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )

    print("Classification:")
    for status, count in classification_counts.most_common():
        print(f"{count:4d}  {status}")

    print("\nResolution details:")
    for status, count in detail_counts.most_common():
        print(f"{count:4d}  {status}")

    print()
    print(f"Wrote: {output_file}")
    print(f"Wrote: {summary_file}")


if __name__ == "__main__":
    main()
