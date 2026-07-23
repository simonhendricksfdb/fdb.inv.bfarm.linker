from __future__ import annotations

import csv
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


SUPPORTED_FORMATS = {
    "json",
    "csv",
    "both",
}


def _safe_filename(value: Any) -> str:
    text = str(value or "bfarm_results").strip()

    text = re.sub(
        r"[^A-Za-z0-9._-]+",
        "_",
        text,
    )

    return text.strip("._") or "bfarm_results"


def _source_record_index(
    source_records: list[dict[str, Any]],
) -> dict[tuple[Any, str], dict[str, Any]]:
    index: dict[
        tuple[Any, str],
        dict[str, Any],
    ] = {}

    for record in source_records:
        source_row = record.get("source_row")
        pzn = str(record.get("pzn") or "")

        index[(source_row, pzn)] = record

    return index


def _ingredient_text(
    ingredients: list[dict[str, Any]],
) -> str:
    values: list[str] = []

    for ingredient in ingredients:
        name = ingredient.get("name")
        amount = ingredient.get("amount")
        amount_unit = ingredient.get(
            "amount_unit"
        )
        reference_quantity = ingredient.get(
            "reference_quantity"
        )
        reference_unit = ingredient.get(
            "reference_unit"
        )

        parts = [
            str(value)
            for value in (
                name,
                amount,
                amount_unit,
            )
            if value is not None
        ]

        text = " ".join(parts)

        if (
            reference_quantity is not None
            and reference_unit
        ):
            text += (
                f" per {reference_quantity} "
                f"{reference_unit}"
            )

        if text:
            values.append(text)

    return " | ".join(values)


def _join_values(
    values: list[Any],
) -> str:
    return " | ".join(
        str(value)
        for value in values
        if value is not None
        and str(value).strip()
    )


def _csv_boolean(
    value: Any,
) -> str:
    if value is True:
        return "true"

    if value is False:
        return "false"

    return ""


def _csv_row(
    result: dict[str, Any],
    source_record: dict[str, Any],
    *,
    batch_id: str | None = None,
    source_snapshot: str | None = None,
    festbetraege_snapshot: str | None = None,
) -> dict[str, Any]:
    product = result.get("bfarm_product") or {}
    pack_match = (
        result.get("bfarm_pack_match") or {}
    )
    matched_pack = (
        pack_match.get("matched_pack") or {}
    )
    provenance = (
        result.get("bfarm_provenance") or {}
    )

    atc_codes = [
        atc.get("code")
        for atc in product.get(
            "atc_codes",
            [],
        )
        if isinstance(atc, dict)
    ]

    ingredients = [
        ingredient
        for ingredient in product.get(
            "active_ingredients",
            [],
        )
        if isinstance(ingredient, dict)
    ]

    source_pack = source_record.get(
        "source_pack"
    )

    if not isinstance(source_pack, dict):
        source_pack = {}

    source_pack_quantity = (
        source_pack.get("total_quantity")
        if source_pack.get(
            "total_quantity"
        ) is not None
        else source_pack.get("quantity")
    )

    if source_pack_quantity is None:
        source_pack_quantity = (
            source_record.get(
                "source_pack_quantity"
            )
        )

    if source_pack_quantity is None:
        source_pack_quantity = (
            source_record.get(
                "source_pack_size"
            )
        )

    source_pack_unit = (
        source_pack.get("quantity_unit")
        or source_pack.get("unit")
        or source_record.get(
            "source_pack_unit"
        )
    )

    return {
        "batch_id": batch_id,
        "batch_source_snapshot": (
            source_snapshot
        ),
        "festbetraege_snapshot": (
            festbetraege_snapshot
        ),
        "source_row": result.get(
            "source_row"
        ),
        "pzn": result.get("pzn"),
        "source_snapshot": source_record.get(
            "source_snapshot"
        ),
        "source_type": source_record.get(
            "source_type"
        ),
        "rmp_key": source_record.get(
            "rmp_key"
        ),
        "source_form_id": source_record.get(
            "source_form_id"
        ),
        "source_name": source_record.get(
            "source_name"
        ),
        "source_form": source_record.get(
            "source_form"
        ),
        "source_pack_quantity": (
            source_pack_quantity
        ),
        "source_pack_unit": source_pack_unit,
        "source_pack_text": source_record.get(
            "source_pack_text"
        ),
        "lookup_method": result.get(
            "lookup_method"
        ),
        "name_search_term": result.get(
            "name_search_term"
        ),
        "name_search_result_count": result.get(
            "name_search_result_count"
        ),
        "fallback_candidate_index": result.get(
            "fallback_candidate_index"
        ),
        "fallback_candidate_count": result.get(
            "fallback_candidate_count"
        ),
        "fallback_candidate_enrichment_status": (
            result.get(
                "fallback_candidate_enrichment_status"
            )
        ),
        "fallback_candidate_classification": (
            result.get(
                "fallback_candidate_classification"
            )
        ),
        "fallback_unique_product_names": (
            result.get(
                "fallback_unique_product_names"
            )
        ),
        "fallback_unique_dosage_forms": (
            result.get(
                "fallback_unique_dosage_forms"
            )
        ),
        "fallback_unique_approval_numbers": (
            result.get(
                "fallback_unique_approval_numbers"
            )
        ),
        "fallback_unique_licence_holders": (
            result.get(
                "fallback_unique_licence_holders"
            )
        ),
        "status": result.get("status"),
        "enrichment_status": result.get(
            "enrichment_status"
        ),
        "mapping_readiness": result.get(
            "mapping_readiness"
        ),
        "product_mapping_ready": _csv_boolean(
            result.get(
                "product_mapping_ready"
            )
        ),
        "pack_mapping_ready": _csv_boolean(
            result.get(
                "pack_mapping_ready"
            )
        ),
        "review_reason": result.get(
            "review_reason"
        ),
        "match_notes": result.get(
            "match_notes"
        ),
        "bfarm_product_name": product.get(
            "product_name"
        )
        or result.get("drug_name"),
        "bfarm_dosage_form": product.get(
            "dosage_form"
        )
        or result.get("drug_form"),
        "bfarm_route": product.get("route"),
        "bfarm_ingredients": (
            _ingredient_text(ingredients)
        ),
        "bfarm_atc_codes": _join_values(
            atc_codes
        ),
        "bfarm_entry_number": product.get(
            "entry_number"
        )
        or result.get("entry_number"),
        "bfarm_approval_number": (
            product.get("approval_number")
            or result.get("approval_number")
        ),
        "bfarm_licence_holder": (
            result.get("licence_holder")
        ),
        "bfarm_record_version": result.get(
            "version"
        ),
        "bfarm_related_pzns": _join_values(
            product.get("all_pzns", [])
        ),
        "pack_match_status": pack_match.get(
            "status"
        ),
        "matched_bfarm_pack_id": (
            matched_pack.get(
                "bfarm_pack_id"
            )
        ),
        "matched_pack_size_text": (
            matched_pack.get(
                "pack_size_text"
            )
        ),
        "matched_total_quantity": (
            matched_pack.get(
                "total_quantity"
            )
        ),
        "matched_quantity_unit": (
            matched_pack.get(
                "quantity_unit"
            )
        ),
        "matched_inner_container_count": (
            matched_pack.get(
                "inner_container_count"
            )
        ),
        "matched_quantity_per_container": (
            matched_pack.get(
                "quantity_per_inner_container"
            )
        ),
        "matched_container_type": (
            matched_pack.get(
                "inner_container_type"
            )
        ),
        "candidate_pack_ids": _join_values(
            pack_match.get(
                "matching_pack_ids",
                [],
            )
        ),
        "global_document_id": provenance.get(
            "global_document_id"
        )
        or result.get(
            "global_document_id"
        ),
        "document_url": provenance.get(
            "document_url"
        )
        or result.get("document_url"),
        "retrieved_at": provenance.get(
            "retrieved_at"
        ),
    }


def write_result_files(
    *,
    results: list[dict[str, Any]],
    summary: dict[str, Any],
    source_records: list[dict[str, Any]],
    output_directory: Path,
    output_format: str = "both",
    file_prefix: str = "bfarm_enriched",
    workflow_instance_id: str | None = None,
    batch_id: str | None = None,
    source_snapshot: str | None = None,
    festbetraege_snapshot: str | None = None,
) -> dict[str, Any]:
    output_format = str(
        output_format
    ).lower().strip()

    if output_format not in SUPPORTED_FORMATS:
        raise ValueError(
            "output_format must be one of: "
            "json, csv, both."
        )

    output_directory.mkdir(
        parents=True,
        exist_ok=True,
    )

    generated_at = datetime.now(
        timezone.utc
    )

    timestamp = generated_at.strftime(
        "%Y%m%dT%H%M%SZ"
    )

    suffix = (
        _safe_filename(workflow_instance_id)
        if workflow_instance_id
        else timestamp
    )

    base_name = (
        f"{_safe_filename(file_prefix)}_"
        f"{suffix}"
    )

    files: list[dict[str, Any]] = []

    source_index = _source_record_index(
        source_records
    )

    if output_format in {"json", "both"}:
        json_path = (
            output_directory
            / f"{base_name}.json"
        )

        json_payload = {
            "generated_at": (
                generated_at.isoformat()
            ),
            "workflow_instance_id": (
                workflow_instance_id
            ),
            "batch_id": batch_id,
            "source_snapshot": source_snapshot,
            "festbetraege_snapshot": (
                festbetraege_snapshot
            ),
            "source_records": source_records,
            "results": results,
            "summary": summary,
        }

        json_path.write_text(
            json.dumps(
                json_payload,
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )

        files.append(
            {
                "format": "json",
                "path": str(
                    json_path.resolve()
                ),
                "size_bytes": (
                    json_path.stat().st_size
                ),
            }
        )

    if output_format in {"csv", "both"}:
        csv_path = (
            output_directory
            / f"{base_name}.csv"
        )

        rows: list[dict[str, Any]] = []

        for result in results:
            source_key = (
                result.get("source_row"),
                str(result.get("pzn") or ""),
            )

            source_record = source_index.get(
                source_key,
                {},
            )

            fallback_candidates = result.get(
                "name_fallback_candidates"
            )

            if (
                isinstance(
                    fallback_candidates,
                    list,
                )
                and fallback_candidates
            ):
                candidate_count = len(
                    fallback_candidates
                )

                for candidate in fallback_candidates:
                    if not isinstance(
                        candidate,
                        dict,
                    ):
                        continue

                    candidate_result = {
                        **result,
                        **candidate,
                        "source_row": result.get(
                            "source_row"
                        ),
                        "pzn": result.get("pzn"),
                        "status": result.get(
                            "status"
                        ),
                        "enrichment_status": (
                            result.get(
                                "enrichment_status"
                            )
                        ),
                        "mapping_readiness": (
                            result.get(
                                "mapping_readiness"
                            )
                        ),
                        "product_mapping_ready": (
                            result.get(
                                "product_mapping_ready"
                            )
                        ),
                        "pack_mapping_ready": (
                            result.get(
                                "pack_mapping_ready"
                            )
                        ),
                        "review_reason": result.get(
                            "review_reason"
                        ),
                        "match_notes": result.get(
                            "match_notes"
                        ),
                        "lookup_method": result.get(
                            "lookup_method"
                        ),
                        "name_search_term": (
                            result.get(
                                "name_search_term"
                            )
                        ),
                        "name_search_result_count": (
                            result.get(
                                "name_search_result_count"
                            )
                        ),
                        "fallback_candidate_index": (
                            candidate.get(
                                "candidate_index"
                            )
                        ),
                        "fallback_candidate_count": (
                            candidate_count
                        ),
                        "fallback_candidate_enrichment_status": (
                            candidate.get(
                                "enrichment_status"
                            )
                        ),
                        "fallback_candidate_classification": (
                            result.get(
                                "fallback_candidate_classification"
                            )
                        ),
                        "fallback_unique_product_names": (
                            (
                                result.get(
                                    "fallback_candidate_summary"
                                )
                                or {}
                            ).get(
                                "unique_product_names"
                            )
                        ),
                        "fallback_unique_dosage_forms": (
                            (
                                result.get(
                                    "fallback_candidate_summary"
                                )
                                or {}
                            ).get(
                                "unique_dosage_forms"
                            )
                        ),
                        "fallback_unique_approval_numbers": (
                            (
                                result.get(
                                    "fallback_candidate_summary"
                                )
                                or {}
                            ).get(
                                "unique_approval_numbers"
                            )
                        ),
                        "fallback_unique_licence_holders": (
                            (
                                result.get(
                                    "fallback_candidate_summary"
                                )
                                or {}
                            ).get(
                                "unique_licence_holders"
                            )
                        ),
                    }

                    rows.append(
                        _csv_row(
                            candidate_result,
                            source_record,
                            batch_id=batch_id,
                            source_snapshot=(
                                source_snapshot
                            ),
                            festbetraege_snapshot=(
                                festbetraege_snapshot
                            ),
                        )
                    )

                continue

            rows.append(
                _csv_row(
                    result,
                    source_record,
                    batch_id=batch_id,
                    source_snapshot=(
                        source_snapshot
                    ),
                    festbetraege_snapshot=(
                        festbetraege_snapshot
                    ),
                )
            )

        if rows:
            fieldnames = list(rows[0].keys())
        else:
            fieldnames = [
                "source_row",
                "pzn",
                "status",
            ]

        with csv_path.open(
            "w",
            encoding="utf-8-sig",
            newline="",
        ) as csv_file:
            writer = csv.DictWriter(
                csv_file,
                fieldnames=fieldnames,
                extrasaction="ignore",
            )

            writer.writeheader()
            writer.writerows(rows)

        files.append(
            {
                "format": "csv",
                "path": str(
                    csv_path.resolve()
                ),
                "size_bytes": (
                    csv_path.stat().st_size
                ),
            }
        )

    return {
        "write_status": "WRITTEN",
        "output_format": output_format,
        "record_count": len(results),
        "batch_id": batch_id,
        "source_snapshot": source_snapshot,
        "festbetraege_snapshot": (
            festbetraege_snapshot
        ),
        "output_directory": str(
            output_directory.resolve()
        ),
        "files": files,
    }
