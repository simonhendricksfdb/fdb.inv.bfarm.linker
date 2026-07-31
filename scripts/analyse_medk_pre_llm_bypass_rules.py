#!/usr/bin/env python3

import csv
import itertools
import json
from collections import Counter
from pathlib import Path
from typing import Any, Callable


COHORT_PATH = Path(
    "output/medknowledge_mapping/assessment/llm_review/"
    "representative_2360/medk_representative_1530_llm_cohort.jsonl"
)

LLM_PATH = Path(
    "output/medknowledge_mapping/assessment/llm_review/"
    "representative_2360/final_1530_results/"
    "medk_representative_1530_final_results.jsonl"
)

ADJUDICATION_PATH = Path(
    "output/medknowledge_mapping/assessment/"
    "representative_2360_validation/master/"
    "medk_representative_2360_master_adjudication_with_gcn.jsonl"
)

OUTPUT_DIR = Path(
    "output/medknowledge_mapping/assessment/"
    "representative_2360_pre_llm_bypass_analysis"
)


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    rows = []

    with path.open(encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            line = line.strip()

            if not line:
                continue

            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError as exc:
                raise RuntimeError(
                    f"Invalid JSON in {path} at line {line_number}: {exc}"
                ) from exc

    return rows


def normalise_gcn(value: Any) -> str | None:
    if value is None:
        return None

    text = str(value).strip()

    if not text or text.lower() in {"none", "null", "nan"}:
        return None

    try:
        return str(int(float(text)))
    except (TypeError, ValueError):
        return text


def as_float(value: Any) -> float | None:
    try:
        if value is None or value == "":
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def safe_len(value: Any) -> int:
    if value is None:
        return 0

    if isinstance(value, (list, tuple, set, dict)):
        return len(value)

    return 1


def find_candidate(
    candidates: list[dict[str, Any]],
    gcn: str | None,
) -> dict[str, Any] | None:
    if gcn is None:
        return None

    for candidate in candidates:
        if normalise_gcn(candidate.get("gcn_seqno")) == gcn:
            return candidate

    return None


def evidence_status(
    candidate: dict[str, Any] | None,
    field: str,
) -> str:
    if not candidate:
        return ""

    evidence = candidate.get(field)

    if not isinstance(evidence, dict):
        return ""

    return str(evidence.get("status") or "")


def evidence_score(
    candidate: dict[str, Any] | None,
    field: str,
) -> float | None:
    if not candidate:
        return None

    evidence = candidate.get(field)

    if not isinstance(evidence, dict):
        return None

    return as_float(evidence.get("score"))


def candidate_scores(
    candidates: list[dict[str, Any]],
) -> list[float]:
    scores = []

    for candidate in candidates:
        score = as_float(candidate.get("overall_score"))
        if score is not None:
            scores.append(score)

    return sorted(scores, reverse=True)


def pct(numerator: int, denominator: int) -> float:
    if denominator == 0:
        return 0.0

    return 100.0 * numerator / denominator


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    if not rows:
        return

    path.parent.mkdir(parents=True, exist_ok=True)

    fields = list(rows[0])

    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


cohort_rows = read_jsonl(COHORT_PATH)
llm_rows = read_jsonl(LLM_PATH)
adjudication_rows = read_jsonl(ADJUDICATION_PATH)

cohort_by_pzn = {
    str(row["pzn"]): row
    for row in cohort_rows
}

llm_by_pzn = {
    str(row["pzn"]): row
    for row in llm_rows
}

adjudication_by_pzn = {
    str(row["pzn"]): row
    for row in adjudication_rows
}

overlap = sorted(
    set(cohort_by_pzn)
    & set(llm_by_pzn)
    & set(adjudication_by_pzn)
)

records: list[dict[str, Any]] = []

for pzn in overlap:
    cohort = cohort_by_pzn[pzn]
    llm = llm_by_pzn[pzn]
    adjudication = adjudication_by_pzn[pzn]

    hybrid_gcn = normalise_gcn(
        adjudication.get("hybrid_gcn")
        or cohort.get("rescored_top_gcn")
        or llm.get("hybrid_top_gcn")
    )

    llm_gcn = normalise_gcn(
        adjudication.get("llm_selected_gcn")
        or llm.get("selected_gcn_seqno")
    )

    accepted_gcn = normalise_gcn(
        adjudication.get("adjudicated_gcn")
    )

    # Only analyse records where manual adjudication established one GCN.
    if accepted_gcn is None:
        continue

    if hybrid_gcn == accepted_gcn and llm_gcn == accepted_gcn:
        outcome = "HYBRID_CORRECT_LLM_SAME"
        target = 1
    elif hybrid_gcn != accepted_gcn and llm_gcn == accepted_gcn:
        outcome = "LLM_IMPROVED_HYBRID_SELECTION"
        target = 0
    else:
        # Exclude other patterns from the primary bypass analysis.
        continue

    candidates = cohort.get("candidates") or []
    hybrid_candidate = find_candidate(candidates, hybrid_gcn)

    scores = candidate_scores(candidates)
    top_score = scores[0] if scores else None
    second_score = scores[1] if len(scores) > 1 else None

    score_margin = None
    if top_score is not None and second_score is not None:
        score_margin = top_score - second_score

    limitations = []
    hard_conflicts = []

    if hybrid_candidate:
        limitations = hybrid_candidate.get("comparison_limitations") or []
        hard_conflicts = hybrid_candidate.get("hard_conflicts") or []

    baseline_gcn = normalise_gcn(
        cohort.get("baseline_rescored_top_gcn")
    )

    record = {
        "pzn": pzn,
        "product_name": cohort.get("product_name"),
        "outcome": outcome,
        "bypass_safe_label": target,
        "operational_tier": adjudication.get("operational_tier"),
        "assessment_cohort": cohort.get("assessment_cohort"),
        "hybrid_gcn": hybrid_gcn,
        "accepted_gcn": accepted_gcn,
        "baseline_hybrid_agree": baseline_gcn == hybrid_gcn,
        "hybrid_changed_from_baseline": baseline_gcn != hybrid_gcn,
        "hybrid_top_decision": cohort.get("top_decision"),
        "baseline_top_decision": cohort.get("baseline_top_decision"),
        "hybrid_candidate_origin": (
            hybrid_candidate.get("candidate_origin")
            if hybrid_candidate else ""
        ),
        "hybrid_retrieval_routes": "|".join(
            hybrid_candidate.get("retrieval_routes") or []
        ) if hybrid_candidate else "",
        "hybrid_overall_score": (
            as_float(hybrid_candidate.get("overall_score"))
            if hybrid_candidate else None
        ),
        "top_score": top_score,
        "second_score": second_score,
        "score_margin": score_margin,
        "candidate_overlap_count": cohort.get(
            "candidate_overlap_count"
        ),
        "baseline_candidate_count": cohort.get(
            "baseline_candidate_count"
        ),
        "vector_candidate_count": cohort.get(
            "vector_candidate_count"
        ),
        "hybrid_candidate_count": cohort.get(
            "hybrid_candidate_count"
        ),
        "source_ingredient_count": cohort.get("ingredient_count"),
        "source_strength_count": safe_len(
            cohort.get("declared_strengths")
        ),
        "source_dose_form_count": safe_len(
            cohort.get("dose_forms")
        ),
        "source_route_count": safe_len(
            cohort.get("routes")
        ),
        "ingredient_status": evidence_status(
            hybrid_candidate,
            "ingredient_evidence",
        ),
        "ingredient_score": evidence_score(
            hybrid_candidate,
            "ingredient_evidence",
        ),
        "strength_status": evidence_status(
            hybrid_candidate,
            "strength_evidence",
        ),
        "strength_score": evidence_score(
            hybrid_candidate,
            "strength_evidence",
        ),
        "form_status": evidence_status(
            hybrid_candidate,
            "form_evidence",
        ),
        "form_score": evidence_score(
            hybrid_candidate,
            "form_evidence",
        ),
        "route_status": evidence_status(
            hybrid_candidate,
            "route_evidence",
        ),
        "route_score": evidence_score(
            hybrid_candidate,
            "route_evidence",
        ),
        "comparison_limitation_count": len(limitations),
        "comparison_limitations": "|".join(
            str(value) for value in limitations
        ),
        "hard_conflict_count": len(hard_conflicts),
        "hard_conflicts": "|".join(
            str(value) for value in hard_conflicts
        ),
        "is_parenteral_nutrition_candidate": (
            hybrid_candidate.get(
                "is_parenteral_nutrition_candidate"
            )
            if hybrid_candidate else False
        ),
        "manual_review_required_by_scorer": (
            hybrid_candidate.get("manual_review_required")
            if hybrid_candidate else None
        ),
        "non_conventional_gate": cohort.get(
            "non_conventional_gate"
        ),
    }

    records.append(record)


OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

write_csv(
    OUTPUT_DIR / "medk_pre_llm_bypass_feature_records.csv",
    records,
)

correct_rows = [
    row for row in records
    if row["bypass_safe_label"] == 1
]

recovery_rows = [
    row for row in records
    if row["bypass_safe_label"] == 0
]

print()
print("Pre-LLM bypass analysis population")
print("=" * 78)
print(f"All four-file overlap:                    {len(overlap):>5}")
print(f"Accepted-link comparison records:         {len(records):>5}")
print(f"Hybrid correct; LLM same:                 {len(correct_rows):>5}")
print(f"LLM improved hybrid selection:            {len(recovery_rows):>5}")
print()


# ---------------------------------------------------------------------
# Descriptive feature profiles
# ---------------------------------------------------------------------

categorical_fields = [
    "operational_tier",
    "assessment_cohort",
    "baseline_hybrid_agree",
    "hybrid_changed_from_baseline",
    "hybrid_top_decision",
    "baseline_top_decision",
    "hybrid_candidate_origin",
    "hybrid_retrieval_routes",
    "ingredient_status",
    "strength_status",
    "form_status",
    "route_status",
    "source_ingredient_count",
    "source_strength_count",
    "source_dose_form_count",
    "source_route_count",
    "comparison_limitation_count",
    "hard_conflict_count",
    "manual_review_required_by_scorer",
]

profile_rows = []

for field in categorical_fields:
    values = sorted(
        {
            str(row.get(field))
            for row in records
        }
    )

    for value in values:
        selected = [
            row for row in records
            if str(row.get(field)) == value
        ]

        correct = sum(
            row["bypass_safe_label"]
            for row in selected
        )

        profile_rows.append(
            {
                "field": field,
                "value": value,
                "records": len(selected),
                "hybrid_correct_llm_same": correct,
                "llm_improved_hybrid": len(selected) - correct,
                "hybrid_correct_rate": round(
                    pct(correct, len(selected)),
                    2,
                ),
                "population_coverage": round(
                    pct(len(selected), len(records)),
                    2,
                ),
            }
        )

write_csv(
    OUTPUT_DIR / "medk_pre_llm_bypass_feature_profiles.csv",
    profile_rows,
)


# ---------------------------------------------------------------------
# Interpretable rule search
# ---------------------------------------------------------------------

Predicate = tuple[str, Callable[[dict[str, Any]], bool]]

predicates: list[Predicate] = [
    (
        "hybrid decision = HIGH_CONFIDENCE",
        lambda row: (
            row["hybrid_top_decision"]
            == "HIGH_CONFIDENCE_CANDIDATE"
        ),
    ),
    (
        "baseline and hybrid top agree",
        lambda row: bool(row["baseline_hybrid_agree"]),
    ),
    (
        "candidate origin = BOTH",
        lambda row: (
            row["hybrid_candidate_origin"] == "BOTH"
        ),
    ),
    (
        "candidate retrieved deterministically",
        lambda row: (
            "DETERMINISTIC"
            in str(row["hybrid_candidate_origin"])
            or "STRUCTURED"
            in str(row["hybrid_retrieval_routes"])
        ),
    ),
    (
        "single source ingredient",
        lambda row: row["source_ingredient_count"] == 1,
    ),
    (
        "single source strength",
        lambda row: row["source_strength_count"] == 1,
    ),
    (
        "single source dose form",
        lambda row: row["source_dose_form_count"] <= 1,
    ),
    (
        "single source route",
        lambda row: row["source_route_count"] <= 1,
    ),
    (
        "no comparison limitations",
        lambda row: row["comparison_limitation_count"] == 0,
    ),
    (
        "no hard conflicts",
        lambda row: row["hard_conflict_count"] == 0,
    ),
    (
        "ingredient status exact",
        lambda row: str(row["ingredient_status"]).upper()
        in {
            "EXACT",
            "MATCH",
            "COMPATIBLE",
            "FULL_MATCH",
        },
    ),
    (
        "strength status exact",
        lambda row: str(row["strength_status"]).upper()
        in {
            "EXACT",
            "MATCH",
            "COMPATIBLE",
            "FULL_MATCH",
        },
    ),
    (
        "form status exact",
        lambda row: str(row["form_status"]).upper()
        in {
            "EXACT",
            "MATCH",
            "COMPATIBLE",
            "FULL_MATCH",
        },
    ),
    (
        "route status exact",
        lambda row: str(row["route_status"]).upper()
        in {
            "EXACT",
            "MATCH",
            "COMPATIBLE",
            "FULL_MATCH",
        },
    ),
]

for threshold in [0.70, 0.75, 0.80, 0.85, 0.90]:
    predicates.append(
        (
            f"hybrid score >= {threshold:.2f}",
            lambda row, threshold=threshold: (
                row["hybrid_overall_score"] is not None
                and row["hybrid_overall_score"] >= threshold
            ),
        )
    )

for threshold in [0.02, 0.05, 0.10, 0.15, 0.20, 0.25]:
    predicates.append(
        (
            f"score margin >= {threshold:.2f}",
            lambda row, threshold=threshold: (
                row["score_margin"] is not None
                and row["score_margin"] >= threshold
            ),
        )
    )


def evaluate_rule(
    rule_names: tuple[str, ...],
    rule_functions: tuple[Callable[[dict[str, Any]], bool], ...],
) -> dict[str, Any] | None:
    bypassed = [
        row
        for row in records
        if all(function(row) for function in rule_functions)
    ]

    if not bypassed:
        return None

    safe = sum(
        row["bypass_safe_label"]
        for row in bypassed
    )

    unsafe = len(bypassed) - safe

    recoveries_retained = len(recovery_rows) - unsafe

    return {
        "rule": " AND ".join(rule_names),
        "predicate_count": len(rule_names),
        "bypassed_records": len(bypassed),
        "bypass_coverage_pct": round(
            pct(len(bypassed), len(records)),
            2,
        ),
        "safe_bypasses": safe,
        "unsafe_bypasses": unsafe,
        "bypass_correctness_pct": round(
            pct(safe, len(bypassed)),
            2,
        ),
        "llm_recoveries_retained": recoveries_retained,
        "llm_recoveries_retained_pct": round(
            pct(recoveries_retained, len(recovery_rows)),
            2,
        ),
        "llm_calls_retained": len(records) - len(bypassed),
        "llm_call_reduction_pct": round(
            pct(len(bypassed), len(records)),
            2,
        ),
    }


rule_rows = []

# Test single predicates and conjunctions of two or three predicates.
for size in [1, 2, 3]:
    for combination in itertools.combinations(predicates, size):
        names = tuple(item[0] for item in combination)
        functions = tuple(item[1] for item in combination)

        result = evaluate_rule(names, functions)

        if result:
            rule_rows.append(result)

rule_rows.sort(
    key=lambda row: (
        row["unsafe_bypasses"],
        -row["bypassed_records"],
        row["predicate_count"],
    )
)

write_csv(
    OUTPUT_DIR / "medk_pre_llm_bypass_rule_scan.csv",
    rule_rows,
)


# Rules with no observed unsafe bypasses.
zero_error_rules = [
    row for row in rule_rows
    if row["unsafe_bypasses"] == 0
]

# Rules preserving at least 95% of Gemini recoveries.
high_recovery_rules = [
    row for row in rule_rows
    if row["llm_recoveries_retained_pct"] >= 95.0
]

print("Largest rules with zero observed unsafe bypasses")
print("=" * 78)

for row in zero_error_rules[:20]:
    print(
        f"{row['bypassed_records']:>3} bypassed "
        f"({row['bypass_coverage_pct']:>5.1f}%) | "
        f"{row['bypass_correctness_pct']:>6.2f}% correct | "
        f"{row['rule']}"
    )

print()
print("Largest rules retaining at least 95% of Gemini recoveries")
print("=" * 78)

high_recovery_rules.sort(
    key=lambda row: (
        -row["bypassed_records"],
        row["unsafe_bypasses"],
        row["predicate_count"],
    )
)

for row in high_recovery_rules[:20]:
    print(
        f"{row['bypassed_records']:>3} bypassed "
        f"({row['bypass_coverage_pct']:>5.1f}%) | "
        f"{row['unsafe_bypasses']:>2} unsafe | "
        f"{row['bypass_correctness_pct']:>6.2f}% correct | "
        f"{row['llm_recoveries_retained_pct']:>6.2f}% "
        f"recoveries retained | "
        f"{row['rule']}"
    )

print()
print(f"Outputs written to: {OUTPUT_DIR}")
