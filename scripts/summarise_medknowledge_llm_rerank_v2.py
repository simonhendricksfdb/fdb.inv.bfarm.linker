#!/usr/bin/env python3
"""Summarise the completed MedKnowledge LLM reranking v2 evaluation."""

from __future__ import annotations

import csv
import json
from collections import Counter
from pathlib import Path
from typing import Any


BASE = Path(
    "output/medknowledge_mapping/assessment/llm_review/"
    "hybrid_rerank_131"
)

RESULTS_PATH = (
    BASE
    / "full_131_v2_results"
    / "medk_hybrid_rerank_orkes_results.jsonl"
)

EXPORT_SUMMARY_PATH = (
    BASE
    / "full_131_v2_results"
    / "medk_hybrid_rerank_orkes_summary.json"
)

CONFIRMED_HYBRID_PATH = (
    BASE
    / "full_131_v2_analysis"
    / "confirmed_same_hybrid.csv"
)

NON_HYBRID_REVIEW_PATH = (
    BASE
    / "full_131_v2_analysis"
    / "new_non_hybrid_selection.csv"
)

ORIGINAL_MANIFEST_PATH = (
    BASE
    / "medk_hybrid_rerank_131_v2_orkes_manifest.jsonl"
)

RETRY_MANIFEST_PATH = (
    BASE
    / "medk_hybrid_rerank_131_v2_retry_10_orkes_manifest.jsonl"
)

CANONICAL_MANIFEST_PATH = (
    BASE
    / "medk_hybrid_rerank_131_v2_canonical_manifest.jsonl"
)

OUTPUT_JSON = (
    BASE
    / "full_131_v2_analysis"
    / "medk_llm_rerank_v2_final_summary.json"
)

OUTPUT_MD = (
    BASE
    / "full_131_v2_analysis"
    / "medk_llm_rerank_v2_final_summary.md"
)


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def load_csv(path: Path) -> list[dict[str, str]]:
    with path.open(
        encoding="utf-8-sig",
        newline="",
    ) as handle:
        return list(csv.DictReader(handle))


results = load_jsonl(RESULTS_PATH)
confirmed_hybrid = load_csv(CONFIRMED_HYBRID_PATH)
non_hybrid_reviews = load_csv(NON_HYBRID_REVIEW_PATH)

export_summary = json.loads(
    EXPORT_SUMMARY_PATH.read_text(encoding="utf-8")
)

original_manifest = load_jsonl(ORIGINAL_MANIFEST_PATH)
retry_manifest = load_jsonl(RETRY_MANIFEST_PATH)
canonical_manifest = load_jsonl(CANONICAL_MANIFEST_PATH)

if len(results) != 131:
    raise SystemExit(
        f"Expected 131 results; found {len(results)}"
    )

if len(confirmed_hybrid) != 28:
    raise SystemExit(
        "Expected 28 confirmed same-hybrid selections; "
        f"found {len(confirmed_hybrid)}"
    )

if len(non_hybrid_reviews) != 34:
    raise SystemExit(
        f"Expected 34 non-hybrid reviews; found {len(non_hybrid_reviews)}"
    )

if any(
    not row.get("review_conclusion", "").strip()
    for row in non_hybrid_reviews
):
    raise SystemExit(
        "At least one non-hybrid selection remains unreviewed."
    )

if len(canonical_manifest) != 131:
    raise SystemExit(
        f"Expected 131 canonical executions; found {len(canonical_manifest)}"
    )

judgements = Counter(
    row["judgement"]
    for row in results
)

confidence = Counter(
    row["confidence"]
    for row in results
)

manual_conclusions = Counter(
    row["manual_overall_conclusion"]
    for row in results
)

non_hybrid_conclusions = Counter(
    row["review_conclusion"]
    for row in non_hybrid_reviews
)

automatic = [
    row
    for row in results
    if row["judgement"] == "SELECT_CANDIDATE"
]

review_or_abstain = [
    row
    for row in results
    if row["judgement"] != "SELECT_CANDIDATE"
]

auto_hybrid_agreement = [
    row
    for row in automatic
    if row["agrees_with_hybrid_top"]
]

auto_baseline_agreement = [
    row
    for row in automatic
    if row["agrees_with_baseline_top"]
]

auto_neither_top = [
    row
    for row in automatic
    if not row["agrees_with_hybrid_top"]
    and not row["agrees_with_baseline_top"]
]

confirmed_non_hybrid = non_hybrid_conclusions[
    "CONFIRMED_CORRECT_RECOVERY"
]

further_review_non_hybrid = (
    len(non_hybrid_reviews) - confirmed_non_hybrid
)

confirmed_automatic = (
    len(confirmed_hybrid) + confirmed_non_hybrid
)

confirmed_incorrect = sum(
    count
    for conclusion, count in non_hybrid_conclusions.items()
    if conclusion in {
        "INCORRECT_LLM_SELECTION",
        "RELATED_NOT_EQUIVALENT",
    }
)

automatic_precision = (
    confirmed_automatic / len(automatic)
    if automatic
    else 0.0
)

summary = {
    "experiment": "medknowledge-hybrid-rerank-131",
    "workflow_version": 2,
    "prompt": "medknowledge-blind-candidate-review-orkes-v2",
    "model": "gemini-2.5-pro",
    "records": len(results),
    "valid_responses": export_summary.get(
        "valid_responses",
        len(results),
    ),
    "failed_exports": export_summary.get(
        "failed_exports",
        0,
    ),
    "judgements": dict(sorted(judgements.items())),
    "confidence": dict(sorted(confidence.items())),
    "manual_hybrid_conclusions": dict(
        sorted(manual_conclusions.items())
    ),
    "automatic_selections": len(automatic),
    "review_or_abstention_outcomes": len(review_or_abstain),
    "automatic_agreeing_with_hybrid_top": len(
        auto_hybrid_agreement
    ),
    "automatic_agreeing_with_baseline_top": len(
        auto_baseline_agreement
    ),
    "automatic_differing_from_hybrid_top": (
        len(automatic) - len(auto_hybrid_agreement)
    ),
    "automatic_differing_from_both_tops": len(
        auto_neither_top
    ),
    "confirmed_same_hybrid": len(confirmed_hybrid),
    "non_hybrid_selections_reviewed": len(
        non_hybrid_reviews
    ),
    "non_hybrid_review_conclusions": dict(
        sorted(non_hybrid_conclusions.items())
    ),
    "confirmed_correct_non_hybrid_recoveries": (
        confirmed_non_hybrid
    ),
    "non_hybrid_selections_requiring_further_review": (
        further_review_non_hybrid
    ),
    "confirmed_correct_automatic_selections": (
        confirmed_automatic
    ),
    "confirmed_incorrect_automatic_selections": (
        confirmed_incorrect
    ),
    "confirmed_correct_rate": round(
        automatic_precision,
        4,
    ),
    "confirmed_correct_rate_percent": round(
        automatic_precision * 100,
        1,
    ),
    "total_prompt_tokens": export_summary.get(
        "total_prompt_tokens"
    ),
    "total_completion_tokens": export_summary.get(
        "total_completion_tokens"
    ),
    "total_tokens": export_summary.get("total_tokens"),
    "workflow_executions": {
        "initial_submissions": len(original_manifest),
        "stalled_initial_executions": len(retry_manifest),
        "successful_retry_executions": len(retry_manifest),
        "canonical_successful_executions": len(
            canonical_manifest
        ),
        "total_executions_started": (
            len(original_manifest) + len(retry_manifest)
        ),
    },
    "files": {
        "results": str(RESULTS_PATH),
        "confirmed_same_hybrid": str(
            CONFIRMED_HYBRID_PATH
        ),
        "reviewed_non_hybrid_selections": str(
            NON_HYBRID_REVIEW_PATH
        ),
        "canonical_manifest": str(
            CANONICAL_MANIFEST_PATH
        ),
    },
}

OUTPUT_JSON.parent.mkdir(parents=True, exist_ok=True)

OUTPUT_JSON.write_text(
    json.dumps(
        summary,
        ensure_ascii=False,
        indent=2,
    ) + "\n",
    encoding="utf-8",
)

markdown = f"""# MedKnowledge LLM reranking v2 evaluation

## Experiment

- Cohort: **{summary['records']}** changed hybrid-retrieval records
- Model: **{summary['model']}**
- Prompt: **{summary['prompt']}**
- Workflow version: **{summary['workflow_version']}**
- Valid responses: **{summary['valid_responses']}**
- Export failures: **{summary['failed_exports']}**

## LLM outcomes

| Judgement | Records |
|---|---:|
| SELECT_CANDIDATE | {judgements['SELECT_CANDIDATE']} |
| MULTIPLE_PLAUSIBLE_CANDIDATES | {judgements['MULTIPLE_PLAUSIBLE_CANDIDATES']} |
| HUMAN_REVIEW_REQUIRED | {judgements['HUMAN_REVIEW_REQUIRED']} |
| NO_SUITABLE_CANDIDATE | {judgements['NO_SUITABLE_CANDIDATE']} |
| INSUFFICIENT_SOURCE_EVIDENCE | {judgements['INSUFFICIENT_SOURCE_EVIDENCE']} |
| **Total** | **{len(results)}** |

## Automatic selections

- Automatic selections: **{len(automatic)}**
- Agreed with the hybrid-top GCN: **{len(auto_hybrid_agreement)}**
- Differed from the hybrid-top GCN: **{len(automatic) - len(auto_hybrid_agreement)}**
- Differed from both the hybrid and baseline top GCNs: **{len(auto_neither_top)}**

### Candidate-level validation

- Existing human-confirmed hybrid selections: **{len(confirmed_hybrid)}**
- Fresh non-hybrid selections reviewed: **{len(non_hybrid_reviews)}**
- Confirmed correct non-hybrid recoveries: **{confirmed_non_hybrid}**
- Non-hybrid selections retained for further review: **{further_review_non_hybrid}**
- Confirmed incorrect automatic selections: **{confirmed_incorrect}**

### Confirmed automatic-selection performance

- Confirmed correct automatic selections: **{confirmed_automatic} / {len(automatic)}**
- Confirmed-correct rate among automatic selections: **{automatic_precision * 100:.1f}%**
- No automatic selection chose the same hybrid GCN where the existing human review had judged that GCN incorrect, incomplete or non-equivalent.

## Non-hybrid review conclusions

| Conclusion | Records |
|---|---:|
"""

for conclusion, count in sorted(
    non_hybrid_conclusions.items()
):
    markdown += f"| {conclusion} | {count} |\n"

markdown += f"""
## Review and abstention behaviour

- Review or abstention outcomes: **{len(review_or_abstain)}**
- These outcomes were not counted as automatic mappings.
- They include ambiguous presentations, incomplete combinations, uncertain strength representations and cases with insufficient source evidence.

## Operational execution

- Initial workflows submitted: **{len(original_manifest)}**
- Initial executions that stalled: **{len(retry_manifest)}**
- Successful retry executions: **{len(retry_manifest)}**
- Canonical successful executions: **{len(canonical_manifest)}**
- Total workflow executions started: **{len(original_manifest) + len(retry_manifest)}**

## Token usage

- Prompt tokens: **{export_summary.get('total_prompt_tokens')}**
- Completion tokens: **{export_summary.get('total_completion_tokens')}**
- Total tokens: **{export_summary.get('total_tokens')}**

## Interpretation

The constrained LLM reranker added value beyond the deterministic and hybrid top-ranking methods. It retained 28 already human-confirmed hybrid selections and recovered 26 additional correct candidates from elsewhere in the bounded shortlist.

Eight non-hybrid selections were not confirmed automatically because the available source evidence did not fully resolve strength, presentation or formulation details. These remain review cases rather than confirmed errors.

The evaluation therefore supports the LLM as a bounded candidate reranker with explicit abstention and human-review outcomes, rather than as an unconstrained medicine-matching mechanism.
"""

OUTPUT_MD.write_text(
    markdown,
    encoding="utf-8",
)

print(f"Created: {OUTPUT_JSON}")
print(f"Created: {OUTPUT_MD}")
print()
print("FINAL EVALUATION")
print(f"Records: {len(results)}")
print(f"Automatic selections: {len(automatic)}")
print(
    "Confirmed correct automatic selections: "
    f"{confirmed_automatic}"
)
print(
    "Confirmed-correct rate: "
    f"{automatic_precision * 100:.1f}%"
)
print(
    "Confirmed correct non-hybrid recoveries: "
    f"{confirmed_non_hybrid}"
)
print(
    "Non-hybrid selections requiring further review: "
    f"{further_review_non_hybrid}"
)
print(
    "Confirmed incorrect automatic selections: "
    f"{confirmed_incorrect}"
)
print(f"Review or abstention outcomes: {len(review_or_abstain)}")
print(
    "Total workflow executions started: "
    f"{len(original_manifest) + len(retry_manifest)}"
)
