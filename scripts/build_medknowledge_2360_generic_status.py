#!/usr/bin/env python3

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Any


DEFAULT_RESULTS = Path(
    "output/medknowledge_mapping/assessment/"
    "representative_2360_analysis/"
    "medk_representative_2360_joined_assessment.jsonl"
)

DEFAULT_SOURCE = Path(
    "output/medknowledge_mapping/assessment/"
    "medk_assessment_2360_source_features.jsonl"
)

DEFAULT_INDEX = Path(
    "output/medknowledge_index/"
    "medknowledge_gcn_candidate_index.jsonl"
)

DEFAULT_PACKS = Path(
    "output/medknowledge_pack_matching/"
    "german_source_pack_lookup.jsonl"
)

DEFAULT_OUTPUT = Path(
    "output/medknowledge_pack_matching/"
    "medk_2360_generic_content_status.jsonl"
)

DEFAULT_SUMMARY = Path(
    "output/medknowledge_pack_matching/"
    "medk_2360_generic_content_status_summary.json"
)


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    with path.open(encoding="utf-8") as handle:
        return [
            json.loads(line)
            for line in handle
            if line.strip()
        ]


def normalise_pzn(value: Any) -> str:
    return str(value).strip().zfill(8)


def normalise_gcn(value: Any) -> str | None:
    if value in (None, ""):
        return None

    try:
        return str(int(value))
    except (TypeError, ValueError):
        text = str(value).strip()
        return text or None


def derive_generic_status(
    record: dict[str, Any],
) -> dict[str, Any]:
    tier = record.get("operational_tier")
    llm_judgement = record.get("llm_judgement")

    llm_gcn = normalise_gcn(
        record.get("llm_selected_gcn")
    )
    hybrid_gcn = normalise_gcn(
        record.get("hybrid_top_gcn")
    )

    selected_gcn = None
    selected_source = None

    if tier == "PROVISIONAL_CONFIDENT_NO_LINK":
        generic_status = "NO_GENERIC_TARGET_IDENTIFIED"
        crm_generic_action = "CREATE_OR_REVIEW_GENERIC_CONCEPT"
        confidence = "PROVISIONAL_HIGH"

    elif tier == "PROVISIONAL_STRAIGHT_THROUGH":
        generic_status = "GENERIC_CONCEPT_IDENTIFIED"
        crm_generic_action = "REUSE_EXISTING_GENERIC_CONCEPT"
        confidence = "PROVISIONAL_HIGH"

        if llm_gcn is not None:
            selected_gcn = llm_gcn
            selected_source = "LLM_SELECTED"
        else:
            selected_gcn = hybrid_gcn
            selected_source = "HYBRID_TOP"

    elif tier == "UNVALIDATED_BASELINE_HIGH":
        generic_status = "GENERIC_CONCEPT_PROPOSED_UNVALIDATED"
        crm_generic_action = (
            "VALIDATE_THEN_REUSE_EXISTING_GENERIC_CONCEPT"
        )
        confidence = "UNVALIDATED_HIGH"
        selected_gcn = hybrid_gcn
        selected_source = "HYBRID_TOP"

    elif tier == "REVIEW_LIGHT":
        generic_status = "GENERIC_CONCEPT_LIKELY_REVIEW_LIGHT"
        crm_generic_action = (
            "LIGHT_REVIEW_THEN_REUSE_OR_CREATE"
        )
        confidence = "REVIEW_REQUIRED"

        if llm_gcn is not None:
            selected_gcn = llm_gcn
            selected_source = "LLM_SELECTED"
        else:
            selected_gcn = hybrid_gcn
            selected_source = "HYBRID_TOP"

    elif tier == "SUBSTANTIVE_REVIEW":
        generic_status = (
            "GENERIC_CONCEPT_POSSIBLE_SUBSTANTIVE_REVIEW"
        )
        crm_generic_action = (
            "SUBSTANTIVE_REVIEW_THEN_REUSE_OR_CREATE"
        )
        confidence = "REVIEW_REQUIRED"

        if (
            llm_judgement == "SELECT_CANDIDATE"
            and llm_gcn is not None
        ):
            selected_gcn = llm_gcn
            selected_source = "LLM_SELECTED"
        else:
            selected_gcn = hybrid_gcn
            selected_source = "HYBRID_TOP_PROVISIONAL"

    else:
        generic_status = "GENERIC_STATUS_UNRESOLVED"
        crm_generic_action = "INVESTIGATE_PIPELINE_STATUS"
        confidence = "UNKNOWN"

    return {
        "generic_content_status": generic_status,
        "selected_gcn": selected_gcn,
        "selected_gcn_source": selected_source,
        "generic_confidence": confidence,
        "crm_generic_action": crm_generic_action,
    }


def main() -> None:
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--results",
        type=Path,
        default=DEFAULT_RESULTS,
    )
    parser.add_argument(
        "--source",
        type=Path,
        default=DEFAULT_SOURCE,
    )
    parser.add_argument(
        "--index",
        type=Path,
        default=DEFAULT_INDEX,
    )
    parser.add_argument(
        "--packs",
        type=Path,
        default=DEFAULT_PACKS,
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT,
    )
    parser.add_argument(
        "--summary",
        type=Path,
        default=DEFAULT_SUMMARY,
    )

    args = parser.parse_args()

    results = load_jsonl(args.results)

    source_by_pzn = {
        normalise_pzn(record.get("pzn")): record
        for record in load_jsonl(args.source)
    }

    index_by_gcn = {
        normalise_gcn(record.get("gcn_seqno")): record
        for record in load_jsonl(args.index)
    }

    packs_by_pzn = {
        normalise_pzn(record.get("pzn")): record
        for record in load_jsonl(args.packs)
    }

    output_records = []

    for result in results:
        pzn = normalise_pzn(result.get("pzn"))
        source = source_by_pzn.get(pzn, {})
        derived = derive_generic_status(result)

        selected_gcn = derived["selected_gcn"]
        medk = (
            index_by_gcn.get(selected_gcn)
            if selected_gcn
            else None
        )

        products = (
            medk.get("products", [])
            if medk
            else []
        )

        pack_record = packs_by_pzn.get(pzn)
        source_pack = (
            pack_record.get("source_pack")
            if pack_record
            else None
        )

        output_records.append(
            {
                "pzn": pzn,
                "product_name": result.get(
                    "product_name"
                ),
                "assessment_cohort": result.get(
                    "assessment_cohort"
                ),
                "medicine_category": result.get(
                    "medicine_category"
                ),
                "non_conventional_gate": result.get(
                    "non_conventional_gate"
                ),
                "operational_tier": result.get(
                    "operational_tier"
                ),
                "baseline_top_decision": result.get(
                    "baseline_top_decision"
                ),
                "baseline_top_gcn": normalise_gcn(
                    result.get("baseline_top_gcn")
                ),
                "hybrid_top_decision": result.get(
                    "hybrid_top_decision"
                ),
                "hybrid_top_gcn": normalise_gcn(
                    result.get("hybrid_top_gcn")
                ),
                "llm_judgement": result.get(
                    "llm_judgement"
                ),
                "llm_confidence": result.get(
                    "llm_confidence"
                ),
                "llm_requires_human_review": result.get(
                    "llm_requires_human_review"
                ),
                "llm_selected_gcn": normalise_gcn(
                    result.get("llm_selected_gcn")
                ),
                **derived,
                "selected_gcn_in_index": medk is not None,
                "medk_generic_name": (
                    medk.get("generic_name")
                    if medk
                    else None
                ),
                "medk_dose_form": (
                    medk.get("dose_form")
                    if medk
                    else None
                ),
                "medk_route": (
                    medk.get("route")
                    if medk
                    else None
                ),
                "medk_product_count": len(products),
                "medk_brand_medid_count": (
                    medk.get("brand_medid_count", 0)
                    if medk
                    else 0
                ),
                "german_pack_available": (
                    source_pack is not None
                ),
                "source_pack": source_pack,
                "source_dose_forms": source.get(
                    "dose_forms"
                ),
                "source_routes": source.get(
                    "routes"
                ),
                "source_ingredient_names": source.get(
                    "ingredient_names"
                ),
            }
        )

    args.output.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    with args.output.open(
        "w",
        encoding="utf-8",
    ) as handle:
        for record in output_records:
            handle.write(
                json.dumps(
                    record,
                    ensure_ascii=False,
                )
                + "\n"
            )

    status_counts = Counter(
        record["generic_content_status"]
        for record in output_records
    )

    action_counts = Counter(
        record["crm_generic_action"]
        for record in output_records
    )

    selected_count = sum(
        record["selected_gcn"] is not None
        for record in output_records
    )

    selected_in_index = sum(
        record["selected_gcn_in_index"]
        for record in output_records
    )

    summary = {
        "record_count": len(output_records),
        "generic_content_status_counts": dict(
            status_counts.most_common()
        ),
        "crm_generic_action_counts": dict(
            action_counts.most_common()
        ),
        "records_with_selected_gcn": selected_count,
        "selected_gcns_found_in_index": selected_in_index,
        "records_with_german_pack": sum(
            record["german_pack_available"]
            for record in output_records
        ),
        "interpretation": (
            "Generic statuses are operational pipeline "
            "classifications, not final clinical adjudications."
        ),
    }

    args.summary.write_text(
        json.dumps(
            summary,
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    print(f"Records written: {len(output_records):,}")
    print(f"Output: {args.output}")
    print(f"Summary: {args.summary}")

    print("\nGENERIC CONTENT STATUS")
    for status, count in status_counts.most_common():
        print(f"{count:5d}  {status}")

    print("\nSELECTED GCN COVERAGE")
    print(f"{selected_count:5d}  records with selected GCN")
    print(f"{selected_in_index:5d}  selected GCNs found in index")


if __name__ == "__main__":
    main()
