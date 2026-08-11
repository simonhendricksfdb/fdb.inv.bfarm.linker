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
    "pack_match_results.jsonl"
)

DEFAULT_OUTPUT = Path(
    "output/medknowledge_pack_matching/"
    "commercial_pack_assessment.jsonl"
)

DEFAULT_SUMMARY = Path(
    "output/medknowledge_pack_matching/"
    "commercial_pack_assessment_summary.json"
)


QUANTITY_MATCH_STATUSES = {
    "EXACT_PACK_QUANTITY_MATCH",
    "MULTIPLE_MEDK_PRODUCTS_MATCH_PACK",
    "SINGLE_EQUIVALENT_QUANTITY_PACK_FOUND",
    "MULTIPLE_EQUIVALENT_QUANTITY_PACKS_FOUND",
}


# Terms that generally describe strength, dose form or pack structure rather
# than the identifying brand portion of a medicine name.
NAME_STOPWORDS = {
    "mg",
    "mcg",
    "mikrogramm",
    "mikrogramme",
    "g",
    "gramm",
    "ml",
    "ie",
    "i.e",
    "iu",
    "prozent",
    "tablette",
    "tabletten",
    "tablet",
    "tablets",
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
    "modified",
    "release",
    "extended",
    "prolonged",
    "solution",
    "losung",
    "loesung",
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
    "x",
}


FORM_CODE_COMPATIBILITY = {
    "FTBL": {
        "Blister Pack",
        "Bottle",
        "Box",
    },
    "TABL": {
        "Blister Pack",
        "Bottle",
        "Box",
    },
    "TABR": {
        "Blister Pack",
        "Bottle",
        "Box",
    },
    "TBLM": {
        "Blister Pack",
        "Bottle",
        "Box",
        "Kit",
    },
    "STABL": {
        "Blister Pack",
        "Bottle",
        "Box",
    },
    "KAPS": {
        "Blister Pack",
        "Bottle",
        "Box",
    },
    "KAPM": {
        "Blister Pack",
        "Bottle",
        "Box",
    },
    "KAPR": {
        "Blister Pack",
        "Bottle",
        "Box",
    },
    "INHK": {
        "Blister Pack + Device",
        "Blister Pack",
        "Inhaler",
        "Bottle + Inhaler",
    },
}


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    with path.open(encoding="utf-8") as handle:
        return [
            json.loads(line)
            for line in handle
            if line.strip()
        ]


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
        r"[^a-z0-9]+",
        " ",
        text,
    )

    return re.sub(r"\s+", " ", text).strip()


def brand_tokens(value: Any) -> list[str]:
    tokens = normalise_text(value).split()

    output = []

    for token in tokens:
        if token in NAME_STOPWORDS:
            continue

        if re.fullmatch(r"\d+(?:\.\d+)?", token):
            continue

        if len(token) < 3:
            continue

        output.append(token)

    return output


def token_similarity(
    left_tokens: list[str],
    right_tokens: list[str],
) -> float:
    left = set(left_tokens)
    right = set(right_tokens)

    if not left or not right:
        return 0.0

    return len(left & right) / len(left | right)


def extract_form_code(source_pack: dict[str, Any]) -> str | None:
    text = str(
        source_pack.get("raw_text")
        or source_pack.get("raw_pack_text")
        or ""
    )

    match = re.search(
        r"\bForm\s+([A-Za-z0-9]+)\b",
        text,
        flags=re.IGNORECASE,
    )

    if not match:
        return None

    return match.group(1).upper()


def assess_package_compatibility(
    source_pack: dict[str, Any],
    candidate: dict[str, Any],
) -> dict[str, Any]:
    form_code = extract_form_code(source_pack)

    medk_description = str(
        candidate.get("package_description") or ""
    ).strip()

    compatible_descriptions = (
        FORM_CODE_COMPATIBILITY.get(form_code)
        if form_code
        else None
    )

    if not form_code:
        return {
            "form_code": None,
            "status": "NOT_ASSESSABLE",
            "reason": "GERMAN_FORM_CODE_NOT_AVAILABLE",
        }

    if not medk_description:
        return {
            "form_code": form_code,
            "status": "NOT_ASSESSABLE",
            "reason": "MEDK_PACKAGE_DESCRIPTION_MISSING",
        }

    if compatible_descriptions is None:
        return {
            "form_code": form_code,
            "status": "NOT_ASSESSABLE",
            "reason": "GERMAN_FORM_CODE_NOT_MAPPED",
        }

    if medk_description in compatible_descriptions:
        return {
            "form_code": form_code,
            "status": "COMPATIBLE",
            "reason": "PACKAGE_DESCRIPTION_COMPATIBLE_WITH_FORM",
        }

    return {
        "form_code": form_code,
        "status": "POTENTIALLY_INCOMPATIBLE",
        "reason": "PACKAGE_DESCRIPTION_NOT_EXPECTED_FOR_FORM",
    }


def assess_brand_alignment(
    german_product: str,
    medk_product_name: str,
    medk_generic_name: str,
) -> dict[str, Any]:
    german_tokens = brand_tokens(german_product)
    medk_tokens = brand_tokens(medk_product_name)

    generic_tokens = set(
        brand_tokens(medk_generic_name)
    )

    german_tokens = [
        token
        for token in german_tokens
        if token not in generic_tokens
    ]

    medk_tokens = [
        token
        for token in medk_tokens
        if token not in generic_tokens
    ]

    german_normalised = " ".join(german_tokens)
    medk_normalised = " ".join(medk_tokens)

    shared_tokens = sorted(
        set(german_tokens) & set(medk_tokens)
    )

    similarity = token_similarity(
        german_tokens,
        medk_tokens,
    )

    exact_normalised = (
        bool(german_normalised)
        and german_normalised == medk_normalised
    )

    contained = (
        bool(german_normalised)
        and bool(medk_normalised)
        and (
            german_normalised in medk_normalised
            or medk_normalised in german_normalised
        )
    )

    if exact_normalised:
        status = "STRONG"
        reason = "NORMALISED_PRODUCT_NAMES_MATCH"
    elif contained and shared_tokens:
        status = "STRONG"
        reason = "NORMALISED_NAME_CONTAINMENT"
    elif similarity >= 0.50 and shared_tokens:
        status = "MODERATE"
        reason = "SUBSTANTIAL_BRAND_TOKEN_OVERLAP"
    elif shared_tokens:
        status = "WEAK"
        reason = "LIMITED_NAME_TOKEN_OVERLAP"
    else:
        status = "NONE"
        reason = "NO_BRAND_NAME_ALIGNMENT"

    return {
        "status": status,
        "reason": reason,
        "similarity": round(similarity, 4),
        "german_brand_tokens": german_tokens,
        "medk_brand_tokens": medk_tokens,
        "shared_brand_tokens": shared_tokens,
    }


def assess_candidate(
    german_product: str,
    medk_generic_name: str,
    source_pack: dict[str, Any],
    candidate: dict[str, Any],
) -> dict[str, Any]:
    product_name = str(
        candidate.get("product_label_name") or ""
    )

    brand = assess_brand_alignment(
        german_product,
        product_name,
        medk_generic_name,
    )

    package = assess_package_compatibility(
        source_pack,
        candidate,
    )

    if (
        brand["status"] == "STRONG"
        and package["status"] == "COMPATIBLE"
    ):
        commercial_status = (
            "BRAND_AND_PACKAGE_ALIGNED_QUANTITY_MATCH"
        )
    elif (
        brand["status"] in {"STRONG", "MODERATE"}
        and package["status"] == "NOT_ASSESSABLE"
    ):
        commercial_status = (
            "BRAND_ALIGNED_QUANTITY_MATCH"
        )
    elif (
        brand["status"] in {"STRONG", "MODERATE"}
        and package["status"] == "COMPATIBLE"
    ):
        commercial_status = (
            "BRAND_AND_PACKAGE_ALIGNED_QUANTITY_MATCH"
        )
    elif package["status"] == "COMPATIBLE":
        commercial_status = (
            "PACKAGE_COMPATIBLE_QUANTITY_MATCH"
        )
    else:
        commercial_status = "QUANTITY_MATCH_ONLY"

    return {
        **candidate,
        "brand_alignment": brand,
        "package_compatibility": package,
        "commercial_pack_candidate_status": (
            commercial_status
        ),
    }


def rank_candidate(candidate: dict[str, Any]) -> tuple:
    status_rank = {
        "BRAND_AND_PACKAGE_ALIGNED_QUANTITY_MATCH": 4,
        "BRAND_ALIGNED_QUANTITY_MATCH": 3,
        "PACKAGE_COMPATIBLE_QUANTITY_MATCH": 2,
        "QUANTITY_MATCH_ONLY": 1,
    }

    brand_rank = {
        "STRONG": 4,
        "MODERATE": 3,
        "WEAK": 2,
        "NONE": 1,
    }

    commercial_status = candidate.get(
        "commercial_pack_candidate_status"
    )

    brand = candidate.get("brand_alignment") or {}

    package = candidate.get(
        "package_compatibility"
    ) or {}

    return (
        status_rank.get(commercial_status, 0),
        brand_rank.get(brand.get("status"), 0),
        package.get("status") == "COMPATIBLE",
        brand.get("similarity", 0.0),
    )


def classify_record(
    record: dict[str, Any],
) -> dict[str, Any]:
    german_product = str(
        record.get("german_product") or ""
    )

    source_pack = record.get("source_pack") or {}

    medk_generic_name = str(
        record.get("medk_generic_name") or ""
    )

    matched_candidates = record.get(
        "matched_medk_products"
    ) or []

    assessed_candidates = [
        assess_candidate(
            german_product,
            medk_generic_name,
            source_pack,
            candidate,
        )
        for candidate in matched_candidates
    ]

    assessed_candidates.sort(
        key=rank_candidate,
        reverse=True,
    )

    best = (
        assessed_candidates[0]
        if assessed_candidates
        else None
    )

    statuses = {
        candidate[
            "commercial_pack_candidate_status"
        ]
        for candidate in assessed_candidates
    }

    if not assessed_candidates:
        overall_status = "NO_QUANTITY_MATCH_CANDIDATE"
    elif (
        "BRAND_AND_PACKAGE_ALIGNED_QUANTITY_MATCH"
        in statuses
    ):
        aligned = [
            candidate
            for candidate in assessed_candidates
            if candidate[
                "commercial_pack_candidate_status"
            ]
            == "BRAND_AND_PACKAGE_ALIGNED_QUANTITY_MATCH"
        ]

        if len(aligned) == 1:
            overall_status = (
                "SINGLE_BRAND_AND_PACKAGE_ALIGNED_CANDIDATE"
            )
        else:
            overall_status = (
                "MULTIPLE_BRAND_AND_PACKAGE_ALIGNED_CANDIDATES"
            )
    elif "BRAND_ALIGNED_QUANTITY_MATCH" in statuses:
        overall_status = "BRAND_ALIGNED_CANDIDATE_FOUND"
    elif "PACKAGE_COMPATIBLE_QUANTITY_MATCH" in statuses:
        overall_status = (
            "PACKAGE_COMPATIBLE_QUANTITY_ONLY"
        )
    else:
        overall_status = "QUANTITY_MATCH_ONLY"

    limitations = [
        (
            "This assessment compares names, unit quantity "
            "and broad package compatibility only."
        ),
        (
            "It does not establish identical market "
            "authorisation, manufacturer, PZN or commercial "
            "pack identity."
        ),
    ]

    if overall_status.startswith("MULTIPLE_"):
        limitations.append(
            "Multiple Med Knowledge products remain plausible."
        )

    if best:
        package_status = best.get(
            "package_compatibility",
            {},
        ).get("status")

        if package_status == "NOT_ASSESSABLE":
            limitations.append(
                "Package presentation could not be "
                "deterministically assessed."
            )

    return {
        "pzn": record.get("pzn"),
        "german_product": german_product,
        "adjudicated_gcn": record.get(
            "adjudicated_gcn"
        ),
        "medk_generic_name": record.get(
            "medk_generic_name"
        ),
        "source_pack": source_pack,
        "quantity_match_status": record.get(
            "pack_match_status"
        ),
        "quantity_matched_candidate_count": len(
            matched_candidates
        ),
        "commercial_pack_assessment_status": (
            overall_status
        ),
        "best_candidate": best,
        "assessed_candidates": assessed_candidates,
        "limitations": limitations,
        "manual_review_required": (
            overall_status
            not in {
                "SINGLE_BRAND_AND_PACKAGE_ALIGNED_CANDIDATE",
            }
        ),
    }


def main() -> None:
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--input",
        type=Path,
        default=DEFAULT_INPUT,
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

    source_records = load_jsonl(args.input)

    quantity_matched_records = [
        record
        for record in source_records
        if record.get("pack_match_status")
        in QUANTITY_MATCH_STATUSES
    ]

    results = [
        classify_record(record)
        for record in quantity_matched_records
    ]

    args.output.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    with args.output.open(
        "w",
        encoding="utf-8",
    ) as handle:
        for result in results:
            handle.write(
                json.dumps(
                    result,
                    ensure_ascii=False,
                )
                + "\n"
            )

    counts = Counter(
        result[
            "commercial_pack_assessment_status"
        ]
        for result in results
    )

    summary = {
        "input_quantity_matched_records": len(
            quantity_matched_records
        ),
        "output_record_count": len(results),
        "status_counts": dict(
            sorted(counts.items())
        ),
        "single_brand_and_package_aligned": counts.get(
            "SINGLE_BRAND_AND_PACKAGE_ALIGNED_CANDIDATE",
            0,
        ),
        "scope": (
            "Second-stage deterministic assessment of "
            "quantity-matched Med Knowledge products using "
            "normalised product-name overlap and broad "
            "package-description compatibility."
        ),
        "important_interpretation": (
            "A brand-and-package-aligned candidate is a "
            "plausible corresponding packaged product. It "
            "is not proof of identical German commercial "
            "pack identity."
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

    print(
        f"Quantity-matched records: "
        f"{len(quantity_matched_records)}"
    )
    print(f"Output: {args.output}")
    print(f"Summary: {args.summary}")

    print("\nSTATUS COUNTS")
    for status, count in counts.most_common():
        print(f"{count:5d}  {status}")


if __name__ == "__main__":
    main()
