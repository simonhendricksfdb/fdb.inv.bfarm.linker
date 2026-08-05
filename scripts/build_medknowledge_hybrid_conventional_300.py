#!/usr/bin/env python3
"""Build hybrid deterministic + vector candidate records for the 75-record pilot."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from retrieve_medknowledge_review_candidates import (
    best_similarity,
    ingredient_set_score,
    is_source_parenteral_nutrition,
    normalise,
)


DEFAULT_ASSESSMENT = (
    "output/medknowledge_mapping/assessment/analysis/"
    "medk_assessment_2360_rescored_with_cohort.jsonl"
)
DEFAULT_VECTOR_RESULTS = (
    "output/medknowledge_mapping/assessment/vector_retrieval/"
    "conventional_300/results/"
    "medk_conventional_300_top50_candidates.jsonl"
)
DEFAULT_TARGET_INDEX = (
    "output/medknowledge_mapping/reference/"
    "medknowledge_gcn_retrieval_index.jsonl"
)
DEFAULT_OUTPUT = (
    "output/medknowledge_mapping/assessment/vector_retrieval/"
    "conventional_300/hybrid/"
    "medk_conventional_300_hybrid_candidates.jsonl"
)
DEFAULT_SUMMARY = (
    "output/medknowledge_mapping/assessment/vector_retrieval/"
    "conventional_300/hybrid/"
    "medk_conventional_300_hybrid_candidates_summary.json"
)
DEFAULT_EXPECTED_RECORDS = 300


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Union deterministic and vector MedKnowledge candidates for "
            "the fixed 75-record pilot."
        )
    )
    parser.add_argument("--assessment", default=DEFAULT_ASSESSMENT)
    parser.add_argument("--vector-results", default=DEFAULT_VECTOR_RESULTS)
    parser.add_argument("--target-index", default=DEFAULT_TARGET_INDEX)
    parser.add_argument("--output", default=DEFAULT_OUTPUT)
    parser.add_argument("--summary", default=DEFAULT_SUMMARY)
    parser.add_argument(
        "--expected-records",
        type=int,
        default=DEFAULT_EXPECTED_RECORDS,
    )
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


def load_target_index(path: Path) -> dict[int, dict[str, Any]]:
    output: dict[int, dict[str, Any]] = {}

    for record in load_jsonl(path):
        gcn = int(record["gcn_seqno"])

        if gcn in output:
            raise SystemExit(
                f"Duplicate GCN in target index: {gcn}"
            )

        output[gcn] = record

    return output


def build_vector_candidate(
    source_record: dict[str, Any],
    target: dict[str, Any],
    vector_candidate: dict[str, Any],
) -> dict[str, Any]:
    product_name = normalise(
        source_record.get("product_name")
    )

    source_ingredients = [
        value
        for value in (
            source_record.get("ingredient_names")
            or []
        )
        if normalise(value)
    ]

    name_score = best_similarity(
        product_name,
        target.get("normalised_names") or [],
    )

    ingredient_result = ingredient_set_score(
        source_ingredients,
        target.get("ingredient_names") or [],
    )

    ingredient_score = float(
        ingredient_result["score"]
    )

    retrieval_score = min(
        1.0,
        (
            0.35 * name_score
            + 0.65 * ingredient_score
        ),
    )

    source_is_pn = is_source_parenteral_nutrition(
        source_record
    )

    return {
        "gcn_seqno": int(target["gcn_seqno"]),
        "generic_medids": target.get("generic_medids") or [],
        "generic_name": target.get("generic_name"),
        "names": target.get("names") or [],
        "dose_form": target.get("dose_form"),
        "route": target.get("route"),
        "strength_text": target.get("strength_text"),
        "strengths": target.get("strengths") or [],
        "ingredient_names": target.get("ingredient_names") or [],
        "ingredient_count": int(
            target.get("ingredient_count") or 0
        ),
        "retrieval_routes": ["VECTOR"],
        "name_score": round(name_score, 4),
        "ingredient_score": ingredient_score,
        "ingredient_source_coverage": (
            ingredient_result["source_coverage"]
        ),
        "ingredient_target_coverage": (
            ingredient_result["target_coverage"]
        ),
        "ingredient_matches": (
            ingredient_result["matches"]
        ),
        "preliminary_retrieval_score": round(
            retrieval_score,
            4,
        ),
        "source_is_parenteral_nutrition": source_is_pn,
        "parenteral_nutrition_bonus": 0.0,
        "structured_retrieval_bonus": 0.0,
        "product_count": int(
            target.get("product_count") or 0
        ),
        "manual_review_required": (
            target.get("manual_review_required") is True
        ),
        "manual_review_reason": target.get(
            "manual_review_reason"
        ),
        "vector_rank": int(vector_candidate["rank"]),
        "vector_similarity": float(
            vector_candidate["similarity"]
        ),
        "vector_distance": float(
            vector_candidate["distance"]
        ),
        "candidate_origin": "VECTOR_ONLY",
    }


def annotate_baseline_candidate(
    candidate: dict[str, Any],
    vector_by_gcn: dict[int, dict[str, Any]],
) -> dict[str, Any]:
    output = dict(candidate)
    gcn = int(candidate["gcn_seqno"])

    vector_candidate = vector_by_gcn.get(gcn)

    if vector_candidate:
        output["vector_rank"] = int(
            vector_candidate["rank"]
        )
        output["vector_similarity"] = float(
            vector_candidate["similarity"]
        )
        output["vector_distance"] = float(
            vector_candidate["distance"]
        )
        output["candidate_origin"] = (
            "DETERMINISTIC_AND_VECTOR"
        )
    else:
        output["vector_rank"] = None
        output["vector_similarity"] = None
        output["vector_distance"] = None
        output["candidate_origin"] = (
            "DETERMINISTIC_ONLY"
        )

    return output


def main() -> int:
    args = parse_args()

    assessment_path = Path(args.assessment)
    vector_path = Path(args.vector_results)
    target_path = Path(args.target_index)
    output_path = Path(args.output)
    summary_path = Path(args.summary)

    for path in (
        assessment_path,
        vector_path,
        target_path,
    ):
        if not path.exists():
            raise SystemExit(f"Input not found: {path}")

    assessment_records = load_jsonl(assessment_path)
    vector_records = load_jsonl(vector_path)
    targets_by_gcn = load_target_index(target_path)

    if len(vector_records) != args.expected_records:
        raise SystemExit(
            f"Expected {args.expected_records} vector records, "
            f"found {len(vector_records)}."
        )

    assessment_by_pzn = {
        str(record.get("pzn") or ""): record
        for record in assessment_records
    }

    output_records: list[dict[str, Any]] = []

    baseline_candidate_total = 0
    vector_candidate_total = 0
    hybrid_candidate_total = 0
    overlap_total = 0
    vector_only_total = 0
    records_with_vector_overlap = 0

    for vector_record in vector_records:
        pzn = str(vector_record.get("pzn") or "")

        source_record = assessment_by_pzn.get(pzn)

        if source_record is None:
            raise SystemExit(
                f"PZN {pzn} is missing from the assessment."
            )

        baseline_candidates = (
            source_record.get("candidates")
            or []
        )

        vector_candidates = (
            vector_record.get("vector_candidates")
            or []
        )

        vector_by_gcn = {
            int(candidate["gcn_seqno"]): candidate
            for candidate in vector_candidates
        }

        baseline_gcns = {
            int(candidate["gcn_seqno"])
            for candidate in baseline_candidates
        }

        overlap_gcns = baseline_gcns & set(
            vector_by_gcn
        )

        if overlap_gcns:
            records_with_vector_overlap += 1

        hybrid_candidates = [
            annotate_baseline_candidate(
                candidate,
                vector_by_gcn,
            )
            for candidate in baseline_candidates
        ]

        for vector_candidate in vector_candidates:
            gcn = int(vector_candidate["gcn_seqno"])

            if gcn in baseline_gcns:
                continue

            target = targets_by_gcn.get(gcn)

            if target is None:
                raise SystemExit(
                    f"Vector GCN {gcn} is missing from "
                    "the retrieval index."
                )

            hybrid_candidates.append(
                build_vector_candidate(
                    source_record,
                    target,
                    vector_candidate,
                )
            )

        output_record = dict(source_record)

        output_record["pilot_position"] = (
            vector_record.get("pilot_position")
        )
        output_record["medicine_category"] = (
            vector_record.get("medicine_category")
        )
        output_record["baseline_top_decision"] = (
            source_record.get("top_decision")
        )
        output_record["baseline_rescored_top_gcn"] = (
            source_record.get("rescored_top_gcn")
        )
        output_record["baseline_candidate_count"] = len(
            baseline_candidates
        )
        output_record["vector_candidate_count"] = len(
            vector_candidates
        )
        output_record["candidate_overlap_count"] = len(
            overlap_gcns
        )
        output_record["hybrid_candidate_count"] = len(
            hybrid_candidates
        )
        output_record["candidates"] = hybrid_candidates

        output_records.append(output_record)

        baseline_candidate_total += len(
            baseline_candidates
        )
        vector_candidate_total += len(
            vector_candidates
        )
        hybrid_candidate_total += len(
            hybrid_candidates
        )
        overlap_total += len(overlap_gcns)
        vector_only_total += (
            len(hybrid_candidates)
            - len(baseline_candidates)
        )

    output_records.sort(
        key=lambda record: int(
            record.get("pilot_position") or 0
        )
    )

    if len(output_records) != args.expected_records:
        raise SystemExit(
            f"Expected {args.expected_records} output records, "
            f"created {len(output_records)}."
        )

    output_path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )
    summary_path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    with output_path.open(
        "w",
        encoding="utf-8",
    ) as handle:
        for record in output_records:
            handle.write(
                json.dumps(
                    record,
                    ensure_ascii=False,
                    separators=(",", ":"),
                )
                + "\n"
            )

    summary = {
        "records": len(output_records),
        "assessment_source": str(assessment_path),
        "vector_source": str(vector_path),
        "target_index": str(target_path),
        "output": str(output_path),
        "baseline_candidate_rows": (
            baseline_candidate_total
        ),
        "vector_candidate_rows": (
            vector_candidate_total
        ),
        "hybrid_candidate_rows": (
            hybrid_candidate_total
        ),
        "overlapping_candidate_rows": overlap_total,
        "vector_only_candidate_rows": vector_only_total,
        "records_with_at_least_one_overlap": (
            records_with_vector_overlap
        ),
        "mean_hybrid_candidates_per_record": (
            hybrid_candidate_total
            / len(output_records)
        ),
    }

    summary_path.write_text(
        json.dumps(
            summary,
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    print("=== HYBRID CANDIDATE BUILD ===")
    print(f"Records:                         {len(output_records):,}")
    print(f"Baseline candidate rows:         {baseline_candidate_total:,}")
    print(f"Vector candidate rows:           {vector_candidate_total:,}")
    print(f"Overlapping candidate rows:      {overlap_total:,}")
    print(f"Vector-only candidate rows:      {vector_only_total:,}")
    print(f"Hybrid candidate rows:           {hybrid_candidate_total:,}")
    print(
        "Records with vector overlap:    "
        f"{records_with_vector_overlap:,}"
    )
    print(f"Output:                          {output_path}")
    print(f"Summary:                         {summary_path}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
