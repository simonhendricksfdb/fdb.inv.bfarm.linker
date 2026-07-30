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
    "pzn",
    "gcn_seqno",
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
    "baseline_rank",
    "vector_rank",
    "vector_similarity",
    "candidate_origin",
}

CANDIDATE_ID_PATTERN = re.compile(r"^CANDIDATE_\d{2}$")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Validate blind LLM-review inputs for information leakage "
            "and consistency with the hidden comparison key."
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
        default=2360,
    )
    parser.add_argument(
        "--expected-candidates",
        type=int,
        default=None,
        help=(
            "Optional fixed candidate count. If omitted, variable "
            "candidate counts are permitted."
        ),
    )
    parser.add_argument(
        "--minimum-candidates",
        type=int,
        default=1,
        help="Minimum permitted candidate count per blind record.",
    )
    parser.add_argument(
        "--maximum-candidates",
        type=int,
        default=None,
        help="Optional maximum permitted candidate count per record.",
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
                    f"{path}: invalid JSON on line "
                    f"{line_number}: {exc}"
                ) from exc

            if not isinstance(row, dict):
                raise SystemExit(
                    f"{path}: line {line_number} is not "
                    "a JSON object."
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


def index_by_review_id(
    rows: list[dict[str, Any]],
    label: str,
    errors: list[str],
) -> dict[str, dict[str, Any]]:
    indexed: dict[str, dict[str, Any]] = {}

    for position, row in enumerate(rows, start=1):
        review_id = str(row.get("review_id") or "").strip()

        if not review_id:
            errors.append(
                f"{label} record {position}: missing review_id."
            )
            continue

        if review_id in indexed:
            errors.append(
                f"{label}: duplicate review_id {review_id}."
            )
            continue

        indexed[review_id] = row

    return indexed


def main() -> int:
    args = parse_args()

    blind_path = Path(args.blind_input)
    hidden_path = Path(args.hidden_key)

    if not blind_path.exists():
        raise SystemExit(
            f"Blind input not found: {blind_path}"
        )

    if not hidden_path.exists():
        raise SystemExit(
            f"Hidden key not found: {hidden_path}"
        )

    if args.minimum_candidates < 1:
        raise SystemExit(
            "--minimum-candidates must be at least 1."
        )

    if (
        args.maximum_candidates is not None
        and args.maximum_candidates < args.minimum_candidates
    ):
        raise SystemExit(
            "--maximum-candidates cannot be lower than "
            "--minimum-candidates."
        )

    blind_rows = load_jsonl(blind_path)
    hidden_rows = load_jsonl(hidden_path)

    errors: list[str] = []

    if len(blind_rows) != args.expected_records:
        errors.append(
            "Blind record count: expected "
            f"{args.expected_records}, found {len(blind_rows)}."
        )

    if len(hidden_rows) != args.expected_records:
        errors.append(
            "Hidden record count: expected "
            f"{args.expected_records}, found {len(hidden_rows)}."
        )

    blind_by_id = index_by_review_id(
        blind_rows,
        "Blind input",
        errors,
    )
    hidden_by_id = index_by_review_id(
        hidden_rows,
        "Hidden key",
        errors,
    )

    if set(blind_by_id) != set(hidden_by_id):
        missing_hidden = sorted(
            set(blind_by_id) - set(hidden_by_id)
        )
        missing_blind = sorted(
            set(hidden_by_id) - set(blind_by_id)
        )

        errors.append(
            "Blind/hidden review_id mismatch. "
            f"Missing hidden: {missing_hidden[:5]}; "
            f"missing blind: {missing_blind[:5]}."
        )

    hidden_pzns: list[str] = []

    for review_id, hidden in hidden_by_id.items():
        pzn = str(hidden.get("pzn") or "").strip()

        if not pzn:
            errors.append(
                f"{review_id}: hidden key has no PZN."
            )
        else:
            hidden_pzns.append(pzn)

    if len(set(hidden_pzns)) != len(hidden_pzns):
        errors.append(
            "Duplicate PZN values in hidden key."
        )

    leaked_fields: list[str] = []
    candidate_counts: list[int] = []
    order_assessed = 0
    unchanged_order_count = 0

    for review_id, blind in blind_by_id.items():
        source = blind.get("source_medicine")
        candidates = blind.get("candidates")

        if not isinstance(source, dict):
            errors.append(
                f"{review_id}: source_medicine is not an object."
            )
            continue

        if not isinstance(candidates, list):
            errors.append(
                f"{review_id}: candidates is not a list."
            )
            continue

        candidate_count = len(candidates)
        candidate_counts.append(candidate_count)

        if candidate_count < args.minimum_candidates:
            errors.append(
                f"{review_id}: expected at least "
                f"{args.minimum_candidates} candidates, "
                f"found {candidate_count}."
            )

        if (
            args.maximum_candidates is not None
            and candidate_count > args.maximum_candidates
        ):
            errors.append(
                f"{review_id}: expected no more than "
                f"{args.maximum_candidates} candidates, "
                f"found {candidate_count}."
            )

        if (
            args.expected_candidates is not None
            and candidate_count != args.expected_candidates
        ):
            errors.append(
                f"{review_id}: expected "
                f"{args.expected_candidates} candidates, "
                f"found {candidate_count}."
            )

        for key, key_path in walk_keys(blind):
            if key in FORBIDDEN_FIELDS:
                leaked_fields.append(
                    f"{review_id}: {key_path}"
                )

        candidate_ids: list[str] = []

        for position, candidate in enumerate(
            candidates,
            start=1,
        ):
            if not isinstance(candidate, dict):
                errors.append(
                    f"{review_id}: candidate {position} "
                    "is not an object."
                )
                continue

            candidate_id = str(
                candidate.get("candidate_id") or ""
            ).strip()

            candidate_ids.append(candidate_id)

        if len(candidate_ids) != candidate_count:
            continue

        if len(set(candidate_ids)) != len(candidate_ids):
            errors.append(
                f"{review_id}: duplicate candidate_id values."
            )

        if not all(
            CANDIDATE_ID_PATTERN.fullmatch(candidate_id)
            for candidate_id in candidate_ids
        ):
            errors.append(
                f"{review_id}: invalid neutral candidate_id format."
            )

        hidden = hidden_by_id.get(review_id)

        if hidden is None:
            continue

        hidden_candidates = hidden.get("candidate_key")

        if not isinstance(hidden_candidates, list):
            errors.append(
                f"{review_id}: hidden candidate_key is not a list."
            )
            continue

        hidden_by_candidate_id: dict[
            str,
            dict[str, Any],
        ] = {}

        for position, candidate in enumerate(
            hidden_candidates,
            start=1,
        ):
            if not isinstance(candidate, dict):
                errors.append(
                    f"{review_id}: hidden candidate {position} "
                    "is not an object."
                )
                continue

            candidate_id = str(
                candidate.get("candidate_id") or ""
            ).strip()

            if not candidate_id:
                errors.append(
                    f"{review_id}: hidden candidate {position} "
                    "has no candidate_id."
                )
                continue

            if candidate_id in hidden_by_candidate_id:
                errors.append(
                    f"{review_id}: duplicate hidden "
                    f"candidate_id {candidate_id}."
                )
                continue

            hidden_by_candidate_id[candidate_id] = candidate

            if candidate.get("gcn_seqno") in (None, ""):
                errors.append(
                    f"{review_id}/{candidate_id}: "
                    "hidden candidate has no GCN."
                )

        if set(candidate_ids) != set(
            hidden_by_candidate_id
        ):
            errors.append(
                f"{review_id}: blind and hidden candidate "
                "IDs do not match."
            )
            continue

        if len(hidden_candidates) != candidate_count:
            errors.append(
                f"{review_id}: blind candidate count "
                f"{candidate_count} differs from hidden count "
                f"{len(hidden_candidates)}."
            )

        original_ranks = [
            hidden_by_candidate_id[candidate_id].get(
                "original_rank"
            )
            for candidate_id in candidate_ids
        ]

        if all(
            isinstance(rank, int)
            for rank in original_ranks
        ):
            order_assessed += 1

            if original_ranks == list(
                range(1, candidate_count + 1)
            ):
                unchanged_order_count += 1

    if leaked_fields:
        sample = "; ".join(leaked_fields[:10])

        errors.append(
            "Forbidden fields leaked into blind input "
            f"({len(leaked_fields)}): {sample}"
        )

    if errors:
        print("VALIDATION FAILED")

        for error in errors[:50]:
            print(f"- {error}")

        if len(errors) > 50:
            print(
                f"- ...and {len(errors) - 50} "
                "additional errors"
            )

        return 1

    total_candidates = sum(candidate_counts)

    print("VALIDATION PASSED")
    print(
        f"Blind records:             {len(blind_rows)}"
    )
    print(
        f"Hidden records:            {len(hidden_rows)}"
    )
    print(
        f"Unique review IDs:         {len(blind_by_id)}"
    )
    print(
        f"Unique hidden PZNs:        {len(set(hidden_pzns))}"
    )
    print(
        f"Blind candidates:          {total_candidates}"
    )
    print(
        "Candidate count range:     "
        f"{min(candidate_counts)}-{max(candidate_counts)}"
    )
    print("Forbidden field leaks:     0")
    print("Visible PZN leakage:       0")
    print("Visible GCN leakage:       0")

    if order_assessed:
        print(
            "Records retaining original candidate order: "
            f"{unchanged_order_count}/{order_assessed}"
        )
    else:
        print(
            "Original-order check:     not available in "
            "this hidden-key format"
        )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
