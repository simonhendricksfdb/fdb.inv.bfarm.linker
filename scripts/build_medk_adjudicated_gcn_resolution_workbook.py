#!/usr/bin/env python3
"""Build a compact workbook for resolving ambiguous accepted GCNs."""

from __future__ import annotations

import csv
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation


INPUT = Path(
    "output/medknowledge_mapping/assessment/"
    "representative_2360_validation/master/"
    "medk_adjudicated_gcn_resolution_worklist.csv"
)

OUTPUT = Path(
    "output/medknowledge_mapping/assessment/"
    "representative_2360_validation/master/"
    "medk_adjudicated_gcn_resolution_workbook.xlsx"
)

SOURCE_OPTIONS = [
    "BASELINE",
    "HYBRID",
    "LLM_SELECTED",
    "ALTERNATIVE",
    "NO_SINGLE_GCN",
    "UNRESOLVED",
]


def main() -> int:
    with INPUT.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))

    if len(rows) != 121:
        raise SystemExit(
            f"Expected 121 rows, found {len(rows)}"
        )

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "GCN resolution"
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = f"A1:R{len(rows) + 1}"

    list_sheet = workbook.create_sheet("_lists")
    list_sheet.sheet_state = "hidden"

    for index, value in enumerate(SOURCE_OPTIONS, start=1):
        list_sheet.cell(index, 1, value)

    fields = list(rows[0].keys())

    for column, field in enumerate(fields, start=1):
        cell = sheet.cell(1, column, field)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="1F4E78")
        cell.alignment = Alignment(
            wrap_text=True,
            vertical="top",
        )

    for row_number, row in enumerate(rows, start=2):
        for column, field in enumerate(fields, start=1):
            cell = sheet.cell(
                row_number,
                column,
                row.get(field, ""),
            )
            cell.alignment = Alignment(
                wrap_text=True,
                vertical="top",
            )

            if field in {
                "adjudicated_gcn",
                "adjudicated_candidate_source",
                "adjudicated_gcn_notes",
            }:
                cell.fill = PatternFill(
                    "solid",
                    fgColor="FFF2CC",
                )

    source_column = (
        fields.index("adjudicated_candidate_source") + 1
    )

    validation = DataValidation(
        type="list",
        formula1="'_lists'!$A$1:$A$6",
        allow_blank=True,
    )
    sheet.add_data_validation(validation)

    start = sheet.cell(2, source_column).coordinate
    end = sheet.cell(len(rows) + 1, source_column).coordinate
    validation.add(f"{start}:{end}")

    widths = {
        "pzn": 12,
        "product_name": 34,
        "review_tranche": 28,
        "reviewer_overall_conclusion": 32,
        "baseline_gcn": 14,
        "baseline_generic_name": 36,
        "hybrid_gcn": 14,
        "hybrid_generic_name": 36,
        "llm_selected_gcn": 16,
        "llm_generic_name": 36,
        "alternative_gcns": 24,
        "reviewer_ingredient": 24,
        "reviewer_strength": 24,
        "reviewer_dose_form": 24,
        "reviewer_route": 24,
        "reviewer_notes": 70,
        "adjudicated_gcn": 18,
        "adjudicated_candidate_source": 28,
        "adjudicated_gcn_notes": 60,
    }

    for column, field in enumerate(fields, start=1):
        sheet.column_dimensions[
            sheet.cell(1, column).column_letter
        ].width = widths.get(field, 20)

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    workbook.save(OUTPUT)

    print(f"Rows: {len(rows)}")
    print(f"Workbook: {OUTPUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
