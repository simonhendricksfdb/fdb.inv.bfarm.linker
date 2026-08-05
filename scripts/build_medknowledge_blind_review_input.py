#!/usr/bin/env python3
"""Build deterministic blind LLM-review inputs from frozen MedKnowledge results."""

from __future__ import annotations

import argparse
import hashlib
import json
import random
from pathlib import Path
from typing import Any

DEFAULT_SOURCE = (
    "output/medknowledge_mapping/assessment/analysis/"
    "medk_assessment_2360_rescored_with_cohort.jsonl"
)
DEFAULT_OUTPUT_DIR = "output/medknowledge_mapping/assessment/llm_review"
DEFAULT_PREFIX = "medk_assessment_2360"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Create blind LLM-review input and a separate hidden comparison key "
            "from cohort-labelled rescored MedKnowledge assessment records."
        )
    )
    parser.add_argument("--source", default=DEFAULT_SOURCE)
    parser.add_argument("--output-dir", default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--output-prefix", default=DEFAULT_PREFIX)
    parser.add_argument("--expected-records", type=int, default=2360)
    parser.add_argument("--seed", default="medknowledge-blind-review-v1")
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
                raise SystemExit(f"Invalid JSON on line {line_number}: {exc}") from exc
            if not isinstance(value, dict):
                raise SystemExit(f"Line {line_number} is not a JSON object.")
            rows.append(value)
    return rows


def record_seed(seed_text: str, pzn: str) -> int:
    digest = hashlib.sha256(f"{seed_text}|{pzn}".encode("utf-8")).hexdigest()
    return int(digest[:16], 16)


def clinical_candidate(candidate: dict[str, Any]) -> dict[str, Any]:
    return {
        "gcn_seqno": candidate.get("gcn_seqno"),
        "generic_medids": candidate.get("generic_medids") or [],
        "generic_name": candidate.get("generic_name"),
        "names": candidate.get("names") or [],
        "dose_form": candidate.get("dose_form"),
        "route": candidate.get("route"),
        "strength_text": candidate.get("strength_text"),
        "strengths": candidate.get("strengths") or [],
        "ingredient_names": candidate.get("ingredient_names") or [],
        "ingredient_count": candidate.get("ingredient_count"),
    }


def build_outputs(record: dict[str, Any], seed_text: str) -> tuple[dict[str, Any], dict[str, Any]]:
    pzn = str(record.get("pzn") or "").strip()
    if not pzn:
        raise ValueError("Record is missing PZN.")

    candidates = record.get("candidates") or []
    if not candidates:
        raise ValueError(f"PZN {pzn} has no candidates.")

    entries: list[dict[str, Any]] = []
    for original_rank, candidate in enumerate(candidates, start=1):
        if not isinstance(candidate, dict):
            raise ValueError(f"PZN {pzn} candidate {original_rank} is not an object.")
        entries.append(
            {
                "clinical": clinical_candidate(candidate),
                "hidden": {
                    "original_rank": original_rank,
                    "gcn_seqno": candidate.get("gcn_seqno"),
                    "generic_medids": candidate.get("generic_medids") or [],
                    "preliminary_retrieval_score": candidate.get("preliminary_retrieval_score"),
                    "overall_score": candidate.get("overall_score"),
                    "candidate_decision": candidate.get("decision"),
                    "hard_conflicts": candidate.get("hard_conflicts") or [],
                    "comparison_limitations": candidate.get("comparison_limitations") or [],
                },
            }
        )

    random.Random(record_seed(seed_text, pzn)).shuffle(entries)

    blind_candidates: list[dict[str, Any]] = []
    hidden_candidates: list[dict[str, Any]] = []
    for position, entry in enumerate(entries, start=1):
        candidate_id = f"CANDIDATE_{position:02d}"
        blind_candidates.append({"candidate_id": candidate_id, **entry["clinical"]})
        hidden_candidates.append({"candidate_id": candidate_id, **entry["hidden"]})

    review_id = f"MEDK-{pzn}"
    blind = {
        "review_id": review_id,
        "source_medicine": {
            "pzn": pzn,
            "product_name": record.get("product_name"),
            "ingredient_names": record.get("ingredient_names") or [],
            "ingredients": record.get("ingredients") or [],
            "ingredient_count": record.get("ingredient_count"),
            "declared_strengths": record.get("declared_strengths") or [],
            "dose_forms": record.get("dose_forms") or [],
            "routes": record.get("routes") or [],
        },
        "candidates": blind_candidates,
    }
    hidden = {
        "review_id": review_id,
        "pzn": pzn,
        "assessment_cohort": record.get("assessment_cohort"),
        "original_top_gcn": record.get("original_top_gcn"),
        "rescored_top_gcn": record.get("rescored_top_gcn"),
        "top_decision": record.get("top_decision"),
        "record_decision_reason": record.get("record_decision_reason"),
        "non_conventional_gate": record.get("non_conventional_gate"),
        "candidate_key": hidden_candidates,
    }
    return blind, hidden


def write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")))
            handle.write("\n")


def main() -> int:
    args = parse_args()
    source = Path(args.source)
    output_dir = Path(args.output_dir)

    if not source.exists():
        raise SystemExit(f"Source file not found: {source}")

    records = load_jsonl(source)
    if len(records) != args.expected_records:
        raise SystemExit(
            f"Unexpected source record count: expected {args.expected_records}, found {len(records)}."
        )

    pzns = [str(record.get("pzn") or "").strip() for record in records]
    if len(set(pzns)) != len(pzns):
        raise SystemExit("Duplicate PZNs found in source data.")

    blind_rows: list[dict[str, Any]] = []
    hidden_rows: list[dict[str, Any]] = []
    for record in records:
        try:
            blind, hidden = build_outputs(record, args.seed)
        except ValueError as exc:
            raise SystemExit(str(exc)) from exc
        blind_rows.append(blind)
        hidden_rows.append(hidden)

    output_dir.mkdir(parents=True, exist_ok=True)
    blind_path = output_dir / f"{args.output_prefix}_blind_input.jsonl"
    hidden_path = output_dir / f"{args.output_prefix}_hidden_comparison_key.jsonl"
    summary_path = output_dir / f"{args.output_prefix}_blind_input_summary.json"

    write_jsonl(blind_path, blind_rows)
    write_jsonl(hidden_path, hidden_rows)

    candidate_counts = [len(row["candidates"]) for row in blind_rows]
    summary = {
        "source": str(source),
        "record_count": len(blind_rows),
        "unique_pzn_count": len(set(pzns)),
        "candidate_count_min": min(candidate_counts),
        "candidate_count_max": max(candidate_counts),
        "candidate_count_total": sum(candidate_counts),
        "shuffle_seed": args.seed,
        "blind_input": str(blind_path),
        "hidden_comparison_key": str(hidden_path),
        "blind_fields_excluded": [
            "assessment_cohort",
            "original_top_gcn",
            "rescored_top_gcn",
            "top_decision",
            "record_decision_reason",
            "preliminary_retrieval_score",
            "overall_score",
            "candidate_decision",
            "hard_conflicts",
            "comparison_limitations",
            "retrieval_routes",
            "name_score",
            "ingredient_score",
            "evidence_statuses",
        ],
    }
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(f"Source records:       {len(records)}")
    print(f"Unique PZNs:          {len(set(pzns))}")
    print(f"Blind candidates:     {sum(candidate_counts)}")
    print(f"Blind input:          {blind_path}")
    print(f"Hidden key:           {hidden_path}")
    print(f"Summary:              {summary_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
