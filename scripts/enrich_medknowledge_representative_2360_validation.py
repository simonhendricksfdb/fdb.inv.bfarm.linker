#!/usr/bin/env python3
"""Enrich the 2,360 validation sample with human-readable candidate details."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any


DEFAULT_SAMPLE = Path(
    "output/medknowledge_mapping/assessment/"
    "representative_2360_validation/"
    "medk_representative_2360_validation_sample.jsonl"
)

DEFAULT_HYBRID = Path(
    "output/medknowledge_mapping/assessment/vector_retrieval/"
    "representative_2360/hybrid/"
    "medk_representative_2360_hybrid_rescored.jsonl"
)

DEFAULT_LLM_RESULTS = Path(
    "output/medknowledge_mapping/assessment/llm_review/"
    "representative_2360/final_1530_results/"
    "medk_representative_1530_final_results.jsonl"
)

DEFAULT_OUTPUT_DIR = Path(
    "output/medknowledge_mapping/assessment/"
    "representative_2360_validation/enriched"
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--sample",
        type=Path,
        default=DEFAULT_SAMPLE,
    )
    parser.add_argument(
        "--hybrid",
        type=Path,
        default=DEFAULT_HYBRID,
    )
    parser.add_argument(
        "--llm-results",
        type=Path,
        default=DEFAULT_LLM_RESULTS,
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
    )

    return parser.parse_args()


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    rows = []

    with path.open(encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            if not line.strip():
                continue

            try:
                row = json.loads(line)
            except json.JSONDecodeError as exc:
                raise SystemExit(
                    f"{path}: invalid JSON on line "
                    f"{line_number}: {exc}"
                ) from exc

            if not isinstance(row, dict):
                raise SystemExit(
                    f"{path}: line {line_number} "
                    "is not a JSON object"
                )

            rows.append(row)

    return rows


def index_unique(
    rows: list[dict[str, Any]],
    key: str,
    label: str,
) -> dict[str, dict[str, Any]]:
    output = {}

    for row in rows:
        value = str(row.get(key) or "").strip()

        if not value:
            raise SystemExit(
                f"{label}: row missing {key}"
            )

        if value in output:
            raise SystemExit(
                f"{label}: duplicate {key} {value}"
            )

        output[value] = row

    return output


def normalise_gcn(value: Any) -> str | None:
    if value is None:
        return None

    text = str(value).strip()

    if not text:
        return None

    return text


def join_values(values: Any) -> str:
    if not isinstance(values, list):
        return ""

    return " | ".join(
        str(value)
        for value in values
        if value is not None and str(value).strip()
    )


def evidence_status(
    candidate: dict[str, Any] | None,
    field: str,
) -> str:
    if not candidate:
        return ""

    evidence = candidate.get(field)

    if not isinstance(evidence, dict):
        return ""

    return str(evidence.get("status") or "")


def candidate_by_gcn(
    source_record: dict[str, Any],
    gcn: Any,
) -> dict[str, Any] | None:
    target = normalise_gcn(gcn)

    if target is None:
        return None

    for candidate in source_record.get("candidates") or []:
        if normalise_gcn(
            candidate.get("gcn_seqno")
        ) == target:
            return candidate

    return None


def candidate_fields(
    prefix: str,
    candidate: dict[str, Any] | None,
) -> dict[str, Any]:
    if not candidate:
        return {
            f"{prefix}_candidate_found": False,
            f"{prefix}_gcn": "",
            f"{prefix}_generic_name": "",
            f"{prefix}_names": "",
            f"{prefix}_ingredients": "",
            f"{prefix}_strength": "",
            f"{prefix}_dose_form": "",
            f"{prefix}_route": "",
            f"{prefix}_origin": "",
            f"{prefix}_decision": "",
            f"{prefix}_overall_score": "",
            f"{prefix}_ingredient_evidence": "",
            f"{prefix}_strength_evidence": "",
            f"{prefix}_form_evidence": "",
            f"{prefix}_route_evidence": "",
            f"{prefix}_hard_conflicts": "",
            f"{prefix}_comparison_limitations": "",
            f"{prefix}_vector_rank": "",
            f"{prefix}_vector_similarity": "",
        }

    return {
        f"{prefix}_candidate_found": True,
        f"{prefix}_gcn": candidate.get("gcn_seqno"),
        f"{prefix}_generic_name": candidate.get(
            "generic_name"
        ) or "",
        f"{prefix}_names": join_values(
            candidate.get("names")
        ),
        f"{prefix}_ingredients": join_values(
            candidate.get("ingredient_names")
        ),
        f"{prefix}_strength": (
            candidate.get("strength_text") or ""
        ),
        f"{prefix}_dose_form": (
            candidate.get("dose_form") or ""
        ),
        f"{prefix}_route": (
            candidate.get("route") or ""
        ),
        f"{prefix}_origin": (
            candidate.get("candidate_origin") or ""
        ),
        f"{prefix}_decision": (
            candidate.get("decision") or ""
        ),
        f"{prefix}_overall_score": (
            candidate.get("overall_score")
            if candidate.get("overall_score") is not None
            else ""
        ),
        f"{prefix}_ingredient_evidence": evidence_status(
            candidate,
            "ingredient_evidence",
        ),
        f"{prefix}_strength_evidence": evidence_status(
            candidate,
            "strength_evidence",
        ),
        f"{prefix}_form_evidence": evidence_status(
            candidate,
            "form_evidence",
        ),
        f"{prefix}_route_evidence": evidence_status(
            candidate,
            "route_evidence",
        ),
        f"{prefix}_hard_conflicts": join_values(
            candidate.get("hard_conflicts")
        ),
        f"{prefix}_comparison_limitations": join_values(
            candidate.get("comparison_limitations")
        ),
        f"{prefix}_vector_rank": (
            candidate.get("vector_rank")
            if candidate.get("vector_rank") is not None
            else ""
        ),
        f"{prefix}_vector_similarity": (
            candidate.get("vector_similarity")
            if candidate.get("vector_similarity") is not None
            else ""
        ),
    }


def llm_alternatives(
    llm_result: dict[str, Any] | None,
    source_record: dict[str, Any],
) -> tuple[str, str]:
    if not llm_result:
        return "", ""

    response = llm_result.get("response") or {}
    alternative_ids = (
        response.get(
            "acceptable_alternative_candidate_ids"
        )
        or []
    )

    if not alternative_ids:
        return "", ""

    candidate_key = {
        str(candidate.get("candidate_id")): candidate
        for candidate in (
            llm_result.get("raw_response", {})
            .get("candidate_key", [])
            if isinstance(
                llm_result.get("raw_response"),
                dict,
            )
            else []
        )
        if isinstance(candidate, dict)
    }

    # Candidate IDs are resolved more reliably using the hidden candidate
    # mapping already reflected in the selected GCN. For alternatives, use
    # the final response IDs if GCNs are not locally available.
    descriptions = []
    gcns = []

    for candidate_id in alternative_ids:
        details = candidate_key.get(str(candidate_id))

        if details:
            gcn = details.get("gcn_seqno")

            if gcn is not None:
                gcns.append(str(gcn))

                candidate = candidate_by_gcn(
                    source_record,
                    gcn,
                )

                if candidate:
                    descriptions.append(
                        f"{gcn}: "
                        f"{candidate.get('generic_name') or ''} | "
                        f"{join_values(candidate.get('ingredient_names'))} | "
                        f"{candidate.get('strength_text') or ''} | "
                        f"{candidate.get('dose_form') or ''} | "
                        f"{candidate.get('route') or ''}"
                    )
                    continue

        descriptions.append(str(candidate_id))

    return (
        " | ".join(gcns),
        " || ".join(descriptions),
    )


def main() -> int:
    args = parse_args()

    sample_rows = load_jsonl(args.sample)
    hybrid_rows = load_jsonl(args.hybrid)
    llm_rows = load_jsonl(args.llm_results)

    if len(sample_rows) != 552:
        raise SystemExit(
            f"Expected 552 sample rows, found "
            f"{len(sample_rows):,}"
        )

    hybrid_by_pzn = index_unique(
        hybrid_rows,
        "pzn",
        "hybrid",
    )

    llm_by_pzn = index_unique(
        llm_rows,
        "pzn",
        "LLM results",
    )

    enriched = []

    for sample in sample_rows:
        pzn = str(sample["pzn"])
        source = hybrid_by_pzn.get(pzn)

        if source is None:
            raise SystemExit(
                f"PZN missing from hybrid source: {pzn}"
            )

        llm = llm_by_pzn.get(pzn)

        baseline_candidate = candidate_by_gcn(
            source,
            sample.get("baseline_top_gcn"),
        )

        hybrid_candidate = candidate_by_gcn(
            source,
            sample.get("hybrid_top_gcn"),
        )

        llm_candidate = candidate_by_gcn(
            source,
            sample.get("llm_selected_gcn"),
        )

        alternative_gcns, alternative_details = (
            llm_alternatives(
                llm,
                source,
            )
        )

        row = {
            "pzn": pzn,
            "product_name": source.get("product_name"),
            "assessment_cohort": sample.get(
                "assessment_cohort"
            ),
            "operational_tier": sample.get(
                "operational_tier"
            ),
            "source_ingredients": join_values(
                source.get("ingredient_names")
                or source.get("ingredients")
            ),
            "source_declared_strengths": join_values(
                source.get("declared_strengths")
            ),
            "source_dose_forms": join_values(
                source.get("dose_forms")
            ),
            "source_routes": join_values(
                source.get("routes")
            ),
            "baseline_top_decision": sample.get(
                "baseline_top_decision"
            ),
            "hybrid_top_decision": sample.get(
                "hybrid_top_decision"
            ),
            "hybrid_changed_top": sample.get(
                "hybrid_changed_top"
            ),
            "llm_review_id": sample.get(
                "llm_review_id"
            ),
            "llm_judgement": sample.get(
                "llm_judgement"
            ),
            "llm_confidence": sample.get(
                "llm_confidence"
            ),
            "llm_requires_human_review": sample.get(
                "llm_requires_human_review"
            ),
            "llm_issues": join_values(
                llm.get("issues")
                if llm
                else []
            ),
            "llm_evidence_summary": (
                (llm.get("response") or {}).get(
                    "evidence_summary"
                )
                if llm
                else ""
            ),
            "llm_human_review_reason": (
                (llm.get("response") or {}).get(
                    "human_review_reason"
                )
                if llm
                else ""
            ),
            "llm_alternative_gcns": alternative_gcns,
            "llm_alternative_details": (
                alternative_details
            ),
            "validation_sample_stratum": sample.get(
                "validation_sample_stratum"
            ),
        }

        row.update(
            candidate_fields(
                "baseline",
                baseline_candidate,
            )
        )

        row.update(
            candidate_fields(
                "hybrid",
                hybrid_candidate,
            )
        )

        row.update(
            candidate_fields(
                "llm",
                llm_candidate,
            )
        )

        row.update({
            "reviewer_ingredient_check": "",
            "reviewer_strength_check": "",
            "reviewer_dose_form_check": "",
            "reviewer_route_check": "",
            "reviewer_overall_conclusion": "",
            "reviewer_confidence": "",
            "reviewer_notes": "",
        })

        enriched.append(row)

    args.output_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    jsonl_path = (
        args.output_dir
        / "medk_representative_2360_validation_enriched.jsonl"
    )

    csv_path = (
        args.output_dir
        / "medk_representative_2360_validation_enriched.csv"
    )

    with jsonl_path.open(
        "w",
        encoding="utf-8",
    ) as handle:
        for row in enriched:
            handle.write(
                json.dumps(
                    row,
                    ensure_ascii=False,
                    separators=(",", ":"),
                )
                + "\n"
            )

    fieldnames = list(enriched[0].keys())

    with csv_path.open(
        "w",
        encoding="utf-8-sig",
        newline="",
    ) as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=fieldnames,
        )
        writer.writeheader()
        writer.writerows(enriched)

    missing_baseline = sum(
        not row["baseline_candidate_found"]
        for row in enriched
    )

    missing_hybrid = sum(
        not row["hybrid_candidate_found"]
        for row in enriched
    )

    selected_llm_rows = [
        row for row in enriched
        if row["llm_judgement"] == "SELECT_CANDIDATE"
    ]

    missing_llm_selected = sum(
        not row["llm_candidate_found"]
        for row in selected_llm_rows
    )

    print(f"Sample rows:                {len(enriched):,}")
    print(
        f"Missing baseline candidate: {missing_baseline:,}"
    )
    print(
        f"Missing hybrid candidate:   {missing_hybrid:,}"
    )
    print(
        "Selected LLM rows:          "
        f"{len(selected_llm_rows):,}"
    )
    print(
        "Missing selected LLM candidate: "
        f"{missing_llm_selected:,}"
    )
    print(f"\nJSONL: {jsonl_path}")
    print(f"CSV:   {csv_path}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
