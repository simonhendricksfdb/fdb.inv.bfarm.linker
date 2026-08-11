#!/usr/bin/env python3

import argparse
import json
import re
import unicodedata
from collections import Counter
from pathlib import Path
from typing import Any


DEFAULT_INPUT = Path(
    "output/medknowledge_pack_matching/"
    "medk_2360_generic_content_status.jsonl"
)

DEFAULT_INDEX = Path(
    "output/medknowledge_index/"
    "medknowledge_gcn_candidate_index.jsonl"
)

DEFAULT_OUTPUT = Path(
    "output/medknowledge_pack_matching/"
    "medk_2360_brand_content_status.jsonl"
)

DEFAULT_SUMMARY = Path(
    "output/medknowledge_pack_matching/"
    "medk_2360_brand_content_status_summary.json"
)


NON_BRAND_TOKENS = {
    "mg",
    "mcg",
    "mikrogramm",
    "mikrogramme",
    "g",
    "gramm",
    "ml",
    "ie",
    "iu",
    "percent",
    "prozent",
    "tablet",
    "tablets",
    "tablette",
    "tabletten",
    "filmtablette",
    "filmtabletten",
    "capsule",
    "capsules",
    "kapsel",
    "kapseln",
    "hartkapsel",
    "hartkapseln",
    "weichkapsel",
    "weichkapseln",
    "retardtablette",
    "retardtabletten",
    "retardkapsel",
    "retardkapseln",
    "modified",
    "release",
    "extended",
    "prolonged",
    "solution",
    "losung",
    "loesung",
    "suspension",
    "injection",
    "injektionslosung",
    "injektionsloesung",
    "infusion",
    "emulsion",
    "powder",
    "pulver",
    "oral",
    "orodispersible",
    "schmelztablette",
    "schmelztabletten",
    "inhalation",
    "inhalationspulver",
    "spray",
    "nasenspray",
    "augentropfen",
    "ohrentropfen",
    "pflaster",
    "patch",
    "cream",
    "creme",
    "ointment",
    "salbe",
    "gel",
    "konzentrat",
    "granulat",
    "brausegranulat",
    "starterpackung",
    "startpackung",
    "kombipackung",
    "set",
    "kit",
    "op",
    "pack",
    "blister",
    "bottle",
    "device",
    "plus",
    "und",
    "mit",
    "zur",
    "zum",
    "fur",
    "fuer",
    "einnehmen",
    "herstellung",
    "taglich",
    "taeglich",
    "mal",
    "x",
    "la",
    "xl",
    "sr",
    "mr",
    "ret",
}


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    with path.open(encoding="utf-8") as handle:
        return [
            json.loads(line)
            for line in handle
            if line.strip()
        ]


def normalise_gcn(value: Any) -> str | None:
    if value in (None, ""):
        return None

    try:
        return str(int(value))
    except (TypeError, ValueError):
        text = str(value).strip()
        return text or None


def remove_accents(value: str) -> str:
    return "".join(
        character
        for character in unicodedata.normalize("NFKD", value)
        if not unicodedata.combining(character)
    )


def normalise_text(value: Any) -> str:
    text = remove_accents(str(value or "").lower())
    text = text.replace("ß", "ss")

    text = re.sub(
        r"(?<=\d),(?=\d)",
        ".",
        text,
    )

    text = re.sub(
        r"\bop\s*\d+\b",
        " ",
        text,
    )

    text = re.sub(
        r"\b\d+\s*x\s*\d+\b",
        " ",
        text,
    )

    text = re.sub(
        r"[^a-z0-9]+",
        " ",
        text,
    )

    return re.sub(r"\s+", " ", text).strip()


def name_tokens(value: Any) -> list[str]:
    output = []

    for token in normalise_text(value).split():
        if token in NON_BRAND_TOKENS:
            continue

        if re.fullmatch(r"\d+(?:\.\d+)?", token):
            continue

        if len(token) < 2:
            continue

        output.append(token)

    return output


def remove_generic_tokens(
    product_name: Any,
    generic_name: Any,
    ingredient_names: list[Any] | None = None,
) -> list[str]:
    product_tokens = name_tokens(product_name)

    generic_tokens = set(name_tokens(generic_name))

    for ingredient in ingredient_names or []:
        generic_tokens.update(name_tokens(ingredient))

    return [
        token
        for token in product_tokens
        if token not in generic_tokens
    ]


def token_similarity(
    left_tokens: list[str],
    right_tokens: list[str],
) -> float:
    left = set(left_tokens)
    right = set(right_tokens)

    if not left or not right:
        return 0.0

    return len(left & right) / len(left | right)


def assess_name_alignment(
    german_name: str,
    medk_name: str,
    generic_name: str,
    ingredient_names: list[str],
) -> dict[str, Any]:
    german_tokens = remove_generic_tokens(
        german_name,
        generic_name,
        ingredient_names,
    )

    medk_tokens = remove_generic_tokens(
        medk_name,
        generic_name,
        ingredient_names,
    )

    german_text = " ".join(german_tokens)
    medk_text = " ".join(medk_tokens)

    shared = sorted(
        set(german_tokens) & set(medk_tokens)
    )

    similarity = token_similarity(
        german_tokens,
        medk_tokens,
    )

    exact = (
        bool(german_text)
        and german_text == medk_text
    )

    containment = (
        bool(german_text)
        and bool(medk_text)
        and (
            german_text in medk_text
            or medk_text in german_text
        )
    )

    if exact:
        status = "STRONG"
        reason = "NORMALISED_NON_GENERIC_NAMES_MATCH"

    elif containment and shared:
        status = "STRONG"
        reason = "NON_GENERIC_NAME_CONTAINMENT"

    elif similarity >= 0.50 and shared:
        status = "MODERATE"
        reason = "SUBSTANTIAL_NON_GENERIC_TOKEN_OVERLAP"

    elif shared:
        status = "WEAK"
        reason = "LIMITED_NON_GENERIC_TOKEN_OVERLAP"

    else:
        status = "NONE"
        reason = "NO_NON_GENERIC_NAME_ALIGNMENT"

    return {
        "status": status,
        "reason": reason,
        "similarity": round(similarity, 4),
        "german_non_generic_tokens": german_tokens,
        "medk_non_generic_tokens": medk_tokens,
        "shared_non_generic_tokens": shared,
    }


def candidate_names(
    product: dict[str, Any],
) -> list[tuple[str, str]]:
    values = []

    for field in (
        "product_brand_name",
        "product_label_name",
        "brand_medid_description",
    ):
        value = product.get(field)

        if value not in (None, ""):
            values.append(
                (
                    field,
                    str(value),
                )
            )

    seen = set()
    unique = []

    for field, value in values:
        key = normalise_text(value)

        if key and key not in seen:
            seen.add(key)
            unique.append((field, value))

    return unique


def rank_alignment(
    alignment: dict[str, Any],
) -> tuple:
    status_rank = {
        "STRONG": 4,
        "MODERATE": 3,
        "WEAK": 2,
        "NONE": 1,
    }

    return (
        status_rank.get(
            alignment.get("status"),
            0,
        ),
        alignment.get("similarity", 0.0),
        len(
            alignment.get(
                "shared_non_generic_tokens",
                [],
            )
        ),
    )


def assess_product(
    german_name: str,
    generic_name: str,
    ingredient_names: list[str],
    product: dict[str, Any],
) -> dict[str, Any]:
    assessments = []

    for field, value in candidate_names(product):
        alignment = assess_name_alignment(
            german_name,
            value,
            generic_name,
            ingredient_names,
        )

        assessments.append(
            {
                "name_field": field,
                "name_value": value,
                "alignment": alignment,
            }
        )

    assessments.sort(
        key=lambda item: rank_alignment(
            item["alignment"]
        ),
        reverse=True,
    )

    best = assessments[0] if assessments else None

    return {
        "product_id": product.get("product_id"),
        "product_brand_name": product.get(
            "product_brand_name"
        ),
        "product_label_name": product.get(
            "product_label_name"
        ),
        "brand_medid": product.get(
            "brand_medid"
        ),
        "brand_medid_description": product.get(
            "brand_medid_description"
        ),
        "generic_medid": product.get(
            "generic_medid"
        ),
        "package_description": product.get(
            "package_description"
        ),
        "package_size": product.get(
            "package_size"
        ),
        "package_unit": product.get(
            "package_unit"
        ),
        "package_count": product.get(
            "package_count"
        ),
        "best_name_assessment": best,
        "all_name_assessments": assessments,
    }


def product_rank(
    product: dict[str, Any],
) -> tuple:
    best = product.get(
        "best_name_assessment"
    ) or {}

    return rank_alignment(
        best.get("alignment") or {}
    )


def classify_record(
    record: dict[str, Any],
    medk: dict[str, Any] | None,
) -> dict[str, Any]:
    selected_gcn = record.get("selected_gcn")
    generic_status = record.get(
        "generic_content_status"
    )

    output = {
        **record,
        "brand_content_status": None,
        "brand_match_confidence": None,
        "brand_candidate_count": 0,
        "strong_brand_candidate_count": 0,
        "moderate_brand_candidate_count": 0,
        "best_brand_candidate": None,
        "brand_candidates": [],
        "brand_assessment_notes": [],
    }

    if selected_gcn is None:
        output["brand_content_status"] = (
            "BRAND_NOT_ASSESSABLE_NO_GENERIC_TARGET"
        )
        output["brand_match_confidence"] = (
            "NOT_ASSESSABLE"
        )
        return output

    if medk is None:
        output["brand_content_status"] = (
            "BRAND_NOT_ASSESSABLE_GCN_NOT_IN_INDEX"
        )
        output["brand_match_confidence"] = (
            "NOT_ASSESSABLE"
        )
        return output

    products = medk.get("products", []) or []

    if not products:
        output["brand_content_status"] = (
            "NO_MEDK_PACKAGED_OR_BRAND_PRODUCT_CONTENT"
        )
        output["brand_match_confidence"] = "HIGH"
        output["brand_assessment_notes"].append(
            "Selected GCN has no linked packaged products."
        )
        return output

    generic_name = str(
        medk.get("generic_name") or ""
    )

    ingredient_names = [
        str(value)
        for value in (
            medk.get("ingredient_names") or []
        )
        if value not in (None, "")
    ]

    assessed = [
        assess_product(
            str(record.get("product_name") or ""),
            generic_name,
            ingredient_names,
            product,
        )
        for product in products
    ]

    assessed.sort(
        key=product_rank,
        reverse=True,
    )

    strong = []
    moderate = []
    weak = []

    for candidate in assessed:
        best = candidate.get(
            "best_name_assessment"
        ) or {}

        alignment = best.get("alignment") or {}
        status = alignment.get("status")

        if status == "STRONG":
            strong.append(candidate)
        elif status == "MODERATE":
            moderate.append(candidate)
        elif status == "WEAK":
            weak.append(candidate)

    output["brand_candidate_count"] = len(
        assessed
    )
    output["strong_brand_candidate_count"] = len(
        strong
    )
    output["moderate_brand_candidate_count"] = len(
        moderate
    )
    output["best_brand_candidate"] = (
        assessed[0]
        if assessed
        else None
    )
    output["brand_candidates"] = assessed

    if len(strong) == 1:
        output["brand_content_status"] = (
            "SINGLE_STRONG_BRAND_CANDIDATE"
        )
        output["brand_match_confidence"] = "HIGH"

    elif len(strong) > 1:
        output["brand_content_status"] = (
            "MULTIPLE_STRONG_BRAND_CANDIDATES"
        )
        output["brand_match_confidence"] = "HIGH"

    elif len(moderate) == 1:
        output["brand_content_status"] = (
            "SINGLE_POSSIBLE_BRAND_CANDIDATE"
        )
        output["brand_match_confidence"] = "MODERATE"

    elif len(moderate) > 1:
        output["brand_content_status"] = (
            "MULTIPLE_POSSIBLE_BRAND_CANDIDATES"
        )
        output["brand_match_confidence"] = "MODERATE"

    elif weak:
        output["brand_content_status"] = (
            "WEAK_BRAND_NAME_EVIDENCE_ONLY"
        )
        output["brand_match_confidence"] = "LOW"

    else:
        output["brand_content_status"] = (
            "NO_BRAND_ALIGNMENT_FOUND"
        )
        output["brand_match_confidence"] = "HIGH"

    if generic_status in {
        "GENERIC_CONCEPT_POSSIBLE_SUBSTANTIVE_REVIEW",
        "GENERIC_CONCEPT_LIKELY_REVIEW_LIGHT",
    }:
        output["brand_assessment_notes"].append(
            "Brand finding is conditional on the provisional "
            "selected GCN being correct."
        )

    return output


def main() -> None:
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--input",
        type=Path,
        default=DEFAULT_INPUT,
    )
    parser.add_argument(
        "--index",
        type=Path,
        default=DEFAULT_INDEX,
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

    records = load_jsonl(args.input)

    index_by_gcn = {
        normalise_gcn(record.get("gcn_seqno")): record
        for record in load_jsonl(args.index)
    }

    output_records = []

    for record in records:
        selected_gcn = normalise_gcn(
            record.get("selected_gcn")
        )

        medk = (
            index_by_gcn.get(selected_gcn)
            if selected_gcn
            else None
        )

        output_records.append(
            classify_record(
                record,
                medk,
            )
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
        record["brand_content_status"]
        for record in output_records
    )

    linked_records = [
        record
        for record in output_records
        if record.get("selected_gcn") is not None
    ]

    summary = {
        "record_count": len(output_records),
        "records_with_selected_gcn": len(
            linked_records
        ),
        "brand_content_status_counts": dict(
            status_counts.most_common()
        ),
        "records_with_any_strong_brand_candidate": sum(
            record[
                "strong_brand_candidate_count"
            ] > 0
            for record in linked_records
        ),
        "records_with_any_moderate_brand_candidate": sum(
            record[
                "moderate_brand_candidate_count"
            ] > 0
            for record in linked_records
        ),
        "records_with_no_medk_product_content": sum(
            record["brand_content_status"]
            == "NO_MEDK_PACKAGED_OR_BRAND_PRODUCT_CONTENT"
            for record in linked_records
        ),
        "interpretation": (
            "Brand assessment is independent of pack quantity. "
            "Generic and ingredient terms are removed before "
            "product-name comparison."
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

    print("\nBRAND CONTENT STATUS")
    for status, count in status_counts.most_common():
        print(f"{count:5d}  {status}")


if __name__ == "__main__":
    main()
