from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import orchestration.handlers.bfarm_lookup_batch as handler_module


SOURCE_RECORD = {
    "source_row": 1,
    "pzn": "00003458",
    "source_name": (
        "Insuman Rapid 100 I.E./ml "
        "Injektionslösung in Patrone - OP(10x3ml)"
    ),
    "source_form": "Injektionslösung",
}


def build_task(
    source_record: dict[str, Any] | None = None,
) -> SimpleNamespace:
    return SimpleNamespace(
        input_data={
            "records": [
                source_record or SOURCE_RECORD
            ],
            "headless": True,
            "timeout_ms": 60_000,
            "pause_between_searches_ms": 0,
            "include_document_details": True,
            "include_pack_presentations": True,
            "persistent_cache_enabled": False,
        }
    )


def candidate_record(
    *,
    index: int,
) -> dict[str, Any]:
    return {
        "drug_name": SOURCE_RECORD["source_name"],
        "drug_form": "Injektionslösung",
        "licence_holder": f"Holder {index}",
        "entry_number": f"ENTRY-{index}",
        "approval_number": "EU/1/97/030/056",
        "version": f"{index}.0.0",
        "document_url": (
            "https://example.test/document/"
            f"{index}"
        ),
        "global_document_id": f"DOC-{index}",
    }


def candidate_document(
    *,
    index: int,
) -> dict[str, Any]:
    return {
        "product": {
            "entry_number": f"ENTRY-{index}",
            "approval_number": (
                "EU/1/97/030/056"
            ),
            "product_name": (
                SOURCE_RECORD["source_name"]
            ),
            "dosage_form": "Injektionslösung",
            "routes": [
                "Injektion subkutan",
            ],
            "atc_codes": [
                {
                    "code": "A10AB01",
                    "name": "Insulin (human)",
                }
            ],
            "all_pzns": [
                f"0308842{index}",
            ],
            "active_ingredients": [
                {
                    "name": "Insulin human",
                    "amount": 100,
                    "amount_unit": "I.E.",
                    "reference_quantity": 1,
                    "reference_unit": "ml",
                }
            ],
        },
        "pack_presentations": [],
        "regulatory": {
            "authorisation_status": (
                "EMA-notifiziert"
            ),
        },
        "historical_names": [],
        "provenance": {
            "global_document_id": f"DOC-{index}",
            "document_url": (
                "https://example.test/document/"
                f"{index}"
            ),
        },
    }


class BaseFakeClient:
    def __init__(self, **kwargs: Any) -> None:
        self.kwargs = kwargs

    def __enter__(self):
        return self

    def __exit__(
        self,
        exc_type,
        exc_value,
        traceback,
    ) -> None:
        return None


def test_exact_pzn_match_does_not_use_name_fallback(
    monkeypatch,
) -> None:
    class FakeClient(BaseFakeClient):
        name_search_called = False

        def search_pzn(
            self,
            pzn: str,
        ) -> dict[str, Any]:
            return {
                "pzn": pzn,
                "search_verified": True,
                "result_count": 1,
                "records": [
                    {
                        **candidate_record(index=1),
                        "drug_name": (
                            SOURCE_RECORD[
                                "source_name"
                            ]
                        ),
                    }
                ],
            }

        def search_product_name(
            self,
            product_name: str,
        ) -> dict[str, Any]:
            self.name_search_called = True

            raise AssertionError(
                "Name fallback must not be called "
                "for an exact PZN result."
            )

        def get_document_output(
            self,
            document_url: str,
            *,
            global_document_id: str | None = None,
        ) -> dict[str, Any]:
            document = candidate_document(index=1)
            document["product"]["all_pzns"] = [
                SOURCE_RECORD["pzn"],
            ]

            return document

    monkeypatch.setattr(
        handler_module,
        "BfarmClient",
        FakeClient,
    )

    output = handler_module.bfarmLookupBatch(
        build_task()
    )

    result = output["results"][0]

    assert result["status"] == (
        "VERIFIED_PZN_MATCH"
    )
    assert result["product_mapping_ready"] is True
    assert (
        "name_fallback_candidates"
        not in result
    )


def test_no_pzn_result_enriches_all_name_candidates(
    monkeypatch,
) -> None:
    class FakeClient(BaseFakeClient):
        def search_pzn(
            self,
            pzn: str,
        ) -> dict[str, Any]:
            return {
                "pzn": pzn,
                "search_verified": True,
                "result_count": 0,
                "records": [],
            }

        def search_product_name(
            self,
            product_name: str,
        ) -> dict[str, Any]:
            return {
                "product_name": product_name,
                "search_field": "MPD_NAME",
                "search_label": (
                    "Arzneimittelname"
                ),
                "search_term": product_name,
                "search_verified": True,
                "result_count": 3,
                "records": [
                    candidate_record(index=1),
                    candidate_record(index=2),
                    candidate_record(index=3),
                ],
            }

        def get_document_output(
            self,
            document_url: str,
            *,
            global_document_id: str | None = None,
        ) -> dict[str, Any]:
            index = int(
                str(global_document_id).split(
                    "-"
                )[-1]
            )

            return candidate_document(
                index=index
            )

    monkeypatch.setattr(
        handler_module,
        "BfarmClient",
        FakeClient,
    )

    output = handler_module.bfarmLookupBatch(
        build_task()
    )

    result = output["results"][0]
    candidates = result[
        "name_fallback_candidates"
    ]

    assert result["status"] == (
        "NAME_FALLBACK_CANDIDATES_FOUND"
    )
    assert result["lookup_method"] == (
        "PZN_THEN_ARZNEIMITTELNAME"
    )
    assert result[
        "name_search_result_count"
    ] == 3

    assert len(candidates) == 3

    assert result[
        "fallback_candidate_classification"
    ] == "SAME_PRODUCT_MULTIPLE_HOLDERS"

    assert result[
        "fallback_candidate_summary"
    ] == {
        "classification": (
            "SAME_PRODUCT_MULTIPLE_HOLDERS"
        ),
        "candidate_count": 3,
        "unique_product_names": 1,
        "unique_dosage_forms": 1,
        "unique_approval_numbers": 1,
        "unique_licence_holders": 3,
    }

    assert all(
        candidate["enrichment_status"]
        == "ENRICHED"
        for candidate in candidates
    )

    assert [
        candidate["candidate_index"]
        for candidate in candidates
    ] == [1, 2, 3]

    assert output["summary"][
        "documents_fetched"
    ] == 3

    assert output["summary"][
        "status_counts"
    ] == {
        "NAME_FALLBACK_CANDIDATES_FOUND": 1
    }


def test_one_candidate_failure_does_not_discard_others(
    monkeypatch,
) -> None:
    class FakeClient(BaseFakeClient):
        def search_pzn(
            self,
            pzn: str,
        ) -> dict[str, Any]:
            return {
                "pzn": pzn,
                "search_verified": True,
                "result_count": 0,
                "records": [],
            }

        def search_product_name(
            self,
            product_name: str,
        ) -> dict[str, Any]:
            return {
                "product_name": product_name,
                "search_verified": True,
                "result_count": 2,
                "records": [
                    candidate_record(index=1),
                    candidate_record(index=2),
                ],
            }

        def get_document_output(
            self,
            document_url: str,
            *,
            global_document_id: str | None = None,
        ) -> dict[str, Any]:
            if global_document_id == "DOC-2":
                raise RuntimeError(
                    "Simulated document failure"
                )

            return candidate_document(
                index=1
            )

    monkeypatch.setattr(
        handler_module,
        "BfarmClient",
        FakeClient,
    )

    output = handler_module.bfarmLookupBatch(
        build_task()
    )

    result = output["results"][0]
    candidates = result[
        "name_fallback_candidates"
    ]

    assert len(candidates) == 2

    assert candidates[0][
        "enrichment_status"
    ] == "ENRICHED"

    assert candidates[1][
        "enrichment_status"
    ] == "DOCUMENT_ENRICHMENT_FAILED"

    assert (
        "Simulated document failure"
        in candidates[1]["enrichment_error"]
    )

    assert result["enrichment_status"] == (
        "PARTIAL_NAME_FALLBACK_ENRICHMENT"
    )


def test_name_fallback_with_no_results_remains_unmatched(
    monkeypatch,
) -> None:
    class FakeClient(BaseFakeClient):
        def search_pzn(
            self,
            pzn: str,
        ) -> dict[str, Any]:
            return {
                "pzn": pzn,
                "search_verified": True,
                "result_count": 0,
                "records": [],
            }

        def search_product_name(
            self,
            product_name: str,
        ) -> dict[str, Any]:
            return {
                "product_name": product_name,
                "search_verified": True,
                "result_count": 0,
                "records": [],
            }

    monkeypatch.setattr(
        handler_module,
        "BfarmClient",
        FakeClient,
    )

    output = handler_module.bfarmLookupBatch(
        build_task()
    )

    result = output["results"][0]

    assert result["status"] == (
        "NO_MATCH_AFTER_NAME_FALLBACK"
    )

    assert result[
        "name_search_result_count"
    ] == 0

    assert result["product_mapping_ready"] is False
    assert result["pack_mapping_ready"] is False
    assert result["review_reason"] is not None


def test_missing_source_name_cannot_run_fallback(
    monkeypatch,
) -> None:
    source_record = {
        **SOURCE_RECORD,
        "source_name": "",
    }

    class FakeClient(BaseFakeClient):
        def search_pzn(
            self,
            pzn: str,
        ) -> dict[str, Any]:
            return {
                "pzn": pzn,
                "search_verified": True,
                "result_count": 0,
                "records": [],
            }

        def search_product_name(
            self,
            product_name: str,
        ) -> dict[str, Any]:
            raise AssertionError(
                "Name search must not be called "
                "without a source name."
            )

    monkeypatch.setattr(
        handler_module,
        "BfarmClient",
        FakeClient,
    )

    output = handler_module.bfarmLookupBatch(
        build_task(source_record)
    )

    result = output["results"][0]

    assert result["status"] == (
        "NO_MATCH_AFTER_NAME_FALLBACK"
    )
    assert result["name_search_term"] is None


def test_worker_wrapper_isolates_active_asyncio_loop(
    monkeypatch,
) -> None:
    import asyncio
    import threading

    outer_thread_id = None

    def fake_impl(task):
        try:
            asyncio.get_running_loop()
            running_loop = True
        except RuntimeError:
            running_loop = False

        return {
            "running_loop": running_loop,
            "thread_id": threading.get_ident(),
        }

    monkeypatch.setattr(
        handler_module,
        "_bfarm_lookup_batch_impl",
        fake_impl,
    )

    async def call_worker():
        nonlocal outer_thread_id

        outer_thread_id = threading.get_ident()

        return handler_module.bfarmLookupBatch(
            build_task()
        )

    output = asyncio.run(call_worker())

    assert output["running_loop"] is False
    assert output["thread_id"] != outer_thread_id


def test_persistent_name_and_document_cache_are_reused(
    monkeypatch,
    tmp_path,
) -> None:
    cache_path = tmp_path / "bfarm_cache.sqlite3"

    source_record = {
        **SOURCE_RECORD,
        "source_name": "Cached product",
    }

    class FirstRunClient(BaseFakeClient):
        name_search_calls = 0
        document_calls = 0

        def search_pzn(
            self,
            pzn: str,
        ) -> dict[str, Any]:
            return {
                "pzn": pzn,
                "search_verified": True,
                "result_count": 0,
                "records": [],
            }

        def search_product_name(
            self,
            product_name: str,
        ) -> dict[str, Any]:
            type(self).name_search_calls += 1

            return {
                "product_name": product_name,
                "search_verified": True,
                "result_count": 1,
                "records": [
                    candidate_record(index=1),
                ],
            }

        def get_document_output(
            self,
            document_url: str,
            *,
            global_document_id: str | None = None,
        ) -> dict[str, Any]:
            type(self).document_calls += 1

            return candidate_document(index=1)

    monkeypatch.setattr(
        handler_module,
        "BfarmClient",
        FirstRunClient,
    )

    first_task = build_task(source_record)

    first_task.input_data[
        "persistent_cache_enabled"
    ] = True

    first_task.input_data[
        "persistent_cache_path"
    ] = str(cache_path)

    first_output = (
        handler_module.bfarmLookupBatch(
            first_task
        )
    )

    assert FirstRunClient.name_search_calls == 1
    assert FirstRunClient.document_calls == 1

    assert first_output["summary"][
        "persistent_name_cache_writes"
    ] == 1

    assert first_output["summary"][
        "persistent_document_cache_writes"
    ] == 1

    class SecondRunClient(BaseFakeClient):
        def search_pzn(
            self,
            pzn: str,
        ) -> dict[str, Any]:
            return {
                "pzn": pzn,
                "search_verified": True,
                "result_count": 0,
                "records": [],
            }

        def search_product_name(
            self,
            product_name: str,
        ) -> dict[str, Any]:
            raise AssertionError(
                "Name search should come from "
                "the persistent cache."
            )

        def get_document_output(
            self,
            document_url: str,
            *,
            global_document_id: str | None = None,
        ) -> dict[str, Any]:
            raise AssertionError(
                "Document should come from "
                "the persistent cache."
            )

    monkeypatch.setattr(
        handler_module,
        "BfarmClient",
        SecondRunClient,
    )

    second_task = build_task(source_record)

    second_task.input_data[
        "persistent_cache_enabled"
    ] = True

    second_task.input_data[
        "persistent_cache_path"
    ] = str(cache_path)

    second_output = (
        handler_module.bfarmLookupBatch(
            second_task
        )
    )

    result = second_output["results"][0]

    assert result["status"] == (
        "NAME_FALLBACK_CANDIDATES_FOUND"
    )

    assert second_output["summary"][
        "persistent_name_cache_hits"
    ] == 1

    assert second_output["summary"][
        "persistent_document_cache_hits"
    ] == 1

    assert second_output["summary"][
        "documents_fetched"
    ] == 0

    assert second_output["summary"][
        "persistent_name_cache_writes"
    ] == 0

    assert second_output["summary"][
        "persistent_document_cache_writes"
    ] == 0


def test_exact_pzn_document_uses_persistent_cache(
    monkeypatch,
    tmp_path,
) -> None:
    cache_path = tmp_path / "bfarm_cache.sqlite3"

    class FirstRunClient(BaseFakeClient):
        document_calls = 0

        def search_pzn(
            self,
            pzn: str,
        ) -> dict[str, Any]:
            return {
                "pzn": pzn,
                "search_verified": True,
                "result_count": 1,
                "records": [
                    candidate_record(index=1),
                ],
            }

        def get_document_output(
            self,
            document_url: str,
            *,
            global_document_id: str | None = None,
        ) -> dict[str, Any]:
            type(self).document_calls += 1

            document = candidate_document(
                index=1
            )

            document["product"]["all_pzns"] = [
                SOURCE_RECORD["pzn"],
            ]

            return document

    monkeypatch.setattr(
        handler_module,
        "BfarmClient",
        FirstRunClient,
    )

    first_task = build_task()

    first_task.input_data[
        "persistent_cache_enabled"
    ] = True

    first_task.input_data[
        "persistent_cache_path"
    ] = str(cache_path)

    first_output = (
        handler_module.bfarmLookupBatch(
            first_task
        )
    )

    assert FirstRunClient.document_calls == 1

    assert first_output["summary"][
        "persistent_document_cache_writes"
    ] == 1

    class SecondRunClient(BaseFakeClient):
        def search_pzn(
            self,
            pzn: str,
        ) -> dict[str, Any]:
            return {
                "pzn": pzn,
                "search_verified": True,
                "result_count": 1,
                "records": [
                    candidate_record(index=1),
                ],
            }

        def get_document_output(
            self,
            document_url: str,
            *,
            global_document_id: str | None = None,
        ) -> dict[str, Any]:
            raise AssertionError(
                "Exact-PZN document should come "
                "from the persistent cache."
            )

    monkeypatch.setattr(
        handler_module,
        "BfarmClient",
        SecondRunClient,
    )

    second_task = build_task()

    second_task.input_data[
        "persistent_cache_enabled"
    ] = True

    second_task.input_data[
        "persistent_cache_path"
    ] = str(cache_path)

    second_output = (
        handler_module.bfarmLookupBatch(
            second_task
        )
    )

    result = second_output["results"][0]

    assert result["status"] == (
        "VERIFIED_PZN_MATCH"
    )

    assert second_output["summary"][
        "persistent_document_cache_hits"
    ] == 1

    assert second_output["summary"][
        "documents_fetched"
    ] == 0
