#!/usr/bin/env python3
"""Export and validate MedKnowledge LLM-review results from Orkes."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

from conductor.client.orkes.orkes_workflow_client import (
    OrkesWorkflowClient,
)


DEFAULT_MANIFEST = Path(
    "output/medknowledge_mapping/assessment/llm_review/"
    "hybrid_rerank_131/"
    "medk_hybrid_rerank_131_orkes_manifest.jsonl"
)

DEFAULT_BLIND_INPUT = Path(
    "output/medknowledge_mapping/assessment/llm_review/"
    "hybrid_rerank_131/"
    "medk_hybrid_rerank_131_blind_input.jsonl"
)

DEFAULT_HIDDEN_KEY = Path(
    "output/medknowledge_mapping/assessment/llm_review/"
    "hybrid_rerank_131/"
    "medk_hybrid_rerank_131_hidden_comparison_key.jsonl"
)

DEFAULT_SCHEMA = Path(
    "config/medknowledge_llm_review/"
    "review_response_schema_v1.json"
)

DEFAULT_OUTPUT_DIR = Path(
    "output/medknowledge_mapping/assessment/llm_review/"
    "hybrid_rerank_131/results"
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Fetch completed Orkes LLM workflows, parse and validate "
            "their responses, and compare selections with the hidden key."
        )
    )
    parser.add_argument(
        "--manifest",
        type=Path,
        default=DEFAULT_MANIFEST,
    )
    parser.add_argument(
        "--blind-input",
        type=Path,
        default=DEFAULT_BLIND_INPUT,
    )
    parser.add_argument(
        "--hidden-key",
        type=Path,
        default=DEFAULT_HIDDEN_KEY,
    )
    parser.add_argument(
        "--schema",
        type=Path,
        default=DEFAULT_SCHEMA,
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
    )
    return parser.parse_args()


def create_workflow_client() -> OrkesWorkflowClient:
    from orchestration.setup import (
        get_orchestration_configuration,
    )

    return OrkesWorkflowClient(
        get_orchestration_configuration()
    )


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []

    with path.open(encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            if not line.strip():
                continue

            try:
                row = json.loads(line)
            except json.JSONDecodeError as error:
                raise SystemExit(
                    f"{path}: invalid JSON on line "
                    f"{line_number}: {error}"
                ) from error

            if not isinstance(row, dict):
                raise SystemExit(
                    f"{path}: line {line_number} is not an object"
                )

            rows.append(row)

    return rows


def index_by_review_id(
    rows: list[dict[str, Any]],
    source_name: str,
) -> dict[str, dict[str, Any]]:
    indexed: dict[str, dict[str, Any]] = {}

    for row in rows:
        review_id = str(row.get("review_id") or "").strip()

        if not review_id:
            raise SystemExit(
                f"{source_name}: record missing review_id"
            )

        if review_id in indexed:
            raise SystemExit(
                f"{source_name}: duplicate review_id {review_id}"
            )

        indexed[review_id] = row

    return indexed


def parse_model_result(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        return value

    if not isinstance(value, str):
        raise ValueError(
            f"review_result must be a string or object, "
            f"found {type(value).__name__}"
        )

    text = value.strip()

    if text.startswith("```"):
        lines = text.splitlines()

        if lines and lines[0].strip().startswith("```"):
            lines = lines[1:]

        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]

        text = "\n".join(lines).strip()

    parsed = json.loads(text)

    if not isinstance(parsed, dict):
        raise ValueError("Parsed model response is not an object")

    return parsed


def candidate_ids(
    blind_record: dict[str, Any],
) -> set[str]:
    return {
        str(candidate.get("candidate_id") or "")
        for candidate in blind_record.get("candidates") or []
        if isinstance(candidate, dict)
    }


def semantic_errors(
    response: dict[str, Any],
    blind_record: dict[str, Any],
) -> list[str]:
    errors: list[str] = []
    available_ids = candidate_ids(blind_record)

    selected = response.get("selected_candidate_id")
    alternatives = (
        response.get("acceptable_alternative_candidate_ids")
        or []
    )
    judgement = response.get("judgement")
    requires_review = response.get("requires_human_review")
    human_reason = response.get("human_review_reason")
    issues = response.get("issues") or []

    if selected is not None and selected not in available_ids:
        errors.append(
            f"selected candidate {selected!r} is not in blind input"
        )

    unknown_alternatives = sorted(
        set(alternatives) - available_ids
    )

    if unknown_alternatives:
        errors.append(
            "unknown alternative candidate IDs: "
            + ", ".join(unknown_alternatives)
        )

    if selected in alternatives:
        errors.append(
            "selected candidate is also listed as an alternative"
        )

    if judgement == "NO_SUITABLE_CANDIDATE":
        if selected is not None:
            errors.append(
                "NO_SUITABLE_CANDIDATE must have null selection"
            )

        if "NO_CLINICALLY_PLAUSIBLE_CANDIDATE" not in issues:
            errors.append(
                "NO_SUITABLE_CANDIDATE is missing the required issue"
            )

    if judgement == "SELECT_CANDIDATE" and selected is None:
        errors.append(
            "SELECT_CANDIDATE must include a selected candidate"
        )

    if requires_review and not human_reason:
        errors.append(
            "human_review_reason is required when review is true"
        )

    if not requires_review and human_reason is not None:
        errors.append(
            "human_review_reason must be null when review is false"
        )

    return errors


def hidden_candidate(
    hidden_record: dict[str, Any],
    candidate_id: str | None,
) -> dict[str, Any] | None:
    if candidate_id is None:
        return None

    for candidate in hidden_record.get("candidate_key") or []:
        if (
            isinstance(candidate, dict)
            and candidate.get("candidate_id") == candidate_id
        ):
            return candidate

    return None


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


def normalise_response_for_export(
    response: dict[str, Any],
    schema: dict[str, Any],
) -> tuple[dict[str, Any], list[str]]:
    """Repair narrow response-format deviations without changing judgement."""
    output = dict(response)
    repairs: list[str] = []

    issues = list(output.get("issues") or [])

    if (
        output.get("judgement") == "NO_SUITABLE_CANDIDATE"
        and "NO_CLINICALLY_PLAUSIBLE_CANDIDATE" not in issues
    ):
        issues.append(
            "NO_CLINICALLY_PLAUSIBLE_CANDIDATE"
        )
        repairs.append(
            "ADDED_REQUIRED_NO_CLINICALLY_PLAUSIBLE_CANDIDATE_ISSUE"
        )

    output["issues"] = issues

    evidence_schema = (
        schema.get("properties", {})
        .get("evidence_summary", {})
    )
    maximum = evidence_schema.get("maxLength")
    evidence = output.get("evidence_summary")

    if (
        isinstance(maximum, int)
        and isinstance(evidence, str)
        and len(evidence) > maximum
    ):
        output["evidence_summary"] = evidence[:maximum]
        repairs.append(
            f"TRUNCATED_EVIDENCE_SUMMARY_TO_{maximum}"
        )

    return output, repairs


def main() -> int:
    args = parse_args()

    for path in (
        args.manifest,
        args.blind_input,
        args.hidden_key,
        args.schema,
    ):
        if not path.exists():
            raise SystemExit(f"File not found: {path}")

    manifest_rows = [
        row
        for row in load_jsonl(args.manifest)
        if row.get("submission_status") == "SUBMITTED"
    ]

    blind_by_id = index_by_review_id(
        load_jsonl(args.blind_input),
        "blind input",
    )

    hidden_by_id = index_by_review_id(
        load_jsonl(args.hidden_key),
        "hidden key",
    )

    schema = json.loads(
        args.schema.read_text(encoding="utf-8")
    )
    validator = Draft202012Validator(schema)

    client = create_workflow_client()

    clean_responses: list[dict[str, Any]] = []
    result_rows: list[dict[str, Any]] = []
    failure_rows: list[dict[str, Any]] = []

    for entry in manifest_rows:
        review_id = str(entry["review_id"])
        workflow_id = str(entry["workflow_id"])

        try:
            workflow = client.get_workflow(
                workflow_id=workflow_id,
                include_tasks=True,
            )

            status = str(
                getattr(workflow, "status", "") or ""
            )

            if status != "COMPLETED":
                raise ValueError(
                    f"workflow status is {status or 'unknown'}"
                )

            output = getattr(workflow, "output", None) or {}

            raw_response = parse_model_result(
                output.get("review_result")
            )

            response, export_repairs = normalise_response_for_export(
                raw_response,
                schema,
            )

            response_review_id = str(
                response.get("review_id") or ""
            ).strip()

            if response_review_id.startswith("MEDK-R-"):
                response_review_id = (
                    "MEDK-"
                    + response_review_id.removeprefix("MEDK-R-")
                )
                response["review_id"] = response_review_id

            if response_review_id != review_id:
                raise ValueError(
                    f"response review_id "
                    f"{response_review_id!r} "
                    f"does not match {review_id!r}"
                )

            schema_errors = sorted(
                validator.iter_errors(response),
                key=lambda error: list(error.path),
            )

            if schema_errors:
                raise ValueError(
                    "schema validation failed: "
                    + "; ".join(
                        error.message
                        for error in schema_errors[:5]
                    )
                )

            blind_record = blind_by_id.get(review_id)

            if blind_record is None:
                raise ValueError(
                    "review_id missing from blind input"
                )

            response_semantic_errors = semantic_errors(
                response,
                blind_record,
            )

            if response_semantic_errors:
                raise ValueError(
                    "semantic validation failed: "
                    + "; ".join(response_semantic_errors)
                )

            hidden_record = hidden_by_id.get(review_id)

            if hidden_record is None:
                raise ValueError(
                    "review_id missing from hidden key"
                )

            selected_candidate = hidden_candidate(
                hidden_record,
                response.get("selected_candidate_id"),
            )

            selected_gcn = (
                selected_candidate.get("gcn_seqno")
                if selected_candidate
                else None
            )

            row = {
                "review_id": review_id,
                "pzn": hidden_record.get("pzn"),
                "workflow_id": workflow_id,
                "workflow_status": status,
                "judgement": response.get("judgement"),
                "selected_candidate_id": response.get(
                    "selected_candidate_id"
                ),
                "selected_gcn_seqno": selected_gcn,
                "selected_candidate_origin": (
                    selected_candidate.get("candidate_origin")
                    if selected_candidate
                    else None
                ),
                "selected_baseline_rank": (
                    selected_candidate.get("baseline_rank")
                    if selected_candidate
                    else None
                ),
                "selected_vector_rank": (
                    selected_candidate.get("vector_rank")
                    if selected_candidate
                    else None
                ),
                "confidence": response.get("confidence"),
                "requires_human_review": response.get(
                    "requires_human_review"
                ),
                "issues": response.get("issues") or [],
                "baseline_top_gcn": hidden_record.get(
                    "baseline_rescored_top_gcn"
                ),
                "hybrid_top_gcn": hidden_record.get(
                    "hybrid_rescored_top_gcn"
                ),
                "agrees_with_baseline_top": (
                    selected_gcn
                    == hidden_record.get(
                        "baseline_rescored_top_gcn"
                    )
                    if selected_gcn is not None
                    else False
                ),
                "agrees_with_hybrid_top": (
                    selected_gcn
                    == hidden_record.get(
                        "hybrid_rescored_top_gcn"
                    )
                    if selected_gcn is not None
                    else False
                ),
                "manual_overall_conclusion": hidden_record.get(
                    "manual_overall_conclusion"
                ),
                "manual_ingredient_check": hidden_record.get(
                    "manual_ingredient_check"
                ),
                "manual_strength_check": hidden_record.get(
                    "manual_strength_check"
                ),
                "manual_dose_form_check": hidden_record.get(
                    "manual_dose_form_check"
                ),
                "manual_route_check": hidden_record.get(
                    "manual_route_check"
                ),
                "finish_reason": output.get("finish_reason"),
                "token_used": output.get("token_used"),
                "prompt_tokens": output.get("prompt_tokens"),
                "completion_tokens": output.get(
                    "completion_tokens"
                ),
                "response": response,
                "raw_response": raw_response,
                "export_repairs": export_repairs,
            }

            clean_responses.append(response)
            result_rows.append(row)

            print(
                f"{review_id}: VALID "
                f"{response['judgement']} "
                f"{response.get('selected_candidate_id')} "
                f"-> GCN {selected_gcn}"
            )

        except Exception as error:
            failure_rows.append(
                {
                    "review_id": review_id,
                    "workflow_id": workflow_id,
                    "error_type": type(error).__name__,
                    "error": str(error),
                }
            )

            print(
                f"{review_id}: FAILED "
                f"{type(error).__name__}: {error}"
            )

    args.output_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    responses_path = (
        args.output_dir
        / "medk_hybrid_rerank_orkes_responses.jsonl"
    )
    results_path = (
        args.output_dir
        / "medk_hybrid_rerank_orkes_results.jsonl"
    )
    failures_path = (
        args.output_dir
        / "medk_hybrid_rerank_orkes_failures.jsonl"
    )
    summary_path = (
        args.output_dir
        / "medk_hybrid_rerank_orkes_summary.json"
    )

    write_jsonl(responses_path, clean_responses)
    write_jsonl(results_path, result_rows)
    write_jsonl(failures_path, failure_rows)

    summary = {
        "manifest_submissions": len(manifest_rows),
        "valid_responses": len(clean_responses),
        "failed_exports": len(failure_rows),
        "selected_candidate_count": sum(
            row["selected_candidate_id"] is not None
            for row in result_rows
        ),
        "agrees_with_baseline_top_count": sum(
            row["agrees_with_baseline_top"]
            for row in result_rows
        ),
        "agrees_with_hybrid_top_count": sum(
            row["agrees_with_hybrid_top"]
            for row in result_rows
        ),
        "total_prompt_tokens": sum(
            int(row["prompt_tokens"] or 0)
            for row in result_rows
        ),
        "total_completion_tokens": sum(
            int(row["completion_tokens"] or 0)
            for row in result_rows
        ),
        "total_tokens": sum(
            int(row["token_used"] or 0)
            for row in result_rows
        ),
        "responses_file": str(responses_path),
        "results_file": str(results_path),
        "failures_file": str(failures_path),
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

    print()
    print(f"Manifest submissions: {len(manifest_rows)}")
    print(f"Valid responses:      {len(clean_responses)}")
    print(f"Failed exports:       {len(failure_rows)}")
    print(f"Responses:            {responses_path}")
    print(f"Results:              {results_path}")
    print(f"Summary:              {summary_path}")

    return 1 if failure_rows else 0


if __name__ == "__main__":
    raise SystemExit(main())
