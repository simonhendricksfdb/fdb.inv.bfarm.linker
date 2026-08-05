from __future__ import annotations

from bfarm_linker.persistent_cache import (
    BfarmPersistentCache,
    normalise_name_search_term,
)


def test_normalises_name_search_term() -> None:
    assert normalise_name_search_term(
        "  Atarax   25 mg  "
    ) == "atarax 25 mg"


def test_name_search_round_trip(tmp_path) -> None:
    cache = BfarmPersistentCache(
        tmp_path / "cache.sqlite3"
    )

    result = {
        "search_verified": True,
        "result_count": 2,
        "records": [
            {
                "drug_name": "Atarax 25 mg",
                "global_document_id": "DOC-1",
            },
            {
                "drug_name": "Atarax 25 mg",
                "global_document_id": "DOC-2",
            },
        ],
    }

    cache.set_name_search(
        "Atarax 25 mg",
        result,
    )

    assert cache.get_name_search(
        "  ATARAX   25 MG "
    ) == result

    assert cache.counts() == {
        "name_searches": 1,
        "documents": 0,
    }


def test_name_search_update_replaces_existing_value(
    tmp_path,
) -> None:
    cache = BfarmPersistentCache(
        tmp_path / "cache.sqlite3"
    )

    cache.set_name_search(
        "Example",
        {
            "result_count": 1,
        },
    )

    cache.set_name_search(
        " example ",
        {
            "result_count": 2,
        },
    )

    assert cache.get_name_search(
        "EXAMPLE"
    ) == {
        "result_count": 2,
    }

    assert cache.counts()["name_searches"] == 1


def test_document_round_trip(tmp_path) -> None:
    cache = BfarmPersistentCache(
        tmp_path / "cache.sqlite3"
    )

    document = {
        "product": {
            "product_name": "Example medicine",
            "all_pzns": [
                "12345678",
            ],
        },
        "provenance": {
            "global_document_id": "DOC-1",
        },
    }

    cache.set_document(
        "DOC-1",
        document,
        global_document_id="DOC-1",
        document_url=(
            "https://example.test/document"
        ),
    )

    assert cache.get_document(
        "DOC-1"
    ) == document

    assert cache.counts() == {
        "name_searches": 0,
        "documents": 1,
    }


def test_missing_values_return_none(tmp_path) -> None:
    cache = BfarmPersistentCache(
        tmp_path / "cache.sqlite3"
    )

    assert cache.get_name_search(
        "Not cached"
    ) is None

    assert cache.get_document(
        "NOT-CACHED"
    ) is None
