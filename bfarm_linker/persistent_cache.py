from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


DEFAULT_CACHE_PATH = Path(
    "output/cache/bfarm_cache.sqlite3"
)


def normalise_name_search_term(value: Any) -> str:
    """
    Normalise an exact product-name search term for cache lookup.

    This only removes insignificant surrounding/repeated whitespace and
    applies case folding. It does not simplify or alter the medicine name.
    """

    return " ".join(
        str(value or "")
        .strip()
        .casefold()
        .split()
    )


class BfarmPersistentCache:
    """
    Process-safe SQLite cache for AMIce name searches and documents.

    A new SQLite connection is opened for each operation so the cache can
    later be shared safely by multiple worker processes.
    """

    def __init__(
        self,
        path: str | Path = DEFAULT_CACHE_PATH,
    ) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        self._initialise()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(
            self.path,
            timeout=30,
        )

        connection.execute(
            "PRAGMA busy_timeout = 30000"
        )
        connection.execute(
            "PRAGMA journal_mode = WAL"
        )
        connection.execute(
            "PRAGMA synchronous = NORMAL"
        )

        return connection

    def _initialise(self) -> None:
        with self._connect() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS name_search_cache (
                    search_key TEXT PRIMARY KEY,
                    search_term TEXT NOT NULL,
                    result_json TEXT NOT NULL,
                    cached_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS document_cache (
                    document_key TEXT PRIMARY KEY,
                    global_document_id TEXT,
                    document_url TEXT,
                    document_json TEXT NOT NULL,
                    cached_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS
                    idx_document_cache_global_document_id
                ON document_cache(global_document_id);
                """
            )

    @staticmethod
    def _cached_at() -> str:
        return datetime.now(
            timezone.utc
        ).isoformat()

    def get_name_search(
        self,
        search_term: str,
    ) -> dict[str, Any] | None:
        search_key = normalise_name_search_term(
            search_term
        )

        if not search_key:
            return None

        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT result_json
                FROM name_search_cache
                WHERE search_key = ?
                """,
                (search_key,),
            ).fetchone()

        if row is None:
            return None

        value = json.loads(row[0])

        if not isinstance(value, dict):
            return None

        return value

    def set_name_search(
        self,
        search_term: str,
        result: dict[str, Any],
    ) -> None:
        search_key = normalise_name_search_term(
            search_term
        )

        if not search_key:
            raise ValueError(
                "A non-empty name-search term is required."
            )

        if not isinstance(result, dict):
            raise TypeError(
                "The cached name-search result must be a dictionary."
            )

        result_json = json.dumps(
            result,
            ensure_ascii=False,
            separators=(",", ":"),
        )

        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO name_search_cache (
                    search_key,
                    search_term,
                    result_json,
                    cached_at
                )
                VALUES (?, ?, ?, ?)
                ON CONFLICT(search_key) DO UPDATE SET
                    search_term = excluded.search_term,
                    result_json = excluded.result_json,
                    cached_at = excluded.cached_at
                """,
                (
                    search_key,
                    str(search_term).strip(),
                    result_json,
                    self._cached_at(),
                ),
            )

    def get_document(
        self,
        document_key: str,
    ) -> dict[str, Any] | None:
        key = str(document_key or "").strip()

        if not key:
            return None

        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT document_json
                FROM document_cache
                WHERE document_key = ?
                """,
                (key,),
            ).fetchone()

        if row is None:
            return None

        value = json.loads(row[0])

        if not isinstance(value, dict):
            return None

        return value

    def set_document(
        self,
        document_key: str,
        document: dict[str, Any],
        *,
        global_document_id: str | None = None,
        document_url: str | None = None,
    ) -> None:
        key = str(document_key or "").strip()

        if not key:
            raise ValueError(
                "A non-empty document cache key is required."
            )

        if not isinstance(document, dict):
            raise TypeError(
                "The cached document must be a dictionary."
            )

        document_json = json.dumps(
            document,
            ensure_ascii=False,
            separators=(",", ":"),
        )

        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO document_cache (
                    document_key,
                    global_document_id,
                    document_url,
                    document_json,
                    cached_at
                )
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(document_key) DO UPDATE SET
                    global_document_id =
                        excluded.global_document_id,
                    document_url =
                        excluded.document_url,
                    document_json =
                        excluded.document_json,
                    cached_at =
                        excluded.cached_at
                """,
                (
                    key,
                    global_document_id,
                    document_url,
                    document_json,
                    self._cached_at(),
                ),
            )

    def counts(self) -> dict[str, int]:
        with self._connect() as connection:
            name_count = connection.execute(
                """
                SELECT COUNT(*)
                FROM name_search_cache
                """
            ).fetchone()[0]

            document_count = connection.execute(
                """
                SELECT COUNT(*)
                FROM document_cache
                """
            ).fetchone()[0]

        return {
            "name_searches": int(name_count),
            "documents": int(document_count),
        }
