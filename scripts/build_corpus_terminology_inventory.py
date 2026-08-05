from __future__ import annotations

import argparse
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Iterable


MISSING_VALUES = {
    "",
    "information nicht vorhanden",
    "nicht vorhanden",
    "none",
    "n/a",
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Build terminology inventories from a consolidated "
            "BfArM development corpus."
        )
    )
    parser.add_argument(
        "--corpus",
        type=Path,
        required=True,
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        required=True,
    )
    return parser.parse_args()


def clean_text(value: Any) -> str:
    return " ".join(str(value or "").strip().split())


def usable_text(value: Any) -> str | None:
    text = clean_text(value)

    if text.casefold() in MISSING_VALUES:
        return None

    return text or None


def split_routes(value: Any) -> list[str]:
    text = usable_text(value)

    if text is None:
        return []

    return [
        item.strip()
        for item in text.split(";")
        if item.strip()
    ]


class Inventory:
    def __init__(self) -> None:
        self.counts: Counter[str] = Counter()
        self.pzns: dict[str, set[str]] = defaultdict(set)
        self.products: dict[str, set[str]] = defaultdict(set)
        self.methods: dict[str, Counter[str]] = defaultdict(Counter)

    def add(
        self,
        term: Any,
        *,
        pzn: Any,
        product_name: Any,
        lookup_method: str,
    ) -> None:
        cleaned = usable_text(term)

        if cleaned is None:
            return

        self.counts[cleaned] += 1

        cleaned_pzn = usable_text(pzn)

        if cleaned_pzn:
            self.pzns[cleaned].add(cleaned_pzn)

        cleaned_product = usable_text(product_name)

        if cleaned_product:
            self.products[cleaned].add(cleaned_product)

        self.methods[cleaned][lookup_method] += 1

    def rows(self) -> list[dict[str, Any]]:
        rows = []

        for term, count in self.counts.most_common():
            rows.append(
                {
                    "german_term": term,
                    "occurrence_count": count,
                    "unique_pzn_count": len(self.pzns[term]),
                    "exact_pzn_occurrences": self.methods[term][
                        "EXACT_PZN"
                    ],
                    "name_fallback_occurrences": self.methods[term][
                        "NAME_FALLBACK"
                    ],
                    "example_pzns": " | ".join(
                        sorted(self.pzns[term])[:10]
                    ),
                    "example_products": " | ".join(
                        sorted(self.products[term])[:5]
                    ),
                    "canonical_english_term": "",
                    "terminology_system": "",
                    "terminology_code": "",
                    "mapping_status": "UNMAPPED",
                    "mapping_notes": "",
                }
            )

        return rows


def iter_products(
    result: dict[str, Any],
) -> Iterable[tuple[str, dict[str, Any], str]]:
    product = result.get("bfarm_product")

    if isinstance(product, dict):
        yield (
            "EXACT_PZN",
            result,
            str(result.get("pzn", "")).strip(),
        )

    candidates = result.get(
        "name_fallback_candidates",
        [],
    )

    if not isinstance(candidates, list):
        return

    source_pzn = str(result.get("pzn", "")).strip()

    for candidate in candidates:
        if (
            isinstance(candidate, dict)
            and isinstance(
                candidate.get("bfarm_product"),
                dict,
            )
        ):
            yield (
                "NAME_FALLBACK",
                candidate,
                source_pzn,
            )


def write_inventory(
    path: Path,
    inventory: Inventory,
) -> None:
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
        writer.writerows(inventory.rows())


def main() -> int:
    args = parse_args()

    records = [
        json.loads(line)
        for line in args.corpus.read_text(
            encoding="utf-8"
        ).splitlines()
        if line.strip()
    ]

    dosage_forms = Inventory()
    routes = Inventory()
    ingredients = Inventory()
    strength_units = Inventory()
    pack_units = Inventory()

    exact_products = 0
    fallback_candidates = 0

    for result in records:
        for lookup_method, item, source_pzn in iter_products(result):
            if lookup_method == "EXACT_PZN":
                exact_products += 1
            else:
                fallback_candidates += 1

            product = item["bfarm_product"]

            product_name = (
                product.get("product_name")
                or item.get("drug_name")
            )

            dosage_forms.add(
                product.get("dosage_form"),
                pzn=source_pzn,
                product_name=product_name,
                lookup_method=lookup_method,
            )

            routes_value = product.get("routes", [])

            if not isinstance(routes_value, list):
                routes_value = []

            if not routes_value and product.get("route"):
                routes_value = [product["route"]]

            for route in routes_value:
                for route_term in split_routes(route):
                    routes.add(
                        route_term,
                        pzn=source_pzn,
                        product_name=product_name,
                        lookup_method=lookup_method,
                    )

            active_ingredients = product.get(
                "active_ingredients",
                [],
            )

            if not isinstance(active_ingredients, list):
                active_ingredients = []

            for ingredient in active_ingredients:
                if not isinstance(ingredient, dict):
                    continue

                ingredients.add(
                    ingredient.get("name"),
                    pzn=source_pzn,
                    product_name=product_name,
                    lookup_method=lookup_method,
                )

                strength_units.add(
                    ingredient.get("amount_unit"),
                    pzn=source_pzn,
                    product_name=product_name,
                    lookup_method=lookup_method,
                )

                strength_units.add(
                    ingredient.get("reference_unit"),
                    pzn=source_pzn,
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

                dosage_forms.add(
                    part.get("dosage_form"),
                    pzn=source_pzn,
                    product_name=product_name,
                    lookup_method=lookup_method,
                )

                for route_term in split_routes(
                    part.get("route")
                ):
                    routes.add(
                        route_term,
                        pzn=source_pzn,
                        product_name=product_name,
                        lookup_method=lookup_method,
                    )

                strength_units.add(
                    part.get("reference_unit"),
                    pzn=source_pzn,
                    product_name=product_name,
                    lookup_method=lookup_method,
                )

            presentations = item.get(
                "bfarm_pack_presentations",
                [],
            )

            if not isinstance(presentations, list):
                presentations = []

            for presentation in presentations:
                if not isinstance(presentation, dict):
                    continue

                pack_units.add(
                    presentation.get("quantity_unit"),
                    pzn=source_pzn,
                    product_name=product_name,
                    lookup_method=lookup_method,
                )

                pack_units.add(
                    presentation.get("inner_quantity_unit"),
                    pzn=source_pzn,
                    product_name=product_name,
                    lookup_method=lookup_method,
                )

    args.output_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    inventories = {
        "bfarm_dosage_forms.csv": dosage_forms,
        "bfarm_routes.csv": routes,
        "bfarm_ingredient_terms.csv": ingredients,
        "bfarm_strength_units.csv": strength_units,
        "bfarm_pack_units.csv": pack_units,
    }

    for filename, inventory in inventories.items():
        write_inventory(
            args.output_dir / filename,
            inventory,
        )

    summary = {
        "development_records": len(records),
        "exact_products_examined": exact_products,
        "fallback_candidates_examined": fallback_candidates,
        "unique_bfarm_dosage_forms": len(dosage_forms.counts),
        "unique_bfarm_routes": len(routes.counts),
        "unique_bfarm_ingredient_terms": len(ingredients.counts),
        "unique_bfarm_strength_units": len(strength_units.counts),
        "unique_bfarm_pack_units": len(pack_units.counts),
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

    print(f"Development records:          {len(records):,}")
    print(f"Exact products examined:      {exact_products:,}")
    print(f"Fallback candidates examined: {fallback_candidates:,}")
    print()
    print(f"Unique dosage forms:          {len(dosage_forms.counts):,}")
    print(f"Unique routes:                {len(routes.counts):,}")
    print(f"Unique ingredient terms:      {len(ingredients.counts):,}")
    print(f"Unique strength units:        {len(strength_units.counts):,}")
    print(f"Unique pack units:            {len(pack_units.counts):,}")
    print(f"Output directory:             {args.output_dir}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
