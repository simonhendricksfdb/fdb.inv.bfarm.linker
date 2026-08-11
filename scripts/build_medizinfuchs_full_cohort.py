from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Any


DEFAULT_INPUT = Path(
    "output/medknowledge_pack_matching/"
    "medk_2360_pack_evidence_cohorts.jsonl"
)

DEFAULT_ROUTING_OUTPUT = Path(
    "output/shop_apotheke_pack_lookup/"
    "medizinfuchs_full_cohort_routing.jsonl"
)

DEFAULT_LOOKUP_OUTPUT = Path(
    "output/shop_apotheke_pack_lookup/"
    "medizinfuchs_full_lookup_input.jsonl"
)

DEFAULT_SUMMARY_OUTPUT = Path(
    "output/shop_apotheke_pack_lookup/"
    "medizinfuchs_full_cohort_summary.json"
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Route MedKnowledge records into deterministic "
            "pack matches or Medizinfuchs lookup cohorts."
        )
    )

    parser.add_argument(
        "--input",
        type=Path,
        default=DEFAULT_INPUT,
    )
    parser.add_argument(
        "--routing-output",
        type=Path,
        default=DEFAULT_ROUTING_OUTPUT,
    )
    parser.add_argument(
        "--lookup-output",
        type=Path,
        default=DEFAULT_LOOKUP_OUTPUT,
    )
    parser.add_argument(
        "--summary-output",
        type=Path,
        default=DEFAULT_SUMMARY_OUTPUT,
    )

    return parser.parse_args()


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    return [
        json.loads(line)
        for line in path.open(encoding="utf-8")
        if line.strip()
    ]


def get_match_status(row: dict[str, Any]) -> str | None:
    match = row.get("bfarm_pack_match") or {}
    return match.get("status")


def route_record(row: dict[str, Any]) -> tuple[str, str]:
    presentation_count = (
        row.get("amice_presentation_count") or 0
    )
    match_status = get_match_status(row)
    evidence_cohort = row.get("pack_evidence_cohort")

    if presentation_count <= 1:
        return (
            "OUT_OF_SCOPE_SINGLE_PRESENTATION",
            "SOLE_OR_SINGLE_AMICE_PRESENTATION",
        )

    if match_status == "UNIQUE_PRESENTATION_MATCH":
        return (
            "ALREADY_RESOLVED_STRUCTURED",
            "UNIQUE_STRUCTURED_PRESENTATION_MATCH",
        )

    if match_status == "AMBIGUOUS_PRESENTATION_MATCH":
        return (
            "MEDIZINFUCHS_LOOKUP_REQUIRED",
            "AMBIGUOUS_STRUCTURED_EVIDENCE",
        )

    if match_status == "PACK_CONFLICT":
        return (
            "MEDIZINFUCHS_LOOKUP_REQUIRED",
            "STRUCTURED_EVIDENCE_CONFLICT",
        )

    if match_status == "PACK_NOT_VALIDATED":
        if evidence_cohort == "DESCRIPTION_EVIDENCE_ONLY":
            return (
                "MEDIZINFUCHS_LOOKUP_REQUIRED",
                "DESCRIPTION_EVIDENCE_NOT_VALIDATED",
            )

        if evidence_cohort == "NO_PZN_SPECIFIC_PACK_EVIDENCE":
            return (
                "MEDIZINFUCHS_LOOKUP_REQUIRED",
                "NO_PZN_SPECIFIC_PACK_EVIDENCE",
            )

        return (
            "MEDIZINFUCHS_LOOKUP_REQUIRED",
            "PACK_NOT_VALIDATED",
        )

    return (
        "ROUTING_REVIEW",
        "UNRECOGNISED_MATCH_STATUS",
    )


def main() -> None:
    args = parse_args()
    rows = load_jsonl(args.input)

    routed_rows: list[dict[str, Any]] = []
    lookup_rows: list[dict[str, Any]] = []

    route_counts: Counter[str] = Counter()
    reason_counts: Counter[str] = Counter()

    for row in rows:
        route, reason = route_record(row)

        routed = {
            **row,
            "medizinfuchs_route": route,
            "medizinfuchs_route_reason": reason,
        }

        routed_rows.append(routed)
        route_counts[route] += 1
        reason_counts[reason] += 1

        if route == "MEDIZINFUCHS_LOOKUP_REQUIRED":
            lookup_rows.append(routed)

    args.routing_output.parent.mkdir(
        parents=True,
        exist_ok=True,
    )
    args.lookup_output.parent.mkdir(
        parents=True,
        exist_ok=True,
    )
    args.summary_output.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    with args.routing_output.open(
        "w",
        encoding="utf-8",
    ) as handle:
        for row in routed_rows:
            handle.write(
                json.dumps(
                    row,
                    ensure_ascii=False,
                )
                + "\n"
            )

    with args.lookup_output.open(
        "w",
        encoding="utf-8",
    ) as handle:
        for row in lookup_rows:
            handle.write(
                json.dumps(
                    row,
                    ensure_ascii=False,
                )
                + "\n"
            )

    summary = {
        "input_record_count": len(rows),
        "multi_presentation_record_count": sum(
            1
            for row in rows
            if (
                row.get("amice_presentation_count")
                or 0
            ) > 1
        ),
        "lookup_required_count": len(lookup_rows),
        "routes": dict(
            sorted(route_counts.items())
        ),
        "route_reasons": dict(
            sorted(reason_counts.items())
        ),
        "routing_output": str(args.routing_output),
        "lookup_output": str(args.lookup_output),
    }

    args.summary_output.write_text(
        json.dumps(
            summary,
            indent=2,
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )

    print(json.dumps(
        summary,
        indent=2,
        ensure_ascii=False,
    ))


if __name__ == "__main__":
    main()
