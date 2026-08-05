#!/usr/bin/env python3

import json
from collections import Counter
from pathlib import Path
from typing import Any, Iterator


SAMPLE_FILE = Path(
    "output/medknowledge_mapping/assessment/"
    "representative_2360_analysis/"
    "medk_representative_2360_joined_assessment.jsonl"
)

ENRICHED_FILES = [
    Path("output/evaluation/medk_locked_evaluation_1600_enriched.jsonl"),
    Path("output/development/medk_development_1400.jsonl"),
]

BATCH_DIRECTORIES = [
    Path(
        "output/cohorts/medk_mapping_3000/"
        "locked_evaluation_batches"
    ),
]

OUTPUT_FILE = Path(
    "output/medknowledge_pack_matching/"
    "medk_2360_amice_pack_association_experiment.jsonl"
)

SUMMARY_FILE = Path(
    "output/medknowledge_pack_matching/"
    "medk_2360_amice_pack_association_experiment_summary.json"
)


def normalise_pzn(value: Any) -> str | None:
    if value is None:
        return None

    digits = "".join(
        character
        for character in str(value)
        if character.isdigit()
    )

    return digits.zfill(8) if digits else None


def read_jsonl(path: Path) -> Iterator[dict[str, Any]]:
    with path.open(encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            if not line.strip():
                continue

            try:
                value = json.loads(line)
            except json.JSONDecodeError as exc:
                raise RuntimeError(
                    f"Invalid JSON in {path}:{line_number}: {exc}"
                ) from exc

            if isinstance(value, dict):
                yield value


def get_presentations(
    record: dict[str, Any],
) -> list[dict[str, Any]]:
    value = record.get("bfarm_pack_presentations")

    if not isinstance(value, list):
        return []

    return [
        item
        for item in value
        if isinstance(item, dict)
    ]


def get_bfarm_source_pack(
    record: dict[str, Any],
) -> dict[str, Any] | None:
    match = record.get("bfarm_pack_match")

    if not isinstance(match, dict):
        return None

    source_pack = match.get("source_pack")

    if not isinstance(source_pack, dict):
        return None

    if not any(
        source_pack.get(key) not in (None, "", [], {})
        for key in (
            "total_quantity",
            "quantity_unit",
            "quantity_per_inner_container",
            "inner_container_count",
            "inner_container_type",
            "raw_pack_text",
        )
    ):
        return None

    return source_pack


sample_by_pzn: dict[str, dict[str, Any]] = {}

for record in read_jsonl(SAMPLE_FILE):
    pzn = normalise_pzn(record.get("pzn"))

    if pzn:
        sample_by_pzn[pzn] = record


enriched_by_pzn: dict[str, dict[str, Any]] = {}
enriched_source_file_by_pzn: dict[str, str] = {}

for path in ENRICHED_FILES:
    for record in read_jsonl(path):
        pzn = normalise_pzn(record.get("pzn"))

        if pzn not in sample_by_pzn:
            continue

        current = enriched_by_pzn.get(pzn)
        current_presentations = get_presentations(current or {})
        new_presentations = get_presentations(record)

        if (
            current is None
            or len(new_presentations) > len(current_presentations)
        ):
            enriched_by_pzn[pzn] = record
            enriched_source_file_by_pzn[pzn] = str(path)


batch_by_pzn: dict[str, dict[str, Any]] = {}

for directory in BATCH_DIRECTORIES:
    if not directory.exists():
        continue

    for path in sorted(directory.glob("*.json")):
        payload = json.loads(path.read_text(encoding="utf-8"))

        if not isinstance(payload, dict):
            continue

        records = payload.get("records")

        if not isinstance(records, list):
            continue

        for record in records:
            if not isinstance(record, dict):
                continue

            pzn = normalise_pzn(record.get("pzn"))

            if pzn in sample_by_pzn:
                batch_by_pzn[pzn] = record


rows = []
counts = Counter()

for pzn, sample in sorted(sample_by_pzn.items()):
    enriched = enriched_by_pzn.get(pzn, {})
    batch_source = batch_by_pzn.get(pzn, {})
    packs = get_presentations(enriched)

    if not packs:
        continue

    batch_source_pack = batch_source.get("source_pack")

    if not isinstance(batch_source_pack, dict):
        batch_source_pack = None

    enriched_source_pack = get_bfarm_source_pack(enriched)

    source_pack = batch_source_pack or enriched_source_pack

    festbetrag_context = batch_source.get(
        "festbetrag_pack_context"
    )

    if not isinstance(festbetrag_context, dict):
        festbetrag_context = None

    source_name = (
        batch_source.get("source_name")
        or enriched.get("drug_name")
        or sample.get("product_name")
    )

    source_form = (
        batch_source.get("source_form")
        or enriched.get("drug_form")
    )

    source_row = (
        batch_source.get("source_row")
        if batch_source
        else enriched.get("source_row")
    )

    source_record_method = (
        "BATCH_RECORD"
        if batch_source
        else "ENRICHED_RECORD_FALLBACK"
    )

    row = {
        "pzn": pzn,
        "product_name": sample.get("product_name"),
        "source_row": source_row,
        "source_name": source_name,
        "source_form": source_form,
        "source_pharmaceutical_products": (
            batch_source.get("source_pharmaceutical_products")
            or []
        ),
        "source_pack": source_pack,
        "source_pack_origin": (
            "BATCH_SOURCE_PACK"
            if batch_source_pack
            else (
                "ENRICHED_BFARM_PACK_MATCH"
                if enriched_source_pack
                else None
            )
        ),
        "festbetrag_pack_context": festbetrag_context,
        "source_record_method": source_record_method,
        "enriched_source_file": (
            enriched_source_file_by_pzn.get(pzn)
        ),
        "global_document_id": enriched.get(
            "global_document_id"
        ),
        "document_url": enriched.get("document_url"),
        "bfarm_pack_presentations": packs,
        "bfarm_pack_match": enriched.get(
            "bfarm_pack_match"
        ),
        "amice_presentation_count": len(packs),
    }

    rows.append(row)

    counts["records"] += 1
    counts["presentation_objects"] += len(packs)
    counts[source_record_method] += 1

    if source_pack:
        counts["source_pack_available"] += 1

    if festbetrag_context:
        counts["festbetrag_context_available"] += 1

    if source_name:
        counts["source_name_available"] += 1

    if source_form:
        counts["source_form_available"] += 1


OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)

with OUTPUT_FILE.open("w", encoding="utf-8") as handle:
    for row in rows:
        handle.write(
            json.dumps(row, ensure_ascii=False) + "\n"
        )


summary = {
    "representative_sample_count": len(sample_by_pzn),
    "records_with_amice_presentations": len(rows),
    "records_using_batch_source": counts["BATCH_RECORD"],
    "records_using_enriched_fallback": (
        counts["ENRICHED_RECORD_FALLBACK"]
    ),
    "records_with_source_pack": (
        counts["source_pack_available"]
    ),
    "records_with_festbetrag_context": (
        counts["festbetrag_context_available"]
    ),
    "records_with_source_name": (
        counts["source_name_available"]
    ),
    "records_with_source_form": (
        counts["source_form_available"]
    ),
    "amice_presentation_objects": (
        counts["presentation_objects"]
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

print(json.dumps(summary, indent=2, ensure_ascii=False))
