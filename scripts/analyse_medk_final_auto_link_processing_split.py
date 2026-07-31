#!/usr/bin/env python3

import csv
import importlib.util
import json
from collections import Counter
from pathlib import Path
from typing import Any


STAGE_SCRIPT = Path("scripts/analyse_medk_stage_metrics.py")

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
    "representative_2360_final_auto_link_processing_split"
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


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    rows = []

    with path.open(encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            line = line.strip()

            if not line:
                continue

            try:
                row = json.loads(line)
            except json.JSONDecodeError as exc:
                raise RuntimeError(
                    f"{path}: invalid JSON at line "
                    f"{line_number}: {exc}"
                ) from exc

            if not isinstance(row, dict):
                raise RuntimeError(
                    f"{path}: line {line_number} "
                    "is not a JSON object"
                )

            rows.append(row)

    return rows


def normalise_gcn(value: Any) -> str | None:
    if value is None:
        return None

    text = str(value).strip()

    if not text or text.lower() in {
        "none",
        "null",
        "nan",
    }:
        return None

    try:
        return str(int(float(text)))
    except (TypeError, ValueError):
        return text


def as_float(value: Any) -> float | None:
    if value is None or value == "":
        return None

    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def as_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value

    return str(value).strip().lower() in {
        "true",
        "1",
        "yes",
        "y",
    }


def find_candidate(
    candidates: list[dict[str, Any]],
    gcn: str | None,
) -> dict[str, Any] | None:
    if gcn is None:
        return None

    for candidate in candidates:
        if (
            normalise_gcn(candidate.get("gcn_seqno"))
            == gcn
        ):
            return candidate

    return None


def percentage(
    numerator: float,
    denominator: float,
) -> float:
    if denominator == 0:
        return 0.0

    return round(
        numerator / denominator * 100,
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

required_functions = [
    "weight_for",
    "llm_gated_prediction",
    "normalise",
]

for function_name in required_functions:
    if not hasattr(stage, function_name):
        raise RuntimeError(
            f"{STAGE_SCRIPT} does not expose "
            f"{function_name}()"
        )


adjudication_rows = read_jsonl(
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


record_rows = []
weighted = Counter()
raw = Counter()


for row in adjudication_rows:
    pzn = str(row.get("pzn") or "")

    if not pzn:
        continue

    # Use the same conventional-only population definition.
    if not as_bool(row.get("adjudicated_in_scope")):
        continue

    weight = stage.weight_for(row)
    weighted["conventional_population"] += weight
    raw["conventional_population"] += 1

    final_route = stage.llm_gated_prediction(row)

    if final_route != "AUTO_LINK":
        continue

    weighted["total_final_auto_links"] += weight
    raw["total_final_auto_links"] += 1

    tier = stage.normalise(
        row.get("operational_tier")
    )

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
                hybrid_candidate.get("overall_score")
            )

        threshold_met = (
            hybrid_score is not None
            and hybrid_score >= BYPASS_THRESHOLD
        )

    retained_stable_baseline_high = (
        tier == "UNVALIDATED_BASELINE_HIGH"
        and not stage.baseline_high_risk_gate(row)
    )

    if retained_stable_baseline_high:
        processing_route = (
            "WITHOUT_LLM_EXISTING_STABLE_HIGH"
        )

    elif threshold_met:
        processing_route = (
            "WITHOUT_LLM_SCORE_THRESHOLD"
        )

    else:
        processing_route = (
            "WITH_LLM_SELECTION"
        )

    weighted[processing_route] += weight
    raw[processing_route] += 1

    record_rows.append(
        {
            "pzn": pzn,
            "operational_tier": tier,
            "final_route": final_route,
            "sample_weight": round(weight, 6),
            "hybrid_score": hybrid_score,
            "bypass_threshold": BYPASS_THRESHOLD,
            "threshold_met": threshold_met,
            "baseline_high_risk_gate": (
                stage.baseline_high_risk_gate(row)
            ),
            "processing_route": processing_route,
        }
    )


without_llm = (
    weighted["WITHOUT_LLM_EXISTING_STABLE_HIGH"]
    + weighted["WITHOUT_LLM_SCORE_THRESHOLD"]
)

with_llm = weighted["WITH_LLM_SELECTION"]

total_auto = weighted["total_final_auto_links"]

conventional_population = weighted[
    "conventional_population"
]


# The processing split must reconcile exactly to the
# validated final automatic-link total.
difference = abs(
    total_auto
    - without_llm
    - with_llm
)

if difference > 1e-6:
    raise RuntimeError(
        "Automatic-link processing routes do not "
        "reconcile: "
        f"total={total_auto}, "
        f"without_llm={without_llm}, "
        f"with_llm={with_llm}, "
        f"difference={difference}"
    )


summary_rows = [
    {
        "measure": "CONVENTIONAL_POPULATION",
        "weighted_products": round(
            conventional_population,
            2,
        ),
        "percentage_of_conventional": 100.0,
        "percentage_of_final_auto_links": "",
    },
    {
        "measure": (
            "WITHOUT_LLM_EXISTING_STABLE_HIGH"
        ),
        "weighted_products": round(
            weighted[
                "WITHOUT_LLM_EXISTING_STABLE_HIGH"
            ],
            2,
        ),
        "percentage_of_conventional": percentage(
            weighted[
                "WITHOUT_LLM_EXISTING_STABLE_HIGH"
            ],
            conventional_population,
        ),
        "percentage_of_final_auto_links": percentage(
            weighted[
                "WITHOUT_LLM_EXISTING_STABLE_HIGH"
            ],
            total_auto,
        ),
    },
    {
        "measure": (
            "WITHOUT_LLM_SCORE_THRESHOLD"
        ),
        "weighted_products": round(
            weighted[
                "WITHOUT_LLM_SCORE_THRESHOLD"
            ],
            2,
        ),
        "percentage_of_conventional": percentage(
            weighted[
                "WITHOUT_LLM_SCORE_THRESHOLD"
            ],
            conventional_population,
        ),
        "percentage_of_final_auto_links": percentage(
            weighted[
                "WITHOUT_LLM_SCORE_THRESHOLD"
            ],
            total_auto,
        ),
    },
    {
        "measure": "ALL_AUTOMATIC_LINKS_WITHOUT_LLM",
        "weighted_products": round(
            without_llm,
            2,
        ),
        "percentage_of_conventional": percentage(
            without_llm,
            conventional_population,
        ),
        "percentage_of_final_auto_links": percentage(
            without_llm,
            total_auto,
        ),
    },
    {
        "measure": "AUTOMATIC_LINKS_WITH_LLM",
        "weighted_products": round(
            with_llm,
            2,
        ),
        "percentage_of_conventional": percentage(
            with_llm,
            conventional_population,
        ),
        "percentage_of_final_auto_links": percentage(
            with_llm,
            total_auto,
        ),
    },
    {
        "measure": "TOTAL_FINAL_AUTOMATIC_LINKS",
        "weighted_products": round(
            total_auto,
            2,
        ),
        "percentage_of_conventional": percentage(
            total_auto,
            conventional_population,
        ),
        "percentage_of_final_auto_links": 100.0,
    },
]


OUTPUT_DIR.mkdir(
    parents=True,
    exist_ok=True,
)

write_csv(
    OUTPUT_DIR
    / "medk_final_auto_link_processing_records.csv",
    record_rows,
)

write_csv(
    OUTPUT_DIR
    / "medk_final_auto_link_processing_summary.csv",
    summary_rows,
)


print()
print("Validated final automatic-link processing split")
print("=" * 78)

print(
    "Weighted conventional population:       "
    f"{conventional_population:>8.2f}"
)

print(
    "Weighted final automatic links:         "
    f"{total_auto:>8.2f}  "
    f"{percentage(total_auto, conventional_population):>6.2f}% "
    "of conventional"
)

print()

print(
    "Without LLM — retained stable high:     "
    f"{weighted['WITHOUT_LLM_EXISTING_STABLE_HIGH']:>8.2f}"
)

print(
    "Without LLM — score >= 0.90 bypass:     "
    f"{weighted['WITHOUT_LLM_SCORE_THRESHOLD']:>8.2f}"
)

print(
    "All automatic links without LLM:       "
    f"{without_llm:>8.2f}  "
    f"{percentage(without_llm, conventional_population):>6.2f}% "
    "of conventional"
)

print(
    "Automatic links requiring LLM:         "
    f"{with_llm:>8.2f}  "
    f"{percentage(with_llm, conventional_population):>6.2f}% "
    "of conventional"
)

print()
print("Share of final automatic links")
print("-" * 78)

print(
    "Without LLM: "
    f"{percentage(without_llm, total_auto):>6.2f}%"
)

print(
    "With LLM:    "
    f"{percentage(with_llm, total_auto):>6.2f}%"
)

print(
    "Total:       "
    f"{percentage(without_llm, total_auto) + percentage(with_llm, total_auto):>6.2f}%"
)

print()
print("Raw validation-sample records")
print("-" * 78)

for key in [
    "WITHOUT_LLM_EXISTING_STABLE_HIGH",
    "WITHOUT_LLM_SCORE_THRESHOLD",
    "WITH_LLM_SELECTION",
    "total_final_auto_links",
]:
    print(
        f"{key:<45} {raw[key]:>5}"
    )

print()
print(f"Outputs written to: {OUTPUT_DIR}")
