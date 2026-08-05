#!/usr/bin/env python3

import json
from collections import Counter
from pathlib import Path


COHORT_FILE = Path(
    "output/medknowledge_pack_matching/"
    "medk_2360_pack_evidence_cohorts.jsonl"
)

MATCH_FILE = Path(
    "output/medknowledge_pack_matching/"
    "medk_2360_description_amice_matches.jsonl"
)

CONFLICT_FILE = Path(
    "output/medknowledge_pack_matching/"
    "medk_2360_sole_presentation_conflicts_classified.jsonl"
)

OUTPUT_FILE = Path(
    "output/medknowledge_pack_matching/"
    "medk_2360_pack_association_final_summary.json"
)


cohort_counts = Counter()
structured_baseline = Counter()

with COHORT_FILE.open(encoding="utf-8") as handle:
    for line in handle:
        if not line.strip():
            continue

        row = json.loads(line)

        cohort = (
            row.get("pack_evidence_cohort")
            or "UNKNOWN"
        )
        cohort_counts[cohort] += 1

        if cohort.startswith("STRUCTURED"):
            match = row.get("bfarm_pack_match") or {}
            status = match.get("status") or "NO_STATUS"
            structured_baseline[status] += 1


overall_description = Counter()
sole_presentation = Counter()
multi_presentation = Counter()
description_only = Counter()
structured_and_description = Counter()

with MATCH_FILE.open(encoding="utf-8") as handle:
    for line in handle:
        if not line.strip():
            continue

        row = json.loads(line)

        status = row.get("match_status") or "UNKNOWN"
        cohort = row.get("pack_evidence_cohort") or "UNKNOWN"
        presentation_count = int(
            row.get("amice_presentation_count") or 0
        )

        overall_description[status] += 1

        if presentation_count == 1:
            sole_presentation[status] += 1
        elif presentation_count > 1:
            multi_presentation[status] += 1

        if cohort == "DESCRIPTION_EVIDENCE_ONLY":
            description_only[status] += 1
        elif cohort == "STRUCTURED_AND_DESCRIPTION_EVIDENCE":
            structured_and_description[status] += 1


conflict_classifications = Counter()

if CONFLICT_FILE.exists():
    with CONFLICT_FILE.open(encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue

            row = json.loads(line)
            classification = (
                row.get("classification")
                or "UNKNOWN"
            )
            conflict_classifications[classification] += 1


structured_total = sum(structured_baseline.values())
description_only_total = sum(description_only.values())
sole_total = sum(sole_presentation.values())
multi_total = sum(multi_presentation.values())

sole_confirmed = (
    sole_presentation["SOLE_PRESENTATION_CONFIRMED"]
    + sole_presentation[
        "SOLE_PRESENTATION_CONTAINER_CONFIRMED"
    ]
)

multi_unique = (
    multi_presentation[
        "UNIQUE_DESCRIPTION_QUANTITY_MATCH"
    ]
    + multi_presentation[
        "UNIQUE_DESCRIPTION_STRUCTURAL_MATCH"
    ]
    + multi_presentation[
        "UNIQUE_CONTAINER_TYPE_MATCH"
    ]
)


summary = {
    "representative_sample": {
        "total_pzns": 2360,
        "pzn_with_amice_presentations": 1904,
        "pzn_without_amice_presentations": 456,
    },
    "pack_evidence_cohorts": dict(cohort_counts),
    "structured_pack_baseline": {
        "total": structured_total,
        "status_counts": dict(structured_baseline),
        "unique_match_count": structured_baseline[
            "UNIQUE_PRESENTATION_MATCH"
        ],
        "unique_match_rate": (
            structured_baseline[
                "UNIQUE_PRESENTATION_MATCH"
            ]
            / structured_total
            if structured_total
            else 0
        ),
        "ambiguous_match_count": structured_baseline[
            "AMBIGUOUS_PRESENTATION_MATCH"
        ],
        "conflict_count": structured_baseline[
            "PACK_CONFLICT"
        ],
    },
    "description_evidence": {
        "total_description_signal_records": sum(
            overall_description.values()
        ),
        "overall_status_counts": dict(
            overall_description
        ),
        "description_only_total": description_only_total,
        "description_only_status_counts": dict(
            description_only
        ),
        "structured_and_description_status_counts": dict(
            structured_and_description
        ),
    },
    "sole_presentation_confirmation": {
        "total": sole_total,
        "confirmed_count": sole_confirmed,
        "confirmed_rate": (
            sole_confirmed / sole_total
            if sole_total
            else 0
        ),
        "status_counts": dict(sole_presentation),
        "remaining_conflict_classifications": dict(
            conflict_classifications
        ),
    },
    "multi_presentation_selection": {
        "total": multi_total,
        "unique_selection_count": multi_unique,
        "unique_selection_rate": (
            multi_unique / multi_total
            if multi_total
            else 0
        ),
        "status_counts": dict(multi_presentation),
    },
    "interpretation": {
        "primary_selection_denominator": (
            "Description-only PZNs with more than one AMIce "
            "presentation."
        ),
        "sole_presentation_note": (
            "Sole-presentation results represent confirmation "
            "of the only presentation on an already verified "
            "document, not selection among alternatives."
        ),
        "association_note": (
            "All results remain inferred PZN-to-presentation "
            "associations because AMIce does not provide an "
            "explicit PZN-to-presentation link."
        ),
    },
}

OUTPUT_FILE.write_text(
    json.dumps(
        summary,
        indent=2,
        ensure_ascii=False,
    )
    + "\n",
    encoding="utf-8",
)

print(json.dumps(
    summary,
    indent=2,
    ensure_ascii=False,
))

print("\nWrote:")
print(OUTPUT_FILE)
