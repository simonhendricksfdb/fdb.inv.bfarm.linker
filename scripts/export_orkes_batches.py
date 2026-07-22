from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any, Iterator

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]

if str(REPOSITORY_ROOT) not in sys.path:
    sys.path.insert(0, str(REPOSITORY_ROOT))

from bfarm_linker.source_adapter import (  # noqa: E402
    dsv_product_to_orkes_record,
)


MAX_BATCH_SIZE = 10
SNAPSHOT_PATTERN = re.compile(r"^\d{8}$")


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Convert nested BfArM DSV JSONL records into "
            "Orkes workflow input batches."
        )
    )

    parser.add_argument(
        "--input",
        required=True,
        type=Path,
        help="Path to bfarm_reference_nested.jsonl",
    )

    parser.add_argument(
        "--output-dir",
        required=True,
        type=Path,
        help="Directory in which batch JSON files will be written",
    )

    parser.add_argument(
        "--snapshot-date",
        required=True,
        help="Source snapshot date in YYYYMMDD format",
    )

    parser.add_argument(
        "--batch-size",
        type=int,
        default=10,
        help="Records per workflow batch; maximum 10",
    )

    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Optional maximum number of source records to export",
    )

    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Allow existing batch files to be replaced",
    )

    return parser.parse_args()


def validate_arguments(args: argparse.Namespace) -> None:
    if not args.input.is_file():
        raise SystemExit(
            f"Input file does not exist: {args.input}"
        )

    if not SNAPSHOT_PATTERN.fullmatch(
        args.snapshot_date
    ):
        raise SystemExit(
            "--snapshot-date must use YYYYMMDD format"
        )

    if not 1 <= args.batch_size <= MAX_BATCH_SIZE:
        raise SystemExit(
            f"--batch-size must be between 1 and "
            f"{MAX_BATCH_SIZE}"
        )

    if args.limit is not None and args.limit < 1:
        raise SystemExit(
            "--limit must be a positive integer"
        )


def read_jsonl(
    input_path: Path,
    *,
    limit: int | None,
) -> Iterator[tuple[int, dict[str, Any]]]:
    emitted = 0

    with input_path.open(
        "r",
        encoding="utf-8",
    ) as input_file:
        for line_number, raw_line in enumerate(
            input_file,
            start=1,
        ):
            line = raw_line.strip()

            if not line:
                continue

            try:
                product = json.loads(line)
            except json.JSONDecodeError as error:
                raise SystemExit(
                    f"Invalid JSON on line {line_number}: "
                    f"{error}"
                ) from error

            if not isinstance(product, dict):
                raise SystemExit(
                    f"Line {line_number} does not contain "
                    "a JSON object"
                )

            yield line_number, product

            emitted += 1

            if limit is not None and emitted >= limit:
                return


def batched(
    records: Iterator[dict[str, Any]],
    batch_size: int,
) -> Iterator[list[dict[str, Any]]]:
    batch: list[dict[str, Any]] = []

    for record in records:
        batch.append(record)

        if len(batch) == batch_size:
            yield batch
            batch = []

    if batch:
        yield batch


def write_json(
    output_path: Path,
    payload: dict[str, Any],
    *,
    overwrite: bool,
) -> None:
    if output_path.exists() and not overwrite:
        raise SystemExit(
            f"Output already exists: {output_path}. "
            "Use --overwrite to replace it."
        )

    temporary_path = output_path.with_suffix(
        output_path.suffix + ".tmp"
    )

    with temporary_path.open(
        "w",
        encoding="utf-8",
    ) as output_file:
        json.dump(
            payload,
            output_file,
            ensure_ascii=False,
            indent=2,
        )
        output_file.write("\n")

    temporary_path.replace(output_path)


def main() -> int:
    args = parse_arguments()
    validate_arguments(args)

    args.output_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    adapted_records = (
        dsv_product_to_orkes_record(
            product,
            source_row=line_number,
            snapshot_date=args.snapshot_date,
        )
        for line_number, product in read_jsonl(
            args.input,
            limit=args.limit,
        )
    )

    batch_files: list[str] = []
    record_count = 0

    for batch_number, records in enumerate(
        batched(
            adapted_records,
            args.batch_size,
        ),
        start=1,
    ):
        batch_id = (
            f"{args.snapshot_date}-"
            f"{batch_number:06d}"
        )

        output_name = (
            f"bfarm_batch_"
            f"{args.snapshot_date}_"
            f"{batch_number:06d}.json"
        )

        output_path = (
            args.output_dir
            / output_name
        )

        payload = {
            "batch_id": batch_id,
            "source_snapshot": (
                args.snapshot_date
            ),
            "records": records,
        }

        write_json(
            output_path,
            payload,
            overwrite=args.overwrite,
        )

        batch_files.append(output_name)
        record_count += len(records)

    if record_count == 0:
        raise SystemExit(
            "No source records were exported"
        )

    manifest = {
        "source_file": str(
            args.input.resolve()
        ),
        "source_snapshot": (
            args.snapshot_date
        ),
        "record_count": record_count,
        "batch_count": len(batch_files),
        "batch_size": args.batch_size,
        "batch_files": batch_files,
    }

    write_json(
        args.output_dir / "manifest.json",
        manifest,
        overwrite=args.overwrite,
    )

    print(
        f"Records exported: {record_count}"
    )
    print(
        f"Batches written:  {len(batch_files)}"
    )
    print(
        f"Output directory: {args.output_dir}"
    )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
