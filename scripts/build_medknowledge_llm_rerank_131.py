#!/usr/bin/env python3
"""Build blind LLM reranking inputs for the frozen 131-record hybrid cohort."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import random
from pathlib import Path
from typing import Any


DEFAULT_BASELINE_SOURCE = Path(
    "output/medknowledge_mapping/assessment/analysis/"
    "medk_assessment_2360_rescored_with_cohort.jsonl"
)

DEFAULT_HYBRID_SOURCE = Path(
    "output/medknowledge_mapping/assessment/vector_retrieval/"
    "conventional_300/hybrid/"
    "medk_conventional_300_hybrid_rescored.jsonl"
)

DEFAULT_REVIEW_SOURCE = Path(
    "output/medknowledge_mapping/assessment/vector_retrieval/"
    "conventional_300/analysis/"
    "medk_conventional_300_changed_131_reviewed.csv"
)

DEFAULT_OUTPUT_DIR = Path(
    "output/medknowledge_mapping/assessment/llm_review/"
    "hybrid_rerank_131"
)

DEFAULT_PREFIX = "medk_hybrid_rerank_131"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Build blind LLM candidate-selection inputs and a separate hidden "
            "comparison key for the frozen 131 changed-candidate records."
        )
    )
    parser.add_argument(
        "--baseline-source",
        default=str(DEFAULT_BASELINE_SOURCE),
    )
    parser.add_argument(
        "--hybrid-source",
        default=str(DEFAULT_HYBRID_SOURCE),
    )
    parser.add_argument(
        "--review-source",
        default=str(DEFAULT_REVIEW_SOURCE),
    )
    parser.add_argument(
        "--output-dir",
        default=str(DEFAULT_OUTPUT_DIR),
    )
    parser.add_argument(
        "--output-prefix",
        default=DEFAULT_PREFIX,
    )
    parser.add_argument(
        "--deterministic-limit",
        type=int,
        default=10,
    )
    parser.add_argument(
        "--vector-limit",
        type=int,
        default=10,
    )
    parser.add_argument(
        "--expected-records",
        type=int,
        default=131,
    )
    parser.add_argument(
        "--seed",
        default="medknowledge-hybrid-rerank-131-v1",
    )
    parser.add_argument(
        "--review-id-prefix",
        default="MEDK",
        help=(
            "Prefix used for neutral review IDs. "
            "For example, MEDK-U produces MEDK-U-000001."
        ),
    )
    return parser.parse_args()


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []

    with path.open(encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            if not line.strip():
                continue

            try:
                row = json.loads(line)
            except json.JSONDecodeError as exc:
                raise SystemExit(
                    f"{path}: invalid JSON on line {line_number}: {exc}"
                ) from exc

            if not isinstance(row, dict):
                raise SystemExit(
                    f"{path}: line {line_number} is not a JSON object"
                )

            rows.append(row)

    return rows


def normalise_pzn(value: object) -> str:
    text = str(value or "").strip()
    return text.zfill(8) if text.isdigit() else text


def record_seed(seed_text: str, pzn: str) -> int:
    digest = hashlib.sha256(
        f"{seed_text}|{pzn}".encode("utf-8")
    ).hexdigest()

    return int(digest[:16], 16)


def visible_candidate(candidate: dict[str, Any]) -> dict[str, Any]:
    return {
        "generic_name": candidate.get("generic_name"),
        "names": candidate.get("names") or [],
        "ingredient_names": candidate.get("ingredient_names") or [],
        "ingredient_count": candidate.get("ingredient_count"),
        "strength_text": candidate.get("strength_text"),
        "strengths": candidate.get("strengths") or [],
        "dose_form": candidate.get("dose_form"),
        "route": candidate.get("route"),
    }


def candidate_gcn(candidate: dict[str, Any]) -> str:
    return str(candidate.get("gcn_seqno") or "").strip()


def candidate_origin(candidate: dict[str, Any]) -> str:
    return str(candidate.get("candidate_origin") or "").strip()


def select_candidates(
    baseline_record: dict[str, Any],
    hybrid_record: dict[str, Any],
    deterministic_limit: int,
    vector_limit: int,
) -> list[dict[str, Any]]:
    baseline_candidates = [
        candidate
        for candidate in (baseline_record.get("candidates") or [])
        if isinstance(candidate, dict)
    ]

    hybrid_candidates = [
        candidate
        for candidate in (hybrid_record.get("candidates") or [])
        if isinstance(candidate, dict)
    ]

    hybrid_by_gcn = {
        candidate_gcn(candidate): candidate
        for candidate in hybrid_candidates
        if candidate_gcn(candidate)
    }

    deterministic_gcns = [
        candidate_gcn(candidate)
        for candidate in baseline_candidates[:deterministic_limit]
        if candidate_gcn(candidate)
    ]

    vector_candidates = [
        candidate
        for candidate in hybrid_candidates
        if candidate.get("vector_rank") not in (None, "")
    ]

    vector_candidates.sort(
        key=lambda candidate: (
            int(candidate.get("vector_rank")),
            -float(candidate.get("vector_similarity") or 0),
        )
    )

    vector_gcns = [
        candidate_gcn(candidate)
        for candidate in vector_candidates[:vector_limit]
        if candidate_gcn(candidate)
    ]

    selected: list[dict[str, Any]] = []
    seen_gcns: set[str] = set()

    for gcn in deterministic_gcns + vector_gcns:
        if not gcn or gcn in seen_gcns:
            continue

        candidate = hybrid_by_gcn.get(gcn)

        if candidate is None:
            raise ValueError(
                f"PZN {hybrid_record.get('pzn')} GCN {gcn} "
                "is missing from the hybrid candidate set"
            )

        seen_gcns.add(gcn)
        selected.append(candidate)

    if not selected:
        raise ValueError(
            f"PZN {hybrid_record.get('pzn')} produced no selected candidates"
        )

    return selected


def write_jsonl(
    path: Path,
    rows: list[dict[str, Any]],
) -> None:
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

    baseline_path = Path(args.baseline_source)
    hybrid_path = Path(args.hybrid_source)
    review_path = Path(args.review_source)
    output_dir = Path(args.output_dir)

    for path in (baseline_path, hybrid_path, review_path):
        if not path.exists():
            raise SystemExit(f"File not found: {path}")

    baseline_records = load_jsonl(baseline_path)
    hybrid_records = load_jsonl(hybrid_path)

    baseline_by_pzn = {
        normalise_pzn(record.get("pzn")): record
        for record in baseline_records
    }

    hybrid_by_pzn = {
        normalise_pzn(record.get("pzn")): record
        for record in hybrid_records
    }

    with review_path.open(
        encoding="utf-8",
        newline="",
    ) as handle:
        review_rows = list(csv.DictReader(handle))

    if len(review_rows) != args.expected_records:
        raise SystemExit(
            f"Expected {args.expected_records} review rows, "
            f"found {len(review_rows)}"
        )

    blind_rows: list[dict[str, Any]] = []
    hidden_rows: list[dict[str, Any]] = []
    seen_pzns: set[str] = set()

    for review_number, review_row in enumerate(
        review_rows,
        start=1,
    ):
        pzn = normalise_pzn(review_row.get("pzn"))

        if pzn in seen_pzns:
            raise SystemExit(f"Duplicate PZN in review file: {pzn}")

        seen_pzns.add(pzn)

        baseline_record = baseline_by_pzn.get(pzn)
        record = hybrid_by_pzn.get(pzn)

        if baseline_record is None:
            raise SystemExit(
                f"Baseline record not found for reviewed PZN {pzn}"
            )

        if record is None:
            raise SystemExit(
                f"Hybrid record not found for reviewed PZN {pzn}"
            )

        selected = select_candidates(
            baseline_record=baseline_record,
            hybrid_record=record,
            deterministic_limit=args.deterministic_limit,
            vector_limit=args.vector_limit,
        )

        entries = []

        for candidate in selected:
            entries.append(
                {
                    "visible": visible_candidate(candidate),
                    "hidden": {
                        "gcn_seqno": candidate.get("gcn_seqno"),
                        "candidate_origin": candidate.get(
                            "candidate_origin"
                        ),
                        "baseline_rank": candidate.get(
                            "baseline_rank"
                        ),
                        "vector_rank": candidate.get("vector_rank"),
                        "vector_similarity": candidate.get(
                            "vector_similarity"
                        ),
                        "overall_score": candidate.get(
                            "overall_score"
                        ),
                        "candidate_decision": candidate.get(
                            "decision"
                        ),
                    },
                }
            )

        random.Random(
            record_seed(args.seed, pzn)
        ).shuffle(entries)

        blind_candidates = []
        hidden_candidates = []

        for position, entry in enumerate(entries, start=1):
            candidate_id = f"CANDIDATE_{position:02d}"

            blind_candidates.append(
                {
                    "candidate_id": candidate_id,
                    **entry["visible"],
                }
            )

            hidden_candidates.append(
                {
                    "candidate_id": candidate_id,
                    **entry["hidden"],
                }
            )

        review_id = (
            f"{args.review_id_prefix}-{review_number:06d}"
        )

        blind_rows.append(
            {
                "review_id": review_id,
                "source_medicine": {
                    "product_name": record.get("product_name"),
                    "ingredient_names": (
                        record.get("ingredient_names") or []
                    ),
                    "ingredients": record.get("ingredients") or [],
                    "ingredient_count": record.get(
                        "ingredient_count"
                    ),
                    "declared_strengths": (
                        record.get("declared_strengths") or []
                    ),
                    "dose_forms": record.get("dose_forms") or [],
                    "routes": record.get("routes") or [],
                },
                "candidates": blind_candidates,
            }
        )

        hidden_rows.append(
            {
                "review_id": review_id,
                "pzn": pzn,
                "baseline_top_decision": record.get(
                    "baseline_top_decision"
                ),
                "baseline_rescored_top_gcn": record.get(
                    "baseline_rescored_top_gcn"
                ),
                "hybrid_top_decision": record.get("top_decision"),
                "hybrid_rescored_top_gcn": record.get(
                    "rescored_top_gcn"
                ),
                "manual_overall_conclusion": review_row.get(
                    "overall_conclusion"
                ),
                "manual_reviewer_confidence": review_row.get(
                    "reviewer_confidence"
                ),
                "manual_ingredient_check": review_row.get(
                    "ingredient_check"
                ),
                "manual_strength_check": review_row.get(
                    "strength_check"
                ),
                "manual_dose_form_check": review_row.get(
                    "dose_form_check"
                ),
                "manual_route_check": review_row.get(
                    "route_check"
                ),
                "candidate_key": hidden_candidates,
            }
        )

    output_dir.mkdir(parents=True, exist_ok=True)

    blind_path = (
        output_dir
        / f"{args.output_prefix}_blind_input.jsonl"
    )

    hidden_path = (
        output_dir
        / f"{args.output_prefix}_hidden_comparison_key.jsonl"
    )

    summary_path = (
        output_dir
        / f"{args.output_prefix}_blind_input_summary.json"
    )

    write_jsonl(blind_path, blind_rows)
    write_jsonl(hidden_path, hidden_rows)

    candidate_counts = [
        len(row["candidates"])
        for row in blind_rows
    ]

    summary = {
        "baseline_source": str(baseline_path),
        "hybrid_source": str(hybrid_path),
        "review_source": str(review_path),
        "record_count": len(blind_rows),
        "unique_pzn_count": len(seen_pzns),
        "deterministic_limit": args.deterministic_limit,
        "vector_limit": args.vector_limit,
        "candidate_count_min": min(candidate_counts),
        "candidate_count_max": max(candidate_counts),
        "candidate_count_mean": round(
            sum(candidate_counts) / len(candidate_counts),
            2,
        ),
        "candidate_count_total": sum(candidate_counts),
        "shuffle_seed": args.seed,
        "review_id_prefix": args.review_id_prefix,
        "blind_input": str(blind_path),
        "hidden_comparison_key": str(hidden_path),
        "visible_candidate_fields": [
            "generic_name",
            "names",
            "ingredient_names",
            "ingredient_count",
            "strength_text",
            "strengths",
            "dose_form",
            "route",
        ],
        "hidden_fields": [
            "gcn_seqno",
            "candidate_origin",
            "baseline_rank",
            "vector_rank",
            "vector_similarity",
            "overall_score",
            "candidate_decision",
            "manual review outcomes",
        ],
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

    print(f"Records:              {len(blind_rows)}")
    print(f"Unique PZNs:          {len(seen_pzns)}")
    print(
        "Candidates per record: "
        f"{min(candidate_counts)}-"
        f"{max(candidate_counts)} "
        f"(mean {sum(candidate_counts) / len(candidate_counts):.2f})"
    )
    print(f"Total candidates:     {sum(candidate_counts)}")
    print(f"Blind input:          {blind_path}")
    print(f"Hidden key:           {hidden_path}")
    print(f"Summary:              {summary_path}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
