#!/usr/bin/env python3

import json
from collections import Counter
from pathlib import Path


INPUT = Path(
    "output/medknowledge_pack_matching/"
    "medk_2360_conventional_absence_groups.json"
)

OUTPUT = Path(
    "output/medknowledge_pack_matching/"
    "medk_2360_generic_gap_classification.json"
)

SUMMARY = Path(
    "output/medknowledge_pack_matching/"
    "medk_2360_generic_gap_classification_summary.json"
)


CLASSIFICATIONS = {
    "ABSENCE-GROUP-01": {
        "status": "EXACT_GENERIC_FORMULATION_NOT_FOUND",
        "crm_action": "CREATE_GENERIC_BRAND_AND_PACK_CONTENT",
        "reason": (
            "German formulation contains ramipril, amlodipine "
            "and hydrochlorothiazide. Proposed GCNs contain only "
            "ramipril and amlodipine."
        ),
    },
    "ABSENCE-GROUP-02": {
        "status": "EXISTING_GENERIC_NO_PRODUCT_CONTENT",
        "crm_action": "REUSE_GENERIC_CREATE_BRAND_AND_PACK",
        "reason": (
            "Glycerin rectal enema generic structure exists, "
            "but no packaged products are linked to the GCN."
        ),
    },
    "ABSENCE-GROUP-03": {
        "status": "EXACT_GENERIC_FORMULATION_NOT_FOUND",
        "crm_action": "CREATE_GENERIC_BRAND_AND_PACK_CONTENT",
        "reason": (
            "Proposed intravenous solution contains a different "
            "electrolyte composition from the German product."
        ),
    },
    "ABSENCE-GROUP-04": {
        "status": "EXACT_GENERIC_FORMULATION_NOT_FOUND",
        "crm_action": "CREATE_GENERIC_BRAND_AND_PACK_CONTENT",
        "reason": (
            "Proposed GCN includes neomycin and has an ophthalmic "
            "route; the German product is bacitracin, polymyxin B "
            "and hydrocortisone for otic use."
        ),
    },
    "ABSENCE-GROUP-05": {
        "status": "EXACT_GENERIC_FORMULATION_NOT_FOUND",
        "crm_action": "CREATE_GENERIC_BRAND_AND_PACK_CONTENT",
        "reason": (
            "Lidocaine gel exists as a topical concept, but the "
            "German product has an intrauterine route."
        ),
    },
    "ABSENCE-GROUP-06": {
        "status": "EXISTING_GENERIC_AND_PRODUCT_CONTENT",
        "crm_action": "REUSE_GENERIC_CREATE_OR_LINK_GERMAN_BRAND_PACK",
        "reason": (
            "A closely corresponding hydroxocobalamin, folate, "
            "vitamin B6 and lidocaine intramuscular concept exists "
            "with packaged-product content."
        ),
    },
    "ABSENCE-GROUP-07": {
        "status": "EXISTING_GENERIC_AND_PRODUCT_CONTENT",
        "crm_action": "REUSE_GENERIC_CREATE_OR_LINK_GERMAN_BRAND_PACK",
        "reason": (
            "Penicillin G benzathine and lidocaine intramuscular "
            "content exists with a corresponding packaged product."
        ),
    },
    "ABSENCE-GROUP-08": {
        "status": "EXACT_GENERIC_FORMULATION_NOT_FOUND",
        "crm_action": "CREATE_GENERIC_BRAND_AND_PACK_CONTENT",
        "reason": (
            "The proposed concept is an HFA metered-dose aerosol; "
            "the German product is a nebuliser solution."
        ),
    },
    "ABSENCE-GROUP-09": {
        "status": "EXACT_GENERIC_FORMULATION_NOT_FOUND",
        "crm_action": "CREATE_GENERIC_BRAND_AND_PACK_CONTENT",
        "reason": (
            "The proposed concept contains atorvastatin rather than "
            "rosuvastatin and is a tablet rather than a capsule."
        ),
    },
    "ABSENCE-GROUP-10": {
        "status": "EXISTING_GENERIC_NO_PRODUCT_CONTENT",
        "crm_action": "REUSE_GENERIC_CREATE_BRAND_AND_PACK",
        "reason": (
            "Tilidine and naloxone oral drops generic structure "
            "exists, but no packaged products are linked."
        ),
    },
    "ABSENCE-GROUP-11": {
        "status": "EXISTING_GENERIC_NO_PRODUCT_CONTENT",
        "crm_action": "REUSE_GENERIC_CREATE_BRAND_AND_PACK",
        "reason": (
            "Tilidine and naloxone extended-release tablet generic "
            "structure exists, but no packaged products are linked."
        ),
    },
    "ABSENCE-GROUP-12": {
        "status": "EXISTING_GENERIC_AND_PRODUCT_CONTENT",
        "crm_action": "REUSE_GENERIC_CREATE_OR_LINK_GERMAN_BRAND_PACK",
        "reason": (
            "Paliperidone palmitate intramuscular syringe content "
            "exists with a corresponding packaged product under "
            "another regional brand."
        ),
    },
}


def main() -> None:
    groups = json.loads(INPUT.read_text(encoding="utf-8"))

    output = []

    for group in groups:
        group_id = group["group_id"]

        if group_id not in CLASSIFICATIONS:
            raise RuntimeError(
                f"No classification supplied for {group_id}"
            )

        classification = CLASSIFICATIONS[group_id]

        output.append({
            **group,
            "generic_gap_status": classification["status"],
            "recommended_crm_action": classification["crm_action"],
            "classification_reason": classification["reason"],
            "classification_basis": (
                "Deterministic comparison of source ingredients, "
                "dose form and route against the rejected hybrid GCN."
            ),
        })

    OUTPUT.write_text(
        json.dumps(
            output,
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    group_counts = Counter(
        row["generic_gap_status"]
        for row in output
    )

    pzn_counts = Counter()

    for row in output:
        pzn_counts[
            row["generic_gap_status"]
        ] += row["pzn_count"]

    action_group_counts = Counter(
        row["recommended_crm_action"]
        for row in output
    )

    summary = {
        "clinical_signature_count": len(output),
        "pzn_count": sum(
            row["pzn_count"]
            for row in output
        ),
        "status_counts_by_clinical_signature": dict(
            group_counts.most_common()
        ),
        "status_counts_by_pzn": dict(
            pzn_counts.most_common()
        ),
        "crm_action_counts_by_clinical_signature": dict(
            action_group_counts.most_common()
        ),
        "exact_generic_creation_candidate_count": (
            group_counts[
                "EXACT_GENERIC_FORMULATION_NOT_FOUND"
            ]
        ),
        "interpretation": (
            "Exact-generic creation candidates are formulation-level "
            "gaps based on comparison with the rejected candidate GCN. "
            "They are not proof that no other suitable GCN exists "
            "elsewhere in Med Knowledge."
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

    print(f"Clinical signatures classified: {len(output)}")
    print(
        "Exact generic creation candidates:",
        group_counts[
            "EXACT_GENERIC_FORMULATION_NOT_FOUND"
        ],
    )
    print(f"Output: {OUTPUT}")
    print(f"Summary: {SUMMARY}")

    print("\nGENERIC GAP STATUS")

    for status, count in group_counts.most_common():
        print(
            f"{count:3d} clinical signatures | "
            f"{pzn_counts[status]:3d} PZNs | "
            f"{status}"
        )


if __name__ == "__main__":
    main()
