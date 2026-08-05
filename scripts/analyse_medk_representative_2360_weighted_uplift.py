#!/usr/bin/env python3
"""Estimate weighted MedKnowledge uplift, automatability, cost and effort."""

from __future__ import annotations

import argparse
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any


DEFAULT_POPULATION = Path(
    "output/medknowledge_mapping/assessment/"
    "representative_2360_analysis/"
    "medk_representative_2360_joined_assessment.jsonl"
)

DEFAULT_ATTRIBUTION = Path(
    "output/medknowledge_mapping/assessment/"
    "representative_2360_uplift_attribution/"
    "medk_representative_552_uplift_attribution.jsonl"
)

DEFAULT_OUTPUT_DIR = Path(
    "output/medknowledge_mapping/assessment/"
    "representative_2360_weighted_uplift"
)


LINK_POSITIVE_CONCLUSIONS = {
    "CONFIRMED_CORRECT_LINK",
    "CORRECT_BUT_REQUIRES_REVIEW",
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--population",
        type=Path,
        default=DEFAULT_POPULATION,
    )
    parser.add_argument(
        "--attribution",
        type=Path,
        default=DEFAULT_ATTRIBUTION,
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
    )

    # Cost per one million tokens. Defaults deliberately left at zero.
    parser.add_argument(
        "--input-cost-per-million",
        type=float,
        default=0.0,
    )
    parser.add_argument(
        "--output-cost-per-million",
        type=float,
        default=0.0,
    )
    parser.add_argument(
        "--currency",
        default="GBP",
    )

    return parser.parse_args()


def normalise(value: Any) -> str:
    if value is None:
        return ""

    if isinstance(value, float) and value.is_integer():
        return str(int(value))

    return str(value).strip()


def as_int(value: Any) -> int:
    if value is None or value == "":
        return 0
    return int(value)


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []

    with path.open(encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            if not line.strip():
                continue

            try:
                row = json.loads(line)
            except json.JSONDecodeError as exc:
                raise SystemExit(
                    f"{path}: invalid JSON on line "
                    f"{line_number}: {exc}"
                ) from exc

            if not isinstance(row, dict):
                raise SystemExit(
                    f"{path}: line {line_number} is not an object"
                )

            rows.append(row)

    return rows


def rounded_dict(
    values: dict[str, float],
) -> dict[str, int]:
    return {
        key: int(round(value))
        for key, value in values.items()
    }


def percentage(
    value: float,
    denominator: float,
) -> float:
    if denominator == 0:
        return 0.0

    return round(value / denominator * 100, 2)


def main() -> int:
    args = parse_args()

    population = load_jsonl(args.population)
    attribution_rows = load_jsonl(args.attribution)

    if len(population) != 2360:
        raise SystemExit(
            f"Expected 2,360 population records, "
            f"found {len(population):,}"
        )

    if len(attribution_rows) != 552:
        raise SystemExit(
            f"Expected 552 attributed reviews, "
            f"found {len(attribution_rows):,}"
        )

    population_by_tier = Counter(
        normalise(row.get("operational_tier"))
        for row in population
    )

    sample_by_tier = Counter(
        normalise(row.get("operational_tier"))
        for row in attribution_rows
    )

    expected_population = {
        "PROVISIONAL_CONFIDENT_NO_LINK": 831,
        "PROVISIONAL_STRAIGHT_THROUGH": 470,
        "UNVALIDATED_BASELINE_HIGH": 830,
        "SUBSTANTIVE_REVIEW": 202,
        "REVIEW_LIGHT": 27,
    }

    expected_sample = {
        "PROVISIONAL_CONFIDENT_NO_LINK": 150,
        "PROVISIONAL_STRAIGHT_THROUGH": 150,
        "UNVALIDATED_BASELINE_HIGH": 150,
        "SUBSTANTIVE_REVIEW": 75,
        "REVIEW_LIGHT": 27,
    }

    if dict(population_by_tier) != expected_population:
        raise SystemExit(
            "Unexpected population tier counts:\n"
            f"{dict(population_by_tier)}"
        )

    if dict(sample_by_tier) != expected_sample:
        raise SystemExit(
            "Unexpected validation sample tier counts:\n"
            f"{dict(sample_by_tier)}"
        )

    weights = {
        tier: population_by_tier[tier] / sample_by_tier[tier]
        for tier in population_by_tier
    }

    weighted_attribution = Counter()
    observed_attribution = Counter()

    weighted_conclusions = Counter()
    observed_conclusions = Counter()

    weighted_by_tier: dict[str, Counter] = defaultdict(Counter)
    weighted_by_baseline_decision: dict[str, Counter] = defaultdict(
        Counter
    )

    weighted_baseline_correct_link = 0.0
    weighted_hybrid_correct_link = 0.0
    weighted_llm_correct_link = 0.0

    weighted_llm_evaluated = 0.0
    weighted_llm_correct_no_link = 0.0
    weighted_llm_correct_scope_abstention = 0.0

    record_rows: list[dict[str, Any]] = []

    for row in attribution_rows:
        tier = normalise(row.get("operational_tier"))
        weight = weights[tier]

        attribution = normalise(
            row.get("uplift_attribution")
        )
        conclusion = normalise(
            row.get("reviewer_overall_conclusion")
        )
        baseline_decision = normalise(
            row.get("baseline_decision")
        )

        observed_attribution[attribution] += 1
        weighted_attribution[attribution] += weight

        observed_conclusions[conclusion] += 1
        weighted_conclusions[conclusion] += weight

        weighted_by_tier[tier][attribution] += weight
        weighted_by_baseline_decision[
            baseline_decision
        ][attribution] += weight

        is_link_positive = (
            conclusion in LINK_POSITIVE_CONCLUSIONS
        )

        if (
            is_link_positive
            and bool(row.get("baseline_matches_adjudication"))
        ):
            weighted_baseline_correct_link += weight

        if (
            is_link_positive
            and bool(row.get("hybrid_matches_adjudication"))
        ):
            weighted_hybrid_correct_link += weight

        if (
            is_link_positive
            and bool(row.get("llm_matches_adjudication"))
        ):
            weighted_llm_correct_link += weight

        llm_judgement = normalise(
            row.get("llm_judgement")
        )
        llm_selected_gcn = normalise(
            row.get("llm_selected_gcn")
        )

        llm_evaluated = bool(
            llm_judgement
            or llm_selected_gcn
        )

        if llm_evaluated:
            weighted_llm_evaluated += weight

        if attribution == "LLM_CORRECT_NO_LINK_ABSTENTION":
            weighted_llm_correct_no_link += weight

        if attribution == "LLM_CORRECT_SCOPE_ABSTENTION":
            weighted_llm_correct_scope_abstention += weight

        record_rows.append(
            {
                "pzn": row.get("pzn"),
                "operational_tier": tier,
                "sample_weight": round(weight, 6),
                "baseline_decision": baseline_decision,
                "reviewer_overall_conclusion": conclusion,
                "uplift_attribution": attribution,
                "baseline_matches_adjudication": bool(
                    row.get("baseline_matches_adjudication")
                ),
                "hybrid_matches_adjudication": bool(
                    row.get("hybrid_matches_adjudication")
                ),
                "llm_matches_adjudication": bool(
                    row.get("llm_matches_adjudication")
                ),
                "weighted_population_estimate": round(
                    weight,
                    6,
                ),
            }
        )

    # Mutually exclusive incremental uplift mechanisms.
    hybrid_retrieval_rescoring = (
        weighted_attribution[
            "VECTOR_RETRIEVAL_HYBRID_UPLIFT_LLM_CONFIRMATION"
        ]
    )

    retrieval_plus_llm = (
        weighted_attribution[
            "VECTOR_RETRIEVAL_LLM_SELECTION_UPLIFT"
        ]
    )

    llm_selection_existing_candidate = (
        weighted_attribution[
            "LLM_SELECTION_UPLIFT_FROM_AVAILABLE_CANDIDATE"
        ]
    )

    hybrid_regression_llm_recovery = (
        weighted_attribution[
            "HYBRID_REGRESSION_LLM_RECOVERY"
        ]
    )

    baseline_hybrid_sufficient_no_llm = (
        weighted_attribution[
            "BASELINE_HYBRID_SUFFICIENT_LLM_NOT_EVALUATED"
        ]
    )

    baseline_confirmed_by_llm = (
        weighted_attribution[
            "BASELINE_SUFFICIENT_LLM_CONFIRMATION"
        ]
    )

    # Final operational outcomes based on reviewed conclusions.
    correct_link = (
        weighted_conclusions[
            "CONFIRMED_CORRECT_LINK"
        ]
    )

    correct_but_review = (
        weighted_conclusions[
            "CORRECT_BUT_REQUIRES_REVIEW"
        ]
    )

    correct_no_link = (
        weighted_conclusions[
            "CONFIRMED_CORRECT_NO_LINK"
        ]
    )

    out_of_scope = (
        weighted_conclusions[
            "OUT_OF_SCOPE_NON_CONVENTIONAL"
        ]
    )

    insufficient = (
        weighted_conclusions[
            "INSUFFICIENT_EVIDENCE"
        ]
    )

    incorrect_link = (
        weighted_conclusions[
            "INCORRECT_LINK"
        ]
    )

    incorrect_no_link = (
        weighted_conclusions[
            "INCORRECT_NO_LINK"
        ]
    )

    # Actual token use from the full 2,360 population file.
    llm_population_rows = [
        row for row in population
        if (
            as_int(row.get("llm_total_tokens")) > 0
            or normalise(row.get("llm_judgement"))
        )
    ]

    prompt_tokens = sum(
        as_int(row.get("llm_prompt_tokens"))
        for row in llm_population_rows
    )

    completion_tokens = sum(
        as_int(row.get("llm_completion_tokens"))
        for row in llm_population_rows
    )

    total_tokens = sum(
        as_int(row.get("llm_total_tokens"))
        for row in llm_population_rows
    )

    input_cost = (
        prompt_tokens
        / 1_000_000
        * args.input_cost_per_million
    )

    output_cost = (
        completion_tokens
        / 1_000_000
        * args.output_cost_per_million
    )

    total_llm_cost = input_cost + output_cost

    # Human effort scenarios.
    #
    # targeted_review:
    #   correct candidate, but manual confirmation is required
    #
    # substantive_review:
    #   insufficient source evidence / unresolved source work
    #
    # error_remediation:
    #   investigation and correction of an incorrect automatic result
    effort_scenarios = {
        "low": {
            "targeted_review_minutes": 2,
            "substantive_review_minutes": 5,
            "error_remediation_minutes": 5,
        },
        "central": {
            "targeted_review_minutes": 3,
            "substantive_review_minutes": 8,
            "error_remediation_minutes": 10,
        },
        "high": {
            "targeted_review_minutes": 5,
            "substantive_review_minutes": 12,
            "error_remediation_minutes": 20,
        },
    }

    effort_results = {}

    for scenario, assumptions in effort_scenarios.items():
        targeted_minutes = (
            correct_but_review
            * assumptions["targeted_review_minutes"]
        )

        substantive_minutes = (
            insufficient
            * assumptions["substantive_review_minutes"]
        )

        remediation_minutes = (
            (incorrect_link + incorrect_no_link)
            * assumptions["error_remediation_minutes"]
        )

        total_minutes = (
            targeted_minutes
            + substantive_minutes
            + remediation_minutes
        )

        effort_results[scenario] = {
            "assumptions": assumptions,
            "targeted_review_hours": round(
                targeted_minutes / 60,
                2,
            ),
            "substantive_review_hours": round(
                substantive_minutes / 60,
                2,
            ),
            "planned_review_hours": round(
                (
                    targeted_minutes
                    + substantive_minutes
                )
                / 60,
                2,
            ),
            "error_remediation_hours": round(
                remediation_minutes / 60,
                2,
            ),
            "total_human_hours_including_remediation": round(
                total_minutes / 60,
                2,
            ),
        }

    weighted_attribution_estimates = rounded_dict(
        dict(weighted_attribution)
    )

    weighted_conclusion_estimates = rounded_dict(
        dict(weighted_conclusions)
    )

    uplift_summary = {
        "population_records": len(population),
        "validated_records": len(attribution_rows),
        "sampling": {
            "population_by_tier": dict(population_by_tier),
            "sample_by_tier": dict(sample_by_tier),
            "weight_by_tier": {
                key: round(value, 6)
                for key, value in weights.items()
            },
        },
        "weighted_attribution_estimates": (
            weighted_attribution_estimates
        ),
        "stage_link_recovery": {
            "baseline_correct_link_estimate": round(
                weighted_baseline_correct_link
            ),
            "baseline_correct_link_percent": percentage(
                weighted_baseline_correct_link,
                len(population),
            ),
            "hybrid_correct_link_estimate": round(
                weighted_hybrid_correct_link
            ),
            "hybrid_correct_link_percent": percentage(
                weighted_hybrid_correct_link,
                len(population),
            ),
            "llm_selected_correct_link_within_evaluated_cohort_estimate": round(
                weighted_llm_correct_link
            ),
            "llm_selected_correct_link_within_evaluated_cohort_population_percent": percentage(
                weighted_llm_correct_link,
                len(population),
            ),
            "final_pipeline_correct_concept_estimate": round(
                correct_link + correct_but_review
            ),
            "final_pipeline_correct_concept_percent": percentage(
                correct_link + correct_but_review,
                len(population),
            ),
            "final_pipeline_straight_through_correct_link_estimate": round(
                correct_link
            ),
            "final_pipeline_straight_through_correct_link_percent": percentage(
                correct_link,
                len(population),
            ),
            "note": (
                "Baseline and hybrid values are weighted stage-match "
                "estimates across the validation design. The LLM value "
                "only represents records on which an LLM result existed, "
                "because the LLM was not run on stable baseline-high "
                "records. The final-pipeline correct-concept estimate "
                "includes both confirmed straight-through links and "
                "correct links that still require human review."
            ),
        },
        "incremental_link_uplift": {
            "baseline_or_hybrid_already_sufficient_without_llm": round(
                baseline_hybrid_sufficient_no_llm
            ),
            "baseline_hybrid_confirmed_by_llm": round(
                baseline_confirmed_by_llm
            ),
            "vector_retrieval_and_deterministic_rescoring": round(
                hybrid_retrieval_rescoring
            ),
            "vector_retrieval_plus_llm_selection": round(
                retrieval_plus_llm
            ),
            "llm_selection_from_already_available_candidate": round(
                llm_selection_existing_candidate
            ),
            "llm_recovery_after_hybrid_regression": round(
                hybrid_regression_llm_recovery
            ),
            "retrieval_dependent_incremental_links": round(
                hybrid_retrieval_rescoring
                + retrieval_plus_llm
            ),
            "llm_selection_dependent_uplift_over_baseline": round(
                retrieval_plus_llm
                + llm_selection_existing_candidate
            ),
            "llm_recovery_of_hybrid_regression": round(
                hybrid_regression_llm_recovery
            ),
            "total_llm_improvement_over_hybrid_top": round(
                retrieval_plus_llm
                + llm_selection_existing_candidate
                + hybrid_regression_llm_recovery
            ),
            "important_note": (
                "Retrieval-dependent and LLM-selection-dependent "
                "uplift overlap where both stages were required. "
                "Recovery of a hybrid regression improves the hybrid "
                "result but is not uplift over baseline because the "
                "baseline candidate was already correct."
            ),
        },
        "llm_abstention_value": {
            "correct_no_link_abstentions": round(
                weighted_llm_correct_no_link
            ),
            "correct_scope_abstentions": round(
                weighted_llm_correct_scope_abstention
            ),
            "total_correct_abstentions": round(
                weighted_llm_correct_no_link
                + weighted_llm_correct_scope_abstention
            ),
        },
        "weighted_final_outcomes": {
            "estimates": weighted_conclusion_estimates,
            "percentages": {
                key: percentage(value, len(population))
                for key, value in weighted_conclusions.items()
            },
        },
        "automatability": {
            "confirmed_correct_links": round(correct_link),
            "confirmed_correct_no_links": round(correct_no_link),
            "currently_resolved_without_review": round(
                correct_link + correct_no_link
            ),
            "currently_resolved_without_review_percent": percentage(
                correct_link + correct_no_link,
                len(population),
            ),
            "potential_scope_exclusions": round(out_of_scope),
            "potential_scope_exclusions_percent": percentage(
                out_of_scope,
                len(population),
            ),
            "potential_automatic_routing_with_scope_gate": round(
                correct_link
                + correct_no_link
                + out_of_scope
            ),
            "potential_automatic_routing_with_scope_gate_percent": (
                percentage(
                    correct_link
                    + correct_no_link
                    + out_of_scope,
                    len(population),
                )
            ),
            "targeted_review": round(correct_but_review),
            "substantive_or_unresolved_review": round(insufficient),
            "estimated_incorrect_results": round(
                incorrect_link + incorrect_no_link
            ),
        },
        "llm_usage_and_cost": {
            "llm_processed_records": len(llm_population_rows),
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "total_tokens": total_tokens,
            "mean_tokens_per_llm_record": round(
                total_tokens / len(llm_population_rows),
                2,
            )
            if llm_population_rows
            else 0,
            "pricing": {
                "currency": args.currency,
                "input_cost_per_million_tokens": (
                    args.input_cost_per_million
                ),
                "output_cost_per_million_tokens": (
                    args.output_cost_per_million
                ),
            },
            "estimated_input_cost": round(input_cost, 4),
            "estimated_output_cost": round(output_cost, 4),
            "estimated_total_llm_cost": round(
                total_llm_cost,
                4,
            ),
            "cost_per_population_record": round(
                total_llm_cost / len(population),
                6,
            ),
            "cost_per_llm_processed_record": round(
                total_llm_cost / len(llm_population_rows),
                6,
            )
            if llm_population_rows
            else 0,
        },
        "human_effort": effort_results,
        "methodological_notes": [
            (
                "Estimates are post-stratified using the population-to-"
                "sample ratio within each operational tier."
            ),
            (
                "The validation sample was stratified; raw proportions "
                "across all 552 records must not be treated as population "
                "proportions."
            ),
            (
                "Stage-match estimates show whether each stage held the "
                "adjudicated GCN. They do not imply the LLM was evaluated "
                "on every population record."
            ),
            (
                "Out-of-scope records count as potentially automatable "
                "only after a reliable scope classifier is implemented "
                "and separately validated."
            ),
            (
                "The human-effort model is scenario-based and should be "
                "recalculated using observed reviewer handling times."
            ),
        ],
    }

    args.output_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    summary_path = (
        args.output_dir
        / "medk_representative_2360_weighted_uplift_summary.json"
    )

    attribution_csv_path = (
        args.output_dir
        / "medk_representative_2360_weighted_uplift_by_mechanism.csv"
    )

    stage_csv_path = (
        args.output_dir
        / "medk_representative_2360_stage_comparison.csv"
    )

    record_csv_path = (
        args.output_dir
        / "medk_representative_552_weighted_attribution_records.csv"
    )

    summary_path.write_text(
        json.dumps(
            uplift_summary,
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    all_attributions = sorted(
        set(observed_attribution)
        | set(weighted_attribution)
    )

    with attribution_csv_path.open(
        "w",
        encoding="utf-8",
        newline="",
    ) as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=[
                "uplift_attribution",
                "observed_sample_count",
                "weighted_population_estimate",
                "weighted_population_percent",
            ],
        )
        writer.writeheader()

        for attribution in all_attributions:
            estimate = weighted_attribution[attribution]

            writer.writerow(
                {
                    "uplift_attribution": attribution,
                    "observed_sample_count": (
                        observed_attribution[attribution]
                    ),
                    "weighted_population_estimate": round(
                        estimate,
                        2,
                    ),
                    "weighted_population_percent": percentage(
                        estimate,
                        len(population),
                    ),
                }
            )

    with stage_csv_path.open(
        "w",
        encoding="utf-8",
        newline="",
    ) as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=[
                "stage_measure",
                "weighted_population_estimate",
                "population_percent",
            ],
        )
        writer.writeheader()

        stage_rows = [
            (
                "baseline_holds_adjudicated_correct_link",
                weighted_baseline_correct_link,
            ),
            (
                "hybrid_holds_adjudicated_correct_link",
                weighted_hybrid_correct_link,
            ),
            (
                "llm_holds_adjudicated_correct_link_within_evaluated_cohort",
                weighted_llm_correct_link,
            ),
            (
                "final_pipeline_identifies_correct_concept",
                correct_link + correct_but_review,
            ),
            (
                "final_pipeline_straight_through_correct_link",
                correct_link,
            ),
            (
                "vector_retrieval_and_rescoring_uplift",
                hybrid_retrieval_rescoring,
            ),
            (
                "vector_retrieval_plus_llm_selection_uplift",
                retrieval_plus_llm,
            ),
            (
                "llm_selection_existing_candidate_uplift",
                llm_selection_existing_candidate,
            ),
            (
                "llm_recovery_after_hybrid_regression",
                hybrid_regression_llm_recovery,
            ),
            (
                "llm_correct_no_link_abstention",
                weighted_llm_correct_no_link,
            ),
            (
                "llm_correct_scope_abstention",
                weighted_llm_correct_scope_abstention,
            ),
        ]

        for measure, estimate in stage_rows:
            writer.writerow(
                {
                    "stage_measure": measure,
                    "weighted_population_estimate": round(
                        estimate,
                        2,
                    ),
                    "population_percent": percentage(
                        estimate,
                        len(population),
                    ),
                }
            )

    if record_rows:
        with record_csv_path.open(
            "w",
            encoding="utf-8",
            newline="",
        ) as handle:
            writer = csv.DictWriter(
                handle,
                fieldnames=list(record_rows[0]),
            )
            writer.writeheader()
            writer.writerows(record_rows)

    print(f"Population:       {len(population):,}")
    print(f"Validated sample: {len(attribution_rows):,}")

    print("\nSampling weights:")
    for tier, weight in sorted(weights.items()):
        print(f"  {tier}: {weight:.4f}")

    print("\nWeighted incremental link uplift:")
    print(
        "  Retrieval + deterministic rescoring: "
        f"{hybrid_retrieval_rescoring:.1f}"
    )
    print(
        "  Retrieval + LLM selection:            "
        f"{retrieval_plus_llm:.1f}"
    )
    print(
        "  LLM selection, candidate available:   "
        f"{llm_selection_existing_candidate:.1f}"
    )
    print(
        "  LLM recovery after hybrid regression: "
        f"{hybrid_regression_llm_recovery:.1f}"
    )

    print("\nWeighted final outcomes:")
    for conclusion, estimate in weighted_conclusions.most_common():
        print(
            f"  {conclusion}: "
            f"{estimate:.1f} "
            f"({percentage(estimate, len(population)):.2f}%)"
        )

    print("\nLLM usage:")
    print(
        f"  Records:           {len(llm_population_rows):,}"
    )
    print(f"  Prompt tokens:     {prompt_tokens:,}")
    print(f"  Completion tokens: {completion_tokens:,}")
    print(f"  Total tokens:      {total_tokens:,}")
    print(
        f"  Estimated cost:    "
        f"{args.currency} {total_llm_cost:,.4f}"
    )

    print("\nHuman-effort scenarios:")
    for scenario, result in effort_results.items():
        print(
            f"  {scenario}: "
            f"{result['planned_review_hours']:.2f} planned hours; "
            f"{result['total_human_hours_including_remediation']:.2f} "
            f"including remediation"
        )

    print(f"\nSummary:     {summary_path}")
    print(f"Mechanisms:  {attribution_csv_path}")
    print(f"Stages:      {stage_csv_path}")
    print(f"Records:     {record_csv_path}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
