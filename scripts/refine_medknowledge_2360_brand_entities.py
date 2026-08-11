#!/usr/bin/env python3

import json
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any


INPUT = Path(
    "output/medknowledge_pack_matching/"
    "medk_2360_brand_content_status.jsonl"
)

OUTPUT = Path(
    "output/medknowledge_pack_matching/"
    "medk_2360_brand_entity_status.jsonl"
)

SUMMARY = Path(
    "output/medknowledge_pack_matching/"
    "medk_2360_brand_entity_status_summary.json"
)


DEVICE_OR_PLATFORM_TOKENS = {
    "ellipta",
    "breezhaler",
    "elpenhaler",
    "turbuhaler",
    "diskus",
    "accuhaler",
    "respimat",
    "easyhaler",
    "nexthaler",
    "genuair",
    "handihaler",
    "novolizer",
    "autohaler",
    "flexhaler",
    "kwikpen",
    "flexpen",
    "solostar",
    "flextouch",
    "innolet",
    "penfill",
    "dcs",
}


NON_BRAND_QUALIFIERS = {
    "akut",
    "duo",
    "gyn",
    "iv",
    "la",
    "xl",
    "sr",
    "mr",
    "retard",
    "peripher",
    "peripheral",
    "zentral",
    "central",
    "ntense",
    "extra",
    "nitrogen",
    "novo",
    "plus",
    "forte",
    "mite",
    "combi",
    "kombi",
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


def normalise(value: Any) -> str:
    text = remove_accents(str(value or "").lower())
    text = text.replace("ß", "ss")
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def tokens(value: Any) -> list[str]:
    return [
        token
        for token in normalise(value).split()
        if len(token) >= 2
    ]


def candidate_brand_name(
    candidate: dict[str, Any],
) -> str:
    return str(
        candidate.get("product_brand_name")
        or candidate.get("brand_medid_description")
        or candidate.get("product_label_name")
        or ""
    )


def candidate_identity(
    candidate: dict[str, Any],
) -> str:
    brand_medid = candidate.get("brand_medid")

    if brand_medid not in (None, ""):
        return f"BRAND_MEDID:{brand_medid}"

    return (
        "NORMALISED_BRAND:"
        + normalise(candidate_brand_name(candidate))
    )


def distinctive_shared_tokens(
    assessment: dict[str, Any],
) -> list[str]:
    shared = (
        assessment.get("shared_non_generic_tokens")
        or []
    )

    return [
        token
        for token in shared
        if token not in DEVICE_OR_PLATFORM_TOKENS
        and token not in NON_BRAND_QUALIFIERS
    ]


def refine_candidate(
    candidate: dict[str, Any],
) -> dict[str, Any]:
    best = candidate.get("best_name_assessment") or {}
    alignment = best.get("alignment") or {}

    original_status = alignment.get("status")
    distinctive_shared = distinctive_shared_tokens(
        alignment
    )

    german_tokens = set(
        alignment.get("german_non_generic_tokens")
        or []
    )
    medk_tokens = set(
        alignment.get("medk_non_generic_tokens")
        or []
    )

    device_only_shared = (
        bool(german_tokens & medk_tokens)
        and not distinctive_shared
    )

    if original_status == "STRONG":
        refined_status = "STRONG"
        reason = "ORIGINAL_STRONG_NON_GENERIC_ALIGNMENT"

    elif distinctive_shared:
        refined_status = "STRONG"
        reason = "DISTINCTIVE_SHARED_BRAND_TOKEN"

    elif device_only_shared:
        refined_status = "NONE"
        reason = "SHARED_DEVICE_OR_PLATFORM_TOKEN_ONLY"

    elif original_status == "MODERATE":
        refined_status = "POSSIBLE"
        reason = "MODERATE_NON_GENERIC_ALIGNMENT"

    else:
        refined_status = "NONE"
        reason = "NO_DISTINCTIVE_BRAND_ALIGNMENT"

    return {
        **candidate,
        "brand_entity_identity": candidate_identity(
            candidate
        ),
        "refined_brand_alignment": {
            "status": refined_status,
            "reason": reason,
            "distinctive_shared_tokens": (
                distinctive_shared
            ),
        },
    }


def classify_record(
    record: dict[str, Any],
) -> dict[str, Any]:
    output = {
        **record,
        "brand_entity_status": None,
        "matching_brand_entity_count": 0,
        "matching_brand_entities": [],
        "best_brand_entity_candidate": None,
    }

    if record.get("selected_gcn") is None:
        output["brand_entity_status"] = (
            "BRAND_NOT_ASSESSABLE_NO_GENERIC_TARGET"
        )
        return output

    if (
        record.get("brand_content_status")
        == "NO_MEDK_PACKAGED_OR_BRAND_PRODUCT_CONTENT"
    ):
        output["brand_entity_status"] = (
            "NO_EXISTING_COMMERCIAL_CONTENT"
        )
        return output

    refined = [
        refine_candidate(candidate)
        for candidate in (
            record.get("brand_candidates") or []
        )
    ]

    matching = [
        candidate
        for candidate in refined
        if (
            candidate.get("refined_brand_alignment")
            or {}
        ).get("status") == "STRONG"
    ]

    grouped = defaultdict(list)

    for candidate in matching:
        grouped[
            candidate["brand_entity_identity"]
        ].append(candidate)

    entities = []

    for identity, candidates in grouped.items():
        representative = candidates[0]

        entities.append(
            {
                "brand_entity_identity": identity,
                "brand_medid": representative.get(
                    "brand_medid"
                ),
                "brand_name": candidate_brand_name(
                    representative
                ),
                "matching_product_count": len(
                    candidates
                ),
                "representative_candidate": (
                    representative
                ),
            }
        )

    entities.sort(
        key=lambda entity: (
            entity["matching_product_count"],
            entity["brand_name"],
        ),
        reverse=True,
    )

    output["matching_brand_entity_count"] = len(
        entities
    )
    output["matching_brand_entities"] = entities
    output["best_brand_entity_candidate"] = (
        entities[0]
        if entities
        else None
    )

    if len(entities) == 1:
        output["brand_entity_status"] = (
            "EXISTING_BRAND_ENTITY_FOUND"
        )
    elif len(entities) > 1:
        output["brand_entity_status"] = (
            "MULTIPLE_EXISTING_BRAND_ENTITIES_FOUND"
        )
    else:
        output["brand_entity_status"] = (
            "NO_EXISTING_BRAND_ENTITY_FOUND"
        )

    return output


def main() -> None:
    records = load_jsonl(INPUT)
    output_records = [
        classify_record(record)
        for record in records
    ]

    with OUTPUT.open("w", encoding="utf-8") as handle:
        for record in output_records:
            handle.write(
                json.dumps(
                    record,
                    ensure_ascii=False,
                )
                + "\n"
            )

    counts = Counter(
        record["brand_entity_status"]
        for record in output_records
    )

    linked = [
        record
        for record in output_records
        if record.get("selected_gcn") is not None
    ]

    summary = {
        "record_count": len(output_records),
        "records_with_selected_gcn": len(linked),
        "brand_entity_status_counts": dict(
            counts.most_common()
        ),
        "records_with_existing_brand_entity": sum(
            record["brand_entity_status"]
            in {
                "EXISTING_BRAND_ENTITY_FOUND",
                "MULTIPLE_EXISTING_BRAND_ENTITIES_FOUND",
            }
            for record in linked
        ),
        "records_with_no_existing_brand_entity": sum(
            record["brand_entity_status"]
            == "NO_EXISTING_BRAND_ENTITY_FOUND"
            for record in linked
        ),
        "records_with_no_existing_commercial_content": sum(
            record["brand_entity_status"]
            == "NO_EXISTING_COMMERCIAL_CONTENT"
            for record in linked
        ),
        "interpretation": (
            "Matching product records are deduplicated into "
            "distinct brand entities using brand MEDID where "
            "available. Shared device/platform tokens alone "
            "are not treated as brand evidence."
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

    print(f"Records written: {len(output_records):,}")
    print(f"Output: {OUTPUT}")
    print(f"Summary: {SUMMARY}")

    print("\nBRAND ENTITY STATUS")
    for status, count in counts.most_common():
        print(f"{count:5d}  {status}")


if __name__ == "__main__":
    main()
