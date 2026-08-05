from __future__ import annotations

import argparse
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Iterable


MISSING_TEXT_VALUES = {
    "",
    "information nicht vorhanden",
    "nicht vorhanden",
    "none",
    "n/a",
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Build frequency-ranked German terminology inventories "
            "from completed BfArM enrichment outputs."
        )
    )

    parser.add_argument(
        "--manifest",
        type=Path,
        required=True,
        help=(
            "JSONL Orkes submission manifest identifying the "
            "completed enrichment workflows."
        ),
    )

    parser.add_argument(
        "--output-dir",
        type=Path,
        required=True,
    )

    parser.add_argument(
        "--orkes-output-dir",
        type=Path,
        default=Path("output/orkes"),
    )

    return parser.parse_args()


def clean_text(value: Any) -> str:
    return " ".join(
        str(value or "").strip().split()
    )


def usable_text(value: Any) -> str | None:
    text = clean_text(value)

    if text.casefold() in MISSING_TEXT_VALUES:
        return None

    return text or None


def split_route_terms(value: Any) -> list[str]:
    """
    Split compound BfArM route values while preserving each
    individual German route designation.
    """

    text = usable_text(value)

    if text is None:
        return []

    return [
        item.strip()
        for item in text.split(";")
        if item.strip()
    ]


def iter_results(
    payload: dict[str, Any],
) -> Iterable[tuple[str, dict[str, Any]]]:
    """
    Yield exact-PZN results and enriched name-fallback candidates.

    The first tuple value records the enrichment route.
    """

    for result in payload.get("results", []):
        if not isinstance(result, dict):
            continue

        product = result.get("bfarm_product")

        if isinstance(product, dict):
            yield "EXACT_PZN", result

        candidates = result.get(
            "name_fallback_candidates",
            [],
        )

        if not isinstance(candidates, list):
            continue

        for candidate in candidates:
            if not isinstance(candidate, dict):
                continue

            candidate_product = candidate.get(
                "bfarm_product"
            )

            if isinstance(candidate_product, dict):
                yield "NAME_FALLBACK", candidate


class Inventory:
    def __init__(self) -> None:
        self.counts: Counter[str] = Counter()
        self.pzns: dict[str, set[str]] = defaultdict(set)
        self.product_names: dict[str, set[str]] = defaultdict(set)
        self.lookup_methods: dict[str, Counter[str]] = defaultdict(
            Counter
        )

    def add(
        self,
        term: Any,
        *,
        pzn: Any,
        product_name: Any,
        lookup_method: str,
    ) -> None:
        cleaned_term = usable_text(term)

        if cleaned_term is None:
            return

        self.counts[cleaned_term] += 1

        cleaned_pzn = usable_text(pzn)

        if cleaned_pzn:
            self.pzns[cleaned_term].add(
                cleaned_pzn
            )

        cleaned_product_name = usable_text(
            product_name
        )

        if cleaned_product_name:
            self.product_names[
                cleaned_term
            ].add(cleaned_product_name)

        self.lookup_methods[cleaned_term][
            lookup_method
        ] += 1

    def rows(self) -> list[dict[str, Any]]:
        values = []

        for term, count in self.counts.most_common():
            examples = sorted(
                self.product_names[term]
            )[:5]

            example_pzns = sorted(
                self.pzns[term]
            )[:10]

            methods = self.lookup_methods[term]

            values.append(
                {
                    "german_term": term,
                    "occurrence_count": count,
                    "unique_pzn_count": len(
                        self.pzns[term]
                    ),
                    "exact_pzn_occurrences": methods[
                        "EXACT_PZN"
                    ],
                    "name_fallback_occurrences": methods[
                        "NAME_FALLBACK"
                    ],
                    "example_pzns": " | ".join(
                        example_pzns
                    ),
                    "example_products": " | ".join(
                        examples
                    ),
                    "canonical_english_term": "",
                    "terminology_system": "",
                    "terminology_code": "",
                    "mapping_status": "UNMAPPED",
                    "mapping_notes": "",
                }
            )

        return values


def write_inventory(
    path: Path,
    inventory: Inventory,
) -> None:
    rows = inventory.rows()

    fieldnames = [
        "german_term",
        "occurrence_count",
        "unique_pzn_count",
        "exact_pzn_occurrences",
        "name_fallback_occurrences",
        "example_pzns",
        "example_products",
        "canonical_english_term",
        "terminology_system",
        "terminology_code",
        "mapping_status",
        "mapping_notes",
    ]

    with path.open(
        "w",
        encoding="utf-8",
        newline="",
    ) as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=fieldnames,
        )

        writer.writeheader()
        writer.writerows(rows)


def main() -> int:
    args = parse_args()

    args.output_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    entries = [
        json.loads(line)
        for line in args.manifest.read_text(
            encoding="utf-8"
        ).splitlines()
        if line.strip()
    ]

    source_forms = Inventory()
    bfarm_forms = Inventory()
    bfarm_routes = Inventory()
    ingredient_terms = Inventory()
    strength_units = Inventory()
    pack_units = Inventory()

    output_count = 0
    source_result_count = 0
    enriched_record_count = 0
    exact_count = 0
    fallback_candidate_count = 0
    missing_outputs = []

    for entry in entries:
        workflow_id = (
            entry.get("workflow_id")
            or entry.get("workflow_instance_id")
        )

        if not workflow_id:
            continue

        path = (
            args.orkes_output_dir
            / f"bfarm_enriched_{workflow_id}.json"
        )

        if not path.exists():
            missing_outputs.append(
                str(path)
            )
            continue

        payload = json.loads(
            path.read_text(encoding="utf-8")
        )

        output_count += 1

        for source_record in payload.get(
            "source_records",
            [],
        ):
            if not isinstance(source_record, dict):
                continue

            source_forms.add(
                source_record.get("source_form"),
                pzn=source_record.get("pzn"),
                product_name=source_record.get(
                    "source_name"
                ),
                lookup_method="SOURCE_DSV",
            )

        source_result_count += len(
            payload.get("results", [])
        )

        for lookup_method, result in iter_results(
            payload
        ):
            enriched_record_count += 1

            if lookup_method == "EXACT_PZN":
                exact_count += 1
            else:
                fallback_candidate_count += 1

            product = result.get(
                "bfarm_product",
                {},
            )

            pzn = result.get("pzn")

            product_name = (
                product.get("product_name")
                or result.get("drug_name")
            )

            bfarm_forms.add(
                product.get("dosage_form"),
                pzn=pzn,
                product_name=product_name,
                lookup_method=lookup_method,
            )

            routes = product.get(
                "routes",
                [],
            )

            if not isinstance(routes, list):
                routes = []

            if not routes:
                route = product.get("route")

                if route:
                    routes = [route]

            for route in routes:
                for route_term in split_route_terms(
                    route
                ):
                    bfarm_routes.add(
                        route_term,
                        pzn=pzn,
                        product_name=product_name,
                        lookup_method=lookup_method,
                    )

            active_ingredients = product.get(
                "active_ingredients",
                [],
            )

            if not isinstance(
                active_ingredients,
                list,
            ):
                active_ingredients = []

            for ingredient in active_ingredients:
                if not isinstance(ingredient, dict):
                    continue

                ingredient_terms.add(
                    ingredient.get("name"),
                    pzn=pzn,
                    product_name=product_name,
                    lookup_method=lookup_method,
                )

                strength_units.add(
                    ingredient.get("amount_unit"),
                    pzn=pzn,
                    product_name=product_name,
                    lookup_method=lookup_method,
                )

                strength_units.add(
                    ingredient.get("reference_unit"),
                    pzn=pzn,
                    product_name=product_name,
                    lookup_method=lookup_method,
                )

            parts = product.get(
                "pharmaceutical_parts",
                [],
            )

            if not isinstance(parts, list):
                parts = []

            for part in parts:
                if not isinstance(part, dict):
                    continue

                bfarm_forms.add(
                    part.get("dosage_form"),
                    pzn=pzn,
                    product_name=product_name,
                    lookup_method=lookup_method,
                )

                for route_term in split_route_terms(
                    part.get("route")
                ):
                    bfarm_routes.add(
                        route_term,
                        pzn=pzn,
                        product_name=product_name,
                        lookup_method=lookup_method,
                    )

                strength_units.add(
                    part.get("reference_unit"),
                    pzn=pzn,
                    product_name=product_name,
                    lookup_method=lookup_method,
                )

            presentations = result.get(
                "bfarm_pack_presentations",
                [],
            )

            if not isinstance(
                presentations,
                list,
            ):
                presentations = []

            for presentation in presentations:
                if not isinstance(
                    presentation,
                    dict,
                ):
                    continue

                pack_units.add(
                    presentation.get(
                        "quantity_unit"
                    ),
                    pzn=pzn,
                    product_name=product_name,
                    lookup_method=lookup_method,
                )

                pack_units.add(
                    presentation.get(
                        "inner_quantity_unit"
                    ),
                    pzn=pzn,
                    product_name=product_name,
                    lookup_method=lookup_method,
                )

    inventories = {
        "german_source_forms.csv": source_forms,
        "bfarm_dosage_forms.csv": bfarm_forms,
        "bfarm_routes.csv": bfarm_routes,
        "bfarm_ingredient_terms.csv": ingredient_terms,
        "bfarm_strength_units.csv": strength_units,
        "bfarm_pack_units.csv": pack_units,
    }

    for filename, inventory in inventories.items():
        write_inventory(
            args.output_dir / filename,
            inventory,
        )

    summary = {
        "manifest_entries": len(entries),
        "outputs_found": output_count,
        "missing_output_count": len(
            missing_outputs
        ),
        "source_result_count": source_result_count,
        "enriched_records_examined": enriched_record_count,
        "exact_pzn_records_examined": exact_count,
        "fallback_candidates_examined": (
            fallback_candidate_count
        ),
        "unique_source_forms": len(
            source_forms.counts
        ),
        "unique_bfarm_dosage_forms": len(
            bfarm_forms.counts
        ),
        "unique_bfarm_routes": len(
            bfarm_routes.counts
        ),
        "unique_bfarm_ingredient_terms": len(
            ingredient_terms.counts
        ),
        "unique_bfarm_strength_units": len(
            strength_units.counts
        ),
        "unique_bfarm_pack_units": len(
            pack_units.counts
        ),
        "missing_outputs": missing_outputs,
    }

    (
        args.output_dir
        / "terminology_inventory_summary.json"
    ).write_text(
        json.dumps(
            summary,
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    print(
        f"Manifest entries:             "
        f"{len(entries):,}"
    )
    print(
        f"Outputs found:                "
        f"{output_count:,}"
    )
    print(
        f"Source results:               "
        f"{source_result_count:,}"
    )
    print(
        f"Enriched records examined:    "
        f"{enriched_record_count:,}"
    )
    print(
        f"Exact-PZN records:            "
        f"{exact_count:,}"
    )
    print(
        f"Fallback candidates:          "
        f"{fallback_candidate_count:,}"
    )
    print()
    print(
        f"Unique source forms:          "
        f"{len(source_forms.counts):,}"
    )
    print(
        f"Unique BfArM dosage forms:    "
        f"{len(bfarm_forms.counts):,}"
    )
    print(
        f"Unique BfArM routes:          "
        f"{len(bfarm_routes.counts):,}"
    )
    print(
        f"Unique ingredient terms:      "
        f"{len(ingredient_terms.counts):,}"
    )
    print(
        f"Unique strength units:        "
        f"{len(strength_units.counts):,}"
    )
    print(
        f"Unique pack units:            "
        f"{len(pack_units.counts):,}"
    )
    print(
        f"Output directory:             "
        f"{args.output_dir}"
    )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
