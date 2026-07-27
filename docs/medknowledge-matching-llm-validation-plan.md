# Plan: Full-Scale MedKnowledge Matching, LLM Review and Validation

## 1. Purpose

This plan describes how to progress from the current MedKnowledge candidate-matching pipeline towards a defensible assessment of matching quality.

The approach deliberately separates:

1. **full-scale candidate generation and evidence-based classification**;
2. **LLM-assisted independent review and triage**;
3. **human adjudication of a smaller representative sample**;
4. **formal performance measurement and confidence calibration**.

The LLM is used as an independent reviewer and prioritisation aid. It is not treated as ground truth and does not replace human validation.

---

## 2. Current position

### Completed assessment milestone

The matching pipeline has now been run across an independent assessment set of **2,360 records**:

- **1,061** development-holdout records;
- **1,299** locked-evaluation records;
- the **100 records used for direct tuning were excluded**.

Candidate retrieval returned ten MedKnowledge candidates for every record. Evidence-based rescoring and cohort-level analysis are complete.

Headline pipeline classifications were:

- 837 `HIGH_CONFIDENCE_CANDIDATE`;
- 685 `NO_PLAUSIBLE_MATCH`;
- 376 `LOW_PLAUSIBILITY`;
- 172 `REVIEW_REQUIRED`;
- 150 `REVIEW_MISSING_OR_PARTIAL_STRENGTH`;
- 86 `REVIEW_MULTIPART_FORMULATION`;
- 54 `REVIEW_COMPLEX_FORMULATION`.

These are pipeline-behaviour results rather than independently validated accuracy measures.

### Current next phase

The next phase is **blind LLM review**.

The matching logic should remain frozen while the LLM review is prepared and executed.

The implemented pipeline already provides:

- BfArM/AMIce enrichment;
- MedKnowledge candidate retrieval;
- evidence-based rescoring;
- top-ranked GCN and MEDID candidates;
- candidate score breakdowns;
- decision classifications;
- review limitations;
- targeted `--pzn` execution for individual records;
- full pipeline documentation and source-reference data in Git.

The full assessment run and distribution analysis are complete. The next step is to prepare and run the blind LLM review against the frozen candidate outputs.

---

## 3. Overall approach

```mermaid
flowchart TD
    A[Full eligible BfArM formulary set] --> B[Stage 2 candidate retrieval]
    B --> C[Evidence-based rescoring and classification]
    C --> D[Full matched output dataset]

    D --> E[Blind LLM reviewer]
    E --> F[LLM candidate choice and review judgement]

    D --> G[Rule-based triage]
    F --> G

    G --> H[Low-risk agreement cases]
    G --> I[Priority human review cases]

    I --> J[Human-adjudicated reference sample]
    J --> K[Performance measurement]
    K --> L[Confidence calibration and threshold refinement]
```

---

## 4. Phase 1 — Run the full matching pipeline

### Objective

Run the existing candidate-retrieval and rescoring pipeline against the full eligible BfArM/AMIce-enriched formulary set.

### Output for each source record

The full output should retain:

- PZN;
- source product name;
- source ingredients;
- source strength representation;
- source pharmaceutical form;
- source route;
- relevant BfArM/AMIce enrichment evidence;
- retrieved MedKnowledge candidates;
- candidate GCN;
- candidate MEDID;
- candidate description;
- candidate ingredients;
- candidate strengths;
- candidate formulation;
- candidate route;
- candidate release profile;
- overall evidence score;
- component-level scores;
- top-candidate score;
- second-candidate score;
- score margin;
- final decision classification;
- limitations and review reasons;
- full top-N candidate list.

### Recommended full-run outputs

```text
output/medknowledge/full/
├── medknowledge_full_results.jsonl
├── medknowledge_full_results.csv
├── medknowledge_full_summary.json
└── medknowledge_full_run_manifest.json
```

### Suggested summary measures

The summary should include:

- total source records;
- eligible records;
- processed records;
- records with at least one candidate;
- records with no plausible candidate;
- decision counts;
- high-confidence candidate count;
- review-required count;
- low-plausibility count;
- non-conventional count;
- complex-formulation count;
- multipart-formulation count;
- missing or partial strength count;
- median top score;
- median score margin;
- frequency of each limitation;
- most common source forms and routes among review cases.

### Interpretation

This phase provides:

- population-scale candidate coverage;
- review burden;
- score and margin distributions;
- common ambiguity patterns;
- common representation mismatches;
- candidate-generation behaviour at scale.

It does **not** provide validated accuracy on its own.

---

## 5. Phase 2 — Add an independent LLM reviewer

### Objective

Use an LLM to independently assess the same candidate set and determine whether it agrees with the pipeline's ranking.

### Important design principle

The first LLM pass should be **blind to the pipeline's final choice** wherever practical.

The LLM should receive:

- source BfArM/AMIce medicine evidence;
- all relevant candidate attributes;
- the candidate list;
- explicit matching rules;
- known uncertainty rules.

It should not initially receive:

- the pipeline's selected winner;
- the final pipeline classification;
- wording that implies one candidate is preferred.

This reduces anchoring and simple endorsement.

---

## 6. LLM review task

### Required LLM judgement

For each record, ask the LLM to:

1. determine whether the source evidence is sufficient for candidate selection;
2. select the best candidate, where one is supported;
3. identify any acceptable alternative;
4. identify any representation mismatch;
5. determine whether human review is required;
6. provide a concise evidence summary.

### Suggested structured response

```json
{
  "pzn": "string",
  "recommended_candidate": {
    "gcn": "string or null",
    "medid": "string or null"
  },
  "judgement": "SELECT_CANDIDATE",
  "confidence_band": "HIGH",
  "acceptable_alternatives": [],
  "evidence_summary": "string",
  "issues": [],
  "requires_human_review": false
}
```

### Suggested `judgement` values

```text
SELECT_CANDIDATE
NO_SUITABLE_CANDIDATE
INSUFFICIENT_SOURCE_EVIDENCE
MULTIPLE_ACCEPTABLE_CANDIDATES
HUMAN_REVIEW_REQUIRED
```

### Suggested `confidence_band` values

```text
HIGH
MEDIUM
LOW
NOT_APPLICABLE
```

### Suggested issue values

```text
INGREDIENT_MISMATCH
STRENGTH_MISMATCH
FORM_MISMATCH
ROUTE_MISMATCH
RELEASE_PROFILE_MISMATCH
COMPONENT_STRUCTURE_MISMATCH
SOURCE_STRENGTH_INCOMPLETE
TARGET_STRENGTH_INCOMPLETE
NON_CONVENTIONAL_PRODUCT
MULTIPART_FORMULATION
STANDARDISED_EXTRACT_REPRESENTATION
SALT_OR_HYDRATE_REPRESENTATION
ADDITIONAL_SOURCE_COMPONENT
NO_CLEAR_DIFFERENTIATOR
```

---

## 7. Phase 3 — Compare pipeline and LLM judgements

### Objective

Compare the pipeline's top candidate with the independently selected LLM candidate.

### Comparison outcomes

```text
PIPELINE_AND_LLM_AGREE
PIPELINE_AND_LLM_AGREE_WITH_LIMITATION
LLM_PREFERS_DIFFERENT_CANDIDATE
PIPELINE_SELECTS_CANDIDATE_LLM_REJECTS
LLM_SELECTS_CANDIDATE_PIPELINE_REJECTS
NO_MODEL_CONSENSUS
BOTH_REQUIRE_HUMAN_REVIEW
```

### Comparison logic

```mermaid
flowchart TD
    A[Pipeline output] --> C[Comparison]
    B[Blind LLM judgement] --> C

    C --> D{Same candidate?}
    D -->|Yes| E{Any material limitation?}
    E -->|No| F[Agreement]
    E -->|Yes| G[Agreement with limitation]

    D -->|No| H{Either rejects all candidates?}
    H -->|Yes| I[Candidate acceptance disagreement]
    H -->|No| J[Different candidate preference]

    I --> K[Human review priority]
    J --> K
    G --> L[Selective review]
    F --> M[Lower-priority sample review]
```

---

## 8. Phase 4 — Optional LLM challenge pass

### Objective

Use a second LLM pass to challenge the selected candidate rather than simply repeat the selection exercise.

### Reviewer B task

Reviewer B should be shown:

- the source record;
- the candidate chosen by Reviewer A;
- the candidate evidence;
- close alternatives.

Reviewer B should be asked:

- what is the strongest reason this candidate may be wrong;
- whether any alternative better fits;
- whether a representation mismatch has been overlooked;
- whether the case should be escalated.

### Suggested response

```json
{
  "challenge_outcome": "SELECTION_SUPPORTED",
  "material_risks": [],
  "preferred_alternative": null,
  "requires_human_review": false,
  "reasoning_summary": "string"
}
```

### Suggested `challenge_outcome` values

```text
SELECTION_SUPPORTED
SELECTION_SUPPORTED_WITH_LIMITATION
PLAUSIBLE_ALTERNATIVE_EXISTS
SELECTION_NOT_SUPPORTED
INSUFFICIENT_EVIDENCE
```

### Model independence

Where available, use either:

- a different model family for the challenge pass; or
- a substantially different prompt and role.

Two identical prompts to the same model should not be treated as independent validation.

---

## 9. Phase 5 — Triage records for human review

### Objective

Use the full-run and LLM-review outputs to concentrate manual effort on the most informative and potentially risky cases.

### Highest-priority human review categories

Human review should prioritise:

- pipeline and LLM disagreement;
- false-looking high-confidence cases;
- low score margin between first and second candidate;
- complex formulations;
- multipart products;
- missing or partial source strength;
- missing or partial target strength;
- non-conventional products;
- standardised extracts;
- additional quantified source components;
- form or route conflicts;
- release-profile conflicts;
- cases where no suitable target is identified;
- cases where the correct concept may not have been retrieved.

### Lower-priority sampling

A random sample should still be taken from:

- pipeline and LLM high-confidence agreement;
- straightforward single-ingredient cases;
- straightforward multi-ingredient cases;
- cases with large score margins.

This is necessary because agreement between two automated systems does not prove correctness.

---

## 10. Phase 6 — Create a human-adjudicated reference sample

### Objective

Create a smaller set of independently reviewed records that can be used as a reference standard.

### Suggested sample structure

A practical initial sample could contain:

- 40–50 high-confidence agreement cases;
- 25–30 pipeline/LLM disagreement cases;
- 20–25 review-required cases;
- 15–20 low-plausibility or no-candidate cases;
- 15–20 complex or multipart formulations;
- 15–20 randomly selected records from the full population.

The final number should reflect reviewer capacity. A set of approximately 100–150 reviewed records would provide a useful initial baseline.

### Reference file structure

```text
pzn
source_name
source_ingredients
source_strength
source_form
source_route
expected_gcn
expected_medid
expected_outcome
acceptable_alternative_gcns
reviewer_notes
review_status
reviewer_id
reviewed_at
```

### Suggested `expected_outcome` values

```text
EXACT_TARGET
ACCEPTABLE_BROADER_TARGET
MULTIPLE_ACCEPTABLE_TARGETS
NO_SUITABLE_TARGET
INSUFFICIENT_SOURCE_INFORMATION
REVIEW_REQUIRED
```

### Review principles

The reviewer should determine:

- whether the top candidate is conceptually correct;
- whether another candidate is preferable;
- whether more than one target is acceptable;
- whether no suitable target exists;
- whether the source evidence is insufficient;
- whether the correct candidate was absent from the retrieved set.

The reviewer should not be asked merely to approve or reject the pipeline's top answer.

---

## 11. Phase 7 — Measure performance

### Core measures

#### Top-1 accuracy

The proportion of reviewed records where the pipeline's first-ranked candidate is the expected target.

#### Top-3 recall

The proportion where an expected acceptable target appears in the first three candidates.

#### Top-5 recall

The proportion where an expected acceptable target appears in the first five candidates.

#### Retrieval recall

The proportion where the expected candidate appears anywhere in the retrieved candidate set.

#### Candidate-selection accuracy

Accuracy conditional on the correct target having been retrieved.

#### Coverage

The proportion of eligible records for which the pipeline returns at least one plausible candidate.

#### Review-routing quality

The proportion of genuinely uncertain or incorrect cases assigned to a review-required category.

#### False-high-confidence rate

The proportion of `HIGH_CONFIDENCE_CANDIDATE` records that are incorrect on human review.

This is a particularly important safety measure.

#### Incorrect-autopromotion rate

The proportion of records incorrectly promoted into a low-review or automatic route.

---

## 12. Phase 8 — Calibrate confidence

### Current position

The current pipeline score is an **evidence score**, not a probability of correctness.

For example, a score of `0.94` does not by itself mean the candidate has a 94% chance of being correct.

### Calibration method

Use the human-adjudicated sample to measure observed correctness by score band.

Example:

```text
0.95–1.00  → observed correctness in reviewed sample
0.90–0.95  → observed correctness in reviewed sample
0.85–0.90  → observed correctness in reviewed sample
0.80–0.85  → observed correctness in reviewed sample
below 0.80 → observed correctness in reviewed sample
```

Also examine:

- score margin;
- decision class;
- formulation complexity;
- missing evidence;
- ingredient count;
- conventional versus non-conventional product type.

### Future calibrated output

After sufficient validation, the system may report:

```text
evidence_score
calibrated_confidence_band
observed_accuracy_for_band
validation_sample_size
```

The calibrated confidence should always include the sample size and validation context.

---

## 13. Suggested full output package

```text
output/medknowledge/assessment/
├── full_results/
│   ├── medknowledge_full_results.jsonl
│   ├── medknowledge_full_results.csv
│   └── medknowledge_full_summary.json
├── llm_review/
│   ├── llm_blind_reviews.jsonl
│   ├── llm_challenge_reviews.jsonl
│   └── pipeline_llm_comparison.csv
├── human_review/
│   ├── selected_review_sample.csv
│   ├── adjudicated_reference.csv
│   └── adjudication_notes.md
└── metrics/
    ├── validation_metrics.json
    ├── validation_metrics.md
    └── confidence_calibration.csv
```

---

## 14. Recommended implementation order

### Step 1 — Complete

Run the pipeline across the full assessment set and produce complete JSONL and summary outputs.

### Step 2 — Complete

Inspect score, margin, decision and limitation distributions.

### Step 3 — Next

Implement blind LLM review using structured JSON output.

### Step 4

Compare pipeline and LLM candidate choices.

### Step 5

Add the challenge pass for disagreements and high-risk cases.

### Step 6

Generate a stratified human-review sample automatically.

### Step 7

Complete human adjudication.

### Step 8

Calculate top-1, top-N, retrieval, review-routing and false-high-confidence metrics.

### Step 9

Calibrate score bands against observed correctness.

### Step 10

Refine thresholds and matching rules only after reviewing measured failure modes.

---

## 15. Claims that can be made at each stage

### After the full pipeline run

Appropriate claim:

> The pipeline generated evidence-based MedKnowledge candidate rankings and review classifications across the full eligible formulary set.

Do not claim accuracy.

### After LLM review

Appropriate claim:

> The pipeline and an independently prompted LLM reviewer agreed on the preferred candidate for X% of records, with disagreements routed for further review.

Do not treat agreement as ground truth.

### After human adjudication

Appropriate claim:

> Across the independently reviewed reference sample, the pipeline achieved X% top-1 accuracy, Y% top-3 recall and a Z% false-high-confidence rate.

### After calibration

Appropriate claim:

> Within the reviewed sample, candidates in the defined score band were correct in X% of cases.

The scope and sample size should always be stated.

---

## 16. Key safeguards

- Do not use the LLM's judgement as the sole gold standard.
- Do not expose the pipeline's selected winner to the first LLM pass unless necessary.
- Do not treat pipeline scores as probabilities until calibrated.
- Do not suppress alternative candidates from the review dataset.
- Do not exclude difficult cases from the validation sample.
- Do not tune thresholds on the same records used for final evaluation.
- Keep development, calibration and evaluation records separate where possible.
- Preserve all source evidence, candidate evidence, model outputs and reviewer decisions.
- Record model name, model version, prompt version and execution date for every LLM review.
- Route clinically or conceptually ambiguous records to human review rather than forcing a final target.

---

## 17. Recommended immediate next step

The next concrete action is:

1. identify the complete Stage 1 output set eligible for Stage 2;
2. confirm the command and input files required for a full retrieval run;
3. execute the full matching pipeline;
4. produce the full-results CSV, JSONL and summary;
5. review the resulting decision and score distributions before implementing the LLM reviewer.

This sequence ensures that the LLM review design is informed by the actual full-population output rather than by a small development sample.
