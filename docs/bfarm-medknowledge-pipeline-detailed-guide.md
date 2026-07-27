# German BfArM (formulary) Enrichment and MedKnowledge Matching Pipeline — Detailed Guide

## 1. Document purpose

This document explains the complete German BfArM formulary enrichment and FDB MedKnowledge matching pipeline in enough detail for:

- product and clinical colleagues who need to understand the purpose, evidence boundaries and review controls;
- analysts who need to understand the source and target data structures, outputs and classifications;
- developers who need to operate, maintain, validate or extend the implementation.

The pipeline is divided into two explicit stages:

1. **Stage 1 — BfArM/AMIce enrichment**
2. **Stage 2 — MedKnowledge candidate retrieval and evidence-based classification**

The stages are documented together because Stage 2 consumes the structured evidence produced by Stage 1. They remain separate in architecture, status logic and provenance.

For a shorter introduction, see [German BfArM (formulary) Enrichment and MedKnowledge Matching Pipeline — Overview](bfarm-medknowledge-pipeline-overview.md).

---

## 2. End-to-end architecture

```mermaid
flowchart TB
    subgraph S1[Stage 1 — BfArM / AMIce enrichment]
        A1[REFERENCE_MEDICINAL_PRODUCT DSV]
        A2[REFERENCE_PHARMACEUTICAL_PRODUCT DSV]
        A3[REFERENCE_SUBSTANCE DSV]
        A1 --> B[build_bfarm_reference.py]
        A2 --> B
        A3 --> B
        B --> C[Normalised nested PZN JSONL]

        D1[Festbeträge source material] --> D2[build_festbetraege_reference.py]
        D2 --> D3[Pack-context JSONL]

        C --> E[export_orkes_batches.py]
        D3 --> E
        E --> F[Orkes workflow]
        F --> G[bfarmLookupBatch]
        G --> H[Exact PZN lookup]
        H --> I{Exact PZN result?}
        I -->|Yes| J[Verify PZN in detailed document]
        I -->|No| K[Full-name fallback]
        J --> L[Structured enrichment and readiness]
        K --> L
        L --> M[writeBfarmResults]
        M --> N[Enriched JSON and CSV]
    end

    subgraph S2[Stage 2 — MedKnowledge candidate matching]
        O1[Clinical formulations]
        O2[Formulation ingredients]
        O3[Formulation strengths]
        O4[Medications]
        O5[MEDID-GCN links]
        O6[Current product-medication links]
        O1 --> P[Build candidate and retrieval indexes]
        O2 --> P
        O3 --> P
        O4 --> P
        O5 --> P
        O6 --> P
        N --> Q[Build source matching features]
        P --> R[Retrieve plausible candidates]
        Q --> R
        R --> S[Evidence-based rescoring]
        S --> T[Ranked candidates and classification]
    end
```

---

# Part I — Stage 1: BfArM/AMIce enrichment

## 3. BfArM DSV source data

The main German formulary reference is built from three DSV file types:

- medicinal product reference;
- pharmaceutical product reference;
- substance reference.

The pipeline joins these sources so that each PZN-level record retains its related pharmaceutical-product and ingredient structures.

A normalised record includes fields such as:

```json
{
  "pzn": "10931099",
  "source_name": "Abacavir/Lamivudin ratiopharm 600 mg/300 mg Filmtabletten",
  "source_form": "Filmtablette",
  "source_form_id": "2350000048",
  "source_pharmaceutical_products": [
    {
      "rpp_key": "10931099-1",
      "form": {
        "name": "Filmtablette",
        "term_id": "2350000048"
      },
      "substances": [
        {
          "name": "Abacavir",
          "strength": "600 mg",
          "substance_id": "29227"
        },
        {
          "name": "Lamivudin",
          "strength": "300 mg",
          "substance_id": "26804"
        }
      ]
    }
  ]
}
```

### Main implementation components

- `scripts/build_bfarm_reference.py`
- `bfarm_linker/source_adapter.py`

The normalised source structure is deliberately retained in later outputs because it is also the source evidence used during MedKnowledge candidate matching.

---

## 4. Festbeträge reference material

Festbeträge material provides additional pack and grouping context for a subset of PZNs.

The pipeline may retain:

- fixed-amount group information;
- dosage-form codes;
- pack-size values;
- product descriptions;
- source file and source-line provenance.

A Festbeträge value is not automatically a physical quantity that can be compared directly with BfArM pack presentations. The pipeline therefore classifies the evidence.

```mermaid
flowchart TD
    A[Festbeträge PZN match] --> B{Can quantity and unit be derived safely?}
    B -->|Yes| C[DETERMINISTIC]
    B -->|No, but informative| D[CONTEXT_ONLY]
    A -->|No matching record| E[No Festbeträge context]
```

### Deterministic example

```json
{
  "classification": "DETERMINISTIC",
  "reason": "DISCRETE_UNIT_COUNT_FORM",
  "source_pack": {
    "total_quantity": 30,
    "quantity_unit": "unit",
    "source": "FESTBETRAEGE",
    "source_snapshot": "20260701"
  }
}
```

### Context-only principle

For an inhalation, injection or other non-comparable presentation, a numeric value may not establish whether the dimension represents units, millilitres, actuations, containers or another measure. Such evidence is retained as context but not forced into deterministic pack matching.

### Main components

- `bfarm_linker/festbetrag_parser.py`
- `scripts/build_festbetraege_reference.py`
- `bfarm_linker/festbetrag_pack_context.py`
- `scripts/analyse_festbetrag_pack_context.py`

---

## 5. Batch creation and provenance

The exporter combines normalised DSV records with Festbeträge context.

Main script:

```text
scripts/export_orkes_batches.py
```

Typical workflow input:

```json
{
  "batch_id": "20260715-000001",
  "source_snapshot": "20260715",
  "festbetraege_snapshot": "20260701",
  "records": [
    {
      "pzn": "10931099",
      "source_name": "...",
      "source_pharmaceutical_products": [],
      "festbetrag_pack_context": {},
      "source_pack": {}
    }
  ]
}
```

The snapshot values, workflow ID and later AMIce retrieval metadata form the Stage 1 provenance chain.

---

## 6. Orkes workflow

The current workflow contains two SIMPLE tasks:

```mermaid
flowchart LR
    A[Workflow input] --> B[bfarmLookupBatch]
    B --> C[writeBfarmResults]
    C --> D[Workflow output]
```

### `bfarmLookupBatch`

This task:

- processes a batch of source PZN records;
- runs an exact-PZN AMIce lookup for each record;
- invokes full-name fallback only when exact-PZN search returns no result;
- enriches all returned fallback candidate documents;
- verifies exact PZN membership against the detailed document;
- compares source and result fields;
- classifies fallback candidate sets;
- assesses product and pack readiness;
- uses local caches to avoid repeating name searches and document fetches.

### `writeBfarmResults`

This task:

- combines source records with enrichment results;
- writes JSON and CSV;
- preserves source, batch and retrieval provenance;
- returns file paths and record counts to the workflow.

Main components:

- `orchestration/handlers/bfarm_lookup_batch.py`
- `orchestration/handlers/write_bfarm_results.py`
- `bfarm_linker/result_writer.py`

---

## 7. Playwright and AMIce behaviour

Playwright acts as a deterministic browser client, not an AI agent.

```mermaid
sequenceDiagram
    participant O as Orkes task
    participant W as Python worker
    participant C as SQLite cache
    participant P as Playwright
    participant A as AMIce

    O->>W: Send source records
    W->>P: Start isolated browser session
    P->>A: Search exact PZN
    alt PZN result found
        A-->>P: Search result
        P->>C: Check document cache
        alt Cached document
            C-->>P: Parsed document
        else Not cached
            P->>A: Open product document
            A-->>P: Structured sections
            P->>C: Cache parsed document
        end
        P->>P: Confirm PZN appears in all_pzns
    else No PZN result
        W->>C: Check full-name search cache
        alt Cached name search
            C-->>W: Candidate list
        else Not cached
            P->>A: Search full Arzneimittelname
            A-->>P: Candidate list
            W->>C: Cache search response
        end
        W->>W: Enrich and classify all candidates
    end
    W-->>O: Return results and summary
```

### Exact-PZN verification rule

The pipeline assigns `VERIFIED_PZN_MATCH` only where the detailed document confirms PZN membership. A visually similar search result is insufficient.

### Full-name fallback rule

Fallback is invoked only when exact-PZN search returns `NO_PZN_RESULT`. The full DSV `Arzneimittelname` is submitted to the AMIce name-search field.

The route preserves evidence:

- all returned rows are retained;
- all available candidate documents are enriched;
- the source PZN is not described as verified;
- the result is marked `NAME_FALLBACK_CANDIDATES_FOUND`;
- mapping readiness remains `CANDIDATE_REVIEW_REQUIRED`.

Candidate sets may be classified as:

- `SINGLE_CANDIDATE`;
- `SAME_PRODUCT_MULTIPLE_HOLDERS`;
- `MULTIPLE_REGULATORY_PRODUCTS`.

These labels describe the evidence set; they are not final mapping decisions.

---

## 8. Stage 1 validation and readiness logic

Typical comparisons include:

- product-name similarity;
- formulation compatibility;
- strength compatibility;
- exact PZN membership;
- pack compatibility where dimensions are comparable.

Missing or non-comparable evidence is represented as `null` rather than automatically treated as a contradiction.

```mermaid
flowchart TD
    A[Exact PZN search] --> B{Result found?}
    B -->|Yes| C[Open detailed document]
    C --> D{PZN present?}
    D -->|No| E[Conflict or review status]
    D -->|Yes| F[VERIFIED_PZN_MATCH]
    B -->|No| G[Search full Arzneimittelname]
    G --> H[Retain all candidates]
    H --> I[CANDIDATE_REVIEW_REQUIRED]
    F --> J[Compare product evidence]
    J --> K[Assess pack evidence]
    K --> L[Assign readiness]
```

### Pack outcomes

- `UNIQUE_PRESENTATION_MATCH`
- `AMBIGUOUS_PRESENTATION_MATCH`
- `PACK_NOT_VALIDATED`
- `PACK_CONFLICT`

### Product and pack readiness

- `READY_FOR_PRODUCT_MAPPING`
- `READY_FOR_PRODUCT_AND_PACK_MAPPING`
- `READY_FOR_PRODUCT_MAPPING_PACK_REVIEW_REQUIRED`

Downstream product mapping should use the product-readiness flag and should not require a unique pack match.

---

## 9. Stage 1 outputs

### JSON

The JSON preserves complete nested structures, including:

- `bfarm_product`;
- `bfarm_pack_presentations`;
- `bfarm_pack_match`;
- `bfarm_regulatory`;
- `bfarm_historical_names`;
- `bfarm_provenance`;
- `mapping_evidence`;
- `mapping_readiness`;
- fallback candidate structures where applicable.

### CSV

The CSV provides a flatter analytical representation containing source identifiers, BfArM attributes, statuses, readiness fields, pack evidence and provenance.

---

## 10. Persistent cache and worker isolation

The lookup worker uses:

```text
output/cache/bfarm_cache.sqlite3
```

The cache stores:

- full-name search responses keyed by normalised search term;
- parsed documents keyed by global document ID or URL.

Document lookup order is:

```text
in-workflow memory cache
→ persistent SQLite cache
→ live AMIce fetch
```

Full-name lookup order is:

```text
persistent SQLite cache
→ live AMIce name search
```

Each `bfarmLookupBatch` execution delegates synchronous Playwright work to a dedicated thread so that it does not inherit the active asyncio loop used by the worker runtime.

---

# Part II — Stage 2: MedKnowledge candidate retrieval and evidence-based classification

## 11. Purpose and boundary

Stage 2 consumes the structured source record and attempts to identify plausible FDB MedKnowledge target concepts.

It does not alter the Stage 1 evidence. In particular:

- a high-ranking MedKnowledge candidate cannot promote an unverified PZN fallback to `VERIFIED_PZN_MATCH`;
- Stage 1 statuses remain source-evidence statuses;
- Stage 2 classifications describe target-candidate plausibility and review requirements.

---

## 12. MedKnowledge reference inputs

The target structures are built from six FDB-controlled CSV files under:

```text
data/medknowledge/reference/
```

These files should be held in the controlled repository using Git LFS.

### 12.1 `medk_clinical_formulations.csv`

Defines clinical formulation concepts and their identifiers. This is the principal target concept set used for candidate construction and final formulation-level reporting.

Typical uses:

- establish the candidate universe;
- provide target descriptions;
- retain target formulation identifiers;
- support formulation-level review.

### 12.2 `medk_clinical_formulation_ingredients.csv`

Associates clinical formulations with ingredient components.

Typical uses:

- compare ingredient sets;
- determine whether a target has missing or additional components;
- support multi-ingredient alignment;
- identify complex ingredient representation.

### 12.3 `medk_clinical_formulation_strengths.csv`

Provides structured strength attributes for clinical formulation components.

Typical uses:

- compare numerator and denominator values and units;
- align strengths to the correct ingredient component;
- distinguish complete from partial strength evidence;
- identify source-powder versus reconstituted-solution differences;
- identify strengths that cannot be compared safely.

### 12.4 `medk_medications.csv`

Provides medication-level concepts and descriptions associated with the MedKnowledge model.

Typical uses:

- contribute searchable medication names;
- retain MEDID context;
- help interpret the relationship between a formulation and its medication-level representation.

### 12.5 `medk_medid_gcn_links.csv`

Links medication identifiers to GCN concepts.

Typical uses:

- support stable candidate reporting;
- provide the MEDID-to-GCN bridge;
- allow evidence to be traced across target levels.

### 12.6 `medk_current_product_medication_links.csv`

Links current product records to medication concepts.

Typical uses:

- add product-name evidence to the retrieval index;
- broaden recall where target formulation descriptions are less recognisable than current product names;
- preserve a route from product-level terminology to the relevant medication and formulation candidates.

### Why all six files are required

```mermaid
flowchart LR
    A[Current product names] --> B[Medication concepts]
    C[MEDID-GCN links] --> B
    B --> D[Clinical formulations]
    E[Formulation ingredients] --> D
    F[Formulation strengths] --> D
    D --> G[Evidence-rich target candidate]
```

No single file provides a sufficient target representation. The index is useful because it combines concept identity, searchable naming, ingredient structure and strength structure.

---

## 13. Stage 2 implementation components

| Script | Responsibility |
|---|---|
| `scripts/build_medknowledge_candidate_index.py` | Builds the evidence-rich MedKnowledge candidate representation from the six reference extracts. |
| `scripts/build_medknowledge_retrieval_index.py` | Builds the retrieval-oriented index used to identify a manageable set of plausible candidates. |
| `scripts/build_medknowledge_development_features.py` | Converts enriched source records into normalised matching features. It now accepts explicit source, output directory, output prefix and expected-record-count arguments so the same methodology can be applied to development, evaluation and assessment cohorts. |
| `scripts/build_medknowledge_matching_review_sample.py` | Produces a review-oriented sample or structured review set from source and candidate data. |
| `scripts/retrieve_medknowledge_review_candidates.py` | Retrieves candidate concepts for an explicitly supplied source-feature dataset or for a targeted PZN using `--pzn`. It supports run-specific output directories, prefixes and expected-record validation. |
| `scripts/rescore_medknowledge_review_candidates.py` | Applies the current evidence rules, compatibility gates, penalties and classifications to retrieved candidates. It supports explicit input/output paths, expected-record validation and targeted `--pzn` processing. |
| `scripts/validate_medknowledge_reference.py` | Checks the reference extracts and their relationships before index construction. |

The target-specific scripts are intentionally separate from the BfArM browser workflow. This allows index creation and candidate rescoring to be rerun without repeating AMIce traffic.

---

## 14. Source feature preparation

Stage 2 converts the Stage 1 output into features suitable for comparison.

Typical source features include:

- original and normalised medicine name;
- source PZN;
- BfArM official product name where available;
- source and BfArM form descriptions;
- route of administration;
- ingredient names and aliases;
- ingredient count and component structure;
- strength values, units and denominators;
- release characteristics;
- pack or reconstitution context where relevant;
- Stage 1 exact-match or fallback status;
- source provenance.

Normalisation should preserve the original values alongside transformed values so that reviewers can inspect the evidence used.

---

## 15. Candidate and retrieval indexes

The candidate index contains the complete evidence needed to score or review a MedKnowledge concept. The retrieval index is optimised for finding a smaller plausible subset.

```mermaid
flowchart TD
    A[Six MedKnowledge CSVs] --> B[Validate identifiers and relationships]
    B --> C[Create evidence-rich candidate records]
    C --> D[Normalise names and aliases]
    D --> E[Add ingredient and strength text]
    E --> F[Add medication and current-product terms]
    F --> G[Persist candidate index]
    F --> H[Persist retrieval index]
```

Retrieval is designed to maximise useful recall without treating lexical similarity as proof. Candidate scoring then applies the more discriminating clinical and structural evidence.

---

## 16. Retrieval methodology

The retrieval process uses normalised source features to find plausible target records. It may use multiple searchable representations, including:

- source and official product names;
- ingredient names and aliases;
- formulation terms;
- medication descriptions;
- current product descriptions;
- strength-bearing text.

The current implementation uses RapidFuzz-based lexical retrieval and produces a ranked candidate list for subsequent rescoring.

The retrieval step should be understood as **candidate generation**, not final matching.

### Targeted development mode

Both retrieval and rescoring support targeted processing by PZN. This allows one record to be inspected without rerunning a full batch:

```bash
python scripts/retrieve_medknowledge_review_candidates.py \
  --pzn <PZN> \
  [other required arguments]

python scripts/rescore_medknowledge_review_candidates.py \
  --pzn <PZN> \
  [other required arguments]
```

Use each script's `--help` output for the current required paths and option names.

---

## 17. Evidence-based rescoring

Rescoring evaluates the retrieved candidates using multiple evidence dimensions.

```mermaid
flowchart TD
    A[Retrieved candidate] --> B[Ingredient compatibility]
    B --> C[Formulation compatibility]
    C --> D[Route compatibility]
    D --> E[Strength and denominator compatibility]
    E --> F[Component and release-profile compatibility]
    F --> G[Special representation checks]
    G --> H[Apply gates, penalties and limitations]
    H --> I[Final rank and classification]
```

### 17.1 Ingredient evidence

The logic considers:

- exact or normalised ingredient identity;
- ingredient aliases;
- source and target component counts;
- missing target ingredients;
- additional target ingredients;
- clinically relevant salts, grades, extracts or marker constituents;
- whether a named source component is represented indirectly in the target.

### 17.2 Strength evidence

The logic considers:

- numeric value;
- numerator unit;
- denominator value and unit;
- component-level alignment;
- multiple strengths in combination products;
- absent or partial target strengths;
- source and target strengths expressed at different preparation stages.

Missing strength evidence is not automatically a conflict. It may lead to a review classification where the remaining evidence is plausible.

### 17.3 Formulation, route and release evidence

The logic considers:

- normalised dose-form aliases;
- route/form compatibility;
- immediate versus modified or prolonged release;
- powders, concentrates and reconstituted solutions;
- multi-part products;
- non-conventional formulations where a conventional ingredient-strength-form model is insufficient.

### 17.4 Special representation limitations

The pipeline records explicit limitations when source and target encode related concepts differently. Examples of limitation types include:

- `ADDITIONAL_QUANTIFIED_SOURCE_COMPONENT`;
- `SPECIFIC_INGREDIENT_GRADE_INFERRED`;
- `STANDARDISED_EXTRACT_MAPPED_TO_MARKER_CONSTITUENT`;
- `SOURCE_POWDER_VS_TARGET_RECONSTITUTED_SOLUTION`.

These limitations make the reason for review visible and reusable. They are preferable to silently lowering a score without explanation.

---

## 18. Candidate classifications

The classification layer communicates how the evidence should be handled.

### `HIGH_CONFIDENCE_CANDIDATE`

The leading candidate has strong, coherent evidence across the available ingredient, formulation, route and strength dimensions, with no unresolved material limitation.

This remains a candidate classification rather than an independently adjudicated gold-standard match.

### `REVIEW_REQUIRED`

A plausible candidate exists, but a specific representation issue or residual ambiguity requires review.

### `REVIEW_COMPLEX_FORMULATION`

The source or target formulation cannot be represented safely as a simple ingredient-strength-form combination.

### `REVIEW_MULTIPART_FORMULATION`

The medicine contains separate components, stages or presentations that may be represented differently between source and target.

### `REVIEW_MISSING_OR_PARTIAL_STRENGTH`

Strength evidence is incomplete, partial or expressed at a different stage of preparation.

### `NON_CONVENTIONAL_REVIEW_ONLY`

The medicine falls outside the conventional matching model. Retrieval evidence may still be useful, but automatic promotion is deliberately blocked.

### `LOW_PLAUSIBILITY`

The retrieved candidates have weak, incomplete or conflicting evidence and should not be treated as likely mappings.

### `NO_PLAUSIBLE_MATCH`

No retrieved candidate satisfies the minimum plausibility criteria.

```mermaid
stateDiagram-v2
    [*] --> Retrieved
    Retrieved --> HighConfidence: coherent evidence
    Retrieved --> ReviewRequired: plausible with limitation
    Retrieved --> ComplexReview: complex or multipart representation
    Retrieved --> NonConventional: outside conventional model
    Retrieved --> LowPlausibility: weak/conflicting evidence
    Retrieved --> NoPlausibleMatch: no candidate passes threshold
```

---

## 19. Methodology and validation approach

The current work should be described as pipeline development and behavioural validation, not as a formal accuracy evaluation against an independently curated gold standard.

The methodology includes:

1. validate the six MedKnowledge extracts and their key relationships;
2. construct reproducible candidate and retrieval indexes;
3. build normalised source features from enriched BfArM records;
4. retrieve a bounded candidate set using multiple name and structure representations;
5. inspect candidate evidence at ingredient, formulation, route and strength levels;
6. add compatibility gates and explicit limitations for recurring representation differences;
7. rerun targeted PZNs after each rule change;
8. rerun the wider development set to detect regressions;
9. compare candidate-rank changes and classification changes before accepting a rule;
10. keep low-evidence and non-conventional cases in explicit review categories rather than forcing a match.

### Targeted regression workflow

```mermaid
flowchart LR
    A[Identify problematic record] --> B[Run targeted retrieval by PZN]
    B --> C[Inspect source and candidate evidence]
    C --> D[Adjust normalisation, alias or gate]
    D --> E[Run targeted rescoring by PZN]
    E --> F{Expected behaviour achieved?}
    F -->|No| C
    F -->|Yes| G[Rerun wider development set]
    G --> H[Check for unintended rank or class changes]
```

A future formal evaluation should use an independently reviewed reference set and report, at minimum:

- correct target in top 1 and top N;
- false-high-confidence rate;
- proportion requiring review;
- agreement by conventional versus complex formulation type;
- error categories by ingredient, strength, form and target-model representation.

---

## 20. Full assessment cohort and completed run

### 20.1 Assessment design

The large assessment run was constructed to avoid including the 100 records used for direct rule tuning.

The assessment population comprises:

- **1,061 development-holdout records** from the 1,161 eligible development records after excluding the 100-record tuning sample;
- **1,299 locked-evaluation records** reconstructed from the completed Stage 1 evaluation workflows;
- **2,360 records in total**;
- **2,360 unique PZNs**;
- **zero PZN overlap** between the development and locked-evaluation cohorts.

```mermaid
flowchart LR
    A[1,161 eligible development records] --> B[Exclude 100 tuning records]
    B --> C[1,061 development holdout]
    D[1,299 locked evaluation records] --> E[Combined assessment]
    C --> E
    E --> F[2,360 unique PZNs]
```

The two cohorts remain labelled as:

```text
DEVELOPMENT_HOLDOUT
LOCKED_EVALUATION
```

This permits combined operational analysis while preserving cohort-level differences.

### 20.2 Assessment source files

The assessment source files are:

```text
output/medknowledge_mapping/assessment/
├── medk_development_holdout_1061_source_features.jsonl
├── medk_assessment_2360_source_features.jsonl
└── medk_assessment_2360_source_features_summary.json
```

The source-feature summary records:

- 1,161 development source records;
- 100 tuning records excluded;
- 1,061 development-holdout records;
- 1,299 locked-evaluation records;
- 2,360 combined records;
- 2,360 unique PZNs;
- zero development/evaluation overlap.

### 20.3 Parameterised source-feature generation

The source-feature builder now supports explicit inputs and run-specific outputs:

```bash
python scripts/build_medknowledge_development_features.py   --source <source-jsonl>   --output-dir <output-directory>   --output-prefix <output-prefix>   --expected-source-records <count>   --expected-eligible-records <count>
```

This allowed the same feature methodology used for the development cohort to be applied to the locked evaluation cohort without changing the extraction logic.

### 20.4 Full candidate retrieval

Candidate retrieval was run across all 2,360 assessment records:

```bash
python scripts/retrieve_medknowledge_review_candidates.py   --source output/medknowledge_mapping/assessment/medk_assessment_2360_source_features.jsonl   --output-dir output/medknowledge_mapping/assessment/full   --output-prefix medk_assessment_2360   --expected-records 2360
```

The run produced ten candidates for every assessment record:

```text
output/medknowledge_mapping/assessment/full/
├── medk_assessment_2360_candidates.jsonl
└── medk_assessment_2360_candidates_summary.json
```

Headline retrieval results:

- source records: **2,360**;
- records with name candidates: **2,360**;
- records with ingredient candidates: **2,360**;
- records with no candidates: **0**;
- records with ten candidates: **2,360**;
- mean top preliminary score: **0.9416**.

The retrieval run took approximately **9 hours 33 minutes** on the development workstation.

The output JSONL is written when the run completes rather than incrementally after each record. Progress is written to the configured log as records complete.

### 20.5 Evidence-based rescoring

The candidate file was then rescored:

```bash
python scripts/rescore_medknowledge_review_candidates.py   --source output/medknowledge_mapping/assessment/full/medk_assessment_2360_candidates.jsonl   --output-dir output/medknowledge_mapping/assessment/full   --output-prefix medk_assessment_2360   --expected-records 2360
```

This produced:

```text
output/medknowledge_mapping/assessment/full/
├── medk_assessment_2360_rescored.jsonl
└── medk_assessment_2360_rescored_summary.json
```

The rescoring stage changed the originally retrieved top candidate for **753 records (31.91%)**.

### 20.6 Overall decision distribution

| Classification | Records | Percentage |
|---|---:|---:|
| `HIGH_CONFIDENCE_CANDIDATE` | 837 | 35.47% |
| `NO_PLAUSIBLE_MATCH` | 685 | 29.03% |
| `LOW_PLAUSIBILITY` | 376 | 15.93% |
| `REVIEW_REQUIRED` | 172 | 7.29% |
| `REVIEW_MISSING_OR_PARTIAL_STRENGTH` | 150 | 6.36% |
| `REVIEW_MULTIPART_FORMULATION` | 86 | 3.64% |
| `REVIEW_COMPLEX_FORMULATION` | 54 | 2.29% |

These figures describe pipeline behaviour and likely review burden. They are not independently validated accuracy measures.

### 20.7 Cohort-level distribution

The development holdout and locked evaluation cohorts produced materially different distributions.

#### Development holdout — 1,061 records

| Classification | Records | Percentage |
|---|---:|---:|
| `NO_PLAUSIBLE_MATCH` | 350 | 32.99% |
| `HIGH_CONFIDENCE_CANDIDATE` | 295 | 27.80% |
| `LOW_PLAUSIBILITY` | 194 | 18.28% |
| `REVIEW_MULTIPART_FORMULATION` | 69 | 6.50% |
| `REVIEW_MISSING_OR_PARTIAL_STRENGTH` | 55 | 5.18% |
| `REVIEW_COMPLEX_FORMULATION` | 50 | 4.71% |
| `REVIEW_REQUIRED` | 48 | 4.52% |

The top candidate changed after rescoring for **314 records (29.59%)**.

#### Locked evaluation — 1,299 records

| Classification | Records | Percentage |
|---|---:|---:|
| `HIGH_CONFIDENCE_CANDIDATE` | 542 | 41.72% |
| `NO_PLAUSIBLE_MATCH` | 335 | 25.79% |
| `LOW_PLAUSIBILITY` | 182 | 14.01% |
| `REVIEW_REQUIRED` | 124 | 9.55% |
| `REVIEW_MISSING_OR_PARTIAL_STRENGTH` | 95 | 7.31% |
| `REVIEW_MULTIPART_FORMULATION` | 17 | 1.31% |
| `REVIEW_COMPLEX_FORMULATION` | 4 | 0.31% |

The top candidate changed after rescoring for **439 records (33.80%)**.

The cohort difference indicates that product and formulation mix affect matching behaviour. Combined extrapolation should therefore retain the cohort context and should not imply that one aggregate percentage is universally applicable to every formulary segment.

### 20.8 Score and margin behaviour

Across the 2,360 records:

- median top evidence score: **0.6125**;
- mean top evidence score: **0.5502**;
- median margin between the first and second rescored candidates: **0.0028**;
- mean margin: **0.0915**.

The very small median margin shows that many records have closely ranked alternatives. A high preliminary lexical score or a first-place rank should therefore not be interpreted without the structured evidence and classification.

### 20.9 Recorded representation limitations

The leading candidate limitations recorded during the assessment include:

| Limitation | Records |
|---|---:|
| `EXPLICIT_SOURCE_INGREDIENTS_VS_GROUPED_TARGET_COMPONENTS` | 54 |
| `SOURCE_POWDER_VS_TARGET_RECONSTITUTED_SOLUTION` | 31 |
| `STANDARDISED_EXTRACT_MAPPED_TO_MARKER_CONSTITUENT` | 2 |
| `SPECIFIC_INGREDIENT_GRADE_INFERRED` | 1 |
| `ADDITIONAL_QUANTIFIED_SOURCE_COMPONENT` | 1 |

The analysis output with restored cohort labels is:

```text
output/medknowledge_mapping/assessment/analysis/
├── medk_assessment_2360_rescored_with_cohort.jsonl
└── medk_assessment_2360_analysis_summary.json
```

### 20.10 Interpretation and evidence boundary

The completed run supports statements about:

- candidate coverage;
- decision and review distributions;
- cohort-level differences;
- candidate-rank changes;
- common representation limitations;
- likely operational review burden.

It does not by itself establish:

- top-1 accuracy;
- top-N recall against a gold standard;
- false-high-confidence rate;
- calibrated probability of correctness.

The evidence score remains a rule-derived evidence measure, not a probability.

### 20.11 Indicative extrapolation

Applying the combined decision proportions directly to the 108,854-record source population would give an indicative operational estimate of approximately:

| Classification | Indicative records |
|---|---:|
| `HIGH_CONFIDENCE_CANDIDATE` | 38,611 |
| `NO_PLAUSIBLE_MATCH` | 31,600 |
| `LOW_PLAUSIBILITY` | 17,340 |
| `REVIEW_REQUIRED` | 7,935 |
| `REVIEW_MISSING_OR_PARTIAL_STRENGTH` | 6,923 |
| `REVIEW_MULTIPART_FORMULATION` | 3,962 |
| `REVIEW_COMPLEX_FORMULATION` | 2,493 |

These are indicative extrapolations of pipeline behaviour, not validated population counts or accuracy estimates. The observed cohort differences should be considered when presenting them.

### 20.12 Next phase — blind LLM review

The next phase is a blind LLM-assisted review of the retrieved candidate sets.

The first LLM pass should receive:

- source BfArM/AMIce medicine evidence;
- candidate identifiers and attributes;
- ingredient, strength, form, route and release evidence;
- explicit uncertainty rules.

It should not receive:

- the pipeline's selected winner;
- `rescored_top_gcn`;
- `top_decision`;
- the pipeline's final overall score;
- wording that implies one candidate is preferred.

The LLM should return a structured candidate judgement, confidence band, issues and human-review requirement. Its judgement will be compared with the hidden pipeline result.

The LLM is an independent reviewer and triage aid. It is not a gold standard and does not replace human adjudication.

---

## 21. End-to-end evidence model

The complete pipeline retains two distinct layers of truth:

### Source-evidence layer

- DSV identity and attributes;
- Festbeträge context;
- AMIce exact-PZN verification or fallback evidence;
- BfArM document provenance;
- product and pack readiness.

### Target-candidate layer

- MedKnowledge candidate identifiers;
- retrieval scores and rank;
- ingredient, strength, form and route evidence;
- limitations and penalties;
- candidate classification.

```mermaid
flowchart TB
    A[Source evidence] --> B[Stage 1 status]
    C[Target reference evidence] --> D[Stage 2 candidate score]
    B --> E[Combined review record]
    D --> E
    E --> F[Human validation or downstream controlled use]
```

The layers should not be collapsed into a single unqualified `matched` flag.

---

## 22. Operating the complete pipeline

Run commands from the repository root with the project virtual environment active.

### 22.1 Prepare Stage 1 source references

```bash
python scripts/build_bfarm_reference.py
python scripts/build_festbetraege_reference.py
```

Use each script's `--help` output to supply the current input files, snapshots and output paths.

### 22.2 Export Orkes batches

```bash
python scripts/export_orkes_batches.py
```

### 22.3 Start the worker

```bash
python main.py
```

### 22.4 Submit batches

```bash
python scripts/submit_orkes_batches.py \
  --input-dir output/orkes_inputs/production_20260715 \
  --manifest output/orkes_submissions/production_run.jsonl \
  --max-batches 50 \
  --delay-seconds 1
```

The manifest is append-only and supports restart and audit.

### 22.5 Validate MedKnowledge reference inputs

```bash
python scripts/validate_medknowledge_reference.py --help
```

Run the command with the six CSV inputs under `data/medknowledge/reference/`.

### 22.6 Build MedKnowledge indexes

```bash
python scripts/build_medknowledge_candidate_index.py --help
python scripts/build_medknowledge_retrieval_index.py --help
```

The candidate index should be rebuilt whenever the MedKnowledge reference extracts change. The retrieval index should be kept aligned with the same snapshot.

### 22.7 Build source features

```bash
python scripts/build_medknowledge_development_features.py   --source <source-jsonl>   --output-dir <output-directory>   --output-prefix <output-prefix>   --expected-source-records <count>   --expected-eligible-records <count>
```

Use `--help` for the current defaults. Explicit counts provide a useful guard against processing the wrong cohort.

### 22.8 Retrieve candidates

```bash
python scripts/retrieve_medknowledge_review_candidates.py --help
```

For a targeted record:

```bash
python scripts/retrieve_medknowledge_review_candidates.py \
  --pzn <PZN> \
  [required paths and options]
```

### 22.9 Rescore and classify

```bash
python scripts/rescore_medknowledge_review_candidates.py --help
```

For a targeted record:

```bash
python scripts/rescore_medknowledge_review_candidates.py \
  --pzn <PZN> \
  [required paths and options]
```

### 22.10 Produce review material

```bash
python scripts/build_medknowledge_matching_review_sample.py --help
```

Review outputs should preserve source evidence, the ranked candidate list, scoring components, limitations and classification.

---

## 23. Testing and change control

### Stage 1

Run the automated suite:

```bash
python -m pytest
```

Relevant tests cover cache behaviour, Playwright thread isolation, fallback classification, Festbeträge logic, batch export and result writing.

### Stage 2

Each material matching-rule change should be checked at two levels:

1. **Targeted record check** using `--pzn` to confirm the intended behaviour;
2. **wider regression run** to identify unintended top-candidate or classification changes.

The change record should capture:

- the rule or alias added;
- the evidence problem it addresses;
- records intentionally affected;
- any wider candidate-rank changes;
- whether the change alters only ranking, only classification, or both.

---

## 24. Data storage and Git

### MedKnowledge CSVs

The six MedKnowledge reference CSVs are FDB-controlled proprietary inputs. They should be committed to the controlled repository through Git LFS:

```bash
git lfs install
git lfs track "data/medknowledge/reference/*.csv"
git add .gitattributes
git add data/medknowledge/reference/*.csv
```

Verify before committing:

```bash
git lfs ls-files
git status --short
```

### Credentials

Local credential-bearing files such as `orchestration/setup.py` must not be committed. The repository should retain only the credential-free example or template already intended for shared use.

### Generated outputs

Generated indexes, caches and run outputs should follow the repository's existing ignore and retention policy. Reference inputs, source code and documentation should be versioned; transient run products should not be committed unless explicitly required as controlled test fixtures.

---

## 25. Main files and responsibilities

| File | Responsibility |
|---|---|
| `scripts/build_bfarm_reference.py` | Builds the joined DSV source reference. |
| `bfarm_linker/source_adapter.py` | Normalises source structures. |
| `scripts/build_festbetraege_reference.py` | Builds Festbeträge reference JSONL. |
| `bfarm_linker/festbetrag_pack_context.py` | Classifies deterministic versus context-only pack evidence. |
| `scripts/export_orkes_batches.py` | Creates workflow-ready batches. |
| `scripts/submit_orkes_batches.py` | Submits batches using a resumable manifest. |
| `bfarm_linker/client.py` | Deterministic Playwright client for AMIce lookup and parsing. |
| `bfarm_linker/persistent_cache.py` | SQLite cache for name searches and parsed documents. |
| `orchestration/handlers/bfarm_lookup_batch.py` | Stage 1 lookup, fallback, evidence and readiness logic. |
| `bfarm_linker/result_writer.py` | Writes enriched JSON and CSV outputs. |
| `scripts/validate_medknowledge_reference.py` | Validates the MedKnowledge reference extracts. |
| `scripts/build_medknowledge_candidate_index.py` | Builds evidence-rich target candidates. |
| `scripts/build_medknowledge_retrieval_index.py` | Builds the retrieval index. |
| `scripts/build_medknowledge_development_features.py` | Builds normalised source matching features. |
| `scripts/retrieve_medknowledge_review_candidates.py` | Retrieves plausible target candidates, including targeted `--pzn` mode. |
| `scripts/rescore_medknowledge_review_candidates.py` | Rescores, reranks and classifies candidates, including targeted `--pzn` mode. |
| `scripts/build_medknowledge_matching_review_sample.py` | Produces review material. |

---

## 26. What is complete

### Stage 1

- DSV joining and normalisation;
- Festbeträge parsing and safe pack-context classification;
- Orkes workflow orchestration;
- Playwright AMIce lookup;
- exact PZN document verification;
- full-name fallback with evidence-preserving candidate retention;
- persistent cross-workflow caching;
- product and pack readiness separation;
- JSON and CSV output with provenance.

### Stage 2

- validation of the six MedKnowledge reference extracts;
- evidence-rich candidate-index construction;
- retrieval-index construction;
- parameterised source-feature preparation;
- RapidFuzz-based candidate retrieval;
- parameterised full-cohort retrieval and rescoring;
- targeted PZN retrieval and rescoring;
- ingredient, strength, form, route and release-profile comparison;
- support for multi-ingredient and complex formulations;
- explicit limitation flags for representation differences;
- ranked candidate output and review-oriented classifications;
- completed 2,360-record independent assessment run;
- cohort-level decision, score-margin and limitation analysis;
- indicative extrapolation of pipeline behaviour to the 108,854-record source population.

---

## 27. Next development priorities

The immediate next phase is the blind LLM review described in the validation plan.

Recommended priorities are:

- generate a blind-review JSONL that hides the pipeline-selected winner and final classification;
- record model name, model version, prompt version and execution date;
- run structured LLM review across the candidate sets;
- compare pipeline and LLM candidate choices;
- prioritise disagreement, low-margin, complex and no-match records for human review;
- create a smaller human-adjudicated reference sample;
- calculate top-1, top-N, retrieval, review-routing and false-high-confidence measures;
- calibrate evidence-score bands only after human review;
- improve retrieval efficiency and resumability for future larger runs;
- version MedKnowledge reference snapshots and generated indexes together.

The current matching logic should remain frozen during the blind-review and assessment phase. The pipeline should continue to expose uncertainty explicitly. A lower review rate is not an improvement if it is achieved by weakening evidence gates.
