from __future__ import annotations

from collections import Counter
from typing import Any

from conductor.client.worker.worker_task import worker_task

from bfarm_linker.client import BfarmClient
from bfarm_linker.matching import classify_lookup, clean_pzn


MAX_BATCH_SIZE = 20


@worker_task(
    task_definition_name="bfarmLookupBatch",
    thread_count=1,
    lease_extend_enabled=True,
    register_task_def=False,
)
def bfarmLookupBatch(task):
    """
    Perform deterministic exact-PZN BfArM lookups for a batch.

    Expected input:

    {
        "records": [
            {
                "source_row": 1,
                "pzn": "19844539",
                "source_name": "ZONISAMID DESITIN 20MG/ML",
                "source_form": "SUSP",
                "source_pack_size": 250
            }
        ],
        "headless": true,
        "timeout_ms": 60000,
        "pause_between_searches_ms": 300
    }
    """

    input_data = task.input_data or {}
    records = input_data.get("records")

    if not isinstance(records, list) or not records:
        return {
            "error": "'records' must be a non-empty list.",
            "results": [],
        }

    if len(records) > MAX_BATCH_SIZE:
        return {
            "error": (
                f"Batch contains {len(records)} records; "
                f"maximum size is {MAX_BATCH_SIZE}."
            ),
            "results": [],
        }

    headless = bool(input_data.get("headless", True))
    timeout_ms = int(input_data.get("timeout_ms", 60_000))
    pause_ms = int(
        input_data.get(
            "pause_between_searches_ms",
            300,
        )
    )

    results: list[dict[str, Any]] = []

    with BfarmClient(
        headless=headless,
        timeout_ms=timeout_ms,
        pause_between_searches_ms=pause_ms,
    ) as client:
        for source_record in records:
            source_row = source_record.get("source_row")
            raw_pzn = source_record.get("pzn")

            try:
                pzn = clean_pzn(raw_pzn)

            except ValueError as error:
                results.append(
                    {
                        "source_row": source_row,
                        "pzn": str(raw_pzn or ""),
                        "status": "INVALID_OR_MISSING_PZN",
                        "match_notes": str(error),
                    }
                )
                continue

            try:
                lookup = client.search_pzn(pzn)

                result = classify_lookup(
                    source_record,
                    lookup,
                )

            except Exception as error:
                result = {
                    "source_row": source_row,
                    "pzn": pzn,
                    "status": "SEARCH_FAILED",
                    "match_notes": str(error),
                }

            results.append(result)

    status_counts = dict(
        Counter(
            result["status"]
            for result in results
        )
    )

    return {
        "results": results,
        "summary": {
            "requested": len(records),
            "processed": len(results),
            "status_counts": status_counts,
        },
    }
