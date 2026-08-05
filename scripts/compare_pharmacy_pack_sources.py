#!/usr/bin/env python3

import json
from collections import Counter
from pathlib import Path


SHOP_FILE = Path(
    "output/shop_apotheke_pack_lookup/"
    "shop_apotheke_pilot_results.jsonl"
)

MEDIZINFUCHS_FILE = Path(
    "output/shop_apotheke_pack_lookup/"
    "medizinfuchs_pilot_results.jsonl"
)


def read_results(
    path: Path,
    source_field: str,
) -> dict[str, dict]:
    rows = {}

    with path.open(encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue

            row = json.loads(line)
            pzn = str(row.get("pzn") or "").zfill(8)

            rows[pzn] = {
                **row,
                "_lookup": row.get(source_field) or {},
            }

    return rows


shop = read_results(
    SHOP_FILE,
    "shop_apotheke",
)

medizinfuchs = read_results(
    MEDIZINFUCHS_FILE,
    "medizinfuchs",
)

all_pzns = sorted(
    set(shop) | set(medizinfuchs)
)

comparison = Counter()

print(
    "PZN      | Shop Apotheke         "
    "| Medizinfuchs"
)
print("-" * 90)

for pzn in all_pzns:
    shop_lookup = shop.get(
        pzn,
        {},
    ).get("_lookup", {})

    med_lookup = medizinfuchs.get(
        pzn,
        {},
    ).get("_lookup", {})

    shop_status = (
        shop_lookup.get("lookup_status")
        or "MISSING"
    )

    med_status = (
        med_lookup.get("lookup_status")
        or "MISSING"
    )

    shop_pack = shop_lookup.get(
        "package_size_text"
    )

    med_pack = med_lookup.get(
        "package_size_text"
    )

    shop_found = shop_status == "FOUND"
    med_found = med_status == "FOUND"

    if shop_found and med_found:
        comparison["BOTH_FOUND"] += 1

        if shop_pack == med_pack:
            comparison["PACK_TEXT_AGREEMENT"] += 1
        else:
            comparison["PACK_TEXT_DIFFERENCE"] += 1

    elif shop_found:
        comparison["SHOP_ONLY_FOUND"] += 1

    elif med_found:
        comparison["MEDIZINFUCHS_ONLY_FOUND"] += 1

    else:
        comparison["NEITHER_FOUND"] += 1

    print(
        f"{pzn} | "
        f"{shop_status:25s} "
        f"{str(shop_pack or '-'):18s} | "
        f"{med_status:25s} "
        f"{str(med_pack or '-')}"
    )

print()
print("Comparison summary:")

for label, count in comparison.most_common():
    print(f"{count:4d}  {label}")
