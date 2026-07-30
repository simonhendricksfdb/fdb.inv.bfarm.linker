#!/usr/bin/env python3
"""Create a formatted Excel workbook for manual MedKnowledge validation."""

from __future__ import annotations

import argparse
import csv
from collections import Counter
from pathlib import Path
from typing import Any

from openpyxl import Workbook
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation


DEFAULT_INPUT = Path(
    "output/medknowledge_mapping/assessment/"
    "representative_2360_validation/enriched/"
    "medk_representative_2360_validation_enriched.csv"
)

DEFAULT_OUTPUT = Path(
    "output/medknowledge_mapping/assessment/"
    "representative_2360_validation/enriched/"
    "medk_representative_2360_validation_review.xlsx"
)

TIER_SHEETS = [
    ("Straight-through", "PROVISIONAL_STRAIGHT_THROUGH"),
    ("Confident no-link", "PROVISIONAL_CONFIDENT_NO_LINK"),
    ("Baseline high", "UNVALIDATED_BASELINE_HIGH"),
    ("Substantive review", "SUBSTANTIVE_REVIEW"),
    ("Review-light", "REVIEW_LIGHT"),
]

ATTRIBUTE_OPTIONS = [
    "MATCH",
    "ACCEPTABLE_REPRESENTATION_DIFFERENCE",
    "MISMATCH",
    "MISSING_OR_INSUFFICIENT_DATA",
    "NOT_APPLICABLE",
]

CONCLUSION_OPTIONS = [
    "CONFIRMED_CORRECT_LINK",
    "CONFIRMED_CORRECT_NO_LINK",
    "CORRECT_BUT_REQUIRES_REVIEW",
    "INCORRECT_LINK",
    "INCORRECT_NO_LINK",
    "INSUFFICIENT_EVIDENCE",
    "OUT_OF_SCOPE_NON_CONVENTIONAL",
]

CONFIDENCE_OPTIONS = [
    "HIGH",
    "MODERATE",
    "LOW",
]

REVIEW_FIELDS = [
    "reviewer_ingredient_check",
    "reviewer_strength_check",
    "reviewer_dose_form_check",
    "reviewer_route_check",
    "reviewer_overall_conclusion",
    "reviewer_confidence",
    "reviewer_notes",
]

DISPLAY_FIELDS = [
    "pzn",
    "product_name",
    "assessment_cohort",
    "operational_tier",
    "source_ingredients",
    "source_declared_strengths",
    "source_dose_forms",
    "source_routes",

    "baseline_top_decision",
    "baseline_gcn",
    "baseline_generic_name",
    "baseline_ingredients",
    "baseline_strength",
    "baseline_dose_form",
    "baseline_route",

    "hybrid_top_decision",
    "hybrid_changed_top",
    "hybrid_gcn",
    "hybrid_generic_name",
    "hybrid_ingredients",
    "hybrid_strength",
    "hybrid_dose_form",
    "hybrid_route",
    "hybrid_origin",

    "llm_review_id",
    "llm_judgement",
    "llm_confidence",
    "llm_requires_human_review",
    "llm_gcn",
    "llm_generic_name",
    "llm_ingredients",
    "llm_strength",
    "llm_dose_form",
    "llm_route",
    "llm_origin",
    "llm_issues",
    "llm_evidence_summary",
    "llm_human_review_reason",
    "llm_alternative_gcns",
    "llm_alternative_details",

    *REVIEW_FIELDS,
]

HEADER_LABELS = {
    "pzn": "PZN",
    "product_name": "German product",
    "assessment_cohort": "Assessment cohort",
    "operational_tier": "Operational tier",
    "source_ingredients": "Source ingredients",
    "source_declared_strengths": "Source strengths",
    "source_dose_forms": "Source dose forms",
    "source_routes": "Source routes",

    "baseline_top_decision": "Baseline decision",
    "baseline_gcn": "Baseline GCN",
    "baseline_generic_name": "Baseline generic name",
    "baseline_ingredients": "Baseline ingredients",
    "baseline_strength": "Baseline strength",
    "baseline_dose_form": "Baseline dose form",
    "baseline_route": "Baseline route",

    "hybrid_top_decision": "Hybrid decision",
    "hybrid_changed_top": "Hybrid changed top",
    "hybrid_gcn": "Hybrid GCN",
    "hybrid_generic_name": "Hybrid generic name",
    "hybrid_ingredients": "Hybrid ingredients",
    "hybrid_strength": "Hybrid strength",
    "hybrid_dose_form": "Hybrid dose form",
    "hybrid_route": "Hybrid route",
    "hybrid_origin": "Hybrid origin",

    "llm_review_id": "LLM review ID",
    "llm_judgement": "LLM judgement",
    "llm_confidence": "LLM confidence",
    "llm_requires_human_review": "LLM requires review",
    "llm_gcn": "LLM selected GCN",
    "llm_generic_name": "LLM generic name",
    "llm_ingredients": "LLM ingredients",
    "llm_strength": "LLM strength",
    "llm_dose_form": "LLM dose form",
    "llm_route": "LLM route",
    "llm_origin": "LLM candidate origin",
    "llm_issues": "LLM issues",
    "llm_evidence_summary": "LLM evidence summary",
    "llm_human_review_reason": "LLM review reason",
    "llm_alternative_gcns": "Alternative GCNs",
    "llm_alternative_details": "Alternative details",

    "reviewer_ingredient_check": "Reviewer: ingredient",
    "reviewer_strength_check": "Reviewer: strength",
    "reviewer_dose_form_check": "Reviewer: dose form",
    "reviewer_route_check": "Reviewer: route",
    "reviewer_overall_conclusion": "Reviewer: overall conclusion",
    "reviewer_confidence": "Reviewer confidence",
    "reviewer_notes": "Reviewer notes",
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    return parser.parse_args()


def read_csv(path: Path) -> list[dict[str, Any]]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def write_list_sheet(workbook: Workbook) -> None:
    sheet = workbook.create_sheet("_lists")
    sheet.sheet_state = "hidden"

    for column, values in enumerate(
        [ATTRIBUTE_OPTIONS, CONCLUSION_OPTIONS, CONFIDENCE_OPTIONS],
        start=1,
    ):
        for row, value in enumerate(values, start=1):
            sheet.cell(row=row, column=column, value=value)


def add_validations(sheet, last_row: int, field_columns: dict[str, int]) -> None:
    attribute_formula = "'_lists'!$A$1:$A$5"
    conclusion_formula = "'_lists'!$B$1:$B$7"
    confidence_formula = "'_lists'!$C$1:$C$3"

    attribute_validation = DataValidation(
        type="list",
        formula1=attribute_formula,
        allow_blank=True,
    )
    conclusion_validation = DataValidation(
        type="list",
        formula1=conclusion_formula,
        allow_blank=True,
    )
    confidence_validation = DataValidation(
        type="list",
        formula1=confidence_formula,
        allow_blank=True,
    )

    for validation in (
        attribute_validation,
        conclusion_validation,
        confidence_validation,
    ):
        sheet.add_data_validation(validation)

    for field in [
        "reviewer_ingredient_check",
        "reviewer_strength_check",
        "reviewer_dose_form_check",
        "reviewer_route_check",
    ]:
        column = get_column_letter(field_columns[field])
        attribute_validation.add(f"{column}3:{column}{last_row}")

    column = get_column_letter(
        field_columns["reviewer_overall_conclusion"]
    )
    conclusion_validation.add(f"{column}3:{column}{last_row}")

    column = get_column_letter(field_columns["reviewer_confidence"])
    confidence_validation.add(f"{column}3:{column}{last_row}")


def add_guidance_sheet(workbook: Workbook, tier_counts: Counter) -> None:
    sheet = workbook.active
    sheet.title = "Guidance"
    sheet.sheet_view.showGridLines = False

    dark_fill = PatternFill("solid", fgColor="1F4E78")
    sub_fill = PatternFill("solid", fgColor="D9EAF7")
    caution_fill = PatternFill("solid", fgColor="FCE4D6")
    white_font = Font(color="FFFFFF", bold=True, size=13)

    sheet.merge_cells("A1:F1")
    sheet["A1"] = "MedKnowledge representative assessment — manual validation"
    sheet["A1"].fill = dark_fill
    sheet["A1"].font = white_font
    sheet["A1"].alignment = Alignment(vertical="center")
    sheet.row_dimensions[1].height = 24

    sheet["A3"] = "Review sequence"
    sheet["A3"].font = Font(bold=True)
    sheet["A3"].fill = sub_fill

    guidance = [
        "1. Verify the German source ingredients, strength, dose form and route.",
        "2. Review the candidate used for the operational outcome.",
        "3. Record each attribute check using the constrained dropdown.",
        "4. Select one overall conclusion and record uncertainty in Reviewer notes.",
        "5. Use official German product information where the supplied source data is insufficient.",
    ]

    for row, text in enumerate(guidance, start=4):
        sheet.cell(row=row, column=1, value=text)

    sheet["A10"] = "Overall conclusion"
    sheet["B10"] = "Definition"
    for cell in sheet[10]:
        cell.fill = sub_fill
        cell.font = Font(bold=True)

    definitions = [
        (
            "CONFIRMED_CORRECT_LINK",
            "The proposed GCN is the correct product-level match.",
        ),
        (
            "CONFIRMED_CORRECT_NO_LINK",
            "No candidate in the supplied set is an appropriate product-level match.",
        ),
        (
            "CORRECT_BUT_REQUIRES_REVIEW",
            "The result is clinically defensible but should not be accepted without human review.",
        ),
        (
            "INCORRECT_LINK",
            "The selected GCN is not the correct product-level match.",
        ),
        (
            "INCORRECT_NO_LINK",
            "A suitable candidate exists but the system abstained.",
        ),
        (
            "INSUFFICIENT_EVIDENCE",
            "The available source or candidate data is insufficient to adjudicate.",
        ),
        (
            "OUT_OF_SCOPE_NON_CONVENTIONAL",
            "The product is non-conventional or otherwise outside the intended MedKnowledge mapping scope.",
        ),
    ]

    for row, (value, definition) in enumerate(definitions, start=11):
        sheet.cell(row=row, column=1, value=value)
        sheet.cell(row=row, column=2, value=definition)

    sheet["A20"] = "Sample by operational tier"
    sheet["A20"].font = Font(bold=True)
    sheet["A20"].fill = sub_fill

    sheet["A21"] = "Tier"
    sheet["B21"] = "Records"
    sheet["A21"].font = Font(bold=True)
    sheet["B21"].font = Font(bold=True)

    for row, (tier, count) in enumerate(tier_counts.most_common(), start=22):
        sheet.cell(row=row, column=1, value=tier)
        sheet.cell(row=row, column=2, value=count)

    sheet["A30"] = (
        "Important: system confidence and operational tier are not ground truth. "
        "Use the reviewer fields to establish validation outcomes."
    )
    sheet["A30"].fill = caution_fill
    sheet["A30"].alignment = Alignment(wrap_text=True)

    sheet.column_dimensions["A"].width = 46
    sheet.column_dimensions["B"].width = 92
    sheet.freeze_panes = "A3"


def add_review_sheet(
    workbook: Workbook,
    title: str,
    rows: list[dict[str, Any]],
) -> None:
    sheet = workbook.create_sheet(title)
    sheet.sheet_view.showGridLines = False

    section_fill = PatternFill("solid", fgColor="1F4E78")
    source_fill = PatternFill("solid", fgColor="E2F0D9")
    baseline_fill = PatternFill("solid", fgColor="D9E1F2")
    hybrid_fill = PatternFill("solid", fgColor="DDEBF7")
    llm_fill = PatternFill("solid", fgColor="E4DFEC")
    review_fill = PatternFill("solid", fgColor="FCE4D6")
    missing_fill = PatternFill("solid", fgColor="FFF2CC")
    white_font = Font(color="FFFFFF", bold=True)
    header_font = Font(bold=True)
    thin_grey = Side(style="thin", color="B7B7B7")

    groups = [
        ("Record and source", 1, 8, source_fill),
        ("Baseline candidate", 9, 15, baseline_fill),
        ("Hybrid candidate", 16, 24, hybrid_fill),
        ("LLM assessment", 25, 40, llm_fill),
        ("Manual validation", 41, 47, review_fill),
    ]

    for label, start, end, fill in groups:
        sheet.merge_cells(
            start_row=1,
            start_column=start,
            end_row=1,
            end_column=end,
        )
        cell = sheet.cell(row=1, column=start, value=label)
        cell.fill = section_fill
        cell.font = white_font
        cell.alignment = Alignment(horizontal="center")

    field_columns: dict[str, int] = {}

    for column, field in enumerate(DISPLAY_FIELDS, start=1):
        field_columns[field] = column
        cell = sheet.cell(
            row=2,
            column=column,
            value=HEADER_LABELS[field],
        )
        cell.font = header_font
        cell.alignment = Alignment(
            horizontal="center",
            vertical="center",
            wrap_text=True,
        )

        if column <= 8:
            cell.fill = source_fill
        elif column <= 15:
            cell.fill = baseline_fill
        elif column <= 24:
            cell.fill = hybrid_fill
        elif column <= 40:
            cell.fill = llm_fill
        else:
            cell.fill = review_fill

        cell.border = Border(bottom=thin_grey)

    for row_index, source_row in enumerate(rows, start=3):
        for column, field in enumerate(DISPLAY_FIELDS, start=1):
            value = source_row.get(field, "")
            cell = sheet.cell(
                row=row_index,
                column=column,
                value=value,
            )
            cell.alignment = Alignment(
                vertical="top",
                wrap_text=True,
            )

            if field in REVIEW_FIELDS:
                cell.font = Font(color="0000FF")
            else:
                cell.font = Font(color="008000")

    last_row = len(rows) + 2
    add_validations(sheet, last_row, field_columns)

    conclusion_column = get_column_letter(
        field_columns["reviewer_overall_conclusion"]
    )
    sheet.conditional_formatting.add(
        f"{conclusion_column}3:{conclusion_column}{last_row}",
        FormulaRule(
            formula=[f'{conclusion_column}3=""'],
            fill=missing_fill,
        ),
    )

    baseline_gcn_col = get_column_letter(field_columns["baseline_gcn"])
    hybrid_gcn_col = get_column_letter(field_columns["hybrid_gcn"])

    sheet.conditional_formatting.add(
        f"{hybrid_gcn_col}3:{hybrid_gcn_col}{last_row}",
        FormulaRule(
            formula=[
                f"${hybrid_gcn_col}3<>${baseline_gcn_col}3"
            ],
            fill=review_fill,
        ),
    )

    sheet.auto_filter.ref = f"A2:{get_column_letter(len(DISPLAY_FIELDS))}{last_row}"
    sheet.freeze_panes = "I3"
    sheet.row_dimensions[1].height = 22
    sheet.row_dimensions[2].height = 46

    widths = {
        "pzn": 12,
        "product_name": 36,
        "assessment_cohort": 20,
        "operational_tier": 30,
        "source_ingredients": 40,
        "source_declared_strengths": 24,
        "source_dose_forms": 22,
        "source_routes": 20,
        "baseline_top_decision": 31,
        "baseline_gcn": 12,
        "baseline_generic_name": 36,
        "baseline_ingredients": 38,
        "baseline_strength": 20,
        "baseline_dose_form": 24,
        "baseline_route": 20,
        "hybrid_top_decision": 31,
        "hybrid_changed_top": 16,
        "hybrid_gcn": 12,
        "hybrid_generic_name": 36,
        "hybrid_ingredients": 38,
        "hybrid_strength": 20,
        "hybrid_dose_form": 24,
        "hybrid_route": 20,
        "hybrid_origin": 24,
        "llm_review_id": 16,
        "llm_judgement": 29,
        "llm_confidence": 15,
        "llm_requires_human_review": 18,
        "llm_gcn": 14,
        "llm_generic_name": 36,
        "llm_ingredients": 38,
        "llm_strength": 20,
        "llm_dose_form": 24,
        "llm_route": 20,
        "llm_origin": 24,
        "llm_issues": 42,
        "llm_evidence_summary": 70,
        "llm_human_review_reason": 50,
        "llm_alternative_gcns": 20,
        "llm_alternative_details": 60,
        "reviewer_ingredient_check": 32,
        "reviewer_strength_check": 32,
        "reviewer_dose_form_check": 32,
        "reviewer_route_check": 32,
        "reviewer_overall_conclusion": 34,
        "reviewer_confidence": 22,
        "reviewer_notes": 60,
    }

    for field, column in field_columns.items():
        sheet.column_dimensions[
            get_column_letter(column)
        ].width = widths.get(field, 18)


def main() -> int:
    args = parse_args()
    rows = read_csv(args.input)

    if len(rows) != 552:
        raise SystemExit(
            f"Expected 552 input rows, found {len(rows):,}"
        )

    tier_counts = Counter(
        row.get("operational_tier") or "<blank>"
        for row in rows
    )

    workbook = Workbook()
    add_guidance_sheet(workbook, tier_counts)
    write_list_sheet(workbook)

    for sheet_name, tier in TIER_SHEETS:
        tier_rows = [
            row for row in rows
            if row.get("operational_tier") == tier
        ]
        add_review_sheet(workbook, sheet_name, tier_rows)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    workbook.save(args.output)

    print(f"Rows:     {len(rows):,}")
    print(f"Workbook: {args.output}")

    for sheet_name, tier in TIER_SHEETS:
        print(
            f"  {sheet_name}: "
            f"{tier_counts.get(tier, 0):,}"
        )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
