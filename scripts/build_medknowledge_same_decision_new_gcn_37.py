#!/usr/bin/env python3

from __future__ import annotations

import csv
import json
from pathlib import Path


CHANGED_SOURCE = Path(
    "output/medknowledge_mapping/assessment/vector_retrieval/"
    "conventional_300/analysis/"
    "medk_conventional_300_changed_candidates.csv"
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
    "medk_conventional_300_same_decision_new_gcn_37.csv"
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
    if not CHANGED_SOURCE.exists():
        raise SystemExit(f"File not found: {CHANGED_SOURCE}")

    with CHANGED_SOURCE.open(
        encoding="utf-8",
        newline="",
    ) as handle:
        changed_rows = list(csv.DictReader(handle))

    selected = [
        row
        for row in changed_rows
        if row.get("outcome_change") == "SAME_DECISION_NEW_GCN"
    ]

    if len(selected) != 37:
        raise SystemExit(
            f"Expected 37 SAME_DECISION_NEW_GCN rows, found {len(selected)}"
        )

    hybrid_by_pzn = {
        normalise_pzn(record.get("pzn")): record
        for record in load_jsonl(HYBRID_SOURCE)
    }

    target_by_gcn = {
        str(
            record.get("gcn_seqno")
            or record.get("gcn")
            or record.get("GCN_SEQNO")
            or ""
        ): record
        for record in load_jsonl(TARGET_INDEX)
    }

    output_rows = []

    for row in selected:
        pzn = normalise_pzn(row["pzn"])
        hybrid = hybrid_by_pzn.get(pzn)

        if hybrid is None:
            raise SystemExit(f"Hybrid record not found for PZN {pzn}")

        gcn = str(hybrid.get("rescored_top_gcn") or "")
        target = target_by_gcn.get(gcn)

        if target is None:
            raise SystemExit(
                f"Target GCN {gcn} not found for PZN {pzn}"
            )

        output_rows.append(
            {
                "pzn": pzn,
                "product_name": row.get("product_name", ""),
                "baseline_decision": row.get("baseline_decision", ""),
                "baseline_gcn": row.get("baseline_gcn", ""),
                "baseline_candidate": row.get("baseline_candidate", ""),
                "baseline_score": row.get("baseline_score", ""),
                "hybrid_decision": row.get("hybrid_decision", ""),
                "hybrid_gcn": gcn,
                "hybrid_candidate": row.get("hybrid_candidate", ""),
                "hybrid_score": row.get("hybrid_score", ""),
                "vector_rank": row.get("vector_rank", ""),
                "vector_similarity": row.get("vector_similarity", ""),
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
                "ingredient_check": "",
                "strength_check": "",
                "dose_form_check": "",
                "route_check": "",
                "overall_conclusion": "",
                "reviewer_confidence": "",
                "reviewer_notes": "",
            }
        )

    output_rows.sort(key=lambda row: row["pzn"])

    with OUTPUT.open(
        "w",
        encoding="utf-8",
        newline="",
    ) as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=output_rows[0].keys(),
        )
        writer.writeheader()
        writer.writerows(output_rows)

    print(f"Records: {len(output_rows)}")
    print(f"Output:  {OUTPUT}")
    print()

    for row in output_rows:
        print("=" * 100)
        print(f"PZN:        {row['pzn']}")
        print(f"Product:    {row['product_name']}")
        print(f"Decision:   {row['hybrid_decision']}")
        print(f"Baseline:   {row['baseline_candidate']}")
        print(f"Candidate:  {row['target_generic_name']}")
        print(f"Strength:   {row['target_strength_text']}")
        print(f"Dose form:  {row['target_dose_form']}")
        print(f"Route:      {row['target_route']}")
        print(
            f"Vector:     rank {row['vector_rank']}, "
            f"similarity {row['vector_similarity']}"
        )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
