# German Medicines to Med K Matching — Detailed Evaluation and Proposed Architecture

> **Document status**  
> This is the supporting technical reference for `Germany_medknowledge_matching_exec_summary_final.md`. Sections describing the earlier 300-record and 131-record development experiments are retained for methodological history. The validated 2,360-product results and current operating assumptions below supersede those earlier figures for planning and reporting.

## Current validated results and operating model

The final evaluation used a purposefully representative assessment population of **2,360 products**, weighted to the wider source population of approximately **108,854 products**. Approximately **34%** of the wider source population is estimated to comprise homoeopathic or other non-conventional products. These should be identified and excluded before conventional Med Knowledge mapping, rather than treated as failed matches.

Across the estimated **71,800 conventional products**, the safety-gated hybrid and selective-LLM approach routes:

- **70.77%** to automatic linking;
- **6.76%** to a confident no-link decision; and
- **22.47%** to human review.

These displayed routing outcomes total **100.00%**. The complete automatic-link route achieves **89.97% F1**. No wrong retained automatic links were observed after the safety gate in the validation sample; this is an observed validation result rather than a guarantee of zero production error.

Of the final automatic links:

- **61.35% do not require LLM selection**, equivalent to **43.41% of conventional products**;
- **38.65% require LLM selection**, equivalent to **27.35% of conventional products**.

The non-LLM automatic-link route has **94.27% precision**, **52.85% recall** and **67.73% F1**. Its lower F1 reflects deliberately narrower coverage rather than poor precision. It comprises the retained stable-high route (**58.22% of final automatic links; 93.97% observed precision**) plus the hybrid-score threshold bypass (**3.13% of final automatic links; 100% observed precision across 11 qualifying validation records**). The threshold should therefore be treated as a candidate production rule pending larger held-out validation.

---

## 1. Purpose and audience

This document provides the detailed technical, clinical and product interpretation of the German medicinal-product to FDB Med Knowledge (Med K) matching project.

It is intended for:

- product and programme leads assessing scope, value and operational implications;
- clinical and medicines-information colleagues assessing equivalence, safety and review controls;
- informatics and data specialists assessing source and target models;
- engineers maintaining retrieval, scoring, LLM and orchestration components;
- reviewers interpreting the evaluation results and limitations.

The document focuses on:

- methodology;
- German source and Med K target data;
- cohort construction and representativeness;
- treatment of homoeopathic and non-conventional products;
- deterministic, vector and LLM evaluation results;
- clinical and product interpretation;
- recommended production architecture;
- evidence boundaries and next steps.

---

## 2. Problem definition

The objective is to link a German PZN-level medicine record to the most appropriate Med K concept.

This is not a simple bilingual name-matching problem. German source products and Med K targets may differ in:

- terminology and language;
- brand and generic naming;
- salt, hydrate, ester or active-moiety representation;
- ingredient granularity;
- strength expression;
- total dose versus concentration;
- nominal versus delivered dose;
- dose form and route;
- immediate versus modified release;
- powder, concentrate and reconstituted presentation;
- container, device and pack representation;
- biologic suffixes and product specificity;
- the level of abstraction represented by the source and target concepts.

The matching system must therefore distinguish among:

- exact or substantively equivalent product-level match;
- valid representation difference;
- acceptable broader or narrower target;
- related but non-equivalent candidate;
- insufficient source evidence;
- no suitable Med K target;
- non-conventional product outside the intended automated model.

---

## 3. End-to-end methodology

The project uses a staged architecture that preserves source verification separately from target selection.

```mermaid
flowchart TB
    subgraph S1[Stage 1 — German source enrichment]
        A1[BfArM DSV medicinal products]
        A2[BfArM DSV pharmaceutical products]
        A3[BfArM DSV substances]
        A4[Festbeträge context]
        A1 --> B[Normalise PZN-level source]
        A2 --> B
        A3 --> B
        A4 --> B
        B --> C[AMIce exact-PZN lookup]
        C --> D{Exact PZN verified?}
        D -->|Yes| E[Verified BfArM evidence]
        D -->|No| F[Labelled name-fallback evidence]
    end

    subgraph S2[Stage 2 — Med K candidate generation]
        G1[Clinical formulations]
        G2[Formulation ingredients]
        G3[Formulation strengths]
        G4[Medications]
        G5[MEDID-GCN links]
        G6[Current product links]
        G1 --> H[Candidate index]
        G2 --> H
        G3 --> H
        G4 --> H
        G5 --> H
        G6 --> H
        E --> I[Source matching features]
        F --> I
        H --> J[Deterministic retrieval]
        H --> K[Vector retrieval]
        I --> J
        I --> K
    end

    J --> L[Combined bounded shortlist]
    K --> L
    L --> M[Evidence-based scoring]
    M --> N[Constrained LLM reranking]
    N --> O{Decision}
    O -->|Supported single target| P[Automatic selection]
    O -->|Ambiguous| Q[Human review]
    O -->|No suitable target| R[Explicit non-match]
```

The central architectural principle is that each stage answers a different question:

- **Stage 1:** what German product evidence can be established?
- **Stage 2 retrieval:** which Med K concepts are plausible candidates?
- **Scoring and LLM review:** which candidate is best supported, if any?
- **Decision policy:** can the result be accepted automatically, or must it be reviewed?

A strong target candidate must never be allowed to rewrite or overstate the German source evidence.

---

# Part I — Source and target data

## 4. German source data

### 4.1 BfArM DSV source

The source reference is assembled from BfArM DSV medicinal-product, pharmaceutical-product and substance files.

The normalised PZN-level record can retain:

- PZN;
- source product name;
- source pharmaceutical form;
- pharmaceutical-product components;
- ingredient names;
- ingredient strengths;
- source identifiers and terminology IDs;
- source snapshot and provenance.

The nested source structure is retained because ingredient, strength and formulation components are required during later Med K comparison.

### 4.2 AMIce enrichment

AMIce is used to obtain detailed product and regulatory evidence.

The pipeline first searches by exact PZN. An exact-PZN result is only considered verified when the detailed AMIce document confirms that the PZN belongs to the returned product.

For every product in the enriched German list, the record retains hyperlinks to the underlying AMIce source documents—principally the German SmPC-equivalent regulatory product information from which most enrichment is derived. These links allow the clinical team to inspect the source evidence directly, supporting clinical review, traceability and audit assurance.

If exact-PZN search returns no result, the pipeline performs a full-name fallback search. All returned candidates are retained and explicitly labelled as fallback evidence rather than exact matches.

```mermaid
sequenceDiagram
    participant W as Workflow worker
    participant P as Playwright client
    participant A as AMIce
    participant C as Cache

    W->>P: Search exact PZN
    P->>A: Submit PZN
    alt Result found
        A-->>P: Search result
        P->>A: Open detailed document
        A-->>P: Product evidence
        P->>P: Verify PZN membership
    else No result
        W->>C: Check cached name search
        alt Cache miss
            P->>A: Search full product name
            A-->>P: Candidate documents
            W->>C: Cache search and documents
        end
        P->>P: Retain all candidates as fallback evidence
    end
    P-->>W: Structured evidence and provenance
```

This distinction matters because source verification and target plausibility are separate evidence layers.

### 4.3 Festbeträge context

Festbeträge material provides supplementary pack and grouping information for a subset of products.

Where quantity and unit can be interpreted safely, the data can support deterministic pack comparison. Where the dimension is unclear, it is retained as contextual evidence only.

The system therefore distinguishes:

- deterministic pack evidence;
- context-only pack evidence;
- unavailable pack evidence.

Pack ambiguity does not automatically invalidate a product-level mapping.

---

## 5. Med K target data

The target model is assembled from six FDB-controlled reference extracts:

| Reference extract | Function |
|---|---|
| Clinical formulations | Defines the main target concepts and descriptions. |
| Clinical formulation ingredients | Supplies component-level ingredient structure. |
| Clinical formulation strengths | Supplies structured strength values, units and denominators. |
| Medications | Contributes medication-level names and identifiers. |
| MEDID-GCN links | Connects medication identifiers with GCN concepts. |
| Current product-medication links | Adds product and brand naming evidence. |

```mermaid
flowchart LR
    A[Current product names] --> B[Medication concepts]
    C[MEDID-GCN links] --> B
    B --> D[Clinical formulations]
    E[Ingredients] --> D
    F[Strengths] --> D
    D --> G[Evidence-rich Med K candidate]
```

No single extract is sufficient. The matching process relies on the relationships among names, medication concepts, formulations, ingredients and strengths.

---

# Part II — Candidate generation and evidence interpretation

## 6. Deterministic retrieval and rescoring

The deterministic pipeline performs two separate functions:

1. candidate retrieval;
2. evidence-based rescoring and classification.

Candidate retrieval uses normalised names, ingredients, forms, strengths and product terms to identify a manageable shortlist.

Rescoring then evaluates each candidate across explicit evidence dimensions:

```mermaid
flowchart TD
    A[Retrieved Med K candidate] --> B[Ingredient compatibility]
    B --> C[Strength compatibility]
    C --> D[Form compatibility]
    D --> E[Route compatibility]
    E --> F[Release profile]
    F --> G[Component structure]
    G --> H[Presentation and reconstitution]
    H --> I[Penalties and limitations]
    I --> J[Final rank and review classification]
```

The deterministic layer is auditable and provides clinically meaningful conflict detection. It is particularly important for preventing semantically similar but non-equivalent candidates from being accepted.

### 6.1 Main deterministic classifications

- `HIGH_CONFIDENCE_CANDIDATE`
- `REVIEW_REQUIRED`
- `REVIEW_MISSING_OR_PARTIAL_STRENGTH`
- `REVIEW_MULTIPART_FORMULATION`
- `REVIEW_COMPLEX_FORMULATION`
- `NON_CONVENTIONAL_REVIEW_ONLY`
- `LOW_PLAUSIBILITY`
- `NO_PLAUSIBLE_MATCH`

These classifications describe evidence and review requirements. They are not calibrated probabilities of correctness.

---

## 7. Vector retrieval

Vector retrieval was introduced to improve candidate recall where lexical and rule-based retrieval struggled.

The Med K vector index contained 78,981 GCN documents embedded using `text-embedding-3-large` at 1,536 dimensions.

For each evaluation record:

1. retrieve the deterministic top 10;
2. retrieve the vector top 50;
3. combine and deduplicate the candidate sets;
4. apply the unchanged deterministic scorer;
5. compare the baseline and hybrid top candidates.

Vector retrieval is particularly useful for:

- synonym and translation differences;
- brand recovery;
- alternative pharmaceutical terminology;
- salts and hydrates;
- concentration and total-dose descriptions;
- biologics and complex combinations;
- container-oriented target descriptions.

Its weakness is that semantic closeness does not establish equivalence. It can retrieve related products, alternative presentations, incomplete combinations or therapeutically similar but compositionally different products.

The vector layer should therefore maximise recall, not make the final decision.

---

## 8. Constrained LLM reranking

The LLM was used only after deterministic and vector retrieval had produced a bounded shortlist.

For each source record, the model received:

- source product evidence;
- candidate ingredients;
- candidate strengths;
- form and route;
- product names and synonyms;
- explicit matching and uncertainty rules.

The model did not receive:

- the deterministic winner;
- the hybrid winner;
- candidate scores;
- candidate ranks;
- existing review conclusions;
- underlying GCN identifiers.

The candidate identifiers were neutralised and the shortlist was shuffled.

The model could return:

- `SELECT_CANDIDATE`;
- `MULTIPLE_PLAUSIBLE_CANDIDATES`;
- `HUMAN_REVIEW_REQUIRED`;
- `NO_SUITABLE_CANDIDATE`;
- `INSUFFICIENT_SOURCE_EVIDENCE`.

This made the LLM a constrained candidate reviewer rather than a free-search system.

```mermaid
flowchart LR
    A[Bounded candidate shortlist] --> B[LLM compares evidence]
    B --> C{Judgement}
    C -->|One supported target| D[Select candidate]
    C -->|Several plausible| E[Multiple plausible]
    C -->|Evidence insufficient| F[Human review]
    C -->|No valid target| G[No suitable candidate]
```

---

# Part III — Cohort construction and representativeness

## 9. Independent assessment population

The assessment population was constructed to exclude records used directly in rule tuning.

- 1,161 eligible development records existed initially;
- 100 were used for direct tuning and excluded;
- 1,061 remained as development holdout records;
- 1,299 were drawn from the locked evaluation cohort;
- the combined assessment contained 2,360 unique PZNs;
- there was no PZN overlap between the holdout and locked cohorts.

```mermaid
flowchart LR
    A[1,161 eligible development records] --> B[Exclude 100 tuning records]
    B --> C[1,061 development holdout]
    D[1,299 locked evaluation records] --> E[Combined independent assessment]
    C --> E
    E --> F[2,360 unique PZNs]
```

This design supports a more defensible assessment of pipeline behaviour than reusing tuning records.

### 9.1 Representativeness boundary

The 2,360 records are not proven to be a statistically representative sample of the approximately 108,854-record source population or the complete German formulary.

The dataset may not reproduce the wider population distribution for:

- product family frequency;
- branded versus generic products;
- prescription status;
- routes and forms;
- hospital-only and specialist medicines;
- biologics and vaccines;
- herbal and homoeopathic products;
- pack density and PZN multiplicity;
- complex and multipart presentations.

A record-level sample can also over-represent product families with many packs, strengths or presentations.

Consequently, aggregate assessment percentages should be interpreted as project-cohort results, not national market estimates.

---

## 10. Homoeopathic and non-conventional products

The German source data includes homoeopathic-like and other non-conventional products.

These records commonly fall outside a conventional ingredient-strength-form representation because they may contain:

- dilution potency notation;
- source substances rather than conventional active ingredients;
- several highly diluted components;
- uncommon botanical, mineral or biological source descriptions;
- no appropriate Med K concept at the same level of meaning.

For these records, `NO_SUITABLE_CANDIDATE` may be the correct result.

They were therefore treated separately as negative controls and non-conventional review cases.

The purpose was to evaluate whether the pipeline resisted false positive mapping, not whether it could force every record to a GCN.

```mermaid
flowchart TD
    A[Non-conventional source record] --> B{Equivalent Med K concept exists?}
    B -->|Clearly yes| C[Specialist review]
    B -->|No or uncertain| D[Explicit non-match / out of scope]
    D --> E[Correct abstention rather than retrieval failure]
```

This cohort should not be interpreted using the same success criteria as conventional medicines.

---

## 11. Selection of the frozen 300-record difficult cohort

The frozen 300-record cohort was deliberately selected from conventional medicines that the deterministic pipeline found difficult:

- 157 `LOW_PLAUSIBILITY` records;
- 143 `NO_PLAUSIBLE_MATCH` records.

Homoeopathic-like products were excluded.

```mermaid
flowchart TD
    A[2,360 independent assessment records] --> B[Select difficult pipeline outcomes]
    B --> C[157 LOW_PLAUSIBILITY]
    B --> D[143 NO_PLAUSIBLE_MATCH]
    C --> E[Exclude homoeopathic-like negative controls]
    D --> E
    E --> F[300 difficult conventional medicines]
```

The rationale was methodological:

- for conventional medicines, a suitable Med K target is more likely to exist;
- the cohort concentrates retrieval and ranking failures;
- it tests whether vector retrieval adds recall;
- it tests whether an LLM can distinguish the best candidate from a bounded shortlist;
- it avoids counting correct non-match behaviour for homoeopathic products as failure.

The cohort is a stress test, not a prevalence sample. It is representative of the difficult conventional tail within the project’s assessment set, not of the average German product.

---

# Part IV — Evaluation results

## 12. Full 2,360-record deterministic assessment

Candidate retrieval returned ten Med K candidates for every record.

Evidence-based rescoring produced:

| Classification | Records | Percentage |
|---|---:|---:|
| `HIGH_CONFIDENCE_CANDIDATE` | 837 | 35.47% |
| `NO_PLAUSIBLE_MATCH` | 685 | 29.03% |
| `LOW_PLAUSIBILITY` | 376 | 15.93% |
| `REVIEW_REQUIRED` | 172 | 7.29% |
| `REVIEW_MISSING_OR_PARTIAL_STRENGTH` | 150 | 6.36% |
| `REVIEW_MULTIPART_FORMULATION` | 86 | 3.64% |
| `REVIEW_COMPLEX_FORMULATION` | 54 | 2.29% |
| **Total** | **2,360** | **100%** |

Rescoring changed the initially retrieved top candidate for 753 records, or 31.91%.

The median top evidence score was 0.6125 and the median first-to-second candidate margin was 0.0028, showing that many alternatives were closely ranked.

These results establish candidate coverage, review distribution and pipeline behaviour. They do not establish top-1 accuracy or calibrated confidence.

### 12.1 Cohort differences

The development holdout and locked evaluation cohorts behaved differently:

- development holdout: 27.80% high confidence and 32.99% no plausible match;
- locked evaluation: 41.72% high confidence and 25.79% no plausible match.

This indicates that product and formulation mix materially affect system behaviour and reinforces the need to retain cohort context.

---

## 13. Hybrid vector retrieval results

Across the 300 difficult conventional medicines:

- 131 records changed top GCN;
- 169 records retained the same top GCN;
- 94 improved automated decision category;
- 37 changed GCN without changing decision category;
- no record regressed by automated decision category;
- `NO_PLAUSIBLE_MATCH` fell from 143 to 86.

All 131 changed top candidates were manually reviewed:

| Conclusion | Count | Share |
|---|---:|---:|
| Confirmed correct improvement | 46 | 35.1% |
| Correct ingredient; presentation review | 21 | 16.0% |
| Better but incomplete combination | 8 | 6.1% |
| Related but not equivalent | 46 | 35.1% |
| Incorrect vector candidate | 8 | 6.1% |
| Insufficient information | 2 | 1.5% |
| **Total** | **131** | **100%** |

Useful recoveries were defined as confirmed improvements, correct-ingredient presentation-review cases and better incomplete combinations.

This produced:

- 75 useful recoveries among 131 changed cases;
- 46 confirmed correct improvements;
- 75 useful recoveries across the full 300-record cohort;
- 46 confirmed correct matches across the full cohort.

The result supports vector retrieval as a recall mechanism, while confirming the need for deterministic checks and review controls.

---

## 14. LLM evaluation: changed 131-record stratum

The first LLM experiment covered the 131 records whose top GCN changed after hybrid retrieval.

| LLM judgement | Records |
|---|---:|
| `SELECT_CANDIDATE` | 62 |
| `MULTIPLE_PLAUSIBLE_CANDIDATES` | 30 |
| `HUMAN_REVIEW_REQUIRED` | 25 |
| `NO_SUITABLE_CANDIDATE` | 13 |
| `INSUFFICIENT_SOURCE_EVIDENCE` | 1 |
| **Total** | **131** |

The 62 automatic selections comprised:

- 28 selections of the reviewed hybrid-top candidate;
- 34 selections of a different candidate.

All 34 alternative selections received fresh candidate-level adjudication.

Final result:

- 54 substantively correct;
- 8 unresolved;
- 0 confirmed incorrect;
- confirmed-correct rate among automatic selections: 87.1%.

The LLM recovered 26 confirmed correct candidates from elsewhere in the shortlist.

This demonstrated that many failures were ranking failures rather than retrieval failures.

---

## 15. LLM evaluation: unchanged 169-record stratum

The same frozen LLM method was then applied to the 169 records where deterministic and hybrid retrieval retained the same top GCN.

| LLM judgement | Records |
|---|---:|
| `SELECT_CANDIDATE` | 68 |
| `NO_SUITABLE_CANDIDATE` | 42 |
| `HUMAN_REVIEW_REQUIRED` | 35 |
| `MULTIPLE_PLAUSIBLE_CANDIDATES` | 24 |
| **Total** | **169** |

Of the 68 automatic selections:

- 42 agreed with the shared deterministic/hybrid top;
- 26 selected a different GCN.

All 68 were manually adjudicated.

### 15.1 Shared-top automatic selections

| Conclusion | Records |
|---|---:|
| Confirmed correct shared selection | 15 |
| Correct product; strength representation review | 17 |
| Correct product; presentation representation review | 10 |
| **Total** | **42** |

All 42 were substantively correct.

### 15.2 Automatic selections differing from the shared top

| Conclusion | Records |
|---|---:|
| Confirmed correct recovery | 15 |
| Correct ingredient; presentation review | 3 |
| Correct product; strength review | 3 |
| Correct product; presentation review | 1 |
| Human review required | 3 |
| Incorrect LLM candidate | 1 |
| **Total** | **26** |

Therefore:

- 22 were substantively correct;
- 3 remained unresolved;
- 1 was confirmed incorrect.

The incorrect case involved Flixabi, where the LLM selected a more specific `infliximab-abda` concept rather than the better-supported generic infliximab 100 mg intravenous concept.

Across the 68 automatic selections:

- 64 were substantively correct;
- 3 unresolved;
- 1 incorrect;
- confirmed-correct rate: 94.1%.

---

## 16. Combined 300-record LLM result

Across both strata:

| Outcome | Records |
|---|---:|
| Automatic selections | 130 |
| Substantively correct | 118 |
| Unresolved after review | 11 |
| Confirmed incorrect | 1 |
| Review or abstention outcomes | 170 |

The confirmed-correct rate among automatic selections was 90.8%.

By stratum:

| Stratum | Correct | Automatic | Confirmed-correct rate |
|---|---:|---:|---:|
| Hybrid top changed | 54 | 62 | 87.1% |
| Hybrid top unchanged | 64 | 68 | 94.1% |
| **Combined** | **118** | **130** | **90.8%** |

```mermaid
flowchart TD
    A[300 difficult conventional medicines] --> B[130 automatic selections]
    A --> C[170 review / abstention outcomes]
    B --> D[118 substantively correct]
    B --> E[11 unresolved]
    B --> F[1 confirmed incorrect]
```

Additional coverage measures:

- automatic-selection coverage: 130 / 300 = 43.3%;
- substantively correct automatic matches across the full difficult cohort: 118 / 300 = 39.3%.

The 90.8% rate must not be described as overall 300-record accuracy or population-wide accuracy.

---

## 17. Token, scalability and human-review model

### 17.1 Vector candidate retrieval

The Med Knowledge index contains approximately **78,981 concepts** and uses `text-embedding-3-large`. Planning estimates are:

- **8–32 million tokens** to build the Med Knowledge vector index;
- **8–16 million tokens** to embed approximately 108,854 German product queries;
- **16–48 million embedding tokens** for an initial full processing cycle, with a central estimate near **24 million**.

At an indicative public list price of **$0.13 per million embedding tokens**, the initial full embedding cycle is estimated at approximately **$2–$6**, with a central estimate of about **$3**. The index can normally be reused and refreshed incrementally, so subsequent runs should cost less where only new or changed products are embedded. Azure pricing, hosting and vector-database infrastructure costs may differ and are excluded.

### 17.2 Measured LLM basis

Gemini 2.5 Pro was used in the representative evaluation and is therefore the basis for the token and cost estimates. The architecture is model-neutral, but a replacement model would require revalidation of selection quality, abstention behaviour and safety-gate performance.

Across **1,530 LLM-reviewed records**, the experiment used:

- **6.24 million input tokens**;
- **0.47 million output tokens**;
- **6.71 million tokens in total**;
- approximately **4,077 input tokens** and **307 output tokens** per reviewed product.

At indicative rates of **$1.25 per million input tokens** and **$10 per million output tokens**, the experiment cost approximately **$12.50**, or about **$0.0082 per LLM-reviewed product**.

### 17.3 Selective LLM-routing estimate

The processing split for final automatic links must not be applied directly to the whole population: LLM selection is also used for products that ultimately become confident no-links or human-review decisions. Cost planning therefore uses the estimated number of products that actually pass through LLM candidate selection.

| Planning scenario | Approximate products sent to LLM | Estimated input tokens | Estimated output tokens | Indicative cost per wider-population run |
|---|---:|---:|---:|---:|
| Existing routing before an upstream scope gate | ~70,600 | ~287.8m | ~21.7m | **~$575** |
| Scope gate applied before matching | ~33,600 | ~137.0m | ~10.3m | **~$275** |
| Scope gate plus validated score-threshold bypass | ~32,000 | ~130.5m | ~9.8m | **~$262** |

The final row is the current best recurring estimate: approximately **32,000 LLM-reviewed products**, **140.3 million total tokens** and **$262 per full wider-population run**. It reflects only the subset expected to pass through LLM candidate selection after the upstream scope gate and score-threshold bypass.

Compared with applying the scope gate alone, the threshold bypass is expected to avoid approximately **1,600 LLM calls**, **7.0 million tokens** and **$13 per run**. The benefit is not limited to cost: each bypassed case is resolved through explicit retrieval, scoring and threshold rules, increasing determinism, reproducibility, auditability and consistency between runs.

### 17.4 Human-review volume

At full-population scale, the final approach is projected to increase confirmed automatic links from approximately **33,400 to 47,900** and reduce products requiring review from approximately **27,500 to 16,100**. These are weighted planning estimates and depend on the wider source population remaining materially similar to the representative assessment set.

### 17.5 Boundaries and measurements still required

The estimates exclude hosting, storage, retries, orchestration, human-review cost and any second-pass AI evaluation. Production monitoring should separately capture:

- input and output tokens per LLM-reviewed product;
- LLM-routing rate by source and decision tier;
- embedding tokens for index refreshes and changed German products;
- retries, failures and abstentions;
- review time by case type;
- retained-link precision and threshold performance on new held-out samples.

---

## 18. Main representation differences

Many difficult records were not true ingredient mismatches. They reflected different representations of the same or closely related product.

### 17.1 Strength representation

Recurring patterns included:

- concentration versus total content;
- active moiety versus salt-labelled strength;
- hydrate or salt quantity;
- international units versus mass;
- nominal versus delivered inhaler dose;
- strength per actuation;
- missing denominator;
- missing container volume;
- source product title conflicting with structured source strength.

These cases require explicit conversion and provenance rather than generic string similarity.

### 17.2 Form and presentation

Recurring differences included:

- tablet versus film-coated tablet;
- capsule versus granules;
- powder versus reconstituted suspension;
- powder for concentrate versus final infusion solution;
- concentrate versus final diluted solution;
- vial, ampoule, syringe, cartridge and pen;
- nebuliser solution versus generic non-oral solution;
- injection versus infusion;
- multipart presentations.

A robust matcher must distinguish harmless representation differences from clinically meaningful presentation differences.

### 17.3 Release characteristics

Important distinctions include:

- immediate versus modified release;
- once-daily versus 12-hour release;
- prolonged release versus gastro-resistant release;
- release duration not encoded consistently.

These differences can make an otherwise ingredient-and-strength-equivalent candidate unsuitable.

### 17.4 Ingredient and biologic nomenclature

Recurring patterns include:

- German versus international ingredient names;
- hydroxycarbamide versus hydroxyurea;
- ursodeoxycholic acid versus ursodiol;
- active moiety versus salt;
- biologic suffixes such as `-rpcp`, `-gynx` and `-abda`;
- brand-specific versus generic biologic concepts.

The Flixabi error illustrates the risk of choosing an over-specific biologic concept not supported by the source record.

### 17.5 Combination and complex products

Complexity arises where:

- source and target ingredient sets differ in grouping;
- one source omits a component;
- strengths are incomplete for one or more components;
- multipart products are represented as one or several concepts;
- vaccines, immunoglobulins, herbal extracts or strain-specific products require specialised rules.

These products should remain review-oriented until the target granularity and intended downstream use are clearly defined.

---

## 19. Retrieval failure versus ranking failure

The evaluation demonstrates an important distinction:

### Retrieval failure

The correct Med K target is absent from the candidate set.

Potential remedies:

- improve aliases and terminology;
- improve source normalisation;
- add vector recall;
- incorporate product and brand evidence;
- improve candidate-index completeness.

### Ranking failure

The correct target is present but another candidate is placed above it.

Potential remedies:

- improve form and route gates;
- improve strength equivalence logic;
- strengthen partial-combination penalties;
- add biologic specificity rules;
- use constrained LLM reranking.

```mermaid
flowchart TD
    A[Correct target not selected] --> B{Present in shortlist?}
    B -->|No| C[Retrieval failure]
    B -->|Yes| D[Ranking or decision failure]
    C --> E[Improve candidate generation]
    D --> F[Improve scoring / LLM policy]
```

Many of the LLM recoveries were ranking recoveries rather than new retrieval discoveries.

---

## 20. Interpretation of abstention

The LLM abstained or routed to review in 170 of 300 difficult cases.

Abstention is not inherently failure. It may correctly reflect:

- multiple concentration-equivalent presentations;
- missing pack volume;
- incomplete component strengths;
- uncertainty over powder versus prepared form;
- no suitable Med K target;
- correct target absent from the shortlist;
- genuine ambiguity requiring specialist review.

The next evaluation must adjudicate these 170 outcomes to measure review-routing quality.

Key questions include:

- Was abstention appropriate?
- Was an acceptable candidate present?
- Could existing evidence have resolved the case?
- Would richer BfArM, SmPC or pack data resolve it?
- Was the model overly conservative?
- Was the candidate set incomplete?

---

# Part VI — Proposed production architecture

## 21. Recommended layered design

The evidence supports the following production architecture:

```mermaid
flowchart TB
    A[German source feeds] --> B[PZN-level normalisation]
    B --> C[BfArM / AMIce enrichment]
    C --> D[Source-quality and readiness checks]
    D --> E[Deterministic retrieval]
    D --> F[Vector retrieval]
    E --> G[Candidate union and deduplication]
    F --> G
    G --> H[Deterministic compatibility checks]
    H --> I[Constrained LLM reranking]
    I --> J[Policy engine]
    J --> K[Auto-accept]
    J --> L[Human review]
    J --> M[Source enrichment required]
    J --> N[No suitable target / out of scope]
    K --> O[Auditable mapping record]
    L --> O
    M --> O
    N --> O
```

### 20.1 Source enrichment layer

Responsibilities:

- establish exact-PZN or fallback status;
- retain official names, forms, routes and ingredient structure;
- capture denominator, volume, actuation and pack information;
- preserve regulatory provenance;
- classify non-conventional products.

### 20.2 Deterministic retrieval layer

Responsibilities:

- retrieve obvious candidates efficiently;
- exploit exact names, aliases, ingredient sets and product links;
- maintain transparent and reproducible behaviour.

### 20.3 Vector retrieval layer

Responsibilities:

- broaden recall;
- bridge terminology and translation differences;
- recover brand and formulation synonyms;
- contribute candidates, not final decisions.

### 20.4 Compatibility and evidence layer

Responsibilities:

- check ingredient identity and count;
- compare strength and denominator;
- evaluate form, route and release;
- identify partial combinations;
- record representation limitations;
- block materially conflicting candidates.

### 20.5 Constrained LLM layer

Responsibilities:

- compare a bounded shortlist;
- interpret recognised representation differences;
- select a candidate only where one is clearly supported;
- expose issues and confidence;
- abstain where evidence is inadequate.

### 20.6 Policy layer

Responsibilities:

- decide whether a candidate is eligible for automatic acceptance;
- route disagreement and low-evidence cases to review;
- distinguish source-data failure from target-model failure;
- keep homoeopathic and non-conventional products in a separate route;
- support sample auditing and threshold governance.

---

## 22. Suggested automatic-selection policy

A production automatic route should require more than a single LLM judgement.

A candidate should be considered for automatic acceptance only where:

- the source record is sufficiently enriched;
- ingredient identity is exact or a controlled synonym;
- component count is compatible;
- strength is exact or a recognised equivalent representation;
- form and route are compatible;
- release profile is compatible;
- no unresolved biologic, device or presentation issue exists;
- the LLM selects one candidate;
- deterministic evidence does not contain a material conflict;
- the decision policy threshold has been validated on an appropriate cohort.

Mandatory review should apply where:

- the LLM changes or rejects a deterministic high-confidence candidate;
- the candidate is broader or narrower than the source;
- container, device or route differs materially;
- the product is modified release and duration is uncertain;
- source volume or denominator is missing;
- the medicine is multipart, biologic, vaccine, herbal or otherwise complex;
- more than one product-level target remains plausible;
- the source is homoeopathic or non-conventional.

---

## 23. Provenance and audit requirements

Each result should retain:

- source PZN and original German name;
- BfArM source snapshot;
- AMIce document identifiers and retrieval time;
- exact-PZN or fallback status;
- source ingredient, strength, form and route evidence;
- Med K reference snapshot;
- candidate identifiers and descriptions;
- deterministic and vector ranks;
- scoring components and limitations;
- LLM model, prompt and schema version;
- LLM judgement, confidence and issues;
- final policy outcome;
- human review decision where applicable.

```mermaid
flowchart LR
    A[German source provenance] --> E[Mapping evidence record]
    B[Med K snapshot] --> E
    C[Retrieval and scores] --> E
    D[LLM and reviewer decisions] --> E
    E --> F[Audit, validation and controlled downstream use]
```

The system should not collapse these layers into a single unqualified `matched` flag.

---

# Part VII — Evidence boundaries and next steps

## 24. What can be concluded now

The current evidence supports the following conclusions:

1. deterministic retrieval and scoring provide essential structure and safety;
2. vector retrieval materially improves candidate recall in difficult conventional cases;
3. the LLM can recover correct candidates already present elsewhere in the shortlist;
4. deterministic and vector agreement does not prove correctness;
5. bounded LLM reranking can produce high-quality automatic selections in the difficult cohort;
6. explicit abstention is necessary;
7. high LLM confidence alone is not sufficient evidence;
8. homoeopathic and non-conventional products require a separate interpretation and routing policy.

A defensible headline is:

> In a frozen cohort of 300 difficult conventional medicines selected from the low-plausibility and no-plausible-match tail of the independent assessment set, the constrained LLM made 130 automatic selections. All were manually adjudicated: 118 were substantively correct, 11 remained unresolved and one was confirmed incorrect, giving a 90.8% confirmed-correct rate among automatic selections.

---

## 25. What cannot yet be concluded

The project does not yet establish:

- population-wide accuracy across the German formulary;
- statistical representativeness of the 2,360-record assessment set;
- end-to-end accuracy across all 300 difficult records;
- accuracy across the approximately 108,854-record source population;
- the false-high-confidence rate for the 837 deterministic high-confidence candidates;
- review-routing quality for the 170 non-automatic outcomes;
- a calibrated probability of correctness;
- that human review can be eliminated.

The human adjudication completed so far was targeted candidate-level review rather than independent external blinded clinical validation.

---

## 26. Immediate next phase

The priority is to adjudicate the 170 non-automatic outcomes.

The review should classify each record as:

- appropriate abstention;
- suitable candidate present but not selected;
- candidate absent from shortlist;
- source evidence insufficient;
- multiple acceptable targets;
- no suitable Med K target;
- non-conventional or out-of-scope product;
- specialist review required.

This will support measurement of:

- review-routing quality;
- suitable-candidate coverage;
- missed candidate rate;
- source-data insufficiency rate;
- no-suitable-target rate;
- inappropriate abstention rate;
- retrieval failure versus reranking failure.

---

## 27. Engineering priorities

The recurring failure modes suggest the following priorities:

1. improve extraction of pack and container volume;
2. improve denominator and per-actuation strength handling;
3. normalise base, salt, hydrate and active-moiety relationships;
4. model total dose versus concentration explicitly;
5. distinguish powder, concentrate and prepared solution;
6. strengthen modified-release duration checks;
7. improve device and container compatibility;
8. strengthen penalties for partial ingredient combinations;
9. add biologic, vaccine, herbal and strain-specific rules;
10. maintain controlled synonym and alias dictionaries;
11. version Med K reference snapshots, indexes, prompts and schemas together.

---

## 28. Later validation phases

After review of the 170 non-automatic cases, useful later phases include:

- running the frozen LLM method across the full 2,360-record assessment set;
- prioritising the 837 deterministic high-confidence candidates for false-high-confidence analysis;
- constructing a stratified, independently adjudicated reference sample;
- calculating top-1 and top-N accuracy;
- measuring retrieval recall conditional on a suitable target existing;
- measuring review-routing sensitivity and specificity;
- calibrating confidence bands by observed correctness;
- comparing performance by product class, route, form and complexity;
- assessing representativeness against the approximately 108,854-record source population.

---

## 29. Final conclusion

German-to-Med K matching should be implemented as a layered evidence system rather than a single lookup or model prediction.

The evaluation supports the following operating principle:

> BfArM enrichment establishes the source medicine, deterministic and vector retrieval maximise candidate recall, explicit compatibility checks preserve product-level safety, and a constrained LLM reranks only the bounded candidate evidence. A policy layer then decides whether the result can be accepted, reviewed, enriched or rejected.

This architecture provides the best current balance of:

- recall;
- product and clinical fidelity;
- explainability;
- uncertainty handling;
- auditability;
- scalable review.

The current evidence demonstrates meaningful value in difficult conventional medicines while preserving clear limits on generalisation to the wider German formulary.
