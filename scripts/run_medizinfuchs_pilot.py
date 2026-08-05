#!/usr/bin/env python3

from __future__ import annotations

import argparse
import json
import traceback
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from bfarm_linker.medizinfuchs_client import (
    MedizinfuchsClient,
)


DEFAULT_INPUT = Path(
    "output/shop_apotheke_pack_lookup/"
    "shop_apotheke_pilot_48.jsonl"
)

DEFAULT_OUTPUT = Path(
    "output/shop_apotheke_pack_lookup/"
    "medizinfuchs_pilot_results.jsonl"
)

DEFAULT_FAILURE_SCREENSHOT_DIR = Path(
    "output/shop_apotheke_pack_lookup/"
    "medizinfuchs_failure_screenshots"
)


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []

    with path.open(encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            if not line.strip():
                continue

            try:
                row = json.loads(line)
            except json.JSONDecodeError as error:
                raise RuntimeError(
                    f"Invalid JSON on line {line_number} of {path}"
                ) from error

            rows.append(row)

    return rows


def completed_pzns(path: Path) -> set[str]:
    if not path.exists():
        return set()

    completed: set[str] = set()

    with path.open(encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue

            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                # Ignore a possibly interrupted final line.
                continue

            pzn = str(row.get("pzn") or "").zfill(8)

            if pzn:
                completed.add(pzn)

    return completed


def append_jsonl(
    path: Path,
    row: dict[str, Any],
) -> None:
    path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    with path.open("a", encoding="utf-8") as handle:
        handle.write(
            json.dumps(
                row,
                ensure_ascii=False,
            )
            + "\n"
        )
        handle.flush()


def save_failure_screenshot(
    client: MedizinfuchsClient,
    screenshot_dir: Path,
    pzn: str,
) -> str | None:
    try:
        screenshot_dir.mkdir(
            parents=True,
            exist_ok=True,
        )

        path = screenshot_dir / f"{pzn}.png"

        client.page.screenshot(
            path=str(path),
            full_page=True,
        )

        return str(path)

    except Exception:
        return None


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Run a resumable Medizinfuchs PZN pack-size pilot."
        )
    )

    parser.add_argument(
        "--input",
        type=Path,
        default=DEFAULT_INPUT,
    )

    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT,
    )

    parser.add_argument(
        "--failure-screenshot-dir",
        type=Path,
        default=DEFAULT_FAILURE_SCREENSHOT_DIR,
    )

    parser.add_argument(
        "--limit",
        type=int,
        default=None,
    )

    parser.add_argument(
        "--headed",
        action="store_true",
    )

    parser.add_argument(
        "--pause-ms",
        type=int,
        default=1500,
    )

    parser.add_argument(
        "--timeout-ms",
        type=int,
        default=60_000,
    )

    return parser.parse_args()


def main() -> None:
    args = parse_args()

    input_rows = read_jsonl(args.input)
    already_completed = completed_pzns(args.output)

    pending = [
        row
        for row in input_rows
        if str(row.get("pzn") or "").zfill(8)
        not in already_completed
    ]

    if args.limit is not None:
        pending = pending[:args.limit]

    print(f"Input records: {len(input_rows)}")
    print(f"Already completed: {len(already_completed)}")
    print(f"Pending this run: {len(pending)}")
    print()

    if not pending:
        print("Nothing to do.")
        return

    status_counts: Counter[str] = Counter()

    with MedizinfuchsClient(
        headless=not args.headed,
        timeout_ms=args.timeout_ms,
        pause_between_requests_ms=args.pause_ms,
    ) as client:
        for index, source_row in enumerate(
            pending,
            start=1,
        ):
            pzn = str(
                source_row.get("pzn") or ""
            ).zfill(8)

            print(
                f"[{index}/{len(pending)}] "
                f"Looking up PZN {pzn}..."
            )

            try:
                lookup = client.lookup_pzn(pzn)

                source_name = str(
                    source_row.get("source_name")
                    or source_row.get("product_name")
                    or ""
                )

                medizinfuchs_name = str(
                    lookup.get("product_name") or ""
                )

                result = {
                    **source_row,
                    "medizinfuchs": lookup,
                    "product_identity_audit": {
                        "source_name": source_name,
                        "medizinfuchs_name": medizinfuchs_name,
                        "names_exactly_equal": (
                            source_name.strip().casefold()
                            == medizinfuchs_name.strip().casefold()
                        ),
                    },
                }

                status = str(
                    lookup.get("lookup_status")
                    or "UNKNOWN"
                )

                if status != "FOUND":
                    screenshot_path = save_failure_screenshot(
                        client,
                        args.failure_screenshot_dir,
                        pzn,
                    )

                    result[
                        "failure_screenshot"
                    ] = screenshot_path

            except Exception as error:
                status = "UNHANDLED_ERROR"

                screenshot_path = save_failure_screenshot(
                    client,
                    args.failure_screenshot_dir,
                    pzn,
                )

                result = {
                    **source_row,
                    "medizinfuchs": {
                        "pzn": pzn,
                        "lookup_status": status,
                        "error_type": type(error).__name__,
                        "error": str(error),
                        "traceback": traceback.format_exc(),
                        "resolved_url": client.page.url,
                        "retrieved_at": datetime.now(
                            timezone.utc
                        ).isoformat(),
                    },
                    "failure_screenshot": screenshot_path,
                }

            append_jsonl(
                args.output,
                result,
            )

            status_counts[status] += 1

            package_size = (
                result.get("medizinfuchs", {})
                .get("package_size_text")
            )

            print(
                f"  {status}"
                + (
                    f" | {package_size}"
                    if package_size
                    else ""
                )
            )

    print()
    print("Run summary:")

    for status, count in status_counts.most_common():
        print(f"{count:4d}  {status}")

    print()
    print(f"Wrote: {args.output}")


if __name__ == "__main__":
    main()
