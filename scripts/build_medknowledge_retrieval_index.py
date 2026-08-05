from __future__ import annotations

import json
import re
import sys
import unicodedata
from pathlib import Path
from typing import Any


SOURCE = Path(
    "output/medknowledge_index/"
    "medknowledge_gcn_candidate_index.jsonl"
)

OUTPUT_DIR = Path(
    "output/medknowledge_mapping/reference"
)

OUTPUT_JSONL = (
    OUTPUT_DIR
    / "medknowledge_gcn_retrieval_index.jsonl"
)

SUMMARY_JSON = (
    OUTPUT_DIR
    / "medknowledge_gcn_retrieval_index_summary.json"
)


TERM_REPLACEMENTS = {
    "acetaminophen": "paracetamol",
    "adrenaline": "epinephrine",
    "hydrochloride": "hcl",
    "hydrochlorid": "hcl",
    "natrium": "sodium",
    "kalium": "potassium",
    "tartrat": "tartrate",
    "succinat": "succinate",
    "fumarat": "fumarate",
    "maleat": "maleate",
    "citrat": "citrate",
    "phosphat": "phosphate",
    "sulfat": "sulfate",
    "acetat": "acetate",
    "bromid": "bromide",
    "chlorid": "chloride",
    "monohydrat": "monohydrate",
    "dihydrat": "dihydrate",
}


def clean_text(value: Any) -> str | None:
    if value is None:
        return None

    text = re.sub(
        r"\s+",
        " ",
        str(value).strip(),
    )

    return text or None


def normalise(value: Any) -> str:
    text = clean_text(value)

    if text is None:
        return ""

    text = unicodedata.normalize(
        "NFKD",
        text,
    )

    text = "".join(
        character
        for character in text
        if not unicodedata.combining(character)
    )

    text = text.casefold()

    for source, target in TERM_REPLACEMENTS.items():
        text = re.sub(
            rf"\b{re.escape(source)}\b",
            target,
            text,
        )

    text = re.sub(
        r"[^a-z0-9%]+",
        " ",
        text,
    )

    return re.sub(
        r"\s+",
        " ",
        text,
    ).strip()


def unique_text(values: list[Any]) -> list[str]:
    output: list[str] = []
    seen: set[str] = set()

    for value in values:
        text = clean_text(value)

        if text is None:
            continue

        key = text.casefold()

        if key in seen:
            continue

        seen.add(key)
        output.append(text)

    return output


def strength_display(
    strength: dict[str, Any],
) -> str | None:
    value = strength.get("strength")
    unit = strength.get(
        "strength_unit_abbreviation"
    ) or strength.get("strength_unit")

    volume = strength.get("volume")
    volume_unit = strength.get(
        "volume_unit"
    )

    if value is None:
        return None

    text = f"{value:g}" if isinstance(
        value,
        float,
    ) else str(value)

    if unit:
        text += f" {unit}"

    if volume is not None:
        volume_text = (
            f"{volume:g}"
            if isinstance(volume, float)
            else str(volume)
        )

        text += f"/{volume_text}"

        if volume_unit:
            text += f" {volume_unit}"

    return text


def main() -> int:
    if not SOURCE.exists():
        raise SystemExit(
            f"Missing source index: {SOURCE}"
        )

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    records_written = 0
    records_with_generic_medid = 0
    records_with_products = 0
    records_with_strength = 0
    records_with_multiple_ingredients = 0

    with SOURCE.open(
        encoding="utf-8",
    ) as source_handle, OUTPUT_JSONL.open(
        "w",
        encoding="utf-8",
    ) as output_handle:
        for line in source_handle:
            if not line.strip():
                continue

            source = json.loads(line)

            ingredient_names = unique_text(
                list(
                    source.get(
                        "ingredient_names"
                    )
                    or []
                )
                + list(
                    source.get(
                        "precise_ingredient_names"
                    )
                    or []
                )
            )

            strength_texts: list[str] = []

            for ingredient in (
                source.get("ingredients")
                or []
            ):
                for strength in (
                    ingredient.get("strengths")
                    or []
                ):
                    display = strength_display(
                        strength
                    )

                    if display:
                        strength_texts.append(
                            display
                        )

            for strength in (
                source.get(
                    "unmatched_strengths"
                )
                or []
            ):
                display = strength_display(
                    strength
                )

                if display:
                    strength_texts.append(
                        display
                    )

            strength_texts = unique_text(
                strength_texts
            )

            medication_names = unique_text(
                [
                    medication.get(
                        "description"
                    )
                    for medication in (
                        source.get(
                            "linked_medications"
                        )
                        or []
                    )
                ]
            )

            product_names = unique_text(
                [
                    value
                    for product in (
                        source.get("products")
                        or []
                    )
                    for value in (
                        product.get(
                            "product_brand_name"
                        ),
                        product.get(
                            "product_label_name"
                        ),
                    )
                ]
            )

            all_names = unique_text(
                [
                    source.get("generic_name"),
                    *medication_names,
                    *product_names,
                ]
            )

            record = {
                "gcn_seqno": source.get(
                    "gcn_seqno"
                ),
                "generic_medids": source.get(
                    "generic_medids"
                )
                or [],
                "direct_medids": source.get(
                    "direct_medids"
                )
                or [],
                "generic_name": source.get(
                    "generic_name"
                ),
                "names": all_names,
                "normalised_names": [
                    normalise(value)
                    for value in all_names
                    if normalise(value)
                ],
                "ingredient_names": (
                    ingredient_names
                ),
                "normalised_ingredient_names": [
                    normalise(value)
                    for value in ingredient_names
                    if normalise(value)
                ],
                "ingredient_count": source.get(
                    "ingredient_count"
                )
                or 0,
                "strength_text": source.get(
                    "strength_text"
                ),
                "strengths": strength_texts,
                "normalised_strengths": [
                    normalise(value)
                    for value in strength_texts
                    if normalise(value)
                ],
                "dose_form": source.get(
                    "dose_form"
                ),
                "normalised_dose_form": normalise(
                    source.get("dose_form")
                ),
                "route": source.get("route"),
                "normalised_route": normalise(
                    source.get("route")
                ),
                "product_count": source.get(
                    "product_count"
                )
                or 0,
                "brand_medid_count": source.get(
                    "brand_medid_count"
                )
                or 0,
                "manual_review_required": (
                    source.get(
                        "manual_review_required"
                    )
                    is True
                ),
                "manual_review_reason": source.get(
                    "manual_review_reason"
                ),
            }

            output_handle.write(
                json.dumps(
                    record,
                    ensure_ascii=False,
                )
                + "\n"
            )

            records_written += 1

            if record["generic_medids"]:
                records_with_generic_medid += 1

            if record["product_count"] > 0:
                records_with_products += 1

            if strength_texts:
                records_with_strength += 1

            if record["ingredient_count"] > 1:
                records_with_multiple_ingredients += 1

    if records_written != 78981:
        raise SystemExit(
            f"Expected 78,981 records, "
            f"wrote {records_written:,}."
        )

    summary = {
        "records": records_written,
        "records_with_generic_medid": (
            records_with_generic_medid
        ),
        "records_with_products": (
            records_with_products
        ),
        "records_with_strength": (
            records_with_strength
        ),
        "multi_ingredient_records": (
            records_with_multiple_ingredients
        ),
        "output": str(OUTPUT_JSONL),
    }

    SUMMARY_JSON.write_text(
        json.dumps(
            summary,
            indent=2,
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )

    print(
        "=== MEDKNOWLEDGE RETRIEVAL INDEX ==="
    )
    print(
        f"GCN records:                  "
        f"{records_written:,}"
    )
    print(
        f"Records with generic MEDID:   "
        f"{records_with_generic_medid:,}"
    )
    print(
        f"Records with products:        "
        f"{records_with_products:,}"
    )
    print(
        f"Records with strength:        "
        f"{records_with_strength:,}"
    )
    print(
        f"Multi-ingredient records:     "
        f"{records_with_multiple_ingredients:,}"
    )
    print()
    print(f"Index:   {OUTPUT_JSONL}")
    print(f"Summary: {SUMMARY_JSON}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
