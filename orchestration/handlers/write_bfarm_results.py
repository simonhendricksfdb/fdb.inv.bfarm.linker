from __future__ import annotations

from pathlib import Path

from conductor.client.worker.worker_task import worker_task

from bfarm_linker.result_writer import (
    write_result_files,
)


PROJECT_ROOT = Path(
    __file__
).resolve().parents[2]

DEFAULT_OUTPUT_DIRECTORY = (
    PROJECT_ROOT / "output" / "orkes"
)


@worker_task(
    task_definition_name="writeBfarmResults",
    thread_count=1,
    register_task_def=False,
)
def writeBfarmResults(task):
    """
    Write enriched BfArM workflow results to JSON, CSV or both.
    """

    input_data = task.input_data or {}

    results = input_data.get("results")
    summary = input_data.get("summary") or {}
    source_records = (
        input_data.get("source_records") or []
    )
    batch_id = input_data.get("batch_id")
    source_snapshot = input_data.get(
        "source_snapshot"
    )
    festbetraege_snapshot = input_data.get(
        "festbetraege_snapshot"
    )

    if not isinstance(results, list):
        return {
            "write_status": "FAILED",
            "error": (
                "'results' must be a list."
            ),
            "files": [],
        }

    if not isinstance(summary, dict):
        return {
            "write_status": "FAILED",
            "error": (
                "'summary' must be an object."
            ),
            "files": [],
        }

    if not isinstance(source_records, list):
        return {
            "write_status": "FAILED",
            "error": (
                "'source_records' must be a list."
            ),
            "files": [],
        }

    workflow_instance_id = getattr(
        task,
        "workflow_instance_id",
        None,
    )

    try:
        return write_result_files(
            results=results,
            summary=summary,
            source_records=source_records,
            output_directory=(
                DEFAULT_OUTPUT_DIRECTORY
            ),
            output_format=input_data.get(
                "output_format",
                "both",
            ),
            file_prefix=input_data.get(
                "file_prefix",
                "bfarm_enriched",
            ),
            workflow_instance_id=(
                workflow_instance_id
            ),
            batch_id=batch_id,
            source_snapshot=source_snapshot,
            festbetraege_snapshot=(
                festbetraege_snapshot
            ),
        )

    except Exception as error:
        return {
            "write_status": "FAILED",
            "error": str(error),
            "files": [],
        }
