#!/usr/bin/env python3

import csv
import importlib.util
import json
from collections import Counter
from pathlib import Path
from typing import Any


STAGE_SCRIPT = Path(
    "scripts/analyse_medk_stage_metrics.py"
)

ADJUDICATION_PATH = Path(
    "output/medknowledge_mapping/assessment/"
    "representative_2360_validation/master/"
    "medk_representative_2360_master_adjudication_with_gcn.jsonl"
)

LLM_COHORT_PATH = Path(
    "output/medknowledge_mapping/assessment/llm_review/"
    "representative_2360/"
    "medk_representative_1530_llm_cohort.jsonl"
)

OUTPUT_DIR = Path(
    "output/medknowledge_mapping/assessment/"
    "representative_2360_non_llm_auto_link_f1"
)

BYPASS_THRESHOLD = 0.90


def load_stage_module():
    spec = importlib.util.spec_from_file_location(
        "analyse_medk_stage_metrics",
        STAGE_SCRIPT,
    )

    if spec is None or spec.loader is None:
        raise RuntimeError(
            f"Could not import {STAGE_SCRIPT}"
        )

    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    return module


def read_jsonl(
    path: Path,
) -> list[dict[str, Any]]:
    rows = []

    with path.open(encoding="utf-8") as handle:
        for line_number, line in enumerate(
            handle,
            start=1,
        ):
            line = line.strip()

            if not line:
                continue

            row = json.loads(line)

            if not isinstance(row, dict):
                raise RuntimeError(
                    f"{path}: line {line_number} "
                    "is not an object"
                )

            rows.append(row)

    return rows


def normalise_gcn(
    value: Any,
) -> str | None:
    if value is None:
        return None

    text = str(value).strip()

    if not text or text.casefold() in {
        "none",
        "null",
        "nan",
    }:
        return None

    try:
        return str(int(float(text)))
    except (TypeError, ValueError):
        return text


def as_float(
    value: Any,
) -> float | None:
    if value is None or value == "":
        return None

    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def find_candidate(
    candidates: list[dict[str, Any]],
    gcn: str | None,
) -> dict[str, Any] | None:
    if gcn is None:
        return None

    for candidate in candidates:
        if (
            normalise_gcn(
                candidate.get("gcn_seqno")
            )
            == gcn
        ):
            return candidate

    return None


def safe_divide(
    numerator: float,
    denominator: float,
) -> float:
    if denominator == 0:
        return 0.0

    return numerator / denominator


def percentage(
    numerator: float,
    denominator: float,
) -> float:
    return round(
        safe_divide(
            numerator,
            denominator,
        )
        * 100,
        2,
    )


def write_csv(
    path: Path,
    rows: list[dict[str, Any]],
) -> None:
    if not rows:
        return

    path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    with path.open(
        "w",
        encoding="utf-8",
        newline="",
    ) as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=list(rows[0]),
        )
        writer.writeheader()
        writer.writerows(rows)


stage = load_stage_module()

rows = read_jsonl(
    ADJUDICATION_PATH
)

cohort_rows = read_jsonl(
    LLM_COHORT_PATH
)

cohort_by_pzn = {
    str(row["pzn"]): row
    for row in cohort_rows
    if row.get("pzn") is not None
}


weighted = Counter()
raw = Counter()
record_rows = []


for row in rows:
    conclusion = stage.normalise(
        row.get("reviewer_overall_conclusion")
    )

    # This reproduces the conventional-only denominator:
    # all products except adjudicated non-conventional products.
    if conclusion == "OUT_OF_SCOPE_NON_CONVENTIONAL":
        continue

    pzn = str(row.get("pzn") or "")
    weight = stage.weight_for(row)

    weighted["conventional_population"] += weight
    raw["conventional_population"] += 1

    true_auto_link = (
        conclusion == "CONFIRMED_CORRECT_LINK"
    )

    if true_auto_link:
        weighted["actual_auto_links"] += weight
        raw["actual_auto_links"] += 1

    tier = stage.normalise(
        row.get("operational_tier")
    )

    final_route = stage.llm_gated_prediction(row)

    cohort = cohort_by_pzn.get(pzn)

    hybrid_score = None
    threshold_met = False

    if cohort is not None:
        hybrid_gcn = normalise_gcn(
            row.get("hybrid_gcn")
            or cohort.get("rescored_top_gcn")
        )

        hybrid_candidate = find_candidate(
            cohort.get("candidates") or [],
            hybrid_gcn,
        )

        if hybrid_candidate is not None:
            hybrid_score = as_float(
                hybrid_candidate.get(
                    "overall_score"
                )
            )

        threshold_met = (
            hybrid_score is not None
            and hybrid_score >= BYPASS_THRESHOLD
        )

    retained_stable_high = (
        tier == "UNVALIDATED_BASELINE_HIGH"
        and final_route == "AUTO_LINK"
        and not stage.baseline_high_risk_gate(row)
    )

    threshold_bypass = (
        final_route == "AUTO_LINK"
        and not retained_stable_high
        and threshold_met
    )

    predicts_non_llm_auto_link = (
        retained_stable_high
        or threshold_bypass
    )

    if retained_stable_high:
        selected_candidate_matches = (
            stage.baseline_matches(row)
        )
        processing_route = (
            "WITHOUT_LLM_EXISTING_STABLE_HIGH"
        )

    elif threshold_bypass:
        selected_candidate_matches = (
            stage.hybrid_matches(row)
        )
        processing_route = (
            "WITHOUT_LLM_SCORE_THRESHOLD"
        )

    else:
        selected_candidate_matches = False
        processing_route = "NOT_NON_LLM_AUTO_LINK"

    true_positive = (
        predicts_non_llm_auto_link
        and true_auto_link
        and selected_candidate_matches
    )

    false_positive = (
        predicts_non_llm_auto_link
        and not true_positive
    )

    false_negative = (
        true_auto_link
        and not true_positive
    )

    if predicts_non_llm_auto_link:
        weighted["predicted_auto_links"] += weight
        raw["predicted_auto_links"] += 1

    if true_positive:
        weighted["true_positive"] += weight
        raw["true_positive"] += 1

    if false_positive:
        weighted["false_positive"] += weight
        raw["false_positive"] += 1

    if false_negative:
        weighted["false_negative"] += weight
        raw["false_negative"] += 1

    if retained_stable_high:
        weighted["stable_high_predictions"] += weight

        if true_positive:
            weighted["stable_high_true_positive"] += weight

    if threshold_bypass:
        weighted["threshold_predictions"] += weight

        if true_positive:
            weighted["threshold_true_positive"] += weight

    record_rows.append(
        {
            "pzn": pzn,
            "reviewer_overall_conclusion": conclusion,
            "sample_weight": round(weight, 6),
            "true_auto_link": true_auto_link,
            "final_gated_route": final_route,
            "hybrid_score": hybrid_score,
            "threshold_met": threshold_met,
            "processing_route": processing_route,
            "selected_candidate_matches": (
                selected_candidate_matches
            ),
            "predicted_non_llm_auto_link": (
                predicts_non_llm_auto_link
            ),
            "true_positive": true_positive,
            "false_positive": false_positive,
            "false_negative": false_negative,
        }
    )


precision = safe_divide(
    weighted["true_positive"],
    weighted["predicted_auto_links"],
)

recall = safe_divide(
    weighted["true_positive"],
    weighted["actual_auto_links"],
)

f1 = safe_divide(
    2 * precision * recall,
    precision + recall,
)

population_coverage = safe_divide(
    weighted["predicted_auto_links"],
    weighted["conventional_population"],
)

stable_precision = safe_divide(
    weighted["stable_high_true_positive"],
    weighted["stable_high_predictions"],
)

threshold_precision = safe_divide(
    weighted["threshold_true_positive"],
    weighted["threshold_predictions"],
)


summary_rows = [
    {
        "measure": "CONVENTIONAL_POPULATION",
        "weighted_value": round(
            weighted["conventional_population"],
            2,
        ),
        "percentage": 100.0,
    },
    {
        "measure": "ACTUAL_CONFIRMED_CORRECT_LINKS",
        "weighted_value": round(
            weighted["actual_auto_links"],
            2,
        ),
        "percentage": percentage(
            weighted["actual_auto_links"],
            weighted["conventional_population"],
        ),
    },
    {
        "measure": "NON_LLM_AUTO_LINK_PREDICTIONS",
        "weighted_value": round(
            weighted["predicted_auto_links"],
            2,
        ),
        "percentage": round(
            population_coverage * 100,
            2,
        ),
    },
    {
        "measure": "TRUE_POSITIVES",
        "weighted_value": round(
            weighted["true_positive"],
            2,
        ),
        "percentage": "",
    },
    {
        "measure": "FALSE_POSITIVES",
        "weighted_value": round(
            weighted["false_positive"],
            2,
        ),
        "percentage": "",
    },
    {
        "measure": "FALSE_NEGATIVES",
        "weighted_value": round(
            weighted["false_negative"],
            2,
        ),
        "percentage": "",
    },
    {
        "measure": "PRECISION",
        "weighted_value": "",
        "percentage": round(
            precision * 100,
            2,
        ),
    },
    {
        "measure": "RECALL",
        "weighted_value": "",
        "percentage": round(
            recall * 100,
            2,
        ),
    },
    {
        "measure": "F1",
        "weighted_value": "",
        "percentage": round(
            f1 * 100,
            2,
        ),
    },
    {
        "measure": "STABLE_HIGH_SUBSET_PRECISION",
        "weighted_value": "",
        "percentage": round(
            stable_precision * 100,
            2,
        ),
    },
    {
        "measure": "SCORE_THRESHOLD_SUBSET_PRECISION",
        "weighted_value": "",
        "percentage": round(
            threshold_precision * 100,
            2,
        ),
    },
]


OUTPUT_DIR.mkdir(
    parents=True,
    exist_ok=True,
)

write_csv(
    OUTPUT_DIR
    / "medk_non_llm_auto_link_f1_records.csv",
    record_rows,
)

write_csv(
    OUTPUT_DIR
    / "medk_non_llm_auto_link_f1_summary.csv",
    summary_rows,
)


print()
print("Non-LLM automatic-link route performance")
print("=" * 78)

print(
    "Weighted conventional population:       "
    f"{weighted['conventional_population']:>8.2f}"
)

print(
    "Weighted genuinely automatable links:   "
    f"{weighted['actual_auto_links']:>8.2f}"
)

print(
    "Weighted non-LLM automatic links:       "
    f"{weighted['predicted_auto_links']:>8.2f}  "
    f"{population_coverage * 100:>6.2f}% "
    "population coverage"
)

print()
print(
    "True positives:                         "
    f"{weighted['true_positive']:>8.2f}"
)

print(
    "False positives:                        "
    f"{weighted['false_positive']:>8.2f}"
)

print(
    "False negatives:                        "
    f"{weighted['false_negative']:>8.2f}"
)

print()
print(
    f"Precision: {precision * 100:>6.2f}%"
)

print(
    f"Recall:    {recall * 100:>6.2f}%"
)

print(
    f"F1:        {f1 * 100:>6.2f}%"
)

print()
print("Subset correctness")
print("-" * 78)

print(
    "Retained stable-high precision:         "
    f"{stable_precision * 100:>6.2f}%"
)

print(
    "Score >= 0.90 bypass precision:         "
    f"{threshold_precision * 100:>6.2f}%"
)

print()
print("Raw validation-sample records")
print("-" * 78)

for key in [
    "conventional_population",
    "actual_auto_links",
    "predicted_auto_links",
    "true_positive",
    "false_positive",
    "false_negative",
]:
    print(
        f"{key:<40} {raw[key]:>5}"
    )

print()
print(f"Outputs written to: {OUTPUT_DIR}")
