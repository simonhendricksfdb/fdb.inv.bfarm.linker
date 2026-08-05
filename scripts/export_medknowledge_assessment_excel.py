#!/usr/bin/env python3
"""Convert MedKnowledge assessment JSONL output into a reviewable Excel workbook."""

from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Iterable

from openpyxl import Workbook
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter


DECISION_ORDER = [
    "HIGH_CONFIDENCE_CANDIDATE",
    "REVIEW_REQUIRED",
    "REVIEW_MISSING_OR_PARTIAL_STRENGTH",
    "REVIEW_MULTIPART_FORMULATION",
    "REVIEW_COMPLEX_FORMULATION",
    "LOW_PLAUSIBILITY",
    "NO_PLAUSIBLE_MATCH",
]

REVIEW_DECISIONS = {
    "REVIEW_REQUIRED",
    "REVIEW_MISSING_OR_PARTIAL_STRENGTH",
    "REVIEW_MULTIPART_FORMULATION",
    "REVIEW_COMPLEX_FORMULATION",
    "LOW_PLAUSIBILITY",
    "NO_PLAUSIBLE_MATCH",
}

HEADER_FILL = PatternFill("solid", fgColor="1F4E78")
SUBHEADER_FILL = PatternFill("solid", fgColor="D9EAF7")
CAUTION_FILL = PatternFill("solid", fgColor="FCE4D6")
ERROR_FILL = PatternFill("solid", fgColor="F4CCCC")
GOOD_FILL = PatternFill("solid", fgColor="D9EAD3")
TEAL_FILL = PatternFill("solid", fgColor="DDEBF7")
STATIC_FONT = Font(color="666666")
IMPORTED_FONT = Font(color="008000")
WHITE_BOLD_FONT = Font(color="FFFFFF", bold=True)
BOLD_FONT = Font(bold=True)
THIN_GREY = Side(style="thin", color="D9E1F2")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Create an Excel review workbook from MedKnowledge assessment JSONL."
    )
    parser.add_argument(
        "--source",
        default=(
            "output/medknowledge_mapping/assessment/analysis/"
            "medk_assessment_2360_rescored_with_cohort.jsonl"
        ),
        help="Input cohort-labelled rescored JSONL.",
    )
    parser.add_argument(
        "--output",
        default=(
            "output/medknowledge_mapping/assessment/analysis/"
            "medk_assessment_2360_review.xlsx"
        ),
        help="Output XLSX path.",
    )
    parser.add_argument(
        "--low-margin-threshold",
        type=float,
        default=0.05,
        help="Add high-confidence records below this margin to the review queue.",
    )
    return parser.parse_args()


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    with path.open(encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            if not line.strip():
                continue
            try:
                value = json.loads(line)
            except json.JSONDecodeError as exc:
                raise SystemExit(f"Invalid JSON on line {line_number}: {exc}") from exc
            if not isinstance(value, dict):
                raise SystemExit(f"Line {line_number} is not a JSON object.")
            records.append(value)
    if not records:
        raise SystemExit(f"No records found in {path}")
    return records


def json_text(value: Any) -> str:
    if value in (None, [], {}):
        return ""
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def join_values(value: Any) -> str:
    if value in (None, [], {}):
        return ""
    if isinstance(value, list):
        return " | ".join(str(item) for item in value)
    return str(value)


def get_candidate(record: dict[str, Any], rank: int) -> dict[str, Any]:
    candidates = record.get("candidates") or []
    index = rank - 1
    if 0 <= index < len(candidates) and isinstance(candidates[index], dict):
        return candidates[index]
    return {}


def score_margin(record: dict[str, Any]) -> float | None:
    candidates = record.get("candidates") or []
    if not candidates:
        return None
    first = candidates[0].get("overall_score")
    second = candidates[1].get("overall_score") if len(candidates) > 1 else None
    if isinstance(first, (int, float)) and isinstance(second, (int, float)):
        return round(float(first) - float(second), 6)
    return None


def top_changed(record: dict[str, Any]) -> bool:
    return record.get("original_top_gcn") != record.get("rescored_top_gcn")


def candidate_row(record: dict[str, Any], candidate: dict[str, Any], rank: int) -> list[Any]:
    ingredient_evidence = candidate.get("ingredient_evidence") or {}
    strength_evidence = candidate.get("strength_evidence") or {}
    form_evidence = candidate.get("form_evidence") or {}
    route_evidence = candidate.get("route_evidence") or {}

    return [
        record.get("pzn"),
        record.get("assessment_cohort"),
        record.get("product_name"),
        record.get("top_decision"),
        rank,
        candidate.get("gcn_seqno"),
        join_values(candidate.get("generic_medids")),
        candidate.get("generic_name"),
        join_values(candidate.get("names")),
        candidate.get("dose_form"),
        candidate.get("route"),
        candidate.get("strength_text"),
        join_values(candidate.get("ingredient_names")),
        candidate.get("ingredient_count"),
        join_values(candidate.get("retrieval_routes")),
        candidate.get("preliminary_retrieval_score"),
        candidate.get("overall_score"),
        candidate.get("decision"),
        candidate.get("name_score"),
        candidate.get("adjusted_name_score"),
        candidate.get("name_evidence_status"),
        candidate.get("matched_target_name"),
        candidate.get("ingredient_score"),
        candidate.get("ingredient_source_coverage"),
        candidate.get("ingredient_target_coverage"),
        ingredient_evidence.get("status"),
        ingredient_evidence.get("score"),
        ingredient_evidence.get("source_coverage"),
        ingredient_evidence.get("target_coverage"),
        strength_evidence.get("status"),
        strength_evidence.get("score"),
        strength_evidence.get("selected_channel"),
        form_evidence.get("status"),
        form_evidence.get("score"),
        form_evidence.get("target_family"),
        route_evidence.get("status"),
        route_evidence.get("score"),
        join_values(candidate.get("hard_conflicts")),
        join_values(candidate.get("comparison_limitations")),
        candidate.get("manual_review_required"),
        candidate.get("manual_review_reason"),
        candidate.get("non_conventional_gate"),
        candidate.get("product_count"),
        json_text(candidate.get("strengths")),
        json_text(candidate.get("ingredient_matches")),
    ]


def record_row(record: dict[str, Any]) -> list[Any]:
    top = get_candidate(record, 1)
    second = get_candidate(record, 2)
    top_ing = top.get("ingredient_evidence") or {}
    top_strength = top.get("strength_evidence") or {}
    top_form = top.get("form_evidence") or {}
    top_route = top.get("route_evidence") or {}

    return [
        record.get("pzn"),
        record.get("assessment_cohort"),
        record.get("product_name"),
        join_values(record.get("ingredient_names")),
        record.get("ingredient_count"),
        join_values(record.get("dose_forms")),
        join_values(record.get("routes")),
        json_text(record.get("declared_strengths")),
        record.get("review_primary_bucket"),
        join_values(record.get("review_categories")),
        record.get("candidate_count_before_limit"),
        record.get("original_top_gcn"),
        record.get("rescored_top_gcn"),
        top_changed(record),
        record.get("top_decision"),
        record.get("record_decision_reason"),
        record.get("non_conventional_gate"),
        top.get("generic_name"),
        top.get("gcn_seqno"),
        join_values(top.get("generic_medids")),
        top.get("dose_form"),
        top.get("route"),
        top.get("strength_text"),
        join_values(top.get("ingredient_names")),
        top.get("preliminary_retrieval_score"),
        top.get("overall_score"),
        second.get("overall_score"),
        score_margin(record),
        top.get("decision"),
        top.get("name_evidence_status"),
        top_ing.get("status"),
        top_strength.get("status"),
        top_form.get("status"),
        top_route.get("status"),
        join_values(top.get("hard_conflicts")),
        join_values(top.get("comparison_limitations")),
        top.get("manual_review_required"),
        top.get("manual_review_reason"),
    ]


def apply_header(ws, row: int, headers: Iterable[str]) -> None:
    for column, header in enumerate(headers, start=1):
        cell = ws.cell(row=row, column=column, value=header)
        cell.fill = HEADER_FILL
        cell.font = WHITE_BOLD_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = Border(bottom=THIN_GREY)
    ws.row_dimensions[row].height = 32


def style_data_sheet(ws, freeze: str, auto_filter: str, widths: dict[int, float]) -> None:
    ws.freeze_panes = freeze
    ws.auto_filter.ref = auto_filter
    ws.sheet_view.showGridLines = False
    for column, width in widths.items():
        ws.column_dimensions[get_column_letter(column)].width = width
    for row in ws.iter_rows(min_row=2):
        for cell in row:
            cell.font = IMPORTED_FONT
            cell.alignment = Alignment(vertical="top", wrap_text=False)


def add_summary_sheet(wb: Workbook, records: list[dict[str, Any]], source: Path) -> None:
    ws = wb.active
    ws.title = "Summary"
    ws.sheet_view.showGridLines = False
    ws.column_dimensions["A"].width = 40
    ws.column_dimensions["B"].width = 18
    ws.column_dimensions["C"].width = 18
    ws.column_dimensions["D"].width = 18

    ws["A1"] = "MedKnowledge Matching Assessment"
    ws["A1"].font = Font(size=16, bold=True, color="FFFFFF")
    ws["A1"].fill = HEADER_FILL
    ws.merge_cells("A1:D1")

    ws["A3"] = "Source file"
    ws["B3"] = str(source)
    ws["A4"] = "Records"
    ws["B4"] = len(records)
    ws["A5"] = "Unique PZNs"
    ws["B5"] = len({r.get("pzn") for r in records})
    ws["A6"] = "Top candidate changed"
    ws["B6"] = sum(top_changed(r) for r in records)
    ws["C6"] = f"=B6/B4"
    ws["C6"].number_format = "0.0%"

    for cell in ("A3", "A4", "A5", "A6"):
        ws[cell].font = BOLD_FONT
        ws[cell].fill = SUBHEADER_FILL

    decision_counts = Counter(r.get("top_decision") for r in records)
    cohorts: dict[str, Counter[str]] = defaultdict(Counter)
    for record in records:
        cohorts[str(record.get("assessment_cohort") or "UNKNOWN")][
            str(record.get("top_decision") or "")
        ] += 1

    start = 9
    ws.cell(start, 1, "Overall decision distribution")
    ws.cell(start, 1).font = BOLD_FONT
    ws.cell(start, 1).fill = TEAL_FILL

    headers = ["Decision", "Records", "Percentage"]
    apply_header(ws, start + 1, headers)

    ordered = DECISION_ORDER + sorted(
        set(decision_counts) - set(DECISION_ORDER) - {None, ""}
    )
    row = start + 2
    for decision in ordered:
        if not decision:
            continue
        count = decision_counts.get(decision, 0)
        if count == 0:
            continue
        ws.cell(row, 1, decision)
        ws.cell(row, 2, count)
        ws.cell(row, 3, f"=B{row}/$B$4")
        ws.cell(row, 3).number_format = "0.0%"
        row += 1

    row += 2
    ws.cell(row, 1, "Decision distribution by cohort")
    ws.cell(row, 1).font = BOLD_FONT
    ws.cell(row, 1).fill = TEAL_FILL
    row += 1

    cohort_names = sorted(cohorts)
    cohort_headers = ["Decision"]
    for cohort in cohort_names:
        cohort_headers.extend([f"{cohort} records", f"{cohort} %"])
    apply_header(ws, row, cohort_headers)

    cohort_totals = Counter(str(r.get("assessment_cohort") or "UNKNOWN") for r in records)
    row += 1
    for decision in ordered:
        if not decision:
            continue
        if sum(cohorts[c].get(decision, 0) for c in cohort_names) == 0:
            continue
        ws.cell(row, 1, decision)
        column = 2
        for cohort in cohort_names:
            count = cohorts[cohort].get(decision, 0)
            ws.cell(row, column, count)
            ws.cell(row, column + 1, count / cohort_totals[cohort] if cohort_totals[cohort] else 0)
            ws.cell(row, column + 1).number_format = "0.0%"
            column += 2
        row += 1

    for summary_row in ws.iter_rows(min_row=3):
        for cell in summary_row:
            if cell.row not in (start + 1,) and cell.value is not None:
                cell.alignment = Alignment(vertical="top", wrap_text=True)


def add_records_sheet(wb: Workbook, records: list[dict[str, Any]]) -> None:
    ws = wb.create_sheet("Records")
    headers = [
        "PZN", "Assessment cohort", "Source product name", "Source ingredients",
        "Source ingredient count", "Source dose forms", "Source routes",
        "Declared strengths (JSON)", "Review primary bucket", "Review categories",
        "Candidate count before limit", "Original top GCN", "Rescored top GCN",
        "Top candidate changed", "Top decision", "Decision reason",
        "Record non-conventional gate", "Top generic name", "Top GCN",
        "Top MEDIDs", "Top dose form", "Top route", "Top strength text",
        "Top ingredients", "Preliminary retrieval score", "Top overall score",
        "Second overall score", "Score margin", "Top candidate decision",
        "Name evidence status", "Ingredient evidence status",
        "Strength evidence status", "Form evidence status", "Route evidence status",
        "Hard conflicts", "Comparison limitations", "Manual review required",
        "Manual review reason",
    ]
    apply_header(ws, 1, headers)
    for record in records:
        ws.append(record_row(record))

    style_data_sheet(
        ws,
        freeze="A2",
        auto_filter=f"A1:{get_column_letter(len(headers))}{ws.max_row}",
        widths={
            1: 12, 2: 22, 3: 42, 4: 42, 5: 16, 6: 24, 7: 20, 8: 38,
            9: 24, 10: 35, 11: 18, 12: 16, 13: 16, 14: 18, 15: 34,
            16: 42, 17: 18, 18: 34, 19: 14, 20: 20, 21: 22, 22: 16,
            23: 24, 24: 36, 25: 18, 26: 16, 27: 16, 28: 14, 29: 24,
            30: 22, 31: 24, 32: 24, 33: 22, 34: 22, 35: 35, 36: 38,
            37: 20, 38: 34,
        },
    )

    for row in range(2, ws.max_row + 1):
        for column in (25, 26, 27, 28):
            ws.cell(row, column).number_format = "0.0000"

    decision_col = 15
    decision_letter = get_column_letter(decision_col)
    ws.conditional_formatting.add(
        f"{decision_letter}2:{decision_letter}{ws.max_row}",
        FormulaRule(
            formula=[f'${decision_letter}2="HIGH_CONFIDENCE_CANDIDATE"'],
            fill=GOOD_FILL,
        ),
    )
    ws.conditional_formatting.add(
        f"{decision_letter}2:{decision_letter}{ws.max_row}",
        FormulaRule(
            formula=[f'LEFT(${decision_letter}2,7)="REVIEW_"'],
            fill=CAUTION_FILL,
        ),
    )
    ws.conditional_formatting.add(
        f"{decision_letter}2:{decision_letter}{ws.max_row}",
        FormulaRule(
            formula=[
                f'OR(${decision_letter}2="LOW_PLAUSIBILITY",'
                f'${decision_letter}2="NO_PLAUSIBLE_MATCH")'
            ],
            fill=ERROR_FILL,
        ),
    )


def add_candidates_sheet(wb: Workbook, records: list[dict[str, Any]]) -> None:
    ws = wb.create_sheet("Candidates")
    headers = [
        "PZN", "Assessment cohort", "Source product name", "Record top decision",
        "Candidate rank", "GCN", "Generic MEDIDs", "Generic name", "Candidate names",
        "Dose form", "Route", "Strength text", "Ingredient names",
        "Ingredient count", "Retrieval routes", "Preliminary retrieval score",
        "Overall score", "Candidate decision", "Name score", "Adjusted name score",
        "Name evidence status", "Matched target name", "Ingredient retrieval score",
        "Ingredient source coverage", "Ingredient target coverage",
        "Ingredient evidence status", "Ingredient evidence score",
        "Ingredient evidence source coverage", "Ingredient evidence target coverage",
        "Strength evidence status", "Strength evidence score", "Strength channel",
        "Form evidence status", "Form evidence score", "Target form family",
        "Route evidence status", "Route evidence score", "Hard conflicts",
        "Comparison limitations", "Manual review required", "Manual review reason",
        "Non-conventional gate", "Product count", "Strengths (JSON)",
        "Ingredient matches (JSON)",
    ]
    apply_header(ws, 1, headers)

    for record in records:
        for rank, candidate in enumerate(record.get("candidates") or [], start=1):
            ws.append(candidate_row(record, candidate, rank))

    style_data_sheet(
        ws,
        freeze="A2",
        auto_filter=f"A1:{get_column_letter(len(headers))}{ws.max_row}",
        widths={
            1: 12, 2: 22, 3: 42, 4: 32, 5: 14, 6: 12, 7: 20, 8: 34,
            9: 42, 10: 22, 11: 16, 12: 24, 13: 38, 14: 16, 15: 34,
            16: 18, 17: 14, 18: 25, 19: 14, 20: 18, 21: 22, 22: 30,
            23: 18, 24: 18, 25: 18, 26: 24, 27: 18, 28: 18, 29: 18,
            30: 24, 31: 18, 32: 34, 33: 22, 34: 16, 35: 22, 36: 22,
            37: 16, 38: 38, 39: 38, 40: 20, 41: 34, 42: 18, 43: 14,
            44: 44, 45: 60,
        },
    )

    for row in range(2, ws.max_row + 1):
        for column in (16, 17, 19, 20, 23, 24, 25, 27, 28, 29, 31, 34, 37):
            ws.cell(row, column).number_format = "0.0000"


def add_review_queue_sheet(
    wb: Workbook,
    records: list[dict[str, Any]],
    low_margin_threshold: float,
) -> None:
    ws = wb.create_sheet("Review Queue")
    headers = [
        "Review priority", "Review trigger", "PZN", "Assessment cohort",
        "Source product name", "Source ingredients", "Top decision",
        "Decision reason", "Top GCN", "Top generic name", "Top overall score",
        "Second overall score", "Score margin", "Top candidate changed",
        "Hard conflicts", "Comparison limitations",
    ]
    apply_header(ws, 1, headers)

    queue: list[list[Any]] = []
    for record in records:
        top = get_candidate(record, 1)
        second = get_candidate(record, 2)
        decision = record.get("top_decision")
        margin = score_margin(record)

        triggers: list[str] = []
        if decision in REVIEW_DECISIONS:
            triggers.append(str(decision))
        if (
            decision == "HIGH_CONFIDENCE_CANDIDATE"
            and margin is not None
            and margin < low_margin_threshold
        ):
            triggers.append(f"HIGH_CONFIDENCE_LOW_MARGIN_LT_{low_margin_threshold:g}")
        if top_changed(record):
            triggers.append("TOP_CANDIDATE_CHANGED")

        if not triggers:
            continue

        if decision == "HIGH_CONFIDENCE_CANDIDATE":
            priority = "2 - Check"
        elif decision in {
            "REVIEW_COMPLEX_FORMULATION",
            "REVIEW_MULTIPART_FORMULATION",
            "REVIEW_MISSING_OR_PARTIAL_STRENGTH",
            "REVIEW_REQUIRED",
        }:
            priority = "1 - Review"
        else:
            priority = "3 - Triage"

        queue.append([
            priority,
            " | ".join(triggers),
            record.get("pzn"),
            record.get("assessment_cohort"),
            record.get("product_name"),
            join_values(record.get("ingredient_names")),
            decision,
            record.get("record_decision_reason"),
            top.get("gcn_seqno"),
            top.get("generic_name"),
            top.get("overall_score"),
            second.get("overall_score"),
            margin,
            top_changed(record),
            join_values(top.get("hard_conflicts")),
            join_values(top.get("comparison_limitations")),
        ])

    queue.sort(key=lambda row: (row[0], row[12] if row[12] is not None else 999, row[2] or ""))
    for row in queue:
        ws.append(row)

    style_data_sheet(
        ws,
        freeze="A2",
        auto_filter=f"A1:{get_column_letter(len(headers))}{ws.max_row}",
        widths={
            1: 16, 2: 52, 3: 12, 4: 22, 5: 42, 6: 42, 7: 34, 8: 45,
            9: 14, 10: 34, 11: 16, 12: 16, 13: 14, 14: 18, 15: 38, 16: 38,
        },
    )

    for row in range(2, ws.max_row + 1):
        for column in (11, 12, 13):
            ws.cell(row, column).number_format = "0.0000"


def main() -> int:
    args = parse_args()
    source = Path(args.source)
    output = Path(args.output)

    if not source.exists():
        raise SystemExit(f"Source file does not exist: {source}")

    records = load_jsonl(source)

    wb = Workbook()
    add_summary_sheet(wb, records, source)
    add_records_sheet(wb, records)
    add_candidates_sheet(wb, records)
    add_review_queue_sheet(wb, records, args.low_margin_threshold)

    output.parent.mkdir(parents=True, exist_ok=True)
    wb.save(output)

    print(f"Source records: {len(records)}")
    print(f"Candidate rows: {sum(len(r.get('candidates') or []) for r in records)}")
    print(f"Workbook: {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
