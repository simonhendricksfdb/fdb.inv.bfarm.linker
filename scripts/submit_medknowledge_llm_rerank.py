#!/usr/bin/env python3
"""Submit blind MedKnowledge LLM-review records to Orkes."""

from __future__ import annotations

import argparse
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from conductor.client.orkes.orkes_workflow_client import (
    OrkesWorkflowClient,
)


DEFAULT_INPUT = Path(
    "output/medknowledge_mapping/assessment/llm_review/"
    "hybrid_rerank_131/"
    "medk_hybrid_rerank_131_blind_input.jsonl"
)

DEFAULT_SCHEMA = Path(
    "config/medknowledge_llm_review/"
    "review_response_schema_v1.json"
)

DEFAULT_MANIFEST = Path(
    "output/medknowledge_mapping/assessment/llm_review/"
    "hybrid_rerank_131/"
    "medk_hybrid_rerank_131_orkes_manifest.jsonl"
)

DEFAULT_WORKFLOW_NAME = "medknowledge_llm_rerank_single"
DEFAULT_WORKFLOW_VERSION = 1


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Submit blind MedKnowledge review records to the "
            "single-record Orkes LLM workflow."
        )
    )
    parser.add_argument(
        "--input",
        type=Path,
        default=DEFAULT_INPUT,
    )
    parser.add_argument(
        "--schema",
        type=Path,
        default=DEFAULT_SCHEMA,
    )
    parser.add_argument(
        "--manifest",
        type=Path,
        default=DEFAULT_MANIFEST,
    )
    parser.add_argument(
        "--workflow-name",
        default=DEFAULT_WORKFLOW_NAME,
    )
    parser.add_argument(
        "--workflow-version",
        type=int,
        default=DEFAULT_WORKFLOW_VERSION,
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Maximum number of new records to submit.",
    )
    parser.add_argument(
        "--start-at",
        type=int,
        default=1,
        help="One-based record position at which to begin.",
    )
    parser.add_argument(
        "--delay-seconds",
        type=float,
        default=1.0,
    )
    parser.add_argument(
        "--retries",
        type=int,
        default=3,
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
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

            review_id = str(
                row.get("review_id") or ""
            ).strip()

            if not review_id:
                raise SystemExit(
                    f"{path}: line {line_number} has no review_id"
                )

            rows.append(row)

    return rows


def read_submitted_ids(path: Path) -> set[str]:
    submitted: set[str] = set()

    if not path.exists():
        return submitted

    with path.open(encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            if not line.strip():
                continue

            try:
                entry = json.loads(line)
            except json.JSONDecodeError as error:
                raise SystemExit(
                    f"{path}: invalid JSON on line "
                    f"{line_number}: {error}"
                ) from error

            if entry.get("submission_status") == "SUBMITTED":
                review_id = str(
                    entry.get("review_id") or ""
                ).strip()

                if review_id:
                    submitted.add(review_id)

    return submitted


def append_manifest(
    path: Path,
    entry: dict[str, Any],
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)

    with path.open("a", encoding="utf-8") as handle:
        json.dump(
            entry,
            handle,
            ensure_ascii=False,
        )
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())


def submit_with_retry(
    *,
    client: OrkesWorkflowClient,
    workflow_name: str,
    workflow_version: int,
    review_id: str,
    payload: dict[str, Any],
    retries: int,
) -> str:
    last_error: Exception | None = None

    for attempt in range(1, retries + 1):
        try:
            return client.start_workflow_by_name(
                name=workflow_name,
                input=payload,
                version=workflow_version,
                correlationId=review_id,
            )

        except Exception as error:
            last_error = error

            if attempt >= retries:
                break

            wait_seconds = 2 ** attempt

            print(
                f"  Attempt {attempt} failed: "
                f"{type(error).__name__}: {error}"
            )
            print(
                f"  Retrying in {wait_seconds} seconds"
            )

            time.sleep(wait_seconds)

    assert last_error is not None
    raise last_error


def main() -> int:
    args = parse_args()

    for path in (args.input, args.schema):
        if not path.exists():
            raise SystemExit(f"File not found: {path}")

    records = load_jsonl(args.input)

    schema = json.loads(
        args.schema.read_text(encoding="utf-8")
    )

    if not isinstance(schema, dict):
        raise SystemExit("Response schema is not a JSON object")

    if args.start_at < 1:
        raise SystemExit("--start-at must be at least 1")

    submitted_ids = read_submitted_ids(args.manifest)

    selected_records = records[args.start_at - 1 :]

    print(f"Workflow:          {args.workflow_name}")
    print(f"Version:           {args.workflow_version}")
    print(f"Available records: {len(records)}")
    print(f"Already submitted: {len(submitted_ids)}")
    print(f"Starting at:       {args.start_at}")
    print(f"Submission limit:  {args.limit or 'none'}")
    print(f"Manifest:          {args.manifest}")
    print()

    client = None if args.dry_run else create_workflow_client()

    new_submissions = 0

    for position, record in enumerate(
        selected_records,
        start=args.start_at,
    ):
        review_id = str(record["review_id"])

        if review_id in submitted_ids:
            print(
                f"[{position:03d}/{len(records)}] "
                f"{review_id}: already submitted"
            )
            continue

        if (
            args.limit is not None
            and new_submissions >= args.limit
        ):
            break

        payload = {
            "review_record": record,
            "response_schema": schema,
        }

        if args.dry_run:
            print(
                f"[{position:03d}/{len(records)}] "
                f"{review_id}: DRY RUN "
                f"({len(record.get('candidates') or [])} candidates)"
            )
            new_submissions += 1
            continue

        try:
            assert client is not None

            workflow_id = submit_with_retry(
                client=client,
                workflow_name=args.workflow_name,
                workflow_version=args.workflow_version,
                review_id=review_id,
                payload=payload,
                retries=args.retries,
            )

            entry = {
                "submitted_at": utc_now(),
                "submission_status": "SUBMITTED",
                "review_id": review_id,
                "record_position": position,
                "candidate_count": len(
                    record.get("candidates") or []
                ),
                "workflow_name": args.workflow_name,
                "workflow_version": args.workflow_version,
                "workflow_id": workflow_id,
            }

            append_manifest(args.manifest, entry)
            submitted_ids.add(review_id)
            new_submissions += 1

            print(
                f"[{position:03d}/{len(records)}] "
                f"{review_id}: SUBMITTED {workflow_id}"
            )

            time.sleep(args.delay_seconds)

        except Exception as error:
            append_manifest(
                args.manifest,
                {
                    "submitted_at": utc_now(),
                    "submission_status": "FAILED",
                    "review_id": review_id,
                    "record_position": position,
                    "workflow_name": args.workflow_name,
                    "workflow_version": args.workflow_version,
                    "error_type": type(error).__name__,
                    "error": str(error),
                },
            )

            print(
                f"[{position:03d}/{len(records)}] "
                f"{review_id}: FAILED "
                f"{type(error).__name__}: {error}"
            )

    print()
    print(f"New submissions: {new_submissions}")
    print(f"Manifest:        {args.manifest}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
