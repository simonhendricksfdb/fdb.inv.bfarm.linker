from __future__ import annotations

import argparse
import json
import re
import sys
import time
import unicodedata
from collections import defaultdict
from pathlib import Path
from typing import Any

from rapidfuzz import fuzz, process


SOURCE_PATH = Path(
    "output/medknowledge_mapping/development/review_sample/"
    "medk_matching_review_sample_100.jsonl"
)

INDEX_PATH = Path(
    "output/medknowledge_mapping/reference/"
    "medknowledge_gcn_retrieval_index.jsonl"
)

OUTPUT_DIR = Path(
    "output/medknowledge_mapping/development/review_sample"
)

OUTPUT_JSONL = (
    OUTPUT_DIR
    / "medk_matching_review_sample_100_candidates.jsonl"
)

SUMMARY_JSON = (
    OUTPUT_DIR
    / "medk_matching_review_sample_100_candidates_summary.json"
)

TOP_NAME_TERMS = 40
TOP_INGREDIENT_TERMS = 25
TOP_FINAL_CANDIDATES = 10
TOP_STRUCTURED_CANDIDATES = 100


PARENTERAL_NUTRITION_TERMS = {
    "amino acid",
    "amino ac",
    "parenteral amino",
    "dextrose",
    "glucose",
    "fat emulsion",
    "fat emulsions",
    "soybean oil",
    "soy oil",
    "olive oil",
    "fish oil",
    "medium chain triglycerides",
    "mct",
    "parenteral electrolytes",
    "electrolytes",
    "lytes",
}


SOURCE_PARENTERAL_TERMS = {
    "alanin",
    "arginin",
    "glycin",
    "histidin",
    "isoleucin",
    "leucin",
    "lysin",
    "methionin",
    "phenylalanin",
    "threonin",
    "tryptophan",
    "valin",
    "glucose",
    "sojaol",
    "olivenol",
    "fischol",
    "triglyceride",
}


TERM_REPLACEMENTS = {
    # Complete German/English ingredient aliases must
    # precede the more general component replacements.
    "macrogol 3350": "polyethylene glycol 3350",
    "peg 3350": "polyethylene glycol 3350",
    "natriumalendronat": "alendronate sodium",
    "alendronsaure": "alendronic acid",
    "dexamethason": "dexamethasone",
    "cinchocainhydrochlorid": "dibucaine hcl",
    "cinchocain": "dibucaine",
    "butan 1 3 diol": "1 3 butanediol",
    "harnstoff": "urea",
    "macrogollaurylether": "laureth",
    "weinrebenblatter te mit wasser": "grape leaf extract",
    "weinrebenblatter": "grape leaf extract",
    "rosskastaniensamen te mit ethanol ethanol wasser % angaben": (
        "aescin in horse chestnut"
    ),
    "rosskastaniensamen": "aescin in horse chestnut",
    "triterpenglycoside o w a": "aescin",
    "natriumhydrogencarbonat": "sodium bicarbonate",
    "sodium bicarb": "sodium bicarbonate",
    "natriumchlorid": "sodium chloride",
    "kaliumchlorid": "potassium chloride",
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
    "filmtablette": "tablet",
    "filmtabletten": "tablet",
    "tablette": "tablet",
    "tabletten": "tablet",
    "kapsel": "capsule",
    "kapseln": "capsule",
    "hartkapsel": "capsule",
    "hartkapseln": "capsule",
    "sirup": "syrup",
    "salbe": "ointment",
    "creme": "cream",
    "gel": "gel",
    "tropfen": "drops",
    "losung": "solution",
    "flussigkeit": "liquid",
    "retardtablette": "extended release tablet",
    "retardtabletten": "extended release tablet",
    "hepatitis a virus inaktiviert": "hepatitis a virus vaccine",
    "hepatitis b oberflachenantigen rdna": "hepatitis b virus vaccine recombinant",
    "hepatitis b oberflachenantigen": "hepatitis b virus vaccine recombinant",
}


def is_source_parenteral_nutrition(
    record: dict[str, Any],
) -> bool:
    routes = " ".join(
        normalise(value)
        for value in (
            record.get("routes")
            or []
        )
    )

    forms = " ".join(
        normalise(value)
        for value in (
            record.get("dose_forms")
            or []
        )
    )

    ingredients = [
        normalise(value)
        for value in (
            record.get("ingredient_names")
            or []
        )
    ]

    intravenous = any(
        term in routes
        for term in {
            "intravenos",
            "intravenous",
            "zentrale vene",
        }
    )

    infusion_form = any(
        term in forms
        for term in {
            "infusion",
            "emulsion",
        }
    )

    matching_terms = {
        term
        for ingredient in ingredients
        for term in SOURCE_PARENTERAL_TERMS
        if term in ingredient
    }

    amino_acid_count = sum(
        1
        for ingredient in ingredients
        if any(
            term in ingredient
            for term in {
                "alanin",
                "arginin",
                "glycin",
                "histidin",
                "isoleucin",
                "leucin",
                "lysin",
                "methionin",
                "phenylalanin",
                "threonin",
                "tryptophan",
                "valin",
            }
        )
    )

    return (
        intravenous
        and infusion_form
        and (
            amino_acid_count >= 4
            or len(matching_terms) >= 5
        )
    )


def is_target_parenteral_nutrition(
    record: dict[str, Any],
) -> bool:
    route = normalise(
        record.get("route")
    )

    form = normalise(
        record.get("dose_form")
    )

    searchable_text = " ".join(
        normalise(value)
        for value in [
            record.get("generic_name"),
            *(
                record.get("names")
                or []
            ),
            *(
                record.get(
                    "ingredient_names"
                )
                or []
            ),
        ]
        if value
    )

    intravenous = (
        "intravenous" in route
    )

    compatible_form = any(
        term in form
        for term in {
            "emulsion",
            "solution",
            "bag",
            "container",
        }
    )

    matching_terms = {
        term
        for term in PARENTERAL_NUTRITION_TERMS
        if term in searchable_text
    }

    has_core_nutrition_term = any(
        term in searchable_text
        for term in {
            "amino acid",
            "amino ac",
            "parenteral amino",
        }
    )

    return (
        intravenous
        and compatible_form
        and has_core_nutrition_term
        and len(matching_terms) >= 2
    )


def route_family(value: Any) -> str | None:
    text = normalise(value)

    if not text:
        return None

    mappings = {
        "oral": "ORAL",
        "zum einnehmen": "ORAL",
        "intravenos": "INJECTION",
        "intravenous": "INJECTION",
        "intramuskular": "INJECTION",
        "intramuscular": "INJECTION",
        "subkutan": "INJECTION",
        "subcutaneous": "INJECTION",
        "injection": "INJECTION",
        "injektion": "INJECTION",
        "ophthalmic": "OPHTHALMIC",
        "bindehautsack": "OPHTHALMIC",
        "auge": "OPHTHALMIC",
        "topical": "TOPICAL",
        "transdermal": "TOPICAL",
        "haut": "TOPICAL",
        "otic": "OTIC",
        "ohr": "OTIC",
        "nasal": "NASAL",
        "inhalation": "INHALATION",
        "rectal": "RECTAL",
        "rektal": "RECTAL",
        "vaginal": "VAGINAL",
    }

    for term, family in mappings.items():
        if term in text:
            return family

    return None


def form_family(value: Any) -> str | None:
    text = normalise(value)

    if not text:
        return None

    mappings = {
        "tablet": "TABLET",
        "tablette": "TABLET",
        "capsule": "CAPSULE",
        "kapsel": "CAPSULE",
        "ampul": "INJECTION",
        "vial": "INJECTION",
        "syringe": "INJECTION",
        "injection": "INJECTION",
        "injektion": "INJECTION",
        "infusion": "INJECTION",
        "drops": "DROPS",
        "tropfen": "DROPS",
        "gel": "TOPICAL_SEMISOLID",
        "cream": "TOPICAL_SEMISOLID",
        "creme": "TOPICAL_SEMISOLID",
        "ointment": "TOPICAL_SEMISOLID",
        "salbe": "TOPICAL_SEMISOLID",
        "patch": "PATCH",
        "pflaster": "PATCH",
        "solution": "SOLUTION",
        "losung": "SOLUTION",
        "suspension": "SUSPENSION",
        "powder": "POWDER",
        "pulver": "POWDER",
        "emulsion": "EMULSION",
    }

    for term, family in mappings.items():
        if term in text:
            return family

    return None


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

    text = re.sub(
        r"[^a-z0-9%]+",
        " ",
        text,
    )

    text = re.sub(
        r"\s+",
        " ",
        text,
    ).strip()

    for source, target in TERM_REPLACEMENTS.items():
        text = re.sub(
            rf"\b{re.escape(source)}\b",
            target,
            text,
        )

    verbose_carbomer_description = (
        text.startswith("carbomer ")
        and (
            "viskositat" in text
            or "usp nf kennziffer" in text
            or "angaben zur zusammensetzung" in text
        )
    )

    if verbose_carbomer_description:
        text = "carbomer"

    verbose_macrogol_lauryl_ether = (
        text.startswith("laureth ")
        and "oxyethylen einheiten" in text
        and "zwischen 3 und 23" in text
    )

    if verbose_macrogol_lauryl_ether:
        text = "laureth 9"

    return re.sub(
        r"\s+",
        " ",
        text,
    ).strip()


def best_similarity(
    source: str,
    targets: list[str],
) -> float:
    if not source or not targets:
        return 0.0

    return max(
        fuzz.WRatio(
            source,
            target,
        )
        for target in targets
        if target
    ) / 100.0


def ingredient_set_score(
    source_names: list[str],
    target_names: list[str],
) -> dict[str, Any]:
    source = [
        normalise(value)
        for value in source_names
        if normalise(value)
    ]

    target = [
        normalise(value)
        for value in target_names
        if normalise(value)
    ]

    if not source or not target:
        return {
            "score": 0.0,
            "source_coverage": 0.0,
            "target_coverage": 0.0,
            "matches": [],
        }

    source_matches = []
    source_scores = []

    for source_name in source:
        best_target = ""
        best_score = 0.0

        for target_name in target:
            score = fuzz.WRatio(
                source_name,
                target_name,
            ) / 100.0

            if score > best_score:
                best_score = score
                best_target = target_name

        source_scores.append(best_score)

        source_matches.append(
            {
                "source": source_name,
                "target": best_target,
                "score": round(
                    best_score,
                    4,
                ),
            }
        )

    target_scores = []

    for target_name in target:
        target_scores.append(
            max(
                fuzz.WRatio(
                    target_name,
                    source_name,
                ) / 100.0
                for source_name in source
            )
        )

    source_coverage = (
        sum(source_scores)
        / len(source_scores)
    )

    target_coverage = (
        sum(target_scores)
        / len(target_scores)
    )

    if source_coverage + target_coverage:
        score = (
            2
            * source_coverage
            * target_coverage
            / (
                source_coverage
                + target_coverage
            )
        )
    else:
        score = 0.0

    return {
        "score": round(score, 4),
        "source_coverage": round(
            source_coverage,
            4,
        ),
        "target_coverage": round(
            target_coverage,
            4,
        ),
        "matches": source_matches,
    }


def main() -> int:
    global SOURCE_PATH
    global OUTPUT_DIR
    global OUTPUT_JSONL
    global SUMMARY_JSON

    parser = argparse.ArgumentParser(
        description=(
            "Retrieve MedKnowledge candidates "
            "for a source-feature dataset."
        )
    )

    parser.add_argument(
        "--source",
        type=Path,
        default=SOURCE_PATH,
        help="Input source-feature JSONL file.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=OUTPUT_DIR,
        help="Directory for candidate outputs.",
    )
    parser.add_argument(
        "--output-prefix",
        default="medk_matching_review_sample_100",
        help="Filename prefix for generated outputs.",
    )
    parser.add_argument(
        "--expected-records",
        type=int,
        default=None,
        help=(
            "Optional expected source-record count. "
            "The command fails if it differs."
        ),
    )
    parser.add_argument(
        "--pzn",
        help=(
            "Process only one PZN and write "
            "PZN-specific output files."
        ),
    )

    args = parser.parse_args()

    SOURCE_PATH = args.source
    OUTPUT_DIR = args.output_dir

    OUTPUT_JSONL = (
        OUTPUT_DIR
        / f"{args.output_prefix}_candidates.jsonl"
    )
    SUMMARY_JSON = (
        OUTPUT_DIR
        / f"{args.output_prefix}_candidates_summary.json"
    )

    if args.pzn:
        safe_pzn = re.sub(
            r"[^0-9A-Za-z_-]+",
            "_",
            args.pzn,
        )

        OUTPUT_JSONL = (
            OUTPUT_DIR
            / (
                f"{args.output_prefix}_"
                f"{safe_pzn}_candidates.jsonl"
            )
        )

        SUMMARY_JSON = (
            OUTPUT_DIR
            / (
                f"{args.output_prefix}_"
                f"{safe_pzn}_candidates_summary.json"
            )
        )

    if not SOURCE_PATH.exists():
        raise SystemExit(
            f"Missing source features: {SOURCE_PATH}"
        )

    if not INDEX_PATH.exists():
        raise SystemExit(
            f"Missing retrieval index: {INDEX_PATH}"
        )

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    source_records = [
        json.loads(line)
        for line in SOURCE_PATH.read_text(
            encoding="utf-8"
        ).splitlines()
        if line.strip()
    ]

    if (
        args.expected_records is not None
        and len(source_records)
        != args.expected_records
    ):
        raise SystemExit(
            "Expected "
            f"{args.expected_records:,} source records, "
            f"found {len(source_records):,}."
        )

    if args.pzn:
        source_records = [
            record
            for record in source_records
            if str(record.get("pzn") or "")
            == args.pzn
        ]

        if not source_records:
            raise SystemExit(
                f"PZN {args.pzn} was not found "
                f"in {SOURCE_PATH}."
            )

        if len(source_records) > 1:
            raise SystemExit(
                f"PZN {args.pzn} matched "
                f"{len(source_records)} records; "
                "expected exactly one."
            )

    index_records: list[
        dict[str, Any]
    ] = []

    records_by_gcn: dict[
        int,
        dict[str, Any],
    ] = {}

    name_to_gcns: dict[
        str,
        set[int],
    ] = defaultdict(set)

    ingredient_to_gcns: dict[
        str,
        set[int],
    ] = defaultdict(set)

    gcns_by_route_family: dict[
        str,
        set[int],
    ] = defaultdict(set)

    gcns_by_form_family: dict[
        str,
        set[int],
    ] = defaultdict(set)

    parenteral_nutrition_gcns: set[int] = set()

    for line in INDEX_PATH.read_text(
        encoding="utf-8"
    ).splitlines():
        if not line.strip():
            continue

        record = json.loads(line)

        gcn = int(record["gcn_seqno"])

        index_records.append(record)
        records_by_gcn[gcn] = record

        if is_target_parenteral_nutrition(
            record
        ):
            parenteral_nutrition_gcns.add(
                gcn
            )

        target_route_family = route_family(
            record.get("route")
        )

        if target_route_family:
            gcns_by_route_family[
                target_route_family
            ].add(gcn)

        target_form_family = form_family(
            record.get("dose_form")
        )

        if target_form_family:
            gcns_by_form_family[
                target_form_family
            ].add(gcn)

        for name in (
            record.get(
                "normalised_names"
            )
            or []
        ):
            if name:
                name_to_gcns[name].add(gcn)

        for ingredient in (
            record.get(
                "normalised_ingredient_names"
            )
            or []
        ):
            if ingredient:
                ingredient_to_gcns[
                    ingredient
                ].add(gcn)

    name_vocabulary = sorted(
        name_to_gcns
    )

    ingredient_vocabulary = sorted(
        ingredient_to_gcns
    )

    output_records = []

    candidate_count_profile = defaultdict(
        int
    )

    records_with_name_candidates = 0
    records_with_ingredient_candidates = 0
    records_with_no_candidates = 0

    retrieval_started_at = time.monotonic()
    total_source_records = len(source_records)

    for source_index, source in enumerate(
        source_records,
        start=1,
    ):
        product_name = normalise(
            source.get("product_name")
        )

        source_ingredients = [
            value
            for value in (
                source.get(
                    "ingredient_names"
                )
                or []
            )
            if normalise(value)
        ]

        candidate_sources: dict[
            int,
            dict[str, Any],
        ] = {}

        source_is_parenteral_nutrition = (
            is_source_parenteral_nutrition(
                source
            )
        )

        if source_is_parenteral_nutrition:
            for gcn in (
                parenteral_nutrition_gcns
            ):
                evidence = (
                    candidate_sources.setdefault(
                        gcn,
                        {
                            "name_retrieval_score": 0.0,
                            "ingredient_retrieval_score": 0.0,
                            "retrieval_routes": set(),
                            "matched_name_terms": [],
                            "matched_ingredient_terms": [],
                        },
                    )
                )

                evidence[
                    "retrieval_routes"
                ].add(
                    "PARENTERAL_NUTRITION"
                )

        if product_name:
            name_matches = process.extract(
                product_name,
                name_vocabulary,
                scorer=fuzz.WRatio,
                limit=TOP_NAME_TERMS,
                score_cutoff=35,
            )

            for matched_name, score, _ in name_matches:
                for gcn in name_to_gcns[
                    matched_name
                ]:
                    evidence = (
                        candidate_sources.setdefault(
                            gcn,
                            {
                                "name_retrieval_score": 0.0,
                                "ingredient_retrieval_score": 0.0,
                                "retrieval_routes": set(),
                                "matched_name_terms": [],
                                "matched_ingredient_terms": [],
                            },
                        )
                    )

                    value = score / 100.0

                    evidence[
                        "name_retrieval_score"
                    ] = max(
                        evidence[
                            "name_retrieval_score"
                        ],
                        value,
                    )

                    evidence[
                        "retrieval_routes"
                    ].add("NAME")

                    evidence[
                        "matched_name_terms"
                    ].append(
                        {
                            "source": product_name,
                            "target": matched_name,
                            "score": round(
                                value,
                                4,
                            ),
                        }
                    )

        if any(
            "NAME"
            in evidence["retrieval_routes"]
            for evidence in candidate_sources.values()
        ):
            records_with_name_candidates += 1

        for source_ingredient in (
            source_ingredients
        ):
            normalised_source = normalise(
                source_ingredient
            )

            ingredient_matches = process.extract(
                normalised_source,
                ingredient_vocabulary,
                scorer=fuzz.WRatio,
                limit=TOP_INGREDIENT_TERMS,
                score_cutoff=45,
            )

            for (
                matched_ingredient,
                score,
                _,
            ) in ingredient_matches:
                for gcn in ingredient_to_gcns[
                    matched_ingredient
                ]:
                    evidence = (
                        candidate_sources.setdefault(
                            gcn,
                            {
                                "name_retrieval_score": 0.0,
                                "ingredient_retrieval_score": 0.0,
                                "retrieval_routes": set(),
                                "matched_name_terms": [],
                                "matched_ingredient_terms": [],
                            },
                        )
                    )

                    value = score / 100.0

                    evidence[
                        "ingredient_retrieval_score"
                    ] = max(
                        evidence[
                            "ingredient_retrieval_score"
                        ],
                        value,
                    )

                    evidence[
                        "retrieval_routes"
                    ].add("INGREDIENT")

                    evidence[
                        "matched_ingredient_terms"
                    ].append(
                        {
                            "source": normalised_source,
                            "target": matched_ingredient,
                            "score": round(
                                value,
                                4,
                            ),
                        }
                    )

        if any(
            "INGREDIENT"
            in evidence["retrieval_routes"]
            for evidence in candidate_sources.values()
        ):
            records_with_ingredient_candidates += 1

        source_route_families = {
            family
            for value in (
                source.get("routes")
                or []
            )
            if (
                family := route_family(value)
            )
        }

        source_form_families = {
            family
            for value in (
                source.get("dose_forms")
                or []
            )
            if (
                family := form_family(value)
            )
        }

        source_product_name = normalise(
            source.get("product_name")
        )

        otic_drops_presentation = (
            "OTIC" in source_route_families
            and (
                "ohrentropfen"
                in source_product_name
                or "ear drops"
                in source_product_name
            )
        )

        if otic_drops_presentation:
            source_form_families.add(
                "DROPS"
            )

        structured_pool: set[int] = set()

        for route_value in source_route_families:
            structured_pool.update(
                gcns_by_route_family.get(
                    route_value,
                    set(),
                )
            )

        if source_form_families:
            form_pool: set[int] = set()

            for form_value in source_form_families:
                form_pool.update(
                    gcns_by_form_family.get(
                        form_value,
                        set(),
                    )
                )

            if structured_pool:
                structured_pool &= form_pool
            else:
                structured_pool = form_pool

        structured_ranked = []
        partial_presentation_gcns: set[int] = (
            set()
        )

        for gcn in structured_pool:
            target = records_by_gcn[gcn]

            ingredient_result = (
                ingredient_set_score(
                    source_ingredients,
                    target.get(
                        "ingredient_names"
                    )
                    or [],
                )
            )

            strong_source_match_count = sum(
                1
                for match in (
                    ingredient_result.get(
                        "matches"
                    )
                    or []
                )
                if match.get("score", 0.0)
                >= 0.90
            )

            if (
                strong_source_match_count >= 2
                and ingredient_result.get(
                    "target_coverage",
                    0.0,
                )
                >= 0.90
            ):
                partial_presentation_gcns.add(
                    gcn
                )

            structured_ranked.append(
                (
                    ingredient_result["score"],
                    gcn,
                )
            )

        structured_ranked.sort(
            reverse=True
        )

        for gcn in partial_presentation_gcns:
            evidence = (
                candidate_sources.setdefault(
                    gcn,
                    {
                        "name_retrieval_score": 0.0,
                        "ingredient_retrieval_score": 0.0,
                        "retrieval_routes": set(),
                        "matched_name_terms": [],
                        "matched_ingredient_terms": [],
                    },
                )
            )

            evidence[
                "retrieval_routes"
            ].add(
                "PARTIAL_INGREDIENT_SET_WITH_PRESENTATION"
            )

        for _, gcn in structured_ranked[
            :TOP_STRUCTURED_CANDIDATES
        ]:
            evidence = (
                candidate_sources.setdefault(
                    gcn,
                    {
                        "name_retrieval_score": 0.0,
                        "ingredient_retrieval_score": 0.0,
                        "retrieval_routes": set(),
                        "matched_name_terms": [],
                        "matched_ingredient_terms": [],
                    },
                )
            )

            evidence[
                "retrieval_routes"
            ].add(
                "STRUCTURED_INGREDIENT_FORM_ROUTE"
            )

        ranked_candidates = []

        for gcn, retrieval in (
            candidate_sources.items()
        ):
            target = records_by_gcn[gcn]

            name_score = best_similarity(
                product_name,
                target.get(
                    "normalised_names"
                )
                or [],
            )

            ingredient_result = (
                ingredient_set_score(
                    source_ingredients,
                    target.get(
                        "ingredient_names"
                    )
                    or [],
                )
            )

            ingredient_score = (
                ingredient_result["score"]
            )

            # Preliminary retrieval score only.
            # No acceptance threshold is applied here.
            parenteral_nutrition_bonus = (
                0.30
                if (
                    source_is_parenteral_nutrition
                    and "PARENTERAL_NUTRITION"
                    in retrieval[
                        "retrieval_routes"
                    ]
                )
                else 0.0
            )

            structured_bonus = (
                0.20
                if (
                    "STRUCTURED_INGREDIENT_FORM_ROUTE"
                    in retrieval[
                        "retrieval_routes"
                    ]
                )
                else 0.0
            )

            partial_presentation_bonus = (
                0.20
                if (
                    "PARTIAL_INGREDIENT_SET_WITH_PRESENTATION"
                    in retrieval[
                        "retrieval_routes"
                    ]
                )
                else 0.0
            )

            retrieval_score = min(
                1.0,
                (
                    0.35 * name_score
                    + 0.65 * ingredient_score
                    + parenteral_nutrition_bonus
                    + structured_bonus
                    + partial_presentation_bonus
                ),
            )

            ranked_candidates.append(
                {
                    "gcn_seqno": gcn,
                    "generic_medids": (
                        target.get(
                            "generic_medids"
                        )
                        or []
                    ),
                    "generic_name": (
                        target.get(
                            "generic_name"
                        )
                    ),
                    "names": (
                        target.get("names")
                        or []
                    ),
                    "dose_form": target.get(
                        "dose_form"
                    ),
                    "route": target.get(
                        "route"
                    ),
                    "strength_text": (
                        target.get(
                            "strength_text"
                        )
                    ),
                    "strengths": (
                        target.get(
                            "strengths"
                        )
                        or []
                    ),
                    "ingredient_names": (
                        target.get(
                            "ingredient_names"
                        )
                        or []
                    ),
                    "ingredient_count": (
                        target.get(
                            "ingredient_count"
                        )
                        or 0
                    ),
                    "retrieval_routes": sorted(
                        retrieval[
                            "retrieval_routes"
                        ]
                    ),
                    "name_score": round(
                        name_score,
                        4,
                    ),
                    "ingredient_score": (
                        ingredient_score
                    ),
                    "ingredient_source_coverage": (
                        ingredient_result[
                            "source_coverage"
                        ]
                    ),
                    "ingredient_target_coverage": (
                        ingredient_result[
                            "target_coverage"
                        ]
                    ),
                    "ingredient_matches": (
                        ingredient_result[
                            "matches"
                        ]
                    ),
                    "preliminary_retrieval_score": round(
                        retrieval_score,
                        4,
                    ),
                    "source_is_parenteral_nutrition": (
                        source_is_parenteral_nutrition
                    ),
                    "parenteral_nutrition_bonus": (
                        parenteral_nutrition_bonus
                    ),
                    "structured_retrieval_bonus": (
                        structured_bonus
                    ),
                    "product_count": (
                        target.get(
                            "product_count"
                        )
                        or 0
                    ),
                    "manual_review_required": (
                        target.get(
                            "manual_review_required"
                        )
                        is True
                    ),
                    "manual_review_reason": (
                        target.get(
                            "manual_review_reason"
                        )
                    ),
                }
            )

        ranked_candidates.sort(
            key=lambda item: (
                item[
                    "preliminary_retrieval_score"
                ],
                item["ingredient_score"],
                item["name_score"],
            ),
            reverse=True,
        )

        final_candidates = (
            ranked_candidates[
                :TOP_FINAL_CANDIDATES
            ]
        )

        if not final_candidates:
            records_with_no_candidates += 1

        candidate_count_profile[
            len(final_candidates)
        ] += 1

        output_records.append(
            {
                "pzn": source.get("pzn"),
                "product_name": (
                    source.get(
                        "product_name"
                    )
                ),
                "ingredient_names": (
                    source_ingredients
                ),
                "ingredients": (
                    source.get("ingredients")
                    or []
                ),
                "ingredient_count": (
                    source.get("ingredient_count")
                    or len(source_ingredients)
                ),
                "dose_forms": (
                    source.get(
                        "dose_forms"
                    )
                    or []
                ),
                "routes": (
                    source.get(
                        "routes"
                    )
                    or []
                ),
                "declared_strengths": (
                    source.get(
                        "declared_strengths"
                    )
                    or []
                ),
                "review_primary_bucket": (
                    source.get(
                        "_review_primary_bucket"
                    )
                ),
                "review_categories": (
                    source.get(
                        "_review_categories"
                    )
                    or []
                ),
                "candidate_count_before_limit": (
                    len(ranked_candidates)
                ),
                "candidates": final_candidates,
            }
        )

        should_report_progress = (
            source_index == 1
            or source_index % 10 == 0
            or source_index == total_source_records
        )

        if should_report_progress:
            elapsed_seconds = (
                time.monotonic()
                - retrieval_started_at
            )

            average_seconds_per_record = (
                elapsed_seconds
                / source_index
            )

            remaining_records = (
                total_source_records
                - source_index
            )

            eta_seconds = (
                average_seconds_per_record
                * remaining_records
            )

            def format_duration(
                seconds: float,
            ) -> str:
                rounded_seconds = max(
                    0,
                    int(round(seconds)),
                )

                hours, remainder = divmod(
                    rounded_seconds,
                    3600,
                )

                minutes, seconds_value = divmod(
                    remainder,
                    60,
                )

                if hours:
                    return (
                        f"{hours}h "
                        f"{minutes:02d}m "
                        f"{seconds_value:02d}s"
                    )

                return (
                    f"{minutes}m "
                    f"{seconds_value:02d}s"
                )

            percentage = (
                source_index
                / total_source_records
                * 100.0
            )

            display_name = (
                source.get("product_name")
                or "<unnamed product>"
            )

            print(
                (
                    f"[{source_index}/"
                    f"{total_source_records}] "
                    f"{percentage:5.1f}% | "
                    f"elapsed "
                    f"{format_duration(elapsed_seconds)}"
                    f" | ETA "
                    f"{format_duration(eta_seconds)}"
                    f" | {display_name}"
                ),
                flush=True,
            )

    with OUTPUT_JSONL.open(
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

    top_score_values = [
        record["candidates"][0][
            "preliminary_retrieval_score"
        ]
        for record in output_records
        if record["candidates"]
    ]

    summary = {
        "source_records": len(
            source_records
        ),
        "index_records": len(
            index_records
        ),
        "name_vocabulary_size": len(
            name_vocabulary
        ),
        "ingredient_vocabulary_size": len(
            ingredient_vocabulary
        ),
        "records_with_name_candidates": (
            records_with_name_candidates
        ),
        "records_with_ingredient_candidates": (
            records_with_ingredient_candidates
        ),
        "records_with_no_candidates": (
            records_with_no_candidates
        ),
        "records_with_10_candidates": (
            candidate_count_profile[10]
        ),
        "mean_top_preliminary_score": round(
            sum(top_score_values)
            / len(top_score_values),
            4,
        )
        if top_score_values
        else 0.0,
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
        "=== MEDKNOWLEDGE "
        "CANDIDATE RETRIEVAL ==="
    )
    print(
        f"Source records:                  "
        f"{len(source_records):,}"
    )
    print(
        f"MedKnowledge GCN records:        "
        f"{len(index_records):,}"
    )
    print(
        f"Name vocabulary:                 "
        f"{len(name_vocabulary):,}"
    )
    print(
        f"Ingredient vocabulary:           "
        f"{len(ingredient_vocabulary):,}"
    )
    print(
        f"Records with name candidates:    "
        f"{records_with_name_candidates:,}"
    )
    print(
        f"Records with ingredient candidates:"
        f" {records_with_ingredient_candidates:,}"
    )
    print(
        f"Records with no candidates:      "
        f"{records_with_no_candidates:,}"
    )
    print(
        f"Records with 10 candidates:      "
        f"{candidate_count_profile[10]:,}"
    )
    print(
        f"Mean top preliminary score:      "
        f"{summary['mean_top_preliminary_score']:.4f}"
    )
    print()
    print(f"Candidates: {OUTPUT_JSONL}")
    print(f"Summary:    {SUMMARY_JSON}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
