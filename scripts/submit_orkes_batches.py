from __future__ import annotations

import argparse
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from conductor.client.configuration.configuration import (
    Configuration,
)
from conductor.client.configuration.settings.authentication_settings import (
    AuthenticationSettings,
)
from conductor.client.orkes.orkes_workflow_client import (
    OrkesWorkflowClient,
)


DEFAULT_WORKFLOW_NAME = "bfarm_pzn_lookup_test"
DEFAULT_WORKFLOW_VERSION = 3


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Submit exported BfArM batch files to an "
            "Orkes workflow with resumable JSONL tracking."
        )
    )

    parser.add_argument(
        "--input-dir",
        required=True,
        type=Path,
        help=(
            "Directory containing "
            "bfarm_batch_*.json files"
        ),
    )

    parser.add_argument(
        "--manifest",
        required=True,
        type=Path,
        help=(
            "JSONL submission manifest used for "
            "restart and audit"
        ),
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
        "--max-batches",
        type=int,
        default=None,
        help=(
            "Maximum number of new batches to submit "
            "during this run"
        ),
    )

    parser.add_argument(
        "--delay-seconds",
        type=float,
        default=2.0,
        help=(
            "Delay between successful workflow "
            "submissions"
        ),
    )

    parser.add_argument(
        "--retries",
        type=int,
        default=3,
        help="Submission attempts per batch",
    )

    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate and list batches without submitting",
    )

    return parser.parse_args()


def required_environment(name: str) -> str:
    value = os.environ.get(name, "").strip()

    if not value:
        raise SystemExit(
            f"Required environment variable is missing: "
            f"{name}"
        )

    return value


def create_workflow_client() -> OrkesWorkflowClient:
    from orchestration.setup import (
        get_orchestration_configuration,
    )

    return OrkesWorkflowClient(
        get_orchestration_configuration()
    )


def load_payload(path: Path) -> dict[str, Any]:
    try:
        payload = json.loads(
            path.read_text(encoding="utf-8")
        )
    except json.JSONDecodeError as error:
        raise ValueError(
            f"{path.name}: invalid JSON: {error}"
        ) from error

    if not isinstance(payload, dict):
        raise ValueError(
            f"{path.name}: payload is not an object"
        )

    batch_id = str(
        payload.get("batch_id") or ""
    ).strip()

    if not batch_id:
        raise ValueError(
            f"{path.name}: missing batch_id"
        )

    records = payload.get("records")

    if not isinstance(records, list) or not records:
        raise ValueError(
            f"{path.name}: records must be a "
            "non-empty list"
        )

    if not payload.get("source_snapshot"):
        raise ValueError(
            f"{path.name}: missing source_snapshot"
        )

    if not payload.get("festbetraege_snapshot"):
        raise ValueError(
            f"{path.name}: missing "
            "festbetraege_snapshot"
        )

    return payload


def read_completed_batch_ids(
    manifest_path: Path,
) -> set[str]:
    completed: set[str] = set()

    if not manifest_path.exists():
        return completed

    with manifest_path.open(
        "r",
        encoding="utf-8",
    ) as manifest_file:
        for line_number, raw_line in enumerate(
            manifest_file,
            start=1,
        ):
            line = raw_line.strip()

            if not line:
                continue

            try:
                entry = json.loads(line)
            except json.JSONDecodeError as error:
                raise SystemExit(
                    "Invalid submission manifest JSON "
                    f"on line {line_number}: {error}"
                ) from error

            if (
                entry.get("submission_status")
                == "SUBMITTED"
            ):
                batch_id = str(
                    entry.get("batch_id") or ""
                ).strip()

                if batch_id:
                    completed.add(batch_id)

    return completed


def append_manifest_entry(
    manifest_path: Path,
    entry: dict[str, Any],
) -> None:
    manifest_path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    with manifest_path.open(
        "a",
        encoding="utf-8",
    ) as manifest_file:
        json.dump(
            entry,
            manifest_file,
            ensure_ascii=False,
        )
        manifest_file.write("\n")
        manifest_file.flush()
        os.fsync(manifest_file.fileno())


def submit_with_retry(
    *,
    client: OrkesWorkflowClient,
    workflow_name: str,
    workflow_version: int,
    payload: dict[str, Any],
    retries: int,
) -> str:
    batch_id = str(payload["batch_id"])

    last_error: Exception | None = None

    for attempt in range(1, retries + 1):
        try:
            return client.start_workflow_by_name(
                name=workflow_name,
                input=payload,
                version=workflow_version,
                correlationId=batch_id,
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
    args = parse_arguments()

    if not args.input_dir.is_dir():
        raise SystemExit(
            f"Input directory does not exist: "
            f"{args.input_dir}"
        )

    if args.max_batches is not None:
        if args.max_batches < 1:
            raise SystemExit(
                "--max-batches must be positive"
            )

    if args.delay_seconds < 0:
        raise SystemExit(
            "--delay-seconds cannot be negative"
        )

    if args.retries < 1:
        raise SystemExit(
            "--retries must be at least 1"
        )

    batch_paths = sorted(
        args.input_dir.glob(
            "bfarm_batch_*.json"
        )
    )

    if not batch_paths:
        raise SystemExit(
            "No bfarm_batch_*.json files found"
        )

    completed_batch_ids = read_completed_batch_ids(
        args.manifest
    )

    print(
        f"Batch files found:       "
        f"{len(batch_paths):,}"
    )
    print(
        f"Previously submitted:    "
        f"{len(completed_batch_ids):,}"
    )
    print(
        f"Workflow:                "
        f"{args.workflow_name} "
        f"v{args.workflow_version}"
    )
    print(
        f"Submission manifest:     "
        f"{args.manifest}"
    )

    client = (
        None
        if args.dry_run
        else create_workflow_client()
    )

    newly_submitted = 0
    skipped = 0
    failed = 0
    records_submitted = 0

    for batch_path in batch_paths:
        payload = load_payload(batch_path)
        batch_id = str(payload["batch_id"])

        if batch_id in completed_batch_ids:
            skipped += 1
            continue

        if (
            args.max_batches is not None
            and newly_submitted >= args.max_batches
        ):
            break

        record_count = len(payload["records"])

        print(
            f"\n{batch_id}: "
            f"{record_count} record(s)"
        )

        if args.dry_run:
            print("  DRY RUN: would submit")
            newly_submitted += 1
            records_submitted += record_count
            continue

        assert client is not None

        try:
            workflow_id = submit_with_retry(
                client=client,
                workflow_name=args.workflow_name,
                workflow_version=(
                    args.workflow_version
                ),
                payload=payload,
                retries=args.retries,
            )
        except Exception as error:
            failed += 1

            append_manifest_entry(
                args.manifest,
                {
                    "submitted_at": utc_now(),
                    "batch_id": batch_id,
                    "batch_file": str(
                        batch_path.resolve()
                    ),
                    "record_count": record_count,
                    "workflow_name": (
                        args.workflow_name
                    ),
                    "workflow_version": (
                        args.workflow_version
                    ),
                    "submission_status": "FAILED",
                    "error_type": (
                        type(error).__name__
                    ),
                    "error": str(error),
                },
            )

            print(
                f"  FAILED: "
                f"{type(error).__name__}: {error}"
            )

            continue

        append_manifest_entry(
            args.manifest,
            {
                "submitted_at": utc_now(),
                "batch_id": batch_id,
                "batch_file": str(
                    batch_path.resolve()
                ),
                "record_count": record_count,
                "workflow_name": (
                    args.workflow_name
                ),
                "workflow_version": (
                    args.workflow_version
                ),
                "workflow_id": workflow_id,
                "correlation_id": batch_id,
                "submission_status": "SUBMITTED",
            },
        )

        newly_submitted += 1
        records_submitted += record_count
        completed_batch_ids.add(batch_id)

        print(
            f"  SUBMITTED: {workflow_id}"
        )

        if args.delay_seconds:
            time.sleep(args.delay_seconds)

    print("\nSubmission run complete")
    print(
        f"New batches submitted:  "
        f"{newly_submitted:,}"
    )
    print(
        f"Records submitted:      "
        f"{records_submitted:,}"
    )
    print(
        f"Previously completed:   "
        f"{skipped:,}"
    )
    print(
        f"Failed submissions:     "
        f"{failed:,}"
    )

    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
