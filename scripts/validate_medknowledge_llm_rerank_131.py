#!/usr/bin/env python3
"""Validate blind inputs for the frozen 131-record LLM reranking experiment."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any, Iterator


DEFAULT_DIR = Path(
    "output/medknowledge_mapping/assessment/llm_review/"
    "hybrid_rerank_131"
)

DEFAULT_PREFIX = "medk_hybrid_rerank_131"

FORBIDDEN_FIELDS = {
    "pzn",
    "gcn_seqno",
    "candidate_origin",
    "baseline_rank",
    "vector_rank",
    "vector_similarity",
    "preliminary_retrieval_score",
    "overall_score",
    "candidate_decision",
    "decision",
    "hard_conflicts",
    "comparison_limitations",
    "retrieval_routes",
    "name_score",
    "adjusted_name_score",
    "ingredient_score",
    "ingredient_source_coverage",
    "ingredient_target_coverage",
    "ingredient_matches",
    "ingredient_evidence",
    "strength_evidence",
    "form_evidence",
    "route_evidence",
    "manual_review_required",
    "manual_review_reason",
    "overall_conclusion",
    "reviewer_confidence",
    "reviewer_notes",
    "baseline_top_decision",
    "baseline_rescored_top_gcn",
    "hybrid_top_decision",
    "hybrid_rescored_top_gcn",
}

CANDIDATE_ID_PATTERN = re.compile(r"^CANDIDATE_\d{2}$")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Validate the blind and hidden files for the 131-record "
            "MedKnowledge LLM reranking experiment."
        )
    )
    parser.add_argument(
        "--blind-input",
        default=str(
            DEFAULT_DIR / f"{DEFAULT_PREFIX}_blind_input.jsonl"
        ),
    )
    parser.add_argument(
        "--hidden-key",
        default=str(
            DEFAULT_DIR
            / f"{DEFAULT_PREFIX}_hidden_comparison_key.jsonl"
        ),
    )
    parser.add_argument(
        "--expected-records",
        type=int,
        default=131,
    )
    parser.add_argument(
        "--minimum-candidates",
        type=int,
        default=11,
    )
    parser.add_argument(
        "--maximum-candidates",
        type=int,
        default=20,
    )
    parser.add_argument(
        "--review-id-prefix",
        default="MEDK",
        help=(
            "Expected neutral review ID prefix. "
            "For example, MEDK-U accepts MEDK-U-000001."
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
                    f"{path}: line {line_number} is not an object"
                )

            rows.append(row)

    return rows


def walk_keys(
    value: Any,
    path: str = "$",
) -> Iterator[tuple[str, str]]:
    if isinstance(value, dict):
        for key, child in value.items():
            child_path = f"{path}.{key}"
            yield key, child_path
            yield from walk_keys(child, child_path)

    elif isinstance(value, list):
        for index, child in enumerate(value):
            yield from walk_keys(
                child,
                f"{path}[{index}]",
            )


def main() -> int:
    args = parse_args()

    blind_path = Path(args.blind_input)
    hidden_path = Path(args.hidden_key)

    for path in (blind_path, hidden_path):
        if not path.exists():
            raise SystemExit(f"File not found: {path}")

    blind_rows = load_jsonl(blind_path)
    hidden_rows = load_jsonl(hidden_path)

    errors: list[str] = []

    if len(blind_rows) != args.expected_records:
        errors.append(
            f"Expected {args.expected_records} blind records, "
            f"found {len(blind_rows)}"
        )

    if len(hidden_rows) != args.expected_records:
        errors.append(
            f"Expected {args.expected_records} hidden records, "
            f"found {len(hidden_rows)}"
        )

    blind_by_id = {
        str(row.get("review_id") or ""): row
        for row in blind_rows
    }

    hidden_by_id = {
        str(row.get("review_id") or ""): row
        for row in hidden_rows
    }

    if len(blind_by_id) != len(blind_rows):
        errors.append("Duplicate review IDs in blind input")

    if len(hidden_by_id) != len(hidden_rows):
        errors.append("Duplicate review IDs in hidden key")

    if set(blind_by_id) != set(hidden_by_id):
        errors.append(
            "Blind and hidden review-ID sets do not match"
        )

    leaked_fields: list[str] = []
    candidate_counts: list[int] = []

    review_id_pattern = re.compile(
        rf"^{re.escape(args.review_id_prefix)}-\d{{6}}$"
    )

    for review_id, blind in blind_by_id.items():
        if not review_id_pattern.fullmatch(review_id):
            errors.append(
                f"Invalid neutral review ID: {review_id!r}"
            )

        for key, field_path in walk_keys(blind):
            if key in FORBIDDEN_FIELDS:
                leaked_fields.append(
                    f"{review_id}: {field_path}"
                )

        source = blind.get("source_medicine")
        candidates = blind.get("candidates")

        if not isinstance(source, dict):
            errors.append(
                f"{review_id}: source_medicine is not an object"
            )

        if not isinstance(candidates, list):
            errors.append(
                f"{review_id}: candidates is not a list"
            )
            continue

        candidate_count = len(candidates)
        candidate_counts.append(candidate_count)

        if not (
            args.minimum_candidates
            <= candidate_count
            <= args.maximum_candidates
        ):
            errors.append(
                f"{review_id}: candidate count {candidate_count} "
                f"is outside {args.minimum_candidates}-"
                f"{args.maximum_candidates}"
            )

        candidate_ids = []

        for candidate in candidates:
            if not isinstance(candidate, dict):
                errors.append(
                    f"{review_id}: candidate is not an object"
                )
                continue

            candidate_id = str(
                candidate.get("candidate_id") or ""
            )
            candidate_ids.append(candidate_id)

            if not CANDIDATE_ID_PATTERN.fullmatch(
                candidate_id
            ):
                errors.append(
                    f"{review_id}: invalid candidate ID "
                    f"{candidate_id!r}"
                )

        if len(candidate_ids) != len(set(candidate_ids)):
            errors.append(
                f"{review_id}: duplicate candidate IDs"
            )

        hidden = hidden_by_id.get(review_id)

        if not hidden:
            continue

        hidden_candidates = hidden.get("candidate_key") or []

        hidden_candidate_ids = {
            str(candidate.get("candidate_id") or "")
            for candidate in hidden_candidates
            if isinstance(candidate, dict)
        }

        if set(candidate_ids) != hidden_candidate_ids:
            errors.append(
                f"{review_id}: candidate IDs differ between "
                "blind and hidden files"
            )

        hidden_pzn = str(hidden.get("pzn") or "")

        if not hidden_pzn.isdigit() or len(hidden_pzn) != 8:
            errors.append(
                f"{review_id}: invalid hidden PZN {hidden_pzn!r}"
            )

    if leaked_fields:
        errors.append(
            "Forbidden fields leaked into blind input: "
            + "; ".join(leaked_fields[:10])
        )

    if errors:
        print("VALIDATION FAILED")

        for error in errors[:50]:
            print(f"- {error}")

        if len(errors) > 50:
            print(
                f"- ...and {len(errors) - 50} more errors"
            )

        return 1

    print("VALIDATION PASSED")
    print(f"Blind records:          {len(blind_rows)}")
    print(f"Hidden records:         {len(hidden_rows)}")
    print(f"Unique review IDs:      {len(blind_by_id)}")
    print(
        "Candidates per record: "
        f"{min(candidate_counts)}-{max(candidate_counts)}"
    )
    print(
        "Mean candidates:        "
        f"{sum(candidate_counts) / len(candidate_counts):.2f}"
    )
    print(
        "Total candidates:       "
        f"{sum(candidate_counts)}"
    )
    print("Forbidden field leaks:  0")
    print("PZNs exposed blindly:   0")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
