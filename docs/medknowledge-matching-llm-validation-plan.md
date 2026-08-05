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

### Completed constrained LLM evaluation

The constrained LLM reranking experiment has now been completed across the
full frozen cohort of **300 difficult conventional medicines**.

The cohort was analysed in two strata:

- **131 records** where hybrid retrieval changed the top GCN;
- **169 records** where deterministic and hybrid retrieval retained the same
  top GCN.

The LLM reviewed a bounded shortlist formed from the deterministic top 10 and
vector top 10 candidates, after deduplication and shuffling. It was blind to
candidate ranks, scores, the pipeline winner, GCN identifiers and existing
manual-review outcomes.

Across all 300 records:

- 130 received an automatic `SELECT_CANDIDATE` outcome;
- 170 received an abstention or review-routing outcome;
- all 130 automatic selections were manually adjudicated;
- 118 were judged substantively correct;
- 11 remained unresolved after review;
- 1 was confirmed incorrect.

This gives a **90.8% confirmed-correct rate among automatic selections** in
this frozen difficult-medicine cohort.

This is not an estimate of accuracy across the complete German medicines
population. The review was targeted candidate-level adjudication rather than
independent external blinded clinical validation.

The matching logic should remain frozen while the remaining 170 non-automatic
outcomes are assessed for review-routing quality, resolvability and source-data
limitations.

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

Run the pipeline across the full independent assessment set and retain complete
candidate, evidence and classification outputs.

### Step 2 — Complete

Evaluate hybrid vector retrieval across the frozen 300-record difficult-medicine
cohort.

### Step 3 — Complete

Implement constrained blind LLM reranking using:

- Gemini 2.5 Pro through Orkes;
- deterministic top 10 plus vector top 10 candidates;
- deduplicated and shuffled candidate sets;
- neutral candidate identifiers;
- structured JSON output;
- explicit selection, abstention and human-review outcomes;
- a hidden key linking selected candidates back to MedKnowledge GCNs.

### Step 4 — Complete

Run the LLM reranker across both frozen strata:

- 131 records where hybrid retrieval changed the top GCN;
- 169 records where deterministic and hybrid retrieval retained the same top
  GCN.

All 300 records returned valid structured responses.

### Step 5 — Complete

Manually adjudicate every automatic LLM selection.

Across 130 automatic selections:

- 118 were substantively correct;
- 11 remained unresolved;
- 1 was confirmed incorrect;
- the confirmed-correct rate was 90.8%.

### Step 6 — Next

Adjudicate the 170 abstention and review-routing outcomes:

- 69 from the changed 131-record stratum;
- 101 from the unchanged 169-record stratum.

The review should determine whether each outcome:

1. correctly identifies genuine ambiguity;
2. could be resolved from the existing candidate evidence;
3. requires richer BfArM, SmPC or pack information;
4. contains a suitable candidate the LLM failed to select;
5. represents a candidate-retrieval failure rather than a reranking failure.

### Step 7

Measure review-routing quality, including:

- appropriate abstention rate;
- resolvable review rate;
- missed suitable-candidate rate;
- no-suitable-target rate;
- source-evidence insufficiency rate.

### Step 8

Investigate source-data omissions revealed by the review, including:

- pack and container volume;
- component quantity;
- multipart formulation structure;
- missing strength denominators;
- base, salt and active-moiety representation;
- nominal versus delivered inhaler dose;
- powder, concentrate and prepared-solution distinctions.

### Step 9

Calculate full-cohort coverage and selection metrics after the 170
non-automatic outcomes have been adjudicated.

### Step 10

Refine retrieval, evidence extraction, deterministic rules and LLM decision
policy only after the frozen-cohort failure modes have been documented.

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

## 17. Completed LLM reranking evaluation

The constrained LLM reranking evaluation is complete across the full frozen
300-record difficult-medicine cohort.

### Experimental configuration

- Model: `gemini-2.5-pro`
- Orchestration: Orkes workflow version 2
- Prompt: `medknowledge-blind-candidate-review-orkes-v2`
- Candidate set: deterministic top 10 plus vector top 10, deduplicated and
  shuffled
- Input records: 300
- Valid structured responses: 300
- Export failures after schema validation: 0

The LLM did not search the full MedKnowledge database. It acted only on the
bounded candidate shortlist supplied for each source medicine.

### Cohort structure

| Stratum | Records | Description |
|---|---:|---|
| Changed hybrid top | 131 | Hybrid retrieval changed the top GCN |
| Unchanged shared top | 169 | Deterministic and hybrid retrieval retained the same top GCN |
| **Total** | **300** | Frozen difficult-medicine cohort |

### Changed 131-record stratum

The LLM produced:

| Judgement | Records |
|---|---:|
| `SELECT_CANDIDATE` | 62 |
| `MULTIPLE_PLAUSIBLE_CANDIDATES` | 30 |
| `HUMAN_REVIEW_REQUIRED` | 25 |
| `NO_SUITABLE_CANDIDATE` | 13 |
| `INSUFFICIENT_SOURCE_EVIDENCE` | 1 |
| **Total** | **131** |

All 62 automatic selections were adjudicated:

- 54 were substantively correct;
- 8 remained unresolved;
- 0 were confirmed incorrect;
- confirmed-correct rate: 87.1%.

The LLM recovered 26 confirmed correct candidates from elsewhere in the
shortlist rather than selecting the hybrid-top GCN.

### Unchanged 169-record stratum

The LLM produced:

| Judgement | Records |
|---|---:|
| `SELECT_CANDIDATE` | 68 |
| `NO_SUITABLE_CANDIDATE` | 42 |
| `HUMAN_REVIEW_REQUIRED` | 35 |
| `MULTIPLE_PLAUSIBLE_CANDIDATES` | 24 |
| **Total** | **169** |

Of the 68 automatic selections:

- 42 agreed with the shared deterministic/hybrid top;
- 26 selected a different GCN.

Every automatic selection was manually adjudicated.

#### Shared-top selections

All 42 shared-top selections were substantively correct:

| Conclusion | Records |
|---|---:|
| Confirmed correct shared selection | 15 |
| Correct product; strength representation review | 17 |
| Correct product; presentation representation review | 10 |
| **Total** | **42** |

#### Selections differing from the shared top

The 26 differing selections produced:

| Conclusion | Records |
|---|---:|
| Confirmed correct recovery | 15 |
| Correct ingredient; presentation review | 3 |
| Correct product; strength review | 3 |
| Correct product; presentation review | 1 |
| Human review required | 3 |
| Incorrect LLM candidate | 1 |
| **Total** | **26** |

The one confirmed incorrect selection was a Flixabi source record for which the
LLM selected the more specific `infliximab-abda` concept instead of the
better-supported generic infliximab 100 mg intravenous concept.

Across all 68 automatic selections in the unchanged stratum:

- 64 were substantively correct;
- 3 remained unresolved;
- 1 was confirmed incorrect;
- confirmed-correct rate: 94.1%.

### Combined automatic-selection results

| Outcome | Records |
|---|---:|
| Substantively correct | 118 |
| Unresolved after review | 11 |
| Confirmed incorrect | 1 |
| **Automatic selections** | **130** |

This gives a **90.8% confirmed-correct rate among automatic selections**.

The remaining 170 records were routed to abstention or review outcomes:

- 69 in the changed stratum;
- 101 in the unchanged stratum.

### Incremental evidence from the unchanged stratum

Running the LLM against the 169 records where deterministic and hybrid retrieval
had agreed was important because agreement between retrieval approaches did not
prove correctness.

The LLM challenged the shared top in 26 records:

- 22 selections were judged substantively correct;
- 3 remained unresolved;
- 1 was confirmed incorrect.

Fifteen were confirmed correct recoveries, including exact or substantially
better matches for:

- salicylic acid 3% scalp ointment;
- infliximab 100 mg intravenous products;
- idarubicin 1 mg/mL intravenous product;
- Priorix measles, mumps and rubella vaccine;
- dalteparin 18,000 anti-Xa unit syringe;
- insulin lispro U-200 pre-filled pen;
- Bemfola pre-filled pens;
- ascorbic acid 100 mg/mL intravenous ampoules;
- Bondronat 6 mg/6 mL intravenous product;
- potassium aminobenzoate 3 g oral powder;
- Aclasta 5 mg/100 mL intravenous product;
- valerian root 500 mg tablets.

### Interpretation

The results support the use of the LLM as a bounded candidate reranker and
review-routing component.

The findings demonstrate that:

1. deterministic and vector retrieval together provide candidate recall;
2. the LLM can interpret strength, salt, form, route and presentation evidence
   across the bounded shortlist;
3. the LLM can recover correct candidates missed by the existing top-ranking
   logic;
4. agreement between deterministic and vector retrieval is useful evidence but
   is not sufficient proof of correctness;
5. explicit abstention remains necessary;
6. highly confident LLM output can still be wrong.

### Immediate next step

The next phase is to adjudicate the 170 non-automatic outcomes and measure:

- review-routing quality;
- proportion of genuinely ambiguous cases;
- proportion resolvable from existing evidence;
- proportion requiring richer source or pack information;
- suitable candidates missed by the LLM;
- suitable candidates absent from the retrieved shortlist.

The 90.8% confirmed-correct rate applies only to manually adjudicated automatic
selections in this frozen difficult-medicine cohort. It should not be presented
as accuracy across the complete German medicine population.
