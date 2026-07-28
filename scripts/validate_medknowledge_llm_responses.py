#!/usr/bin/env python3
"""Validate one or more MedKnowledge LLM review responses."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator


DEFAULT_CONFIG_DIR = Path("config/medknowledge_llm_review")
DEFAULT_INPUT = Path(
    "output/medknowledge_mapping/assessment/llm_review/"
    "medk_assessment_2360_blind_input.jsonl"
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Validate LLM review responses against the JSON Schema, "
            "blind input and semantic consistency rules."
        )
    )
    parser.add_argument(
        "--responses",
        required=True,
        help="JSONL file containing LLM review responses.",
    )
    parser.add_argument(
        "--blind-input",
        default=str(DEFAULT_INPUT),
        help="Blind input JSONL used for the review.",
    )
    parser.add_argument(
        "--schema",
        default=str(
            DEFAULT_CONFIG_DIR / "review_response_schema_v1.json"
        ),
        help="JSON Schema for each response object.",
    )
    parser.add_argument(
        "--expected-records",
        type=int,
        default=None,
        help="Optional expected response count.",
    )
    parser.add_argument(
        "--allow-subset",
        action="store_true",
        help="Allow responses for only a subset of blind records.",
    )
    return parser.parse_args()


def load_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise SystemExit(f"Invalid JSON in {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise SystemExit(f"Expected a JSON object in {path}.")
    return value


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


def semantic_errors(
    response: dict[str, Any],
    valid_candidate_ids: set[str],
) -> list[str]:
    errors: list[str] = []

    judgement = response.get("judgement")
    selected = response.get("selected_candidate_id")
    alternatives = response.get(
        "acceptable_alternative_candidate_ids"
    ) or []
    issues = set(response.get("issues") or [])
    requires_review = response.get("requires_human_review")
    review_reason = response.get("human_review_reason")

    if selected is not None and selected not in valid_candidate_ids:
        errors.append(
            f"selected_candidate_id {selected!r} is not present "
            "in the blind candidate set"
        )

    unknown_alternatives = sorted(
        set(alternatives) - valid_candidate_ids
    )
    if unknown_alternatives:
        errors.append(
            "acceptable_alternative_candidate_ids contains unknown IDs: "
            + ", ".join(unknown_alternatives)
        )

    if selected is not None and selected in alternatives:
        errors.append(
            "selected_candidate_id must not also appear in "
            "acceptable_alternative_candidate_ids"
        )

    if judgement == "SELECT_CANDIDATE":
        if selected is None:
            errors.append(
                "SELECT_CANDIDATE requires selected_candidate_id"
            )
        if len(alternatives) > 0 and requires_review is False:
            errors.append(
                "SELECT_CANDIDATE with acceptable alternatives should "
                "normally require human review"
            )

    elif judgement == "MULTIPLE_PLAUSIBLE_CANDIDATES":
        candidate_count = len(set(alternatives))
        if selected is not None:
            candidate_count += 1
        if candidate_count < 2:
            errors.append(
                "MULTIPLE_PLAUSIBLE_CANDIDATES requires at least "
                "two distinct candidate IDs"
            )
        if requires_review is not True:
            errors.append(
                "MULTIPLE_PLAUSIBLE_CANDIDATES requires human review"
            )

    elif judgement == "NO_SUITABLE_CANDIDATE":
        if selected is not None:
            errors.append(
                "NO_SUITABLE_CANDIDATE requires "
                "selected_candidate_id to be null"
            )
        if alternatives:
            errors.append(
                "NO_SUITABLE_CANDIDATE must not list acceptable alternatives"
            )
        if "NO_CLINICALLY_PLAUSIBLE_CANDIDATE" not in issues:
            errors.append(
                "NO_SUITABLE_CANDIDATE requires issue "
                "NO_CLINICALLY_PLAUSIBLE_CANDIDATE"
            )

    elif judgement == "INSUFFICIENT_SOURCE_EVIDENCE":
        if selected is not None:
            errors.append(
                "INSUFFICIENT_SOURCE_EVIDENCE should not select a candidate"
            )
        if requires_review is not True:
            errors.append(
                "INSUFFICIENT_SOURCE_EVIDENCE requires human review"
            )

    elif judgement == "HUMAN_REVIEW_REQUIRED":
        if requires_review is not True:
            errors.append(
                "HUMAN_REVIEW_REQUIRED requires "
                "requires_human_review=true"
            )

    if requires_review is True:
        if not isinstance(review_reason, str) or not review_reason.strip():
            errors.append(
                "human_review_reason is required when "
                "requires_human_review=true"
            )
    elif review_reason not in (None, ""):
        errors.append(
            "human_review_reason must be null when "
            "requires_human_review=false"
        )

    return errors


def main() -> int:
    args = parse_args()

    response_path = Path(args.responses)
    blind_path = Path(args.blind_input)
    schema_path = Path(args.schema)

    for path in (response_path, blind_path, schema_path):
        if not path.exists():
            raise SystemExit(f"File not found: {path}")

    schema = load_json(schema_path)
    validator = Draft202012Validator(schema)

    blind_rows = load_jsonl(blind_path)
    responses = load_jsonl(response_path)

    blind_by_id: dict[str, dict[str, Any]] = {}
    for record in blind_rows:
        review_id = str(record.get("review_id") or "")
        if not review_id:
            raise SystemExit("Blind input contains a missing review_id.")
        if review_id in blind_by_id:
            raise SystemExit(
                f"Blind input contains duplicate review_id: {review_id}"
            )
        blind_by_id[review_id] = record

    if args.expected_records is not None:
        if len(responses) != args.expected_records:
            raise SystemExit(
                "Unexpected response count: "
                f"expected {args.expected_records}, found {len(responses)}."
            )

    errors: list[str] = []
    seen_review_ids: set[str] = set()

    for line_number, response in enumerate(responses, start=1):
        review_id = str(response.get("review_id") or "")
        prefix = f"line {line_number}"
        if review_id:
            prefix += f" ({review_id})"

        schema_errors = sorted(
            validator.iter_errors(response),
            key=lambda error: list(error.absolute_path),
        )
        for error in schema_errors:
            location = ".".join(
                str(part) for part in error.absolute_path
            )
            errors.append(
                f"{prefix}: schema error"
                + (f" at {location}" if location else "")
                + f": {error.message}"
            )

        if not review_id:
            errors.append(f"{prefix}: review_id is missing")
            continue

        if review_id in seen_review_ids:
            errors.append(f"{prefix}: duplicate response review_id")
            continue
        seen_review_ids.add(review_id)

        blind_record = blind_by_id.get(review_id)
        if blind_record is None:
            errors.append(
                f"{prefix}: review_id is not present in blind input"
            )
            continue

        valid_candidate_ids = {
            str(candidate.get("candidate_id"))
            for candidate in blind_record.get("candidates") or []
            if isinstance(candidate, dict)
        }

        for error in semantic_errors(
            response,
            valid_candidate_ids,
        ):
            errors.append(f"{prefix}: {error}")

    if not args.allow_subset:
        missing = sorted(set(blind_by_id) - seen_review_ids)
        if missing:
            errors.append(
                f"Missing responses for {len(missing)} blind records; "
                f"examples: {', '.join(missing[:5])}"
            )

    if errors:
        print("VALIDATION FAILED")
        for error in errors[:100]:
            print(f"- {error}")
        if len(errors) > 100:
            print(f"- ...and {len(errors) - 100} additional errors")
        return 1

    print("VALIDATION PASSED")
    print(f"Blind records available: {len(blind_rows)}")
    print(f"Responses validated:     {len(responses)}")
    print(f"Unique review IDs:       {len(seen_review_ids)}")
    print("Schema errors:           0")
    print("Semantic errors:         0")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
