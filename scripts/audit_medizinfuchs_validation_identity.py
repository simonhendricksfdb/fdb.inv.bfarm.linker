#!/usr/bin/env python3

from __future__ import annotations

import argparse
import json
import re
import unicodedata
from collections import Counter
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any


INPUT_FILE = Path(
    "output/shop_apotheke_pack_lookup/"
    "medizinfuchs_validation_250_results.jsonl"
)

OUTPUT_FILE = Path(
    "output/shop_apotheke_pack_lookup/"
    "medizinfuchs_validation_250_identity_audit.jsonl"
)

SUMMARY_FILE = Path(
    "output/shop_apotheke_pack_lookup/"
    "medizinfuchs_validation_250_identity_summary.json"
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Audit product identity between MedKnowledge and "
            "Medizinfuchs lookup results."
        )
    )

    parser.add_argument(
        "--input",
        type=Path,
        default=INPUT_FILE,
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=OUTPUT_FILE,
    )
    parser.add_argument(
        "--summary-output",
        type=Path,
        default=SUMMARY_FILE,
    )

    return parser.parse_args()


def normalise_text(value: Any) -> str:
    text = unicodedata.normalize(
        "NFKC",
        str(value or ""),
    ).casefold()

    replacements = {
        "mikrogramm": "ug",
        "µg": "ug",
        "μg": "ug",
        "i. e.": "ie",
        "i.e.": "ie",
        "einzeldos.": "einzeldosis",
        "filmtabl.": "filmtabletten",
        "schmelztab.": "schmelztabletten",
        "hartkaps.": "hartkapseln",
        "inj.lös.": "injektionslösung",
        "injekt/inf.lsg.": "injektions infusionslösung",
        ",": ".",
    }

    for source, target in replacements.items():
        text = text.replace(source, target)

    text = re.sub(
        r"(?<=\d),(?=\d)",
        ".",
        text,
    )

    text = re.sub(
        r"(?<=\d)\s+(?=(?:mg|g|ug|ml|l|mmol|ie)\b)",
        "",
        text,
    )

    text = re.sub(
        r"[^a-z0-9äöüß.+/ -]+",
        " ",
        text,
    )

    text = re.sub(r"\s+", " ", text).strip()

    return text


def potency_signature(
    value: str,
) -> tuple[str, str] | None:
    """
    Extract homeopathic potency such as C6, C12, D2 or D30.
    """

    match = re.search(
        r"(?<![a-z0-9])([cd])\s*(\d+)(?!\d)",
        normalise_text(value),
        flags=re.IGNORECASE,
    )

    if not match:
        return None

    return (
        match.group(1).upper(),
        match.group(2),
    )


def strength_signatures(
    value: str,
) -> set[tuple[str, str]]:
    """
    Extract explicit medicinal strength quantities.

    This is an audit signal only. It is not used as a definitive
    identity decision because some product names also contain pack
    volumes or device-dose counts.
    """

    text = normalise_text(value)

    matches = re.findall(
        r"(?<![\d.])"
        r"(\d+(?:\.\d+)?)\s*"
        r"(mg|g|ug|ml|l|mmol|ie)"
        r"(?![a-z])",
        text,
        flags=re.IGNORECASE,
    )

    return {
        (
            str(float(number)).rstrip("0").rstrip("."),
            unit.casefold(),
        )
        for number, unit in matches
    }


def lexical_similarity(
    left: str,
    right: str,
) -> float:
    return round(
        SequenceMatcher(
            None,
            normalise_text(left),
            normalise_text(right),
        ).ratio(),
        4,
    )


def classify_identity(
    source_name: str,
    medizinfuchs_name: str,
) -> dict[str, Any]:
    source_normalised = normalise_text(source_name)
    med_normalised = normalise_text(medizinfuchs_name)

    source_potency = potency_signature(source_name)
    med_potency = potency_signature(medizinfuchs_name)

    source_strengths = strength_signatures(source_name)
    med_strengths = strength_signatures(medizinfuchs_name)

    similarity = lexical_similarity(
        source_name,
        medizinfuchs_name,
    )

    if source_normalised == med_normalised:
        status = "NORMALISED_EQUIVALENT"

    elif (
        source_potency is not None
        and med_potency is not None
        and source_potency != med_potency
    ):
        status = "POTENCY_MISMATCH"

    elif (
        source_strengths
        and med_strengths
        and source_strengths.isdisjoint(med_strengths)
    ):
        status = "POSSIBLE_STRENGTH_MISMATCH"

    elif similarity >= 0.72:
        status = "LIKELY_WORDING_VARIATION"

    else:
        status = "IDENTITY_REVIEW"

    return {
        "identity_status": status,
        "source_name_normalised": source_normalised,
        "medizinfuchs_name_normalised": med_normalised,
        "source_potency": source_potency,
        "medizinfuchs_potency": med_potency,
        "source_strength_signatures": sorted(
            source_strengths
        ),
        "medizinfuchs_strength_signatures": sorted(
            med_strengths
        ),
        "lexical_similarity": similarity,
    }


def main() -> None:
    args = parse_args()

    rows = []
    counts: Counter[str] = Counter()

    with args.input.open(encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue

            row = json.loads(line)
            lookup = row.get("medizinfuchs") or {}

            source_name = str(
                row.get("source_name")
                or row.get("product_name")
                or ""
            )

            medizinfuchs_name = str(
                lookup.get("product_name") or ""
            )

            audit = classify_identity(
                source_name,
                medizinfuchs_name,
            )

            counts[audit["identity_status"]] += 1

            rows.append({
                "pzn": str(row.get("pzn") or "").zfill(8),
                "source_name": source_name,
                "medizinfuchs_name": medizinfuchs_name,
                "pzn_verified": lookup.get("pzn_verified"),
                "package_size_text": lookup.get(
                    "package_size_text"
                ),
                **audit,
            })

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.summary_output.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    with args.output.open(
        "w",
        encoding="utf-8",
    ) as handle:
        for row in rows:
            handle.write(
                json.dumps(
                    row,
                    ensure_ascii=False,
                )
                + "\n"
            )

    summary = {
        "record_count": len(rows),
        "identity_statuses": dict(counts),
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

    print("Identity audit:")

    for status, count in counts.most_common():
        print(f"{count:4d}  {status}")

    print()
    print(f"Wrote: {OUTPUT_FILE}")
    print(f"Wrote: {SUMMARY_FILE}")


if __name__ == "__main__":
    main()
