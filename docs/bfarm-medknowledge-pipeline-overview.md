# German BfArM (formulary) Enrichment and MedKnowledge Matching Pipeline — Overview

## Purpose

This pipeline creates a traceable route from German PZN-level formulary data to evidence-based FDB MedKnowledge candidate matches.

It is deliberately divided into two stages:

1. **Stage 1 — BfArM/AMIce enrichment**: builds and enriches a structured German medicine record, verifies exact PZN evidence where possible, and preserves clearly labelled fallback evidence where exact PZN retrieval fails.
2. **Stage 2 — MedKnowledge candidate retrieval and evidence-based classification**: builds a searchable representation of relevant MedKnowledge content, retrieves plausible target concepts, compares source and target evidence, and assigns a review-oriented classification.

The two stages are documented together because Stage 2 depends directly on the structured evidence and provenance created by Stage 1. They remain logically separate so that:

- BfArM enrichment can be rerun without changing MedKnowledge matching logic;
- MedKnowledge retrieval and rescoring can evolve without weakening BfArM verification controls;
- exact PZN verification is never confused with a target-concept selection decision.

For implementation details, data structures, commands and maintenance guidance, see [German BfArM (formulary) Enrichment and MedKnowledge Matching Pipeline — Detailed Guide](bfarm-medknowledge-pipeline-detailed-guide.md).

---

## The complete pipeline at a glance

```mermaid
flowchart LR
    subgraph S1[Stage 1 — BfArM / AMIce enrichment]
        A[BfArM DSV source files] --> B[Normalised PZN-level reference]
        C[Festbeträge reference] --> D[Pack context]
        B --> E[Orkes batches]
        D --> E
        E --> F[Playwright queries AMIce]
        F --> G[Verified exact-PZN result or labelled name fallback evidence]
        G --> H[Enriched JSON and CSV]
    end

    subgraph S2[Stage 2 — MedKnowledge candidate matching]
        I[MedKnowledge reference CSVs] --> J[Candidate and retrieval indexes]
        H --> K[Source feature extraction]
        J --> L[Candidate retrieval]
        K --> L
        L --> M[Evidence-based rescoring]
        M --> N[Candidate ranking and review classification]
    end

    H --> K
```

---

# Stage 1 — BfArM/AMIce enrichment

## What problem Stage 1 solves

The German DSV files provide a broad, current, PZN-level medicine list, but do not by themselves provide all of the regulatory, route, presentation and document evidence needed for downstream mapping.

Stage 1 combines:

- **BfArM DSV reference data** as the structured source formulary;
- **Festbeträge material** as supplementary pack and grouping context;
- **the BfArM AMIce portal** as the live regulatory and product-detail source.

The result is a structured source record with explicit provenance and readiness controls.

## How AMIce lookup works

```mermaid
sequenceDiagram
    participant W as Orkes worker
    participant C as SQLite cache
    participant P as Playwright
    participant A as AMIce

    W->>P: Search exact PZN
    alt Exact PZN result found
        P->>A: Open detailed product document
        A-->>P: Structured product evidence
        P->>P: Confirm PZN appears in document
    else No exact PZN result
        W->>C: Check cached full-name search
        alt Not cached
            P->>A: Search full Arzneimittelname
            A-->>P: Candidate documents
            W->>C: Cache search and parsed documents
        end
        P->>P: Retain and classify all candidates
    end
    P-->>W: Return evidence, status and provenance
```

A search result alone is not treated as proof. An exact PZN result is only marked `VERIFIED_PZN_MATCH` after the detailed BfArM document confirms that the PZN is present.

Where exact PZN search returns no result, the pipeline searches using the full German medicine name and preserves all returned candidates. These candidates are evidence for later review; they are not represented as exact PZN matches.

## Product and pack readiness remain separate

```mermaid
flowchart TD
    A[Exact PZN verified?] -->|No| B[Not eligible for deterministic exact-match route]
    A -->|Yes| C[Product evidence enriched]
    C --> D{Comparable pack evidence available?}
    D -->|No| E[Ready for product mapping]
    D -->|Yes, unique| F[Ready for product and pack mapping]
    D -->|Yes, ambiguous| G[Ready for product mapping; pack review required]
```

This avoids rejecting a valid product-level mapping merely because the pack presentation is unavailable or non-unique.

---

# Stage 2 — MedKnowledge candidate retrieval and evidence-based classification

## What problem Stage 2 solves

A verified German product does not automatically identify a single MedKnowledge concept. The source and target models may represent medicines at different levels, use different terminology, or encode strengths and complex formulations differently.

Stage 2 therefore does not perform a simple name lookup. It creates and ranks plausible MedKnowledge candidates using several evidence dimensions, then makes the uncertainty visible through explicit classifications.

## MedKnowledge source files

The MedKnowledge target representation is built from six FDB-controlled reference extracts stored under:

```text
data/medknowledge/reference/
```

| File | Summary and use |
|---|---|
| `medk_clinical_formulations.csv` | Defines the clinical formulation concepts that form the principal target candidate set. It provides identifiers and the target-level formulation descriptions used during indexing and review. |
| `medk_clinical_formulation_ingredients.csv` | Links clinical formulations to their ingredient components. It is used to compare source ingredients with candidate target ingredients, including multi-ingredient and complex products. |
| `medk_clinical_formulation_strengths.csv` | Supplies structured strength attributes for clinical formulations. It supports normalised strength comparison, component-level matching and identification of partial or non-comparable strengths. |
| `medk_medications.csv` | Provides medication-level descriptions and identifiers associated with the MedKnowledge model. It contributes searchable names and the medication context required to interpret formulation candidates. |
| `medk_medid_gcn_links.csv` | Links MedKnowledge medication identifiers to GCN concepts. It provides the bridge needed to report and trace candidate identifiers consistently. |
| `medk_current_product_medication_links.csv` | Links current product records to medication concepts. It supplies product-level naming evidence and helps broaden candidate retrieval where formulation descriptions alone are insufficient. |

These files are important because they expose how the target model is structured. Candidate selection must be based on the relationships between formulation, ingredient, strength, medication and product records rather than on one description field alone.

The files are proprietary FDB reference inputs and are intended to be stored in the controlled repository using Git LFS.

## Candidate generation and classification

```mermaid
flowchart TD
    A[Enriched BfArM source record] --> B[Normalise names, ingredients, forms and strengths]
    C[MedKnowledge reference extracts] --> D[Build candidate index]
    C --> E[Build retrieval index]
    B --> F[Retrieve plausible candidates]
    D --> F
    E --> F
    F --> G[Compare ingredient evidence]
    G --> H[Compare formulation and route evidence]
    H --> I[Compare strength and component structure]
    I --> J[Apply compatibility gates and penalties]
    J --> K[Rank candidates]
    K --> L[Assign evidence-based review classification]
```

The matching process considers, where available:

- normalised product and formulation names;
- ingredient identity and number of components;
- strength values, units and denominators;
- dose form and route compatibility;
- release characteristics;
- multi-part or reconstituted formulations;
- specific ingredient grades, extracts and marker constituents;
- whether source and target express the same concept using different representation models.

The output is a ranked candidate set with evidence and limitations. It is not an opaque model assertion.

## Main classification approach

Typical classifications include:

- `HIGH_CONFIDENCE_CANDIDATE` — the leading candidate is supported by strong, coherent evidence across the available attributes;
- `REVIEW_REQUIRED` — a plausible candidate exists but one or more material representation issues require human review;
- `REVIEW_COMPLEX_FORMULATION` — a candidate is plausible but the formulation contains multiple components, excipients with clinical relevance, or representation complexity that prevents straightforward equivalence;
- `REVIEW_MULTIPART_FORMULATION` — source and target may represent separate parts or stages of one product differently;
- `REVIEW_MISSING_OR_PARTIAL_STRENGTH` — strength evidence is incomplete, expressed at a different stage, or only partially comparable;
- `NON_CONVENTIONAL_REVIEW_ONLY` — the medicine falls outside the conventional ingredient-strength-dose-form pattern and should not be auto-promoted;
- `LOW_PLAUSIBILITY` — retrieved candidates have weak or conflicting evidence;
- `NO_PLAUSIBLE_MATCH` — no candidate meets the minimum plausibility threshold.

The classifications are designed to support safe review and future rule refinement. They do not imply that all records within one class require the same downstream action.

---

## Why the stages remain separate

```mermaid
flowchart LR
    A[BfArM evidence] --> B{Verified exact PZN?}
    B -->|Yes| C[Eligible source evidence]
    B -->|No| D[Fallback review evidence]
    C --> E[MedKnowledge retrieval]
    D --> E
    E --> F{Candidate evidence sufficient?}
    F -->|Strong| G[High-confidence candidate]
    F -->|Incomplete or complex| H[Review classification]
    F -->|Weak| I[Low plausibility or no plausible match]
```

Stage 1 answers: **What official German product evidence can be established for this source record?**

Stage 2 answers: **Which MedKnowledge concepts are plausible targets, and what evidence or limitations support that conclusion?**

Keeping those questions separate prevents a strong semantic candidate from being mistaken for proof of an exact German regulatory relationship.

---

## Provenance and traceability

Each end-to-end result can retain:

- DSV source snapshot;
- Festbeträge snapshot;
- workflow and batch identifiers;
- AMIce document identifiers, URLs and retrieval time;
- original BfArM source attributes;
- MedKnowledge reference-file version or snapshot;
- candidate identifiers, scores and ranking;
- evidence flags, limitations and final classification.

```mermaid
flowchart LR
    A[German source snapshot] --> E[End-to-end mapping evidence]
    B[Festbeträge snapshot] --> E
    C[AMIce document provenance] --> E
    D[MedKnowledge reference snapshot] --> E
```

---

## Operational shape

The current implementation is operated as a series of reproducible steps:

```bash
# Stage 1: build and enrich German source content
python scripts/build_bfarm_reference.py
python scripts/build_festbetraege_reference.py
python scripts/export_orkes_batches.py
python main.py
python scripts/submit_orkes_batches.py \
  --input-dir output/orkes_inputs/production_20260715 \
  --manifest output/orkes_submissions/production_run.jsonl

# Stage 2: build MedKnowledge target structures
python scripts/build_medknowledge_candidate_index.py
python scripts/build_medknowledge_retrieval_index.py

# Create source features and retrieve candidates
python scripts/build_medknowledge_development_features.py
python scripts/retrieve_medknowledge_review_candidates.py

# Apply the current evidence-based rescoring and classification logic
python scripts/rescore_medknowledge_review_candidates.py
```

The detailed guide explains the purpose and expected inputs and outputs of each command. Exact command-line arguments should be taken from each script's `--help` output because paths and run-specific options may vary.

---

## Current assessment milestone

The matching logic has now been run across an independent assessment set of **2,360 records** that were not used for direct rule tuning:

- **1,061** records from the development holdout;
- **1,299** records from the locked evaluation cohort;
- the **100 records used during tuning were excluded**.

The two cohorts were retained separately in the analysis so that differences in their formulation and product profiles remain visible.

```mermaid
flowchart LR
    A[1,161 eligible development records] --> B[Exclude 100 tuning records]
    B --> C[1,061 development holdout]
    D[1,299 locked evaluation records] --> E[Combined assessment set]
    C --> E
    E --> F[2,360 records]
    F --> G[Candidate retrieval]
    G --> H[Evidence-based rescoring]
    H --> I[Cohort and decision analysis]
```

### Assessment output

Candidate retrieval returned ten MedKnowledge candidates for each of the 2,360 records. Evidence-based rescoring then produced the following leading classifications:

| Classification | Records | Percentage |
|---|---:|---:|
| `HIGH_CONFIDENCE_CANDIDATE` | 837 | 35.47% |
| `NO_PLAUSIBLE_MATCH` | 685 | 29.03% |
| `LOW_PLAUSIBILITY` | 376 | 15.93% |
| `REVIEW_REQUIRED` | 172 | 7.29% |
| `REVIEW_MISSING_OR_PARTIAL_STRENGTH` | 150 | 6.36% |
| `REVIEW_MULTIPART_FORMULATION` | 86 | 3.64% |
| `REVIEW_COMPLEX_FORMULATION` | 54 | 2.29% |

Rescoring changed the originally retrieved top candidate for **753 records (31.91%)**.

The median top evidence score was **0.6125**. The median margin between the first and second rescored candidates was **0.0028**, showing that many records have closely ranked alternatives and should not be interpreted from the top score alone.

These results describe **pipeline behaviour, candidate coverage and expected review burden**. They are not validated accuracy figures.

### Cohort-level differences

The two cohorts produced different distributions and should remain visible in reporting:

- the development holdout produced **27.80%** high-confidence candidates and **32.99%** no plausible matches;
- the locked evaluation cohort produced **41.72%** high-confidence candidates and **25.79%** no plausible matches;
- rescoring changed the top candidate for **29.59%** of development-holdout records and **33.80%** of locked-evaluation records.

These differences indicate that formulation and product-mix variation affects how the matching pipeline behaves.

### Next phase

The next phase is a blind LLM-assisted review. The LLM will receive the source medicine evidence and an unlabelled candidate set without being shown the pipeline's selected candidate or final classification.

The LLM output will be used to:

- compare independently selected candidates with the pipeline result;
- identify disagreements and material representation issues;
- prioritise records for later human adjudication;
- support subsequent performance measurement and confidence calibration.

The LLM is not treated as ground truth and does not replace human validation.

---

## What the pipeline produces

At the end of the complete pipeline, each source PZN can have:

- its original German formulary record;
- structured BfArM regulatory and product evidence;
- verified exact-PZN status or clearly labelled fallback evidence;
- safely interpreted pack context;
- a ranked set of MedKnowledge candidates;
- component-level ingredient, strength and formulation evidence;
- explicit limitations and a review-oriented classification;
- end-to-end provenance.

This provides a controlled basis for human validation, rule refinement and any future assisted decision stage without obscuring uncertainty or weakening the exact-PZN verification boundary.
