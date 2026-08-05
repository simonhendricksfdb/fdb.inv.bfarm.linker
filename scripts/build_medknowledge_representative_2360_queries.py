#!/usr/bin/env python3
"""Build canonical vector queries for the representative 2,360-record cohort."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Any

from build_medknowledge_vector_documents import (
    load_jsonl,
    load_mapping,
    normalise_unit,
    source_document,
)


DEFAULT_SOURCE = (
    "output/medknowledge_mapping/assessment/analysis/"
    "medk_assessment_2360_rescored_with_cohort.jsonl"
)
DEFAULT_OUTPUT = (
    "output/medknowledge_mapping/assessment/vector_retrieval/"
    "representative_2360/documents/"
    "medk_representative_2360_vector_queries.jsonl"
)
DEFAULT_SUMMARY = (
    "output/medknowledge_mapping/assessment/vector_retrieval/"
    "representative_2360/documents/"
    "medk_representative_2360_vector_queries_summary.json"
)
DEFAULT_ROUTE_MAPPING = "output/terminology/mappings/route_mapping.csv"
DEFAULT_UNIT_MAPPING = "output/terminology/mappings/unit_mapping.csv"
DEFAULT_EXPECTED_RECORDS = 2360


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Build canonical vector-query documents for the full "
            "representative MedKnowledge assessment cohort."
        )
    )
    parser.add_argument("--source", default=DEFAULT_SOURCE)
    parser.add_argument("--output", default=DEFAULT_OUTPUT)
    parser.add_argument("--summary", default=DEFAULT_SUMMARY)
    parser.add_argument("--route-mapping", default=DEFAULT_ROUTE_MAPPING)
    parser.add_argument("--unit-mapping", default=DEFAULT_UNIT_MAPPING)
    parser.add_argument(
        "--expected-records",
        type=int,
        default=DEFAULT_EXPECTED_RECORDS,
    )
    return parser.parse_args()


def write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)

    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(
                json.dumps(
                    row,
                    ensure_ascii=False,
                    separators=(",", ":"),
                )
                + "\n"
            )


def main() -> int:
    args = parse_args()

    source_path = Path(args.source)
    output_path = Path(args.output)
    summary_path = Path(args.summary)
    route_mapping_path = Path(args.route_mapping)
    unit_mapping_path = Path(args.unit_mapping)

    for path in (
        source_path,
        route_mapping_path,
        unit_mapping_path,
    ):
        if not path.exists():
            raise SystemExit(f"Input file not found: {path}")

    records = load_jsonl(source_path)

    if len(records) != args.expected_records:
        raise SystemExit(
            f"Expected {args.expected_records} records, "
            f"found {len(records)}."
        )

    pzns = [
        str(record.get("pzn") or "").strip()
        for record in records
    ]

    if any(not pzn for pzn in pzns):
        raise SystemExit("One or more records have no PZN.")

    if len(set(pzns)) != len(pzns):
        raise SystemExit("Duplicate PZNs found in source cohort.")

    route_mapping = load_mapping(
        route_mapping_path,
        ("canonical_english_term", "route_group"),
    )
    unit_mapping = load_mapping(
        unit_mapping_path,
        ("canonical_english_term", "terminology_code"),
        key_normaliser=normalise_unit,
    )

    query_rows: list[dict[str, Any]] = []

    for position, record in enumerate(records, start=1):
        # source_document() was originally built for a source file whose
        # decision field was named baseline_top_decision. In the frozen
        # full assessment cohort, the equivalent field is top_decision.
        compatible_record = dict(record)
        compatible_record["baseline_top_decision"] = record.get(
            "top_decision"
        )

        query = source_document(
            compatible_record,
            route_mapping,
            unit_mapping,
        )

        query["experiment_position"] = position
        query["baseline_rescored_top_gcn"] = record.get(
            "rescored_top_gcn"
        )
        query["baseline_original_top_gcn"] = record.get(
            "original_top_gcn"
        )
        query["baseline_record_decision_reason"] = record.get(
            "record_decision_reason"
        )
        query["review_primary_bucket"] = record.get(
            "review_primary_bucket"
        )
        query["review_categories"] = record.get(
            "review_categories"
        ) or []
        query["non_conventional_gate"] = record.get(
            "non_conventional_gate"
        )

        query_rows.append(query)

    if any(not row["embedding_text"].strip() for row in query_rows):
        raise SystemExit("One or more query documents have empty text.")

    if len(
        {row["document_id"] for row in query_rows}
    ) != len(query_rows):
        raise SystemExit("Duplicate query document IDs.")

    write_jsonl(output_path, query_rows)

    decision_counts = Counter(
        row.get("baseline_top_decision")
        for row in query_rows
    )

    summary = {
        "source": str(source_path),
        "output": str(output_path),
        "records": len(query_rows),
        "unique_pzns": len(set(pzns)),
        "decision_counts": dict(
            sorted(decision_counts.items())
        ),
        "queries_with_declared_strengths": sum(
            bool(row.get("declared_strengths"))
            for row in query_rows
        ),
        "queries_with_canonical_strengths": sum(
            bool(row.get("canonical_strengths"))
            for row in query_rows
        ),
        "queries_with_canonical_route_groups": sum(
            bool(row.get("canonical_route_groups"))
            for row in query_rows
        ),
        "queries_with_empty_embedding_text": sum(
            not str(row.get("embedding_text") or "").strip()
            for row in query_rows
        ),
    }

    summary_path.parent.mkdir(parents=True, exist_ok=True)
    summary_path.write_text(
        json.dumps(
            summary,
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    print(json.dumps(summary, ensure_ascii=False, indent=2))

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
