from __future__ import annotations

from collections import Counter
from typing import Any

from conductor.client.worker.worker_task import worker_task

from bfarm_linker.client import BfarmClient
from bfarm_linker.enrichment import (
    apply_mapping_decision_fields,
    enrich_match_result,
)
from bfarm_linker.matching import (
    classify_lookup,
    clean_pzn,
)


MAX_BATCH_SIZE = 10


@worker_task(
    task_definition_name="bfarmLookupBatch",
    thread_count=1,
    lease_extend_enabled=True,
    register_task_def=False,
)
def bfarmLookupBatch(task):
    """
    Perform deterministic exact-PZN BfArM searches and enrich
    successful matches with structured product and pack information.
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

    headless = bool(
        input_data.get("headless", True)
    )

    timeout_ms = int(
        input_data.get("timeout_ms", 60_000)
    )

    pause_ms = int(
        input_data.get(
            "pause_between_searches_ms",
            300,
        )
    )

    include_document_details = bool(
        input_data.get(
            "include_document_details",
            True,
        )
    )

    include_pack_presentations = bool(
        input_data.get(
            "include_pack_presentations",
            True,
        )
    )

    results: list[dict[str, Any]] = []

    document_cache: dict[
        str,
        dict[str, Any],
    ] = {}

    documents_fetched = 0
    document_cache_hits = 0

    with BfarmClient(
        headless=headless,
        timeout_ms=timeout_ms,
        pause_between_searches_ms=pause_ms,
    ) as client:
        for source_record in records:
            if not isinstance(source_record, dict):
                results.append(
                    {
                        "status": "INVALID_SOURCE_RECORD",
                        "match_notes": (
                            "Each source record must be "
                            "a JSON object."
                        ),
                    }
                )
                continue

            source_row = source_record.get(
                "source_row"
            )

            raw_pzn = source_record.get("pzn")

            try:
                pzn = clean_pzn(raw_pzn)

            except ValueError as error:
                results.append(
                    {
                        "source_row": source_row,
                        "pzn": str(raw_pzn or ""),
                        "status": (
                            "INVALID_OR_MISSING_PZN"
                        ),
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
                results.append(
                    {
                        "source_row": source_row,
                        "pzn": pzn,
                        "status": "SEARCH_FAILED",
                        "match_notes": str(error),
                    }
                )
                continue

            if result["status"] not in {
                "EXACT_PZN_RESULT",
                "VERIFIED_PZN_MATCH",
            }:
                results.append(result)
                continue

            if not include_document_details:
                result["status"] = (
                    "PZN_MATCH_REVIEW_REQUIRED"
                )
                result["enrichment_status"] = (
                    "ENRICHMENT_SKIPPED"
                )
                result["mapping_readiness"] = (
                    "REVIEW_REQUIRED"
                )
                results.append(result)
                continue

            document_url = result.get(
                "document_url"
            )

            global_document_id = result.get(
                "global_document_id"
            )

            if not document_url:
                result["status"] = (
                    "PZN_MATCH_REVIEW_REQUIRED"
                )
                result["enrichment_status"] = (
                    "DOCUMENT_REFERENCE_MISSING"
                )
                result["mapping_readiness"] = (
                    "REVIEW_REQUIRED"
                )
                results.append(result)
                continue

            cache_key = (
                global_document_id
                or document_url
            )

            try:
                if cache_key in document_cache:
                    document = document_cache[
                        cache_key
                    ]
                    document_cache_hits += 1

                else:
                    document = (
                        client.get_document_output(
                            document_url,
                            global_document_id=(
                                global_document_id
                            ),
                        )
                    )

                    document_cache[
                        cache_key
                    ] = document

                    documents_fetched += 1

                result = enrich_match_result(
                    source_record,
                    result,
                    document,
                )

                if not include_pack_presentations:
                    result.pop(
                        "bfarm_pack_presentations",
                        None,
                    )

            except Exception as error:
                # Preserve the exact-PZN evidence, but require review.
                result["status"] = (
                    "PZN_MATCH_REVIEW_REQUIRED"
                )
                result["enrichment_status"] = (
                    "DOCUMENT_ENRICHMENT_FAILED"
                )
                result["enrichment_error"] = (
                    str(error)
                )
                result["mapping_readiness"] = (
                    "REVIEW_REQUIRED"
                )

            results.append(result)

    # Apply the same explicit mapping decision fields to
    # successful, unmatched, invalid and failed records.
    results = [
        apply_mapping_decision_fields(result)
        for result in results
    ]

    status_counts = dict(
        Counter(
            result["status"]
            for result in results
        )
    )

    enrichment_status_counts = dict(
        Counter(
            result["enrichment_status"]
            for result in results
            if result.get("enrichment_status")
        )
    )

    mapping_readiness_counts = dict(
        Counter(
            result["mapping_readiness"]
            for result in results
            if result.get("mapping_readiness")
        )
    )

    pack_status_counts = dict(
        Counter(
            result["bfarm_pack_match"]["status"]
            for result in results
            if isinstance(
                result.get("bfarm_pack_match"),
                dict,
            )
        )
    )

    return {
        "results": results,
        "summary": {
            "requested": len(records),
            "processed": len(results),
            "status_counts": status_counts,
            "enrichment_status_counts": (
                enrichment_status_counts
            ),
            "mapping_readiness_counts": (
                mapping_readiness_counts
            ),
            "pack_status_counts": (
                pack_status_counts
            ),
            "documents_fetched": (
                documents_fetched
            ),
            "document_cache_hits": (
                document_cache_hits
            ),
        },
    }
