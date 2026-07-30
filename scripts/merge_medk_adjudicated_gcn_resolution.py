#!/usr/bin/env python3
"""Merge accepted GCN resolutions into the 552-record master adjudication."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Any

from openpyxl import load_workbook


DEFAULT_MASTER = Path(
    "output/medknowledge_mapping/assessment/"
    "representative_2360_validation/master/"
    "medk_representative_2360_master_adjudication.jsonl"
)

DEFAULT_RESOLUTION = Path(
    "output/medknowledge_mapping/assessment/"
    "representative_2360_validation/master/"
    "medk_adjudicated_gcn_resolution_completed.xlsx"
)

DEFAULT_OUTPUT = Path(
    "output/medknowledge_mapping/assessment/"
    "representative_2360_validation/master/"
    "medk_representative_2360_master_adjudication_with_gcn.jsonl"
)

LINK_POSITIVE_CONCLUSIONS = {
    "CONFIRMED_CORRECT_LINK",
    "CORRECT_BUT_REQUIRES_REVIEW",
}

NO_LINK_CONCLUSIONS = {
    "CONFIRMED_CORRECT_NO_LINK",
}

OUT_OF_SCOPE_CONCLUSIONS = {
    "OUT_OF_SCOPE_NON_CONVENTIONAL",
}

UNRESOLVED_CONCLUSIONS = {
    "INSUFFICIENT_EVIDENCE",
    "INCORRECT_LINK",
    "INCORRECT_NO_LINK",
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--master", type=Path, default=DEFAULT_MASTER)
    parser.add_argument("--resolution", type=Path, default=DEFAULT_RESOLUTION)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    return parser.parse_args()


def normalise(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []

    with path.open(encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError as exc:
                raise SystemExit(
                    f"{path}: invalid JSON on line {line_number}: {exc}"
                ) from exc
            rows.append(row)

    return rows


def load_resolutions(path: Path) -> dict[str, dict[str, str]]:
    workbook = load_workbook(
        path,
        data_only=True,
        read_only=True,
        keep_links=False,
    )
    worksheet = workbook["GCN resolution"]

    iterator = worksheet.iter_rows(values_only=True)
    headers = [normalise(value) for value in next(iterator)]
    indexes = {
        header: index
        for index, header in enumerate(headers)
    }

    required = {
        "pzn",
        "adjudicated_gcn",
        "adjudicated_candidate_source",
        "adjudicated_gcn_notes",
    }

    missing = required - indexes.keys()
    if missing:
        raise SystemExit(
            f"Resolution workbook is missing columns: {sorted(missing)}"
        )

    resolutions: dict[str, dict[str, str]] = {}

    for row_number, values in enumerate(iterator, start=2):
        raw_pzn = normalise(values[indexes["pzn"]])
        if not raw_pzn:
            continue

        pzn = raw_pzn.zfill(8)

        if pzn in resolutions:
            raise SystemExit(
                f"Duplicate resolution PZN {pzn} on row {row_number}"
            )

        resolutions[pzn] = {
            "adjudicated_gcn": normalise(
                values[indexes["adjudicated_gcn"]]
            ),
            "adjudicated_candidate_source": normalise(
                values[indexes["adjudicated_candidate_source"]]
            ),
            "adjudicated_gcn_notes": normalise(
                values[indexes["adjudicated_gcn_notes"]]
            ),
        }

    if len(resolutions) != 121:
        raise SystemExit(
            f"Expected 121 GCN resolutions, found {len(resolutions)}"
        )

    return resolutions


def derive_unambiguous_gcn(
    row: dict[str, Any],
) -> tuple[str, str]:
    stage_gcns = {
        "BASELINE": normalise(row.get("baseline_gcn")),
        "HYBRID": normalise(row.get("hybrid_gcn")),
        "LLM_SELECTED": normalise(row.get("llm_selected_gcn")),
    }

    populated = {
        value
        for value in stage_gcns.values()
        if value
    }

    if len(populated) != 1:
        return "", ""

    accepted_gcn = next(iter(populated))

    sources = [
        source
        for source, gcn in stage_gcns.items()
        if gcn == accepted_gcn
    ]

    return accepted_gcn, "+".join(sources)


def main() -> int:
    args = parse_args()

    master = load_jsonl(args.master)
    resolutions = load_resolutions(args.resolution)

    if len(master) != 552:
        raise SystemExit(
            f"Expected 552 master rows, found {len(master)}"
        )

    output_rows: list[dict[str, Any]] = []
    counts = Counter()
    used_resolution_pzns: set[str] = set()

    for row in master:
        pzn = normalise(row.get("pzn")).zfill(8)
        conclusion = normalise(
            row.get("reviewer_overall_conclusion")
        )

        adjudicated_gcn = ""
        adjudicated_source = ""
        adjudicated_notes = ""
        adjudicated_link_exists: bool | None = None
        adjudicated_in_scope: bool | None = None
        adjudicated_requires_review = (
            conclusion == "CORRECT_BUT_REQUIRES_REVIEW"
        )

        if conclusion in LINK_POSITIVE_CONCLUSIONS:
            if pzn in resolutions:
                resolution = resolutions[pzn]
                adjudicated_gcn = resolution["adjudicated_gcn"]
                adjudicated_source = resolution[
                    "adjudicated_candidate_source"
                ]
                adjudicated_notes = resolution[
                    "adjudicated_gcn_notes"
                ]
                used_resolution_pzns.add(pzn)
            else:
                (
                    adjudicated_gcn,
                    adjudicated_source,
                ) = derive_unambiguous_gcn(row)

                if not adjudicated_gcn:
                    raise SystemExit(
                        f"{pzn}: link-positive record is neither "
                        f"resolved nor mechanically unambiguous"
                    )

            adjudicated_link_exists = (
                adjudicated_source != "UNRESOLVED"
            )
            adjudicated_in_scope = True

        elif conclusion in NO_LINK_CONCLUSIONS:
            adjudicated_source = "NO_LINK"
            adjudicated_link_exists = False
            adjudicated_in_scope = True

        elif conclusion in OUT_OF_SCOPE_CONCLUSIONS:
            adjudicated_source = "OUT_OF_SCOPE"
            adjudicated_link_exists = False
            adjudicated_in_scope = False

        elif conclusion in UNRESOLVED_CONCLUSIONS:
            adjudicated_source = "UNRESOLVED"
            adjudicated_link_exists = None
            adjudicated_in_scope = None

        else:
            raise SystemExit(
                f"{pzn}: unsupported conclusion {conclusion!r}"
            )

        enriched = dict(row)
        enriched.update(
            {
                "adjudicated_gcn": adjudicated_gcn or None,
                "adjudicated_candidate_source": adjudicated_source,
                "adjudicated_gcn_notes": adjudicated_notes or None,
                "adjudicated_link_exists": adjudicated_link_exists,
                "adjudicated_in_scope": adjudicated_in_scope,
                "adjudicated_requires_review": adjudicated_requires_review,
            }
        )

        output_rows.append(enriched)
        counts[adjudicated_source] += 1

    unused = set(resolutions) - used_resolution_pzns
    if unused:
        raise SystemExit(
            "Resolution workbook contains PZNs not used in "
            f"the master: {sorted(unused)}"
        )

    args.output.parent.mkdir(parents=True, exist_ok=True)

    with args.output.open("w", encoding="utf-8") as handle:
        for row in output_rows:
            handle.write(
                json.dumps(row, ensure_ascii=False) + "\n"
            )

    print(f"Master records:       {len(output_rows):,}")
    print(f"GCN resolutions used: {len(used_resolution_pzns):,}")

    print("\nAdjudicated candidate source:")
    for source, count in counts.most_common():
        print(f"  {source}: {count}")

    print(f"\nOutput: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
