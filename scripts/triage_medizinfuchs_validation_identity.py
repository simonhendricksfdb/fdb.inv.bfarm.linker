#!/usr/bin/env python3

from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from pathlib import Path
from typing import Any


INPUT_FILE = Path(
    "output/shop_apotheke_pack_lookup/"
    "medizinfuchs_validation_250_identity_audit.jsonl"
)

OUTPUT_FILE = Path(
    "output/shop_apotheke_pack_lookup/"
    "medizinfuchs_validation_250_identity_triage.jsonl"
)

SUMMARY_FILE = Path(
    "output/shop_apotheke_pack_lookup/"
    "medizinfuchs_validation_250_identity_triage_summary.json"
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Triage Medizinfuchs product identity audit results "
            "into automatic acceptance or review."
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


STOPWORDS = {
    "tablette",
    "tabletten",
    "filmtablette",
    "filmtabletten",
    "hartkapsel",
    "hartkapseln",
    "retardtablette",
    "retardtabletten",
    "schmelztablette",
    "schmelztabletten",
    "lösung",
    "loesung",
    "injektionslösung",
    "injektionsloesung",
    "infusionslösung",
    "infusionsloesung",
    "pulver",
    "konzentrat",
    "creme",
    "gel",
    "salbe",
    "tropfen",
    "pflaster",
    "transdermales",
    "transdermal",
    "inhalation",
    "suspension",
    "mikrogramm",
    "mg",
    "ug",
    "ml",
    "g",
    "st",
    "zur",
    "zum",
    "zur",
    "herstellung",
    "einer",
    "eines",
    "und",
    "mit",
    "für",
    "fuer",
    "pro",
}


def tokenise(value: Any) -> set[str]:
    text = str(value or "").casefold()

    text = (
        text.replace("ä", "ae")
        .replace("ö", "oe")
        .replace("ü", "ue")
        .replace("ß", "ss")
    )

    # Treat punctuation and hyphens as separators so that names
    # such as "MetoHEXAL Succ" and "MetoHEXAL-Succ" share the
    # same meaningful tokens.
    text = re.sub(r"[-_/]+", " ", text)

    tokens = set(
        re.findall(
            r"[a-z][a-z0-9]{2,}",
            text,
        )
    )

    return {
        token
        for token in tokens
        if token not in STOPWORDS
        and len(token) >= 4
    }


def strength_set(
    value: Any,
) -> set[tuple[str, str]]:
    result = set()

    for item in value or []:
        if (
            isinstance(item, list)
            and len(item) == 2
        ):
            result.add(
                (
                    str(item[0]),
                    str(item[1]),
                )
            )

    return result


def classify(
    row: dict[str, Any],
) -> tuple[str, list[str]]:
    original_status = row.get("identity_status")
    reasons: list[str] = []

    if not row.get("pzn_verified"):
        return (
            "REVIEW_PZN_NOT_VERIFIED",
            ["Medizinfuchs did not verify the requested PZN."],
        )

    if original_status == "POTENCY_MISMATCH":
        return (
            "REVIEW_POTENCY_CONFLICT",
            [
                "The source and Medizinfuchs names contain "
                "different homeopathic potencies."
            ],
        )

    source_strengths = strength_set(
        row.get("source_strength_signatures")
    )

    med_strengths = strength_set(
        row.get("medizinfuchs_strength_signatures")
    )

    shared_strengths = (
        source_strengths & med_strengths
    )

    source_tokens = tokenise(
        row.get("source_name")
    )

    med_tokens = tokenise(
        row.get("medizinfuchs_name")
    )

    shared_tokens = source_tokens & med_tokens

    stem_overlap = {
        source_token
        for source_token in source_tokens
        for med_token in med_tokens
        if (
            source_token == med_token
            or (
                len(source_token) >= 5
                and len(med_token) >= 5
                and (
                    source_token.startswith(med_token)
                    or med_token.startswith(source_token)
                )
            )
        )
    }

    shared_tokens |= stem_overlap

    similarity = float(
        row.get("lexical_similarity") or 0
    )

    if original_status == "NORMALISED_EQUIVALENT":
        return (
            "ACCEPT_NORMALISED_EQUIVALENT",
            ["Names are equivalent after normalisation."],
        )

    if shared_strengths:
        reasons.append(
            "Source and Medizinfuchs share at least one "
            "explicit strength."
        )

    if shared_tokens:
        reasons.append(
            "Source and Medizinfuchs share meaningful "
            f"name tokens: {sorted(shared_tokens)}."
        )

    if shared_strengths and shared_tokens:
        return (
            "ACCEPT_SHARED_NAME_AND_STRENGTH",
            reasons,
        )

    if similarity >= 0.72:
        reasons.append(
            "Normalised lexical similarity is at least 0.72."
        )

        return (
            "ACCEPT_HIGH_NAME_SIMILARITY",
            reasons,
        )

    if shared_tokens:
        return (
            "ACCEPT_SHARED_PRODUCT_STEM",
            reasons,
        )

    return (
        "REVIEW_PRODUCT_IDENTITY",
        [
            "The PZN was verified, but the names do not "
            "share a reliable product stem or explicit strength."
        ],
    )


def main() -> None:
    args = parse_args()

    output_rows = []
    counts: Counter[str] = Counter()

    with args.input.open(encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue

            row = json.loads(line)
            status, reasons = classify(row)

            output = {
                **row,
                "identity_triage_status": status,
                "identity_triage_reasons": reasons,
                "source_name_tokens": sorted(
                    tokenise(row.get("source_name"))
                ),
                "medizinfuchs_name_tokens": sorted(
                    tokenise(
                        row.get("medizinfuchs_name")
                    )
                ),
            }

            output_rows.append(output)
            counts[status] += 1

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.summary_output.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    with args.output.open(
        "w",
        encoding="utf-8",
    ) as handle:
        for row in output_rows:
            handle.write(
                json.dumps(
                    row,
                    ensure_ascii=False,
                )
                + "\n"
            )

    summary = {
        "record_count": len(output_rows),
        "triage_statuses": dict(counts),
        "automatic_accept_count": sum(
            count
            for status, count in counts.items()
            if status.startswith("ACCEPT_")
        ),
        "review_count": sum(
            count
            for status, count in counts.items()
            if status.startswith("REVIEW_")
        ),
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

    print("Identity triage:")

    for status, count in counts.most_common():
        print(f"{count:4d}  {status}")

    print()
    print(
        "Automatic accept:",
        summary["automatic_accept_count"],
    )
    print(
        "Review:",
        summary["review_count"],
    )
    print()
    print(f"Wrote: {OUTPUT_FILE}")
    print(f"Wrote: {SUMMARY_FILE}")


if __name__ == "__main__":
    main()
