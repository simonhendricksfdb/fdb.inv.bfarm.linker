#!/usr/bin/env python3
"""Build canonical vector documents for MedKnowledge targets and source medicines."""

from __future__ import annotations

import argparse
import csv
import json
import re
import unicodedata
from pathlib import Path
from typing import Any

from retrieve_medknowledge_review_candidates import normalise


DEFAULT_TARGET_SOURCE = (
    "output/medknowledge_mapping/reference/"
    "medknowledge_gcn_retrieval_index.jsonl"
)
DEFAULT_QUERY_SOURCE = (
    "output/medknowledge_mapping/assessment/vector_retrieval/"
    "medk_low_and_no_plausibility_1061_source_features.jsonl"
)
DEFAULT_OUTPUT_DIR = (
    "output/medknowledge_mapping/assessment/vector_retrieval/documents"
)
DEFAULT_ROUTE_MAPPING = "output/terminology/mappings/route_mapping.csv"
DEFAULT_UNIT_MAPPING = "output/terminology/mappings/unit_mapping.csv"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Build canonical text documents for parallel MedKnowledge "
            "vector retrieval."
        )
    )
    parser.add_argument("--target-source", default=DEFAULT_TARGET_SOURCE)
    parser.add_argument("--query-source", default=DEFAULT_QUERY_SOURCE)
    parser.add_argument("--output-dir", default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--route-mapping", default=DEFAULT_ROUTE_MAPPING)
    parser.add_argument("--unit-mapping", default=DEFAULT_UNIT_MAPPING)
    parser.add_argument("--expected-targets", type=int, default=78981)
    parser.add_argument("--expected-queries", type=int, default=1061)
    return parser.parse_args()


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with path.open(encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            if not line.strip():
                continue
            try:
                value = json.loads(line)
            except json.JSONDecodeError as exc:
                raise SystemExit(
                    f"{path}: invalid JSON on line {line_number}: {exc}"
                ) from exc
            if not isinstance(value, dict):
                raise SystemExit(
                    f"{path}: line {line_number} is not a JSON object."
                )
            rows.append(value)
    return rows


def normalise_unit(value: Any) -> str:
    """Normalise unit terms without collapsing microgram into gram."""
    if value is None:
        return ""

    text = str(value).strip().casefold()
    text = text.replace("µ", "micro")
    text = text.replace("μ", "micro")

    text = unicodedata.normalize("NFKD", text)
    text = "".join(
        character
        for character in text
        if not unicodedata.combining(character)
    )

    text = re.sub(r"[^a-z0-9%]+", " ", text)

    return re.sub(r"\s+", " ", text).strip()


def load_mapping(
    path: Path,
    value_fields: tuple[str, ...],
    key_normaliser=normalise,
) -> dict[str, dict[str, str]]:
    mapping: dict[str, dict[str, str]] = {}

    with path.open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            if not str(row.get("mapping_status") or "").startswith("MAPPED"):
                continue

            key = key_normaliser(row.get("german_term"))
            if not key:
                continue

            values = {
                field: str(row.get(field) or "").strip()
                for field in value_fields
            }
            mapping[key] = values

    return mapping


def unique_text(values: list[Any]) -> list[str]:
    output: list[str] = []
    seen: set[str] = set()

    for value in values:
        if value is None:
            continue
        text = " ".join(str(value).strip().split())
        if not text:
            continue
        key = text.casefold()
        if key in seen:
            continue
        seen.add(key)
        output.append(text)

    return output


def labelled_line(label: str, values: list[Any]) -> str | None:
    cleaned = unique_text(values)
    if not cleaned:
        return None
    return f"{label}: {'; '.join(cleaned)}"


def target_document(record: dict[str, Any]) -> dict[str, Any]:
    parts = [
        labelled_line("Generic medicine", [record.get("generic_name")]),
        labelled_line("Ingredients", record.get("ingredient_names") or []),
        labelled_line("Strengths", record.get("strengths") or []),
        labelled_line("Dose form", [record.get("dose_form")]),
        labelled_line("Route", [record.get("route")]),
        labelled_line("Known names", record.get("names") or []),
    ]

    return {
        "document_id": f"GCN-{record.get('gcn_seqno')}",
        "gcn_seqno": record.get("gcn_seqno"),
        "generic_medids": record.get("generic_medids") or [],
        "direct_medids": record.get("direct_medids") or [],
        "generic_name": record.get("generic_name"),
        "ingredient_names": record.get("ingredient_names") or [],
        "ingredient_count": record.get("ingredient_count"),
        "strengths": record.get("strengths") or [],
        "dose_form": record.get("dose_form"),
        "route": record.get("route"),
        "names": record.get("names") or [],
        "manual_review_required": record.get("manual_review_required") is True,
        "manual_review_reason": record.get("manual_review_reason"),
        "embedding_text": "\n".join(part for part in parts if part),
    }


def canonical_route_values(
    routes: list[Any],
    route_mapping: dict[str, dict[str, str]],
) -> tuple[list[str], list[str]]:
    terms: list[str] = []
    groups: list[str] = []

    for route in routes:
        entry = route_mapping.get(normalise(route))
        if not entry:
            continue
        if entry.get("canonical_english_term"):
            terms.append(entry["canonical_english_term"])
        if entry.get("route_group"):
            groups.append(entry["route_group"])

    return unique_text(terms), unique_text(groups)


def canonicalise_strength_text(
    value: Any,
    unit_mapping: dict[str, dict[str, str]],
) -> str:
    """Canonicalise units within a free-text strength expression."""
    if value is None:
        return ""

    text = " ".join(str(value).strip().split())

    if not text:
        return ""

    unit_pattern = re.compile(
        r"(?<![A-Za-z0-9])"
        r"(µg|μg|mcg|ug|mg|kg|g|ml|mL|l|L)"
        r"(?![A-Za-z0-9])"
    )

    def replace_unit(match: re.Match[str]) -> str:
        original_unit = match.group(0)
        entry = unit_mapping.get(
            normalise_unit(original_unit)
        )

        if not entry:
            return original_unit

        return (
            entry.get("canonical_english_term")
            or original_unit
        )

    text = unit_pattern.sub(replace_unit, text)

    return normalise(text)


def source_strength_values(
    record: dict[str, Any],
    unit_mapping: dict[str, dict[str, str]],
) -> tuple[list[str], list[str]]:
    original: list[str] = []
    canonical: list[str] = []

    for strength in record.get("declared_strengths") or []:
        if not isinstance(strength, dict):
            continue

        ingredient = strength.get("ingredient_name")
        strength_text = strength.get("strength_text")

        if ingredient and strength_text:
            original.append(f"{ingredient} {strength_text}")

            canonical_strength = canonicalise_strength_text(
                strength_text,
                unit_mapping,
            )

            canonical.append(
                f"{normalise(ingredient)} {canonical_strength}"
            )

        elif strength_text:
            original.append(str(strength_text))

            canonical.append(
                canonicalise_strength_text(
                    strength_text,
                    unit_mapping,
                )
            )

    for ingredient in record.get("ingredients") or []:
        if not isinstance(ingredient, dict):
            continue

        amount = ingredient.get("amount")
        amount_unit = ingredient.get("amount_unit")
        reference_quantity = ingredient.get("reference_quantity")
        reference_unit = ingredient.get("reference_unit")
        name = ingredient.get("name")

        if amount is None or not amount_unit:
            continue

        amount_text = (
            f"{amount:g}" if isinstance(amount, float) else str(amount)
        )
        original_text = f"{amount_text} {amount_unit}"

        amount_entry = unit_mapping.get(normalise_unit(amount_unit))
        canonical_amount_unit = (
            amount_entry.get("canonical_english_term")
            if amount_entry
            else None
        )
        canonical_text = (
            f"{amount_text} {canonical_amount_unit}"
            if canonical_amount_unit
            else ""
        )

        if reference_quantity is not None and reference_unit:
            reference_text = (
                f"{reference_quantity:g}"
                if isinstance(reference_quantity, float)
                else str(reference_quantity)
            )
            original_text += f" per {reference_text} {reference_unit}"

            reference_entry = unit_mapping.get(normalise_unit(reference_unit))
            canonical_reference_unit = (
                reference_entry.get("canonical_english_term")
                if reference_entry
                else None
            )
            if canonical_text and canonical_reference_unit:
                canonical_text += (
                    f" per {reference_text} {canonical_reference_unit}"
                )
            else:
                canonical_text = ""

        if name:
            original_text = f"{name} {original_text}"
            if canonical_text:
                canonical_text = f"{normalise(name)} {canonical_text}"

        original.append(original_text)
        if canonical_text:
            canonical.append(canonical_text)

    return unique_text(original), unique_text(canonical)


def source_document(
    record: dict[str, Any],
    route_mapping: dict[str, dict[str, str]],
    unit_mapping: dict[str, dict[str, str]],
) -> dict[str, Any]:
    original_ingredients = unique_text(
        record.get("ingredient_names") or []
    )
    canonical_ingredients = unique_text(
        [normalise(value) for value in original_ingredients]
    )

    original_forms = unique_text(record.get("dose_forms") or [])
    canonical_forms = unique_text(
        [normalise(value) for value in original_forms]
    )

    original_routes = unique_text(record.get("routes") or [])
    canonical_route_terms, canonical_route_groups = (
        canonical_route_values(original_routes, route_mapping)
    )

    original_strengths, canonical_strengths = source_strength_values(
        record,
        unit_mapping,
    )

    parts = [
        labelled_line(
            "Canonical source medicine",
            [normalise(record.get("product_name"))],
        ),
        labelled_line("Canonical ingredients", canonical_ingredients),
        labelled_line("Canonical strengths", canonical_strengths),
        labelled_line("Canonical dose forms", canonical_forms),
        labelled_line("Canonical route groups", canonical_route_groups),
        labelled_line("Canonical route terms", canonical_route_terms),
        labelled_line(
            "Original source medicine",
            [record.get("product_name")],
        ),
        labelled_line("Original ingredients", original_ingredients),
        labelled_line("Original strengths", original_strengths),
        labelled_line("Original dose forms", original_forms),
        labelled_line("Original routes", original_routes),
    ]

    return {
        "document_id": f"PZN-{record.get('pzn')}",
        "pzn": record.get("pzn"),
        "assessment_cohort": record.get("assessment_cohort"),
        "baseline_top_decision": record.get("baseline_top_decision"),
        "product_name": record.get("product_name"),
        "original_ingredient_names": original_ingredients,
        "canonical_ingredient_names": canonical_ingredients,
        "ingredient_count": record.get("ingredient_count"),
        "declared_strengths": record.get("declared_strengths") or [],
        "canonical_strengths": canonical_strengths,
        "original_dose_forms": original_forms,
        "canonical_dose_forms": canonical_forms,
        "original_routes": original_routes,
        "canonical_route_terms": canonical_route_terms,
        "canonical_route_groups": canonical_route_groups,
        "embedding_text": "\n".join(part for part in parts if part),
    }


def write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(
                json.dumps(row, ensure_ascii=False, separators=(",", ":"))
                + "\n"
            )


def main() -> int:
    args = parse_args()

    target_source = Path(args.target_source)
    query_source = Path(args.query_source)
    route_mapping_path = Path(args.route_mapping)
    unit_mapping_path = Path(args.unit_mapping)
    output_dir = Path(args.output_dir)

    for path in (
        target_source,
        query_source,
        route_mapping_path,
        unit_mapping_path,
    ):
        if not path.exists():
            raise SystemExit(f"Input file not found: {path}")

    route_mapping = load_mapping(
        route_mapping_path,
        ("canonical_english_term", "route_group"),
    )
    unit_mapping = load_mapping(
        unit_mapping_path,
        ("canonical_english_term", "terminology_code"),
        key_normaliser=normalise_unit,
    )

    target_records = load_jsonl(target_source)
    query_records = load_jsonl(query_source)

    if len(target_records) != args.expected_targets:
        raise SystemExit(
            f"Expected {args.expected_targets} targets, "
            f"found {len(target_records)}."
        )

    if len(query_records) != args.expected_queries:
        raise SystemExit(
            f"Expected {args.expected_queries} queries, "
            f"found {len(query_records)}."
        )

    target_rows = [target_document(record) for record in target_records]
    query_rows = [
        source_document(record, route_mapping, unit_mapping)
        for record in query_records
    ]

    target_ids = [row["document_id"] for row in target_rows]
    query_ids = [row["document_id"] for row in query_rows]

    if len(set(target_ids)) != len(target_ids):
        raise SystemExit("Duplicate target document IDs.")

    if len(set(query_ids)) != len(query_ids):
        raise SystemExit("Duplicate query document IDs.")

    if any(not row["embedding_text"].strip() for row in target_rows):
        raise SystemExit("One or more target documents have empty text.")

    if any(not row["embedding_text"].strip() for row in query_rows):
        raise SystemExit("One or more query documents have empty text.")

    output_dir.mkdir(parents=True, exist_ok=True)

    target_output = output_dir / "medknowledge_gcn_vector_documents.jsonl"
    query_output = output_dir / (
        "medk_low_and_no_plausibility_vector_queries.jsonl"
    )
    summary_output = output_dir / "vector_document_summary.json"

    write_jsonl(target_output, target_rows)
    write_jsonl(query_output, query_rows)

    summary = {
        "target_source": str(target_source),
        "query_source": str(query_source),
        "route_mapping": str(route_mapping_path),
        "unit_mapping": str(unit_mapping_path),
        "target_document_count": len(target_rows),
        "query_document_count": len(query_rows),
        "target_output": str(target_output),
        "query_output": str(query_output),
        "target_documents_with_strengths": sum(
            bool(row["strengths"]) for row in target_rows
        ),
        "query_documents_with_declared_strengths": sum(
            bool(row["declared_strengths"]) for row in query_rows
        ),
        "query_documents_with_canonical_route_group": sum(
            bool(row["canonical_route_groups"]) for row in query_rows
        ),
        "query_documents_with_canonical_strength": sum(
            bool(row["canonical_strengths"]) for row in query_rows
        ),
        "target_documents_manual_review_required": sum(
            row["manual_review_required"] for row in target_rows
        ),
    }

    summary_output.write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    print(f"Target documents:              {len(target_rows)}")
    print(f"Query documents:               {len(query_rows)}")
    print(
        "Queries with canonical route:  "
        f"{summary['query_documents_with_canonical_route_group']}"
    )
    print(
        "Queries with canonical strength: "
        f"{summary['query_documents_with_canonical_strength']}"
    )
    print(f"Targets output:                {target_output}")
    print(f"Queries output:                {query_output}")
    print(f"Summary:                       {summary_output}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
