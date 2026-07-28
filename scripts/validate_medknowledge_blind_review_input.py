#!/usr/bin/env python3
"""Validate MedKnowledge blind-review input and hidden comparison key."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any, Iterator


DEFAULT_DIR = Path(
    "output/medknowledge_mapping/assessment/llm_review"
)
DEFAULT_PREFIX = "medk_assessment_2360"

FORBIDDEN_FIELDS = {
    "assessment_cohort",
    "original_top_gcn",
    "rescored_top_gcn",
    "top_decision",
    "record_decision_reason",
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
    "original_rank",
}

CANDIDATE_ID_PATTERN = re.compile(r"^CANDIDATE_\d{2}$")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Validate blind LLM-review inputs for leakage and consistency."
    )
    parser.add_argument(
        "--blind-input",
        default=str(DEFAULT_DIR / f"{DEFAULT_PREFIX}_blind_input.jsonl"),
    )
    parser.add_argument(
        "--hidden-key",
        default=str(
            DEFAULT_DIR / f"{DEFAULT_PREFIX}_hidden_comparison_key.jsonl"
        ),
    )
    parser.add_argument(
        "--expected-records",
        type=int,
        default=2360,
    )
    parser.add_argument(
        "--expected-candidates",
        type=int,
        default=10,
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
                    f"{path}: line {line_number} is not a JSON object."
                )
            rows.append(row)
    return rows


def walk_keys(value: Any, path: str = "$") -> Iterator[tuple[str, str]]:
    if isinstance(value, dict):
        for key, child in value.items():
            child_path = f"{path}.{key}"
            yield key, child_path
            yield from walk_keys(child, child_path)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            yield from walk_keys(child, f"{path}[{index}]")


def main() -> int:
    args = parse_args()
    blind_path = Path(args.blind_input)
    hidden_path = Path(args.hidden_key)

    if not blind_path.exists():
        raise SystemExit(f"Blind input not found: {blind_path}")
    if not hidden_path.exists():
        raise SystemExit(f"Hidden key not found: {hidden_path}")

    blind_rows = load_jsonl(blind_path)
    hidden_rows = load_jsonl(hidden_path)

    errors: list[str] = []

    if len(blind_rows) != args.expected_records:
        errors.append(
            f"Blind record count: expected {args.expected_records}, "
            f"found {len(blind_rows)}."
        )
    if len(hidden_rows) != args.expected_records:
        errors.append(
            f"Hidden record count: expected {args.expected_records}, "
            f"found {len(hidden_rows)}."
        )

    blind_by_id = {
        str(row.get("review_id")): row for row in blind_rows
    }
    hidden_by_id = {
        str(row.get("review_id")): row for row in hidden_rows
    }

    if len(blind_by_id) != len(blind_rows):
        errors.append("Duplicate review_id values in blind input.")
    if len(hidden_by_id) != len(hidden_rows):
        errors.append("Duplicate review_id values in hidden key.")

    blind_pzns = [
        str((row.get("source_medicine") or {}).get("pzn") or "")
        for row in blind_rows
    ]
    if len(set(blind_pzns)) != len(blind_pzns):
        errors.append("Duplicate PZN values in blind input.")

    if set(blind_by_id) != set(hidden_by_id):
        missing_hidden = sorted(set(blind_by_id) - set(hidden_by_id))
        missing_blind = sorted(set(hidden_by_id) - set(blind_by_id))
        errors.append(
            "Blind/hidden review_id mismatch. "
            f"Missing hidden: {missing_hidden[:5]}; "
            f"missing blind: {missing_blind[:5]}."
        )

    leaked_fields: list[str] = []
    unchanged_order_count = 0

    for review_id, blind in blind_by_id.items():
        source = blind.get("source_medicine")
        candidates = blind.get("candidates")

        if not isinstance(source, dict):
            errors.append(f"{review_id}: source_medicine is not an object.")
            continue
        if not isinstance(candidates, list):
            errors.append(f"{review_id}: candidates is not a list.")
            continue
        if len(candidates) != args.expected_candidates:
            errors.append(
                f"{review_id}: expected {args.expected_candidates} candidates, "
                f"found {len(candidates)}."
            )

        for key, key_path in walk_keys(blind):
            if key in FORBIDDEN_FIELDS:
                leaked_fields.append(f"{review_id}: {key_path}")

        candidate_ids = [
            str(candidate.get("candidate_id") or "")
            for candidate in candidates
            if isinstance(candidate, dict)
        ]
        if len(candidate_ids) != len(candidates):
            errors.append(f"{review_id}: one or more candidates are not objects.")
            continue
        if len(set(candidate_ids)) != len(candidate_ids):
            errors.append(f"{review_id}: duplicate candidate_id values.")
        if not all(CANDIDATE_ID_PATTERN.fullmatch(cid) for cid in candidate_ids):
            errors.append(f"{review_id}: invalid neutral candidate_id format.")

        hidden = hidden_by_id.get(review_id)
        if not hidden:
            continue

        hidden_candidates = hidden.get("candidate_key") or []
        hidden_by_candidate_id = {
            str(candidate.get("candidate_id")): candidate
            for candidate in hidden_candidates
            if isinstance(candidate, dict)
        }

        if set(candidate_ids) != set(hidden_by_candidate_id):
            errors.append(
                f"{review_id}: blind and hidden candidate IDs do not match."
            )
            continue

        for candidate in candidates:
            candidate_id = str(candidate.get("candidate_id"))
            hidden_candidate = hidden_by_candidate_id[candidate_id]
            if candidate.get("gcn_seqno") != hidden_candidate.get("gcn_seqno"):
                errors.append(
                    f"{review_id}/{candidate_id}: GCN mismatch between "
                    "blind input and hidden key."
                )

        original_ranks = [
            hidden_by_candidate_id[candidate_id].get("original_rank")
            for candidate_id in candidate_ids
        ]
        if original_ranks == list(range(1, args.expected_candidates + 1)):
            unchanged_order_count += 1

        source_pzn = str(source.get("pzn") or "")
        hidden_pzn = str(hidden.get("pzn") or "")
        if source_pzn != hidden_pzn:
            errors.append(
                f"{review_id}: PZN mismatch between blind and hidden files."
            )

    if leaked_fields:
        sample = "; ".join(leaked_fields[:10])
        errors.append(
            f"Forbidden fields leaked into blind input ({len(leaked_fields)}): "
            f"{sample}"
        )

    if errors:
        print("VALIDATION FAILED")
        for error in errors[:50]:
            print(f"- {error}")
        if len(errors) > 50:
            print(f"- ...and {len(errors) - 50} additional errors")
        return 1

    print("VALIDATION PASSED")
    print(f"Blind records:             {len(blind_rows)}")
    print(f"Hidden records:            {len(hidden_rows)}")
    print(f"Unique review IDs:         {len(blind_by_id)}")
    print(f"Unique PZNs:               {len(set(blind_pzns))}")
    print(
        "Blind candidates:          "
        f"{sum(len(row.get('candidates') or []) for row in blind_rows)}"
    )
    print("Forbidden field leaks:     0")
    print(
        "Records retaining original candidate order: "
        f"{unchanged_order_count}"
    )
    print(
        "Note: occasional unchanged order is statistically possible; "
        "the validator reports it for transparency."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
