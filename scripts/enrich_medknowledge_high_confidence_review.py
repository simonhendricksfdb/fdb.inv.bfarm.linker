#!/usr/bin/env python3

from __future__ import annotations

import csv
import json
from pathlib import Path


REVIEW_SOURCE = Path(
    "output/medknowledge_mapping/assessment/vector_retrieval/"
    "conventional_300/analysis/"
    "medk_conventional_300_high_confidence_review.csv"
)

HYBRID_SOURCE = Path(
    "output/medknowledge_mapping/assessment/vector_retrieval/"
    "conventional_300/hybrid/"
    "medk_conventional_300_hybrid_rescored.jsonl"
)

TARGET_INDEX = Path(
    "output/medknowledge_mapping/reference/"
    "medknowledge_gcn_retrieval_index.jsonl"
)

OUTPUT = Path(
    "output/medknowledge_mapping/assessment/vector_retrieval/"
    "conventional_300/analysis/"
    "medk_conventional_300_high_confidence_review_enriched.csv"
)


def normalise_pzn(value: object) -> str:
    text = str(value or "").strip()
    return text.zfill(8) if text.isdigit() else text


def load_jsonl(path: Path) -> list[dict]:
    records = []

    with path.open(encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            if not line.strip():
                continue

            try:
                records.append(json.loads(line))
            except json.JSONDecodeError as exc:
                raise SystemExit(
                    f"Invalid JSON in {path} line {line_number}: {exc}"
                ) from exc

    return records


def stringify(value: object) -> str:
    if value in (None, "", [], {}):
        return ""

    if isinstance(value, list):
        return " | ".join(str(item) for item in value)

    if isinstance(value, dict):
        return json.dumps(value, ensure_ascii=False)

    return str(value)


def main() -> int:
    if not REVIEW_SOURCE.exists():
        raise SystemExit(f"Review CSV not found: {REVIEW_SOURCE}")

    hybrid_records = load_jsonl(HYBRID_SOURCE)
    target_records = load_jsonl(TARGET_INDEX)

    hybrid_by_pzn = {
        normalise_pzn(record.get("pzn")): record
        for record in hybrid_records
    }

    target_by_gcn = {
        str(
            record.get("gcn_seqno")
            or record.get("gcn")
            or record.get("GCN_SEQNO")
            or ""
        ): record
        for record in target_records
    }

    with REVIEW_SOURCE.open(
        encoding="utf-8",
        newline="",
    ) as handle:
        review_rows = list(csv.DictReader(handle))

    # Remove malformed or duplicate PZN rows.
    valid_rows = []
    seen_pzns = set()

    for row in review_rows:
        pzn = normalise_pzn(row.get("pzn"))

        if not pzn.isdigit() or len(pzn) != 8:
            print(f"Skipping malformed PZN row: {row}")
            continue

        if pzn in seen_pzns:
            print(f"Skipping duplicate PZN: {pzn}")
            continue

        seen_pzns.add(pzn)
        row["pzn"] = pzn
        valid_rows.append(row)

    if len(valid_rows) != 12:
        raise SystemExit(
            f"Expected 12 valid unique review rows, found {len(valid_rows)}."
        )

    extra_fields = [
        "hybrid_gcn",
        "target_generic_name",
        "target_names",
        "target_ingredients",
        "target_strength_text",
        "target_strengths",
        "target_dose_form",
        "target_route",
        "target_product_count",
    ]

    output_rows = []

    for row in valid_rows:
        pzn = row["pzn"]
        hybrid = hybrid_by_pzn.get(pzn)

        if hybrid is None:
            raise SystemExit(f"Hybrid record not found for PZN {pzn}")

        gcn = str(hybrid.get("rescored_top_gcn") or "")
        target = target_by_gcn.get(gcn)

        if target is None:
            raise SystemExit(
                f"Target GCN {gcn} not found for PZN {pzn}"
            )

        enriched = dict(row)
        enriched.update(
            {
                "hybrid_gcn": gcn,
                "target_generic_name": stringify(
                    target.get("generic_name")
                ),
                "target_names": stringify(
                    target.get("names")
                ),
                "target_ingredients": stringify(
                    target.get("ingredient_names")
                    or target.get("ingredients")
                ),
                "target_strength_text": stringify(
                    target.get("strength_text")
                ),
                "target_strengths": stringify(
                    target.get("strengths")
                ),
                "target_dose_form": stringify(
                    target.get("dose_form")
                ),
                "target_route": stringify(
                    target.get("route")
                ),
                "target_product_count": stringify(
                    target.get("product_count")
                ),
            }
        )

        output_rows.append(enriched)

    fieldnames = list(valid_rows[0].keys()) + extra_fields

    with OUTPUT.open(
        "w",
        encoding="utf-8",
        newline="",
    ) as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=fieldnames,
        )
        writer.writeheader()
        writer.writerows(output_rows)

    print(f"Records: {len(output_rows)}")
    print(f"Output:  {OUTPUT}")
    print()

    for row in output_rows:
        print("=" * 80)
        print(f"PZN:        {row['pzn']}")
        print(f"Product:    {row['product_name']}")
        print(f"GCN:        {row['hybrid_gcn']}")
        print(f"Candidate:  {row['target_generic_name']}")
        print(f"Strength:   {row['target_strength_text']}")
        print(f"Strengths:  {row['target_strengths']}")
        print(f"Dose form:  {row['target_dose_form']}")
        print(f"Route:      {row['target_route']}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
