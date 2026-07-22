from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path


REPOSITORY_ROOT = Path(
    __file__
).resolve().parents[1]

if str(REPOSITORY_ROOT) not in sys.path:
    sys.path.insert(
        0,
        str(REPOSITORY_ROOT),
    )


from bfarm_linker.festbetrag_parser import (  # noqa: E402
    build_quality_report,
    parse_festbetraege_directory,
)


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Parse a directory of Festbeträge "
            "Markdown group files."
        )
    )

    parser.add_argument(
        "--input-dir",
        required=True,
        type=Path,
        help=(
            "Directory containing stufe-1, "
            "stufe-2 and stufe-3"
        ),
    )

    parser.add_argument(
        "--output-dir",
        required=True,
        type=Path,
        help="Directory for generated outputs",
    )

    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Replace existing output files",
    )

    return parser.parse_args()


def ensure_writable(
    paths: list[Path],
    *,
    overwrite: bool,
) -> None:
    existing = [
        path
        for path in paths
        if path.exists()
    ]

    if existing and not overwrite:
        raise SystemExit(
            "Output files already exist. "
            "Use --overwrite to replace them:\n"
            + "\n".join(
                str(path)
                for path in existing
            )
        )


def main() -> int:
    args = parse_arguments()

    if not args.input_dir.is_dir():
        raise SystemExit(
            f"Input directory not found: "
            f"{args.input_dir}"
        )

    args.output_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    jsonl_path = (
        args.output_dir
        / "festbetraege_reference.jsonl"
    )

    csv_path = (
        args.output_dir
        / "festbetraege_reference.csv"
    )

    report_path = (
        args.output_dir
        / "festbetraege_quality_report.json"
    )

    groups_path = (
        args.output_dir
        / "festbetraege_groups.json"
    )

    ensure_writable(
        [
            jsonl_path,
            csv_path,
            report_path,
            groups_path,
        ],
        overwrite=args.overwrite,
    )

    records, file_summaries = (
        parse_festbetraege_directory(
            args.input_dir
        )
    )

    report = build_quality_report(
        records,
        file_summaries,
        source_directory=args.input_dir,
    )

    with jsonl_path.open(
        "w",
        encoding="utf-8",
    ) as jsonl_file:
        for record in records:
            jsonl_file.write(
                json.dumps(
                    record,
                    ensure_ascii=False,
                )
            )
            jsonl_file.write("\n")

    with csv_path.open(
        "w",
        encoding="utf-8-sig",
        newline="",
    ) as csv_file:
        writer = csv.DictWriter(
            csv_file,
            fieldnames=list(
                records[0].keys()
            ),
        )

        writer.writeheader()
        writer.writerows(records)

    report_path.write_text(
        json.dumps(
            report,
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    groups_path.write_text(
        json.dumps(
            file_summaries,
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    print(
        f"Snapshot:        "
        f"{report['source_snapshot']}"
    )
    print(
        f"Group files:     "
        f"{report['group_file_count']:,}"
    )
    print(
        f"Records:         "
        f"{report['record_count']:,}"
    )
    print(
        f"Unique PZNs:     "
        f"{report['unique_pzn_count']:,}"
    )
    print(
        f"Duplicate PZNs:  "
        f"{report['duplicate_pzn_count']:,}"
    )
    print(
        f"Missing packs:   "
        f"{report['missing_pack_size_count']:,}"
    )
    print(
        f"Missing forms:   "
        f"{report['missing_dosage_form_code_count']:,}"
    )
    print(
        f"Output:          "
        f"{args.output_dir}"
    )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
