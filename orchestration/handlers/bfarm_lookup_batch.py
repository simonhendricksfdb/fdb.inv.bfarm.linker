from __future__ import annotations

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from conductor.client.worker.worker_task import worker_task

from bfarm_linker.client import BfarmClient
from bfarm_linker.enrichment import (
    apply_mapping_decision_fields,
    classify_name_fallback_candidates,
    enrich_match_result,
    enrich_name_fallback_candidate,
)
from bfarm_linker.matching import (
    classify_lookup,
    clean_pzn,
)
from bfarm_linker.persistent_cache import (
    BfarmPersistentCache,
    DEFAULT_CACHE_PATH,
)


MAX_BATCH_SIZE = 10


def _bfarm_lookup_batch_impl(task):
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

    persistent_cache_enabled = bool(
        input_data.get(
            "persistent_cache_enabled",
            True,
        )
    )

    persistent_cache_path = input_data.get(
        "persistent_cache_path",
        str(DEFAULT_CACHE_PATH),
    )

    persistent_cache = (
        BfarmPersistentCache(
            persistent_cache_path
        )
        if persistent_cache_enabled
        else None
    )

    results: list[dict[str, Any]] = []

    document_cache: dict[
        str,
        dict[str, Any],
    ] = {}

    documents_fetched = 0
    document_cache_hits = 0

    persistent_name_cache_hits = 0
    persistent_document_cache_hits = 0
    persistent_name_cache_writes = 0
    persistent_document_cache_writes = 0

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

            if result["status"] == "NO_PZN_RESULT":
                source_name = str(
                    source_record.get(
                        "source_name"
                    )
                    or ""
                ).strip()

                if not source_name:
                    result["status"] = (
                        "NO_MATCH_AFTER_NAME_FALLBACK"
                    )
                    result["lookup_method"] = (
                        "PZN_THEN_ARZNEIMITTELNAME"
                    )
                    result["name_search_term"] = None
                    result["name_search_result_count"] = 0
                    result["match_notes"] = (
                        "Exact PZN search returned no record, "
                        "and the source record did not contain "
                        "an Arzneimittelname for fallback."
                    )
                    result["mapping_readiness"] = (
                        "REVIEW_REQUIRED"
                    )
                    results.append(result)
                    continue

                try:
                    name_lookup = (
                        persistent_cache.get_name_search(
                            source_name
                        )
                        if persistent_cache
                        else None
                    )

                    if name_lookup is not None:
                        persistent_name_cache_hits += 1

                    else:
                        name_lookup = (
                            client.search_product_name(
                                source_name
                            )
                        )

                        if persistent_cache:
                            persistent_cache.set_name_search(
                                source_name,
                                name_lookup,
                            )

                            persistent_name_cache_writes += 1

                except Exception as error:
                    result["status"] = (
                        "NAME_FALLBACK_SEARCH_FAILED"
                    )
                    result["lookup_method"] = (
                        "PZN_THEN_ARZNEIMITTELNAME"
                    )
                    result["name_search_term"] = (
                        source_name
                    )
                    result["name_search_result_count"] = (
                        None
                    )
                    result["name_fallback_error"] = (
                        str(error)
                    )
                    result["match_notes"] = (
                        "Exact PZN search returned no record, "
                        "and the Arzneimittelname fallback "
                        "search failed."
                    )
                    result["mapping_readiness"] = (
                        "REVIEW_REQUIRED"
                    )
                    results.append(result)
                    continue

                name_result_count = int(
                    name_lookup.get(
                        "result_count"
                    )
                    or 0
                )

                if (
                    not name_lookup.get(
                        "search_verified"
                    )
                ):
                    result["status"] = (
                        "NAME_FALLBACK_SEARCH_FAILED"
                    )
                    result["lookup_method"] = (
                        "PZN_THEN_ARZNEIMITTELNAME"
                    )
                    result["name_search_term"] = (
                        source_name
                    )
                    result[
                        "name_search_result_count"
                    ] = name_result_count
                    result["match_notes"] = (
                        "The Arzneimittelname result page "
                        "did not confirm the submitted "
                        "search term."
                    )
                    result["mapping_readiness"] = (
                        "REVIEW_REQUIRED"
                    )
                    results.append(result)
                    continue

                if name_result_count == 0:
                    result["status"] = (
                        "NO_MATCH_AFTER_NAME_FALLBACK"
                    )
                    result["lookup_method"] = (
                        "PZN_THEN_ARZNEIMITTELNAME"
                    )
                    result["name_search_term"] = (
                        source_name
                    )
                    result[
                        "name_search_result_count"
                    ] = 0
                    result["match_notes"] = (
                        "Exact PZN search returned no record, "
                        "and the full Arzneimittelname search "
                        "also returned no record."
                    )
                    result["mapping_readiness"] = (
                        "REVIEW_REQUIRED"
                    )
                    results.append(result)
                    continue

                candidate_records = (
                    name_lookup.get("records")
                    or []
                )

                enriched_candidates = []

                for (
                    candidate_index,
                    candidate_record,
                ) in enumerate(
                    candidate_records,
                    start=1,
                ):
                    candidate = {
                        "candidate_index": (
                            candidate_index
                        ),
                        **candidate_record,
                    }

                    document_url = (
                        candidate_record.get(
                            "document_url"
                        )
                    )

                    global_document_id = (
                        candidate_record.get(
                            "global_document_id"
                        )
                    )

                    if not include_document_details:
                        candidate[
                            "enrichment_status"
                        ] = "ENRICHMENT_SKIPPED"

                        enriched_candidates.append(
                            candidate
                        )
                        continue

                    if not document_url:
                        candidate[
                            "enrichment_status"
                        ] = (
                            "DOCUMENT_REFERENCE_MISSING"
                        )

                        enriched_candidates.append(
                            candidate
                        )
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
                                persistent_cache.get_document(
                                    cache_key
                                )
                                if persistent_cache
                                else None
                            )

                            if document is not None:
                                persistent_document_cache_hits += 1

                            else:
                                document = (
                                    client.get_document_output(
                                        document_url,
                                        global_document_id=(
                                            global_document_id
                                        ),
                                    )
                                )

                                documents_fetched += 1

                                if persistent_cache:
                                    persistent_cache.set_document(
                                        cache_key,
                                        document,
                                        global_document_id=(
                                            global_document_id
                                        ),
                                        document_url=document_url,
                                    )

                                    persistent_document_cache_writes += 1

                            document_cache[
                                cache_key
                            ] = document

                        candidate = (
                            enrich_name_fallback_candidate(
                                source_record,
                                candidate_record,
                                document,
                                candidate_index=(
                                    candidate_index
                                ),
                            )
                        )

                        if (
                            not include_pack_presentations
                        ):
                            candidate.pop(
                                "bfarm_pack_presentations",
                                None,
                            )

                    except Exception as error:
                        candidate[
                            "enrichment_status"
                        ] = (
                            "DOCUMENT_ENRICHMENT_FAILED"
                        )
                        candidate[
                            "enrichment_error"
                        ] = str(error)

                    enriched_candidates.append(
                        candidate
                    )

                enriched_count = sum(
                    1
                    for candidate in enriched_candidates
                    if candidate.get(
                        "enrichment_status"
                    )
                    == "ENRICHED"
                )

                if (
                    enriched_count
                    == len(enriched_candidates)
                ):
                    fallback_enrichment_status = (
                        "ENRICHED_NAME_FALLBACK_"
                        "CANDIDATES"
                    )

                elif enriched_count > 0:
                    fallback_enrichment_status = (
                        "PARTIAL_NAME_FALLBACK_"
                        "ENRICHMENT"
                    )

                else:
                    fallback_enrichment_status = (
                        "NAME_FALLBACK_"
                        "ENRICHMENT_FAILED"
                    )

                fallback_candidate_summary = (
                    classify_name_fallback_candidates(
                        enriched_candidates
                    )
                )

                result = {
                    "source_row": source_row,
                    "pzn": pzn,
                    "status": (
                        "NAME_FALLBACK_CANDIDATES_FOUND"
                    ),
                    "lookup_method": (
                        "PZN_THEN_ARZNEIMITTELNAME"
                    ),
                    "pzn_search_result_count": 0,
                    "name_search_term": (
                        source_name
                    ),
                    "name_search_result_count": (
                        name_result_count
                    ),
                    "name_fallback_candidates": (
                        enriched_candidates
                    ),
                    "fallback_candidate_classification": (
                        fallback_candidate_summary[
                            "classification"
                        ]
                    ),
                    "fallback_candidate_summary": (
                        fallback_candidate_summary
                    ),
                    "enrichment_status": (
                        fallback_enrichment_status
                    ),
                    "mapping_readiness": (
                        "CANDIDATE_REVIEW_REQUIRED"
                    ),
                    "match_notes": (
                        "Exact PZN search returned no record. "
                        "The full Arzneimittelname search "
                        f"returned {name_result_count} "
                        "candidate record(s), all of which "
                        "have been retained for later "
                        "comparison."
                    ),
                }

                results.append(result)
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
                        persistent_cache.get_document(
                            cache_key
                        )
                        if persistent_cache
                        else None
                    )

                    if document is not None:
                        persistent_document_cache_hits += 1

                    else:
                        document = (
                            client.get_document_output(
                                document_url,
                                global_document_id=(
                                    global_document_id
                                ),
                            )
                        )

                        documents_fetched += 1

                        if persistent_cache:
                            persistent_cache.set_document(
                                cache_key,
                                document,
                                global_document_id=(
                                    global_document_id
                                ),
                                document_url=document_url,
                            )

                            persistent_document_cache_writes += 1

                    document_cache[
                        cache_key
                    ] = document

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
            "persistent_cache_enabled": (
                persistent_cache_enabled
            ),
            "persistent_cache_path": (
                str(persistent_cache_path)
                if persistent_cache_enabled
                else None
            ),
            "persistent_name_cache_hits": (
                persistent_name_cache_hits
            ),
            "persistent_document_cache_hits": (
                persistent_document_cache_hits
            ),
            "persistent_name_cache_writes": (
                persistent_name_cache_writes
            ),
            "persistent_document_cache_writes": (
                persistent_document_cache_writes
            ),
        },
    }


@worker_task(
    task_definition_name="bfarmLookupBatch",
    thread_count=2,
    lease_extend_enabled=True,
    register_task_def=False,
)
def bfarmLookupBatch(task):
    """
    Execute synchronous Playwright work in a fresh dedicated thread.

    This prevents the Playwright Sync API from inheriting an active
    asyncio event loop from the surrounding worker runtime.
    """

    with ThreadPoolExecutor(
        max_workers=1,
        thread_name_prefix="bfarm-playwright",
    ) as executor:
        future = executor.submit(
            _bfarm_lookup_batch_impl,
            task,
        )

        return future.result()

