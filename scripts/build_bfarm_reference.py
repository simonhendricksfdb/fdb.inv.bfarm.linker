#!/usr/bin/env python3
"""Build a validated BfArM reference database from the three pipe-delimited DSV files.

The hierarchy is preserved as:
    medicinal_product (one row per RMP/PZN)
        -> pharmaceutical_product (one or more rows per RMP)
            -> substance (zero or more rows per pharmaceutical product)

All identifiers are stored as TEXT so leading zeroes in PZNs are retained.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sqlite3
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable, Iterator


MEDICINAL_COLUMNS = [
    "RMP_KEY",
    "RMP_PZN",
    "RMP_COUNT_SUBSTANCE",
    "RMP_MULTIPLE_PPT",
    "RMP_PFM_PUT_SHORT",
    "RMP_PFM_PUT_LONG",
    "RMP_PFM_NAME",
    "RMP_PFM_TERM_ID",
    "RMP_MPD_NAME",
]

PHARMACEUTICAL_COLUMNS = [
    "RPP_KEY",
    "RMP_KEY",
    "RPP_NUMBER",
    "RPP_PFM_PUT_SHORT",
    "RPP_PFM_PUT_LONG",
    "RPP_PFM_NAME",
    "RPP_PFM_TERM_ID",
    "RPP_DESCRIPTION",
]

SUBSTANCE_COLUMNS = [
    "RSE_KEY",
    "RPP_KEY",
    "RSE_SUBSTANCE_NAME",
    "RSE_SUBSTANCE_STRENGTH",
    "RSE_SUBSTANCE_ID",
    "RSE_SUBSTANCE_RANK",
]


@dataclass(frozen=True)
class InputFiles:
    medicinal: Path
    pharmaceutical: Path
    substance: Path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Load, validate and join BfArM medicinal-product reference DSV files."
    )
    parser.add_argument("--medicinal", type=Path, required=True)
    parser.add_argument("--pharmaceutical", type=Path, required=True)
    parser.add_argument("--substance", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument(
        "--export-long-csv",
        action="store_true",
        help="Export one row per pharmaceutical-product/substance occurrence.",
    )
    parser.add_argument(
        "--export-jsonl",
        action="store_true",
        help="Export one nested JSON object per PZN.",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Replace an existing SQLite database and exports.",
    )
    return parser.parse_args()


def read_header(path: Path) -> list[str]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.reader(handle, delimiter="|")
        try:
            return next(reader)
        except StopIteration as exc:
            raise ValueError(f"Input file is empty: {path}") from exc


def validate_header(path: Path, expected: list[str]) -> None:
    actual = read_header(path)
    if actual != expected:
        raise ValueError(
            f"Unexpected header in {path.name}.\n"
            f"Expected: {expected}\n"
            f"Actual:   {actual}"
        )


def snapshot_date_from_name(path: Path) -> str | None:
    match = re.match(r"^(\d{8})-REFERENCE_", path.name)
    return match.group(1) if match else None


def validate_snapshot_dates(files: InputFiles) -> str | None:
    dates = {
        snapshot_date_from_name(files.medicinal),
        snapshot_date_from_name(files.pharmaceutical),
        snapshot_date_from_name(files.substance),
    }
    dates.discard(None)
    if len(dates) > 1:
        raise ValueError(f"Input files are from different snapshots: {sorted(dates)}")
    return next(iter(dates), None)


def iter_rows(path: Path, expected_columns: list[str]) -> Iterator[tuple[str, ...]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle, delimiter="|")
        if reader.fieldnames != expected_columns:
            raise ValueError(f"Header changed while reading {path}")
        for line_number, row in enumerate(reader, start=2):
            if None in row:
                raise ValueError(f"Too many fields in {path.name}, line {line_number}")
            values = tuple((row[column] or "") for column in expected_columns)
            yield values


def initialise_database(connection: sqlite3.Connection) -> None:
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA journal_mode = WAL")
    connection.execute("PRAGMA synchronous = NORMAL")

    connection.executescript(
        """
        CREATE TABLE medicinal_product (
            RMP_KEY TEXT PRIMARY KEY,
            RMP_PZN TEXT NOT NULL UNIQUE,
            RMP_COUNT_SUBSTANCE TEXT NOT NULL,
            RMP_MULTIPLE_PPT TEXT NOT NULL,
            RMP_PFM_PUT_SHORT TEXT NOT NULL,
            RMP_PFM_PUT_LONG TEXT NOT NULL,
            RMP_PFM_NAME TEXT NOT NULL,
            RMP_PFM_TERM_ID TEXT NOT NULL,
            RMP_MPD_NAME TEXT NOT NULL,
            CHECK (length(RMP_KEY) = 8),
            CHECK (length(RMP_PZN) = 8)
        );

        CREATE TABLE pharmaceutical_product (
            RPP_KEY TEXT PRIMARY KEY,
            RMP_KEY TEXT NOT NULL,
            RPP_NUMBER TEXT NOT NULL,
            RPP_PFM_PUT_SHORT TEXT NOT NULL,
            RPP_PFM_PUT_LONG TEXT NOT NULL,
            RPP_PFM_NAME TEXT NOT NULL,
            RPP_PFM_TERM_ID TEXT NOT NULL,
            RPP_DESCRIPTION TEXT NOT NULL,
            FOREIGN KEY (RMP_KEY) REFERENCES medicinal_product(RMP_KEY)
        );

        CREATE TABLE substance (
            RSE_KEY TEXT PRIMARY KEY,
            RPP_KEY TEXT NOT NULL,
            RSE_SUBSTANCE_NAME TEXT NOT NULL,
            RSE_SUBSTANCE_STRENGTH TEXT NOT NULL,
            RSE_SUBSTANCE_ID TEXT NOT NULL,
            RSE_SUBSTANCE_RANK TEXT NOT NULL,
            FOREIGN KEY (RPP_KEY) REFERENCES pharmaceutical_product(RPP_KEY)
        );

        CREATE INDEX idx_pharmaceutical_rmp_key
            ON pharmaceutical_product(RMP_KEY);
        CREATE INDEX idx_substance_rpp_key
            ON substance(RPP_KEY);
        CREATE INDEX idx_substance_id
            ON substance(RSE_SUBSTANCE_ID);

        CREATE VIEW joined_product_long AS
        SELECT
            m.RMP_KEY,
            m.RMP_PZN,
            m.RMP_COUNT_SUBSTANCE,
            m.RMP_MULTIPLE_PPT,
            m.RMP_PFM_PUT_SHORT,
            m.RMP_PFM_PUT_LONG,
            m.RMP_PFM_NAME,
            m.RMP_PFM_TERM_ID,
            m.RMP_MPD_NAME,
            p.RPP_KEY,
            p.RPP_NUMBER,
            p.RPP_PFM_PUT_SHORT,
            p.RPP_PFM_PUT_LONG,
            p.RPP_PFM_NAME,
            p.RPP_PFM_TERM_ID,
            p.RPP_DESCRIPTION,
            s.RSE_KEY,
            s.RSE_SUBSTANCE_NAME,
            s.RSE_SUBSTANCE_STRENGTH,
            s.RSE_SUBSTANCE_ID,
            s.RSE_SUBSTANCE_RANK
        FROM medicinal_product AS m
        INNER JOIN pharmaceutical_product AS p
            ON p.RMP_KEY = m.RMP_KEY
        LEFT JOIN substance AS s
            ON s.RPP_KEY = p.RPP_KEY;
        """
    )


def bulk_insert(
    connection: sqlite3.Connection,
    table: str,
    columns: list[str],
    rows: Iterable[tuple[str, ...]],
    batch_size: int = 10_000,
) -> int:
    placeholders = ",".join("?" for _ in columns)
    sql = f"INSERT INTO {table} ({','.join(columns)}) VALUES ({placeholders})"
    count = 0
    batch: list[tuple[str, ...]] = []
    for row in rows:
        batch.append(row)
        if len(batch) >= batch_size:
            connection.executemany(sql, batch)
            count += len(batch)
            batch.clear()
    if batch:
        connection.executemany(sql, batch)
        count += len(batch)
    return count


def scalar(connection: sqlite3.Connection, sql: str) -> int:
    value = connection.execute(sql).fetchone()[0]
    return int(value)


def build_quality_report(
    connection: sqlite3.Connection,
    files: InputFiles,
    snapshot_date: str | None,
    loaded_counts: dict[str, int],
) -> dict:
    report: dict[str, object] = {
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "snapshot_date": snapshot_date,
        "inputs": {
            "medicinal": str(files.medicinal),
            "pharmaceutical": str(files.pharmaceutical),
            "substance": str(files.substance),
        },
        "row_counts": loaded_counts,
    }

    checks = {
        "duplicate_medicinal_keys": """
            SELECT COUNT(*) - COUNT(DISTINCT RMP_KEY) FROM medicinal_product
        """,
        "duplicate_pzns": """
            SELECT COUNT(*) - COUNT(DISTINCT RMP_PZN) FROM medicinal_product
        """,
        "duplicate_pharmaceutical_keys": """
            SELECT COUNT(*) - COUNT(DISTINCT RPP_KEY) FROM pharmaceutical_product
        """,
        "duplicate_substance_keys": """
            SELECT COUNT(*) - COUNT(DISTINCT RSE_KEY) FROM substance
        """,
        "orphan_pharmaceutical_products": """
            SELECT COUNT(*)
            FROM pharmaceutical_product p
            LEFT JOIN medicinal_product m ON m.RMP_KEY = p.RMP_KEY
            WHERE m.RMP_KEY IS NULL
        """,
        "orphan_substances": """
            SELECT COUNT(*)
            FROM substance s
            LEFT JOIN pharmaceutical_product p ON p.RPP_KEY = s.RPP_KEY
            WHERE p.RPP_KEY IS NULL
        """,
        "medicinal_products_without_pharmaceutical_product": """
            SELECT COUNT(*)
            FROM medicinal_product m
            LEFT JOIN pharmaceutical_product p ON p.RMP_KEY = m.RMP_KEY
            WHERE p.RPP_KEY IS NULL
        """,
        "pharmaceutical_products_without_substance": """
            SELECT COUNT(*)
            FROM pharmaceutical_product p
            LEFT JOIN substance s ON s.RPP_KEY = p.RPP_KEY
            WHERE s.RSE_KEY IS NULL
        """,
        "rpp_key_parent_mismatches": """
            SELECT COUNT(*)
            FROM pharmaceutical_product
            WHERE substr(RPP_KEY, 1, length(RPP_KEY) - length(RPP_NUMBER) - 1) <> RMP_KEY
        """,
        "rse_key_parent_mismatches": """
            SELECT COUNT(*)
            FROM substance
            WHERE substr(RSE_KEY, 1, length(RSE_KEY) - length(RSE_SUBSTANCE_RANK) - 1) <> RPP_KEY
        """,
        "joined_long_rows": "SELECT COUNT(*) FROM joined_product_long",
    }
    report["checks"] = {name: scalar(connection, sql) for name, sql in checks.items()}

    report["cardinality"] = {
        "max_pharmaceutical_products_per_medicinal_product": scalar(
            connection,
            """
            SELECT MAX(child_count)
            FROM (
                SELECT RMP_KEY, COUNT(*) AS child_count
                FROM pharmaceutical_product
                GROUP BY RMP_KEY
            )
            """,
        ),
        "max_substances_per_pharmaceutical_product": scalar(
            connection,
            """
            SELECT MAX(child_count)
            FROM (
                SELECT RPP_KEY, COUNT(*) AS child_count
                FROM substance
                GROUP BY RPP_KEY
            )
            """,
        ),
    }

    # A small profile of why substance-less pharmaceutical products exist.
    rows = connection.execute(
        """
        SELECT RPP_PFM_NAME, COUNT(*) AS n
        FROM pharmaceutical_product p
        LEFT JOIN substance s ON s.RPP_KEY = p.RPP_KEY
        WHERE s.RSE_KEY IS NULL
        GROUP BY RPP_PFM_NAME
        ORDER BY n DESC, RPP_PFM_NAME
        LIMIT 20
        """
    ).fetchall()
    report["top_forms_without_substance"] = [
        {"RPP_PFM_NAME": form, "count": count} for form, count in rows
    ]

    return report


def export_long_csv(connection: sqlite3.Connection, output_path: Path) -> int:
    cursor = connection.execute(
        """
        SELECT *
        FROM joined_product_long
        ORDER BY RMP_KEY, CAST(RPP_NUMBER AS INTEGER), CAST(RSE_SUBSTANCE_RANK AS INTEGER)
        """
    )
    columns = [item[0] for item in cursor.description]
    row_count = 0
    with output_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(columns)
        for row in cursor:
            writer.writerow(row)
            row_count += 1
    return row_count


def export_nested_jsonl(connection: sqlite3.Connection, output_path: Path) -> int:
    query = """
        SELECT
            m.RMP_KEY,
            m.RMP_PZN,
            m.RMP_COUNT_SUBSTANCE,
            m.RMP_MULTIPLE_PPT,
            m.RMP_PFM_PUT_SHORT,
            m.RMP_PFM_PUT_LONG,
            m.RMP_PFM_NAME,
            m.RMP_PFM_TERM_ID,
            m.RMP_MPD_NAME,
            p.RPP_KEY,
            p.RPP_NUMBER,
            p.RPP_PFM_PUT_SHORT,
            p.RPP_PFM_PUT_LONG,
            p.RPP_PFM_NAME,
            p.RPP_PFM_TERM_ID,
            p.RPP_DESCRIPTION,
            s.RSE_KEY,
            s.RSE_SUBSTANCE_NAME,
            s.RSE_SUBSTANCE_STRENGTH,
            s.RSE_SUBSTANCE_ID,
            s.RSE_SUBSTANCE_RANK
        FROM medicinal_product m
        JOIN pharmaceutical_product p ON p.RMP_KEY = m.RMP_KEY
        LEFT JOIN substance s ON s.RPP_KEY = p.RPP_KEY
        ORDER BY m.RMP_KEY, CAST(p.RPP_NUMBER AS INTEGER), CAST(s.RSE_SUBSTANCE_RANK AS INTEGER)
    """

    product_count = 0
    current_rmp_key: str | None = None
    current_rpp_key: str | None = None
    product: dict | None = None
    pharmaceutical: dict | None = None

    def write_product(handle, item: dict | None) -> int:
        if item is None:
            return 0
        handle.write(json.dumps(item, ensure_ascii=False, separators=(",", ":")) + "\n")
        return 1

    with output_path.open("w", encoding="utf-8", newline="") as handle:
        for row in connection.execute(query):
            (
                rmp_key,
                rmp_pzn,
                rmp_count_substance,
                rmp_multiple_ppt,
                rmp_pfm_put_short,
                rmp_pfm_put_long,
                rmp_pfm_name,
                rmp_pfm_term_id,
                rmp_mpd_name,
                rpp_key,
                rpp_number,
                rpp_pfm_put_short,
                rpp_pfm_put_long,
                rpp_pfm_name,
                rpp_pfm_term_id,
                rpp_description,
                rse_key,
                rse_substance_name,
                rse_substance_strength,
                rse_substance_id,
                rse_substance_rank,
            ) = row

            if rmp_key != current_rmp_key:
                product_count += write_product(handle, product)
                product = {
                    "rmp_key": rmp_key,
                    "pzn": rmp_pzn,
                    "declared_substance_count": rmp_count_substance,
                    "multiple_pharmaceutical_products": rmp_multiple_ppt,
                    "medicinal_product_form": {
                        "put_short": rmp_pfm_put_short,
                        "put_long": rmp_pfm_put_long,
                        "name": rmp_pfm_name,
                        "term_id": rmp_pfm_term_id,
                    },
                    "medicinal_product_name": rmp_mpd_name,
                    "pharmaceutical_products": [],
                }
                current_rmp_key = rmp_key
                current_rpp_key = None

            if rpp_key != current_rpp_key:
                pharmaceutical = {
                    "rpp_key": rpp_key,
                    "number": rpp_number,
                    "form": {
                        "put_short": rpp_pfm_put_short,
                        "put_long": rpp_pfm_put_long,
                        "name": rpp_pfm_name,
                        "term_id": rpp_pfm_term_id,
                    },
                    "description": rpp_description,
                    "substances": [],
                }
                assert product is not None
                product["pharmaceutical_products"].append(pharmaceutical)
                current_rpp_key = rpp_key

            if rse_key is not None:
                assert pharmaceutical is not None
                pharmaceutical["substances"].append(
                    {
                        "rse_key": rse_key,
                        "name": rse_substance_name,
                        "strength": rse_substance_strength,
                        "substance_id": rse_substance_id,
                        "rank": rse_substance_rank,
                    }
                )

        product_count += write_product(handle, product)

    return product_count


def main() -> int:
    args = parse_args()
    files = InputFiles(
        medicinal=args.medicinal.resolve(),
        pharmaceutical=args.pharmaceutical.resolve(),
        substance=args.substance.resolve(),
    )

    for path in (files.medicinal, files.pharmaceutical, files.substance):
        if not path.is_file():
            raise FileNotFoundError(path)

    validate_header(files.medicinal, MEDICINAL_COLUMNS)
    validate_header(files.pharmaceutical, PHARMACEUTICAL_COLUMNS)
    validate_header(files.substance, SUBSTANCE_COLUMNS)
    snapshot_date = validate_snapshot_dates(files)

    output_dir = args.output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    database_path = output_dir / "bfarm_reference.sqlite"
    report_path = output_dir / "bfarm_reference_quality_report.json"
    long_csv_path = output_dir / "bfarm_reference_long.csv"
    jsonl_path = output_dir / "bfarm_reference_nested.jsonl"

    possible_outputs = [database_path, report_path]
    if args.export_long_csv:
        possible_outputs.append(long_csv_path)
    if args.export_jsonl:
        possible_outputs.append(jsonl_path)

    existing = [path for path in possible_outputs if path.exists()]
    if existing and not args.overwrite:
        names = ", ".join(path.name for path in existing)
        raise FileExistsError(f"Outputs already exist ({names}); use --overwrite")
    for path in existing:
        path.unlink()

    connection = sqlite3.connect(database_path)
    try:
        initialise_database(connection)
        with connection:
            medicinal_count = bulk_insert(
                connection,
                "medicinal_product",
                MEDICINAL_COLUMNS,
                iter_rows(files.medicinal, MEDICINAL_COLUMNS),
            )
            pharmaceutical_count = bulk_insert(
                connection,
                "pharmaceutical_product",
                PHARMACEUTICAL_COLUMNS,
                iter_rows(files.pharmaceutical, PHARMACEUTICAL_COLUMNS),
            )
            substance_count = bulk_insert(
                connection,
                "substance",
                SUBSTANCE_COLUMNS,
                iter_rows(files.substance, SUBSTANCE_COLUMNS),
            )

        loaded_counts = {
            "medicinal_product": medicinal_count,
            "pharmaceutical_product": pharmaceutical_count,
            "substance": substance_count,
        }
        report = build_quality_report(connection, files, snapshot_date, loaded_counts)

        if args.export_long_csv:
            report["exports"] = report.get("exports", {})
            report["exports"]["long_csv_rows"] = export_long_csv(
                connection, long_csv_path
            )
        if args.export_jsonl:
            report["exports"] = report.get("exports", {})
            report["exports"]["nested_jsonl_products"] = export_nested_jsonl(
                connection, jsonl_path
            )

        report_path.write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
    finally:
        connection.close()

    print(f"Database: {database_path}")
    print(f"Quality report: {report_path}")
    if args.export_long_csv:
        print(f"Long CSV: {long_csv_path}")
    if args.export_jsonl:
        print(f"Nested JSONL: {jsonl_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
