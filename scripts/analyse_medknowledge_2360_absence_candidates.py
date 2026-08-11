#!/usr/bin/env python3

import json
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any


INPUT = Path(
    "output/medknowledge_pack_matching/"
    "medk_2360_full_hierarchy_candidates_refined.jsonl"
)

INDEX = Path(
    "output/medknowledge_index/"
    "medknowledge_gcn_candidate_index.jsonl"
)

OUTPUT = Path(
    "output/medknowledge_pack_matching/"
    "medk_2360_conventional_absence_analysis.jsonl"
)

GROUPED_OUTPUT = Path(
    "output/medknowledge_pack_matching/"
    "medk_2360_conventional_absence_groups.json"
)

SUMMARY = Path(
    "output/medknowledge_pack_matching/"
    "medk_2360_conventional_absence_analysis_summary.json"
)


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    with path.open(encoding="utf-8") as handle:
        return [
            json.loads(line)
            for line in handle
            if line.strip()
        ]


def normalise(value: Any) -> str:
    text = str(value or "").lower().replace("ß", "ss")

    text = "".join(
        character
        for character in unicodedata.normalize("NFKD", text)
        if not unicodedata.combining(character)
    )

    text = re.sub(r"[^a-z0-9]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def normalise_gcn(value: Any) -> str | None:
    if value in (None, ""):
        return None

    try:
        return str(int(value))
    except (TypeError, ValueError):
        text = str(value).strip()
        return text or None


def clinical_signature(
    record: dict[str, Any],
) -> str:
    ingredients = sorted(
        normalise(value)
        for value in (
            record.get("source_ingredient_names") or []
        )
    )

    forms = sorted(
        normalise(value)
        for value in (
            record.get("source_dose_forms") or []
        )
    )

    return json.dumps(
        {
            "ingredients": ingredients,
            "forms": forms,
        },
        sort_keys=True,
        ensure_ascii=False,
    )


def compact_product(
    product: dict[str, Any],
) -> dict[str, Any]:
    return {
        "product_id": product.get("product_id"),
        "product_brand_name": product.get(
            "product_brand_name"
        ),
        "product_label_name": product.get(
            "product_label_name"
        ),
        "brand_medid": product.get("brand_medid"),
        "generic_medid": product.get("generic_medid"),
        "package_description": product.get(
            "package_description"
        ),
        "package_size": product.get("package_size"),
        "package_unit": product.get("package_unit"),
        "package_count": product.get("package_count"),
    }


def main() -> None:
    candidates = [
        record
        for record in load_jsonl(INPUT)
        if record.get("full_hierarchy_candidate_route")
        == (
            "CONVENTIONAL_MEDICINE_TARGET_"
            "ABSENCE_INVESTIGATION"
        )
    ]

    index_by_gcn = {
        normalise_gcn(record.get("gcn_seqno")): record
        for record in load_jsonl(INDEX)
    }

    analysed = []

    for record in candidates:
        hybrid_gcn = normalise_gcn(
            record.get("hybrid_top_gcn")
        )

        medk = (
            index_by_gcn.get(hybrid_gcn)
            if hybrid_gcn
            else None
        )

        products = (
            medk.get("products", [])
            if medk
            else []
        )

        analysed.append({
            **record,
            "clinical_signature": clinical_signature(
                record
            ),
            "hybrid_gcn_in_index": medk is not None,
            "hybrid_gcn_generic_name": (
                medk.get("generic_name")
                if medk
                else None
            ),
            "hybrid_gcn_dose_form": (
                medk.get("dose_form")
                if medk
                else None
            ),
            "hybrid_gcn_route": (
                medk.get("route")
                if medk
                else None
            ),
            "hybrid_gcn_product_count": len(products),
            "hybrid_gcn_products": [
                compact_product(product)
                for product in products
            ],
        })

    with OUTPUT.open("w", encoding="utf-8") as handle:
        for record in analysed:
            handle.write(
                json.dumps(
                    record,
                    ensure_ascii=False,
                )
                + "\n"
            )

    grouped = defaultdict(list)

    for record in analysed:
        grouped[
            record["clinical_signature"]
        ].append(record)

    group_records = []

    for group_number, (
        signature,
        records,
    ) in enumerate(
        sorted(
            grouped.items(),
            key=lambda item: min(
                record.get("product_name") or ""
                for record in item[1]
            ),
        ),
        start=1,
    ):
        gcns = sorted({
            record.get("hybrid_top_gcn")
            for record in records
            if record.get("hybrid_top_gcn")
            not in (None, "")
        })

        group_records.append({
            "group_id": (
                f"ABSENCE-GROUP-{group_number:02d}"
            ),
            "pzn_count": len(records),
            "pzns": [
                record.get("pzn")
                for record in records
            ],
            "product_names": sorted({
                record.get("product_name")
                for record in records
            }),
            "ingredient_names": records[0].get(
                "source_ingredient_names"
            ),
            "dose_forms": records[0].get(
                "source_dose_forms"
            ),
            "hybrid_gcns": gcns,
            "hybrid_candidate_details": [
                {
                    "gcn": gcn,
                    "generic_name": (
                        index_by_gcn.get(
                            normalise_gcn(gcn),
                            {},
                        ).get("generic_name")
                    ),
                    "dose_form": (
                        index_by_gcn.get(
                            normalise_gcn(gcn),
                            {},
                        ).get("dose_form")
                    ),
                    "route": (
                        index_by_gcn.get(
                            normalise_gcn(gcn),
                            {},
                        ).get("route")
                    ),
                    "product_count": len(
                        index_by_gcn.get(
                            normalise_gcn(gcn),
                            {},
                        ).get("products", [])
                    ),
                }
                for gcn in gcns
            ],
        })

    GROUPED_OUTPUT.write_text(
        json.dumps(
            group_records,
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    summary = {
        "pzn_count": len(analysed),
        "distinct_clinical_signature_count": len(
            group_records
        ),
        "hybrid_gcns_found_in_index": sum(
            record["hybrid_gcn_in_index"]
            for record in analysed
        ),
        "records_with_hybrid_gcn_products": sum(
            record["hybrid_gcn_product_count"] > 0
            for record in analysed
        ),
        "hybrid_decision_counts": dict(
            Counter(
                record.get("hybrid_top_decision")
                for record in analysed
            ).most_common()
        ),
        "interpretation": (
            "Distinct clinical signatures approximate separate "
            "generic formulation requirements. Hybrid GCNs are "
            "rejected candidates and must not be treated as accepted "
            "matches without further evidence."
        ),
    }

    SUMMARY.write_text(
        json.dumps(
            summary,
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    print(f"PZNs analysed: {len(analysed):,}")
    print(
        "Distinct clinical signatures:",
        len(group_records),
    )
    print(f"Detailed output: {OUTPUT}")
    print(f"Grouped output: {GROUPED_OUTPUT}")
    print(f"Summary: {SUMMARY}")


if __name__ == "__main__":
    main()
