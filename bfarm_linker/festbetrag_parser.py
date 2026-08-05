from __future__ import annotations

import html
import re
from collections import Counter
from pathlib import Path
from typing import Any


PZN_PATTERN = re.compile(r"^\d{8}$")

NUMBER_PATTERN = re.compile(
    r"[-+]?"
    r"(?:\d{1,3}(?:\.\d{3})+|\d+)"
    r"(?:,\d+)?"
)

HTML_TAG_PATTERN = re.compile(r"<[^>]+>")
BR_PATTERN = re.compile(
    r"<br\s*/?>",
    re.IGNORECASE,
)

STUFE_PATTERN = re.compile(
    r"^\*\*Stufe:\*\*\s*(\d+)\s*$",
    re.MULTILINE,
)

SNAPSHOT_PATTERN = re.compile(
    r"^\*\*Stand:\*\*\s*"
    r"(\d{2})\.(\d{2})\.(\d{4})\s*$",
    re.MULTILINE,
)

RECORD_COUNT_PATTERN = re.compile(
    r"^\*\*Pack-level records:\*\*\s*"
    r"([\d.,\s]+)\s*$",
    re.MULTILINE,
)

PDF_PAGES_PATTERN = re.compile(
    r"^\*\*Source PDF pages:\*\*\s*(.+?)\s*$",
    re.MULTILINE,
)

EXPECTED_HEADERS = [
    "Wirkstoff",
    "Wirkstoffmenge",
    "w",
    "Packungsgröße",
    "Form",
    "Preis",
    "Festbetrag",
    "Differenz",
    "Arzneimittelname",
    "PZN",
    "PDF page",
]


def clean_cell(value: str) -> str:
    text = html.unescape(value)
    text = BR_PATTERN.sub(" ", text)
    text = HTML_TAG_PATTERN.sub("", text)

    return " ".join(text.split())


def parse_german_number(
    value: str,
) -> int | float | None:
    """
    Parse a German-formatted number.

    Examples:
        1.000   -> 1000
        2.500   -> 2500
        4,6     -> 4.6
        -0,14   -> -0.14
    """

    match = NUMBER_PATTERN.search(
        clean_cell(value)
    )

    if match is None:
        return None

    normalised = (
        match.group(0)
        .replace(".", "")
        .replace(",", ".")
    )

    number = float(normalised)

    if number.is_integer():
        return int(number)

    return number


def parse_integer_count(
    value: str,
) -> int:
    """
    Parse an integer count containing optional thousands
    separators, for example 1,069 or 1.069.
    """

    digits = re.sub(r"[^0-9]", "", value)

    if not digits:
        raise ValueError(
            f"Could not parse integer count: {value!r}"
        )

    return int(digits)


def split_markdown_row(
    line: str,
) -> list[str]:
    stripped = line.strip()

    if not stripped.startswith("|"):
        return []

    if stripped.endswith("|"):
        stripped = stripped[1:-1]
    else:
        stripped = stripped[1:]

    return [
        clean_cell(cell)
        for cell in stripped.split("|")
    ]


def _required_match(
    pattern: re.Pattern[str],
    text: str,
    *,
    field_name: str,
    source_path: Path,
) -> re.Match[str]:
    match = pattern.search(text)

    if match is None:
        raise ValueError(
            f"Missing {field_name} in {source_path}"
        )

    return match


def _extract_title(
    text: str,
    source_path: Path,
) -> str:
    for line in text.splitlines():
        stripped = line.strip()

        if stripped.startswith("# "):
            return stripped[2:].strip()

    raise ValueError(
        f"Missing group title in {source_path}"
    )


def parse_festbetrag_group_file(
    path: Path,
    *,
    root_directory: Path,
) -> tuple[
    list[dict[str, Any]],
    dict[str, Any],
]:
    text = path.read_text(
        encoding="utf-8",
        errors="strict",
    )

    group_name = _extract_title(
        text,
        path,
    )

    stufe_match = _required_match(
        STUFE_PATTERN,
        text,
        field_name="Stufe",
        source_path=path,
    )

    snapshot_match = _required_match(
        SNAPSHOT_PATTERN,
        text,
        field_name="Stand",
        source_path=path,
    )

    record_count_match = _required_match(
        RECORD_COUNT_PATTERN,
        text,
        field_name="Pack-level records",
        source_path=path,
    )

    pdf_pages_match = _required_match(
        PDF_PAGES_PATTERN,
        text,
        field_name="Source PDF pages",
        source_path=path,
    )

    stufe = int(stufe_match.group(1))

    snapshot_date = (
        f"{snapshot_match.group(3)}"
        f"{snapshot_match.group(2)}"
        f"{snapshot_match.group(1)}"
    )

    declared_record_count = parse_integer_count(
        record_count_match.group(1)
    )

    expected_parent = f"stufe-{stufe}"

    if path.parent.name != expected_parent:
        raise ValueError(
            f"Stufe metadata and directory disagree "
            f"for {path}: metadata={stufe}, "
            f"directory={path.parent.name}"
        )

    lines = text.splitlines()
    header_line_number: int | None = None

    for line_number, line in enumerate(
        lines,
        start=1,
    ):
        cells = split_markdown_row(line)

        if cells == EXPECTED_HEADERS:
            header_line_number = line_number
            break

    if header_line_number is None:
        raise ValueError(
            f"Expected table header not found in {path}"
        )

    relative_path = str(
        path.relative_to(root_directory)
    )

    records: list[dict[str, Any]] = []

    for line_number, line in enumerate(
        lines,
        start=1,
    ):
        if line_number <= header_line_number:
            continue

        cells = split_markdown_row(line)

        if len(cells) != len(EXPECTED_HEADERS):
            continue

        pzn = cells[9]

        if not PZN_PATTERN.fullmatch(pzn):
            continue

        records.append(
            {
                "source_type": "FESTBETRAEGE",
                "source_snapshot": snapshot_date,
                "source_file": relative_path,
                "source_line": line_number,
                "stufe": stufe,
                "fixed_amount_group": group_name,
                "source_pdf_pages": (
                    pdf_pages_match.group(1).strip()
                ),
                "active_substance": cells[0],
                "active_substance_amount_raw": (
                    cells[1]
                ),
                "active_substance_amount_value": (
                    parse_german_number(cells[1])
                ),
                "comparison_value_raw": cells[2],
                "comparison_value": (
                    parse_german_number(cells[2])
                ),
                "pack_size_raw": cells[3],
                "pack_size_value": (
                    parse_german_number(cells[3])
                ),
                "dosage_form_code": cells[4],
                "price_raw": cells[5],
                "price_value": (
                    parse_german_number(cells[5])
                ),
                "fixed_amount_raw": cells[6],
                "fixed_amount_value": (
                    parse_german_number(cells[6])
                ),
                "difference_raw": cells[7],
                "difference_value": (
                    parse_german_number(cells[7])
                ),
                "product_name": cells[8],
                "pzn": pzn,
                "pdf_page_raw": cells[10],
                "pdf_page": (
                    parse_german_number(cells[10])
                ),
            }
        )

    if len(records) != declared_record_count:
        raise ValueError(
            f"Record-count mismatch for {path}: "
            f"metadata={declared_record_count}, "
            f"parsed={len(records)}"
        )

    file_summary = {
        "source_file": relative_path,
        "source_snapshot": snapshot_date,
        "stufe": stufe,
        "fixed_amount_group": group_name,
        "source_pdf_pages": (
            pdf_pages_match.group(1).strip()
        ),
        "declared_record_count": (
            declared_record_count
        ),
        "parsed_record_count": len(records),
    }

    return records, file_summary


def parse_festbetraege_directory(
    root_directory: Path,
) -> tuple[
    list[dict[str, Any]],
    list[dict[str, Any]],
]:
    if not root_directory.is_dir():
        raise ValueError(
            f"Directory not found: {root_directory}"
        )

    group_files = sorted(
        path
        for path in root_directory.rglob("*.md")
        if path.name.lower()
        not in {
            "readme.md",
            "index.md",
        }
    )

    if not group_files:
        raise ValueError(
            f"No group Markdown files found in "
            f"{root_directory}"
        )

    all_records: list[dict[str, Any]] = []
    file_summaries: list[dict[str, Any]] = []

    for path in group_files:
        records, summary = (
            parse_festbetrag_group_file(
                path,
                root_directory=root_directory,
            )
        )

        all_records.extend(records)
        file_summaries.append(summary)

    snapshots = {
        summary["source_snapshot"]
        for summary in file_summaries
    }

    if len(snapshots) != 1:
        raise ValueError(
            "More than one Festbeträge snapshot "
            f"was found: {sorted(snapshots)}"
        )

    return all_records, file_summaries


def build_quality_report(
    records: list[dict[str, Any]],
    file_summaries: list[dict[str, Any]],
    *,
    source_directory: Path,
) -> dict[str, Any]:
    pzn_counts = Counter(
        record["pzn"]
        for record in records
    )

    duplicate_pzns = sorted(
        pzn
        for pzn, count in pzn_counts.items()
        if count > 1
    )

    record_counts_by_stufe = Counter(
        record["stufe"]
        for record in records
    )

    file_counts_by_stufe = Counter(
        summary["stufe"]
        for summary in file_summaries
    )

    snapshots = sorted(
        {
            summary["source_snapshot"]
            for summary in file_summaries
        }
    )

    return {
        "source_directory": str(
            source_directory.resolve()
        ),
        "source_snapshot": (
            snapshots[0]
            if len(snapshots) == 1
            else None
        ),
        "group_file_count": len(
            file_summaries
        ),
        "record_count": len(records),
        "unique_pzn_count": len(pzn_counts),
        "duplicate_pzn_count": len(
            duplicate_pzns
        ),
        "duplicate_pzn_examples": (
            duplicate_pzns[:20]
        ),
        "missing_pack_size_count": sum(
            record["pack_size_value"] is None
            for record in records
        ),
        "missing_dosage_form_code_count": sum(
            not record["dosage_form_code"]
            for record in records
        ),
        "group_file_counts_by_stufe": {
            str(stufe): count
            for stufe, count in sorted(
                file_counts_by_stufe.items()
            )
        },
        "record_counts_by_stufe": {
            str(stufe): count
            for stufe, count in sorted(
                record_counts_by_stufe.items()
            )
        },
        "declared_record_total": sum(
            summary["declared_record_count"]
            for summary in file_summaries
        ),
    }
