# International Formulary Onboarding and Coverage — Detailed Germany implementation and architecture

> **Document status**
> Detailed supporting document for the executive summary `International_Formulary_Onboarding_Executive_Summary_Germany.md`. Germany is the first implementation of a proposed reusable international formulary onboarding capability. The document incorporates the validated German Med Knowledge matching assessment, the subsequent product-and-pack coverage analysis, and the proposed Apollo hand-off model. Earlier experimental cohorts are retained only where they explain why particular architectural controls are recommended.

---

# 1. Purpose and audience

FDB needs a reusable capability to onboard international formularies into its medication knowledge ecosystem. Germany provides the first implementation and the evidence base for the proposed design.

This document is intended for:

- product and programme leads defining the capability and delivery roadmap;
- Med Knowledge and Apollo stakeholders defining content and workflow requirements;
- clinical and medicines-information colleagues defining acceptable equivalence and review controls;
- informatics and terminology specialists defining normalisation and canonical representation;
- engineers implementing source ingestion, enrichment, retrieval, matching, policy and audit services;
- operational teams estimating content reuse, review and authoring workload.

The document explains:

- the source-to-Apollo onboarding problem;
- the Germany-specific source-enrichment flow;
- the canonical enriched formulary artefact;
- terminology translation and normalisation;
- Med Knowledge retrieval and matching architecture;
- Generic Product, Brand Product and pack hierarchy assessment;
- graded confidence and human review;
- validated routing evidence;
- projected Med Knowledge reuse and residual Apollo work;
- provenance and audit requirements;
- treatment of non-conventional medicines;
- engineering and validation priorities.

---

# 2. Product definition

The proposed capability is an **International Formulary Onboarding and Coverage Engine with an Apollo bridge**.

Its purpose is to take an external formulary, create an evidence-backed canonical medication representation, maximise reuse of existing Med Knowledge content, and pre-populate the remaining human coverage work in Apollo.

The operating principle is:

> **Enrich once, then use the same evidence for matching, human confirmation, authoring and audit.**

The reusable capability concerns how FDB receives, interprets, maps and closes coverage gaps for an external formulary. Country-specific source adapters sit upstream of a shared canonical model and matching/coverage workflow.

```mermaid
flowchart LR
    A["External formulary"]
    B["Country-specific ingestion and enrichment"]
    C["Canonical evidence-backed formulary artefact"]
    D["Med Knowledge reuse and candidate retrieval"]
    E["Coverage and confidence policy"]
    F["Automatic reuse"]
    G["Apollo confirmation or alignment"]
    H["Apollo authoring"]
    I["Complete onboarded coverage"]

    A --> B --> C --> D --> E
    E --> F
    E --> G
    E --> H
    F --> I
    G --> I
    H --> I
```

Germany is the first country implementation. Other markets will require different source adapters but should converge on the same canonical artefact and downstream coverage model.

---

# 3. Germany input: a pack-level formulary

For Germany, the incoming unit is a **PZN pack presentation**. A PZN identifies a marketed pack, not a Generic Product concept in the Med Knowledge sense.

The BfArM reference DSV files provide the starting reference data. They include medicinal-product, pharmaceutical-product and substance reference structures. The first onboarding step therefore needs to resolve these relationships and construct an initial PZN-level source record.

The design should not imply that every field needed for Med Knowledge matching or Apollo authoring is already present directly on a single DSV record.

The initial source record should retain, where available:

- PZN;
- original product name;
- BfArM identifiers and relationships;
- pharmaceutical product information;
- substance information;
- source snapshot/version;
- provenance of each extracted field.

This record is then enriched before matching.

---

# 4. Germany source-enrichment architecture

## 4.1 End-to-end enrichment sequence

```mermaid
flowchart TD
    A["BfArM reference DSV files"]
    B["Resolve DSV relationships and construct initial PZN-level record"]
    C["AMIce lookup via Playwright"]
    D["Regulatory and clinical product enrichment"]
    E["Festbeträge pack or grouping evidence where available"]
    F["medizinfuchs.de lookup and reconciliation"]
    G["Identify commercial pack information for the AMIce product record"]
    H["Translate and normalise medication metadata"]
    I["Canonical enriched pack-level formulary artefact"]

    A --> B
    B --> C --> D
    B --> E
    D --> F
    E --> F
    F --> G
    D --> H
    G --> H
    H --> I
```

The sources have different roles and should not be treated as interchangeable authorities.

---

## 4.2 AMIce regulatory and clinical enrichment

AMIce is used to obtain detailed medicinal-product and regulatory evidence.

The preferred retrieval sequence is:

1. search by exact PZN;
2. open the returned product/document;
3. verify that the PZN belongs to that product;
4. extract the relevant product-level clinical/regulatory evidence;
5. retain the AMIce URL and retrieval provenance;
6. only where exact PZN evidence is unavailable, perform a controlled product-name fallback search and label it as fallback evidence.

```mermaid
sequenceDiagram
    participant W as Onboarding worker
    participant P as Playwright
    participant A as AMIce
    participant C as Cache

    W->>P: Search exact PZN
    P->>A: Submit PZN
    alt Exact result
        A-->>P: Product result
        P->>A: Open detailed product evidence
        A-->>P: Regulatory and clinical data
        P->>P: Verify PZN membership
    else No exact result
        W->>C: Check cached fallback search
        alt Cache miss
            P->>A: Search product name
            A-->>P: Candidate product records
            W->>C: Cache candidate evidence
        end
        P->>P: Label evidence as fallback
    end
    P-->>W: Structured evidence plus AMIce URL
```

The AMIce URL is part of the output artefact, not transient scraper metadata. It provides the clinical/content team with a direct route back to Germany's official medicinal-product evidence for confirmation and audit.

---

## 4.3 Festbeträge pack evidence

Festbeträge material can provide supplementary pack/grouping information for a subset of products.

Where quantity and unit can be interpreted safely, it can contribute deterministic pack evidence. Where the dimension or grouping is unclear, it should remain contextual evidence rather than being forced into a pack quantity.

The canonical artefact should distinguish:

- deterministic pack evidence;
- context-only pack evidence;
- unavailable pack evidence.

---

## 4.4 medizinfuchs.de pack identification and reconciliation

AMIce enriches the product-level clinical/regulatory record but may not expose the commercial pack presentation in the form required for onboarding.

medizinfuchs.de is therefore used to **identify and reconcile the commercial pack information associated with the AMIce product-level record**. The resulting pack evidence is added to the PZN artefact.

Its role is not to replace AMIce as the clinical authority. It is a pack-information source used to complete the market presentation needed for pack-level onboarding.

The reconciliation should retain:

- search terms used;
- matched commercial product description;
- identified quantity and unit;
- manufacturer information where captured;
- URL or source reference;
- confidence and reconciliation notes.

---

# 5. Translation and terminology normalisation

International formulary data cannot be matched reliably by translating names alone. The onboarding engine should produce a canonical clinical representation while retaining the original source values.

Fields requiring translation or normalisation include:

- ingredient names and synonyms;
- salts, hydrates, esters and active-moiety relationships;
- strength values and units;
- numerator and denominator structure;
- dose form;
- route;
- release characteristics;
- per-actuation expressions;
- concentration versus total dose;
- pack quantity and units;
- container/device presentation;
- manufacturer or marketing identity where relevant.

No single terminology is expected to be authoritative for every field. The design should support field-appropriate reference sources, for example:

- **EDQM** terminology for pharmaceutical dose forms, routes and related pharmaceutical concepts;
- **UCUM** for computable units;
- **UMLS** and curated reference terminologies for synonym and cross-vocabulary support;
- FDB-maintained dictionaries and controlled mappings where Med Knowledge representation differs from the external source.

Each normalised field should preserve:

- original value;
- canonical value;
- terminology/reference source;
- mapping method;
- confidence;
- provenance.

---

# 6. Canonical enriched formulary artefact

The enriched artefact is the central reusable asset of the onboarding process.

A representative record should contain the following groups.

## 6.1 Source identity

- PZN;
- original product name;
- source DSV identifiers;
- source product type where inferable;
- country and formulary version;
- source snapshots.

## 6.2 Clinical metadata

- ingredient(s);
- ingredient relationships;
- strength(s);
- units and denominators;
- dose form;
- route;
- release profile;
- component structure;
- relevant device or presentation characteristics.

## 6.3 Commercial metadata

- brand/product name;
- manufacturer or marketing information;
- pack quantity;
- pack unit;
- container/presentation;
- commercial pack description.

## 6.4 Evidence and provenance

- AMIce product/document URL;
- exact-PZN versus fallback status;
- Festbeträge evidence where used;
- medizinfuchs.de reconciliation evidence;
- terminology mappings;
- retrieval timestamps;
- source confidence.

## 6.5 Matching outputs

- Generic Product candidates;
- Brand Product candidates;
- pack candidates;
- deterministic and vector ranks;
- compatibility findings;
- LLM judgement where invoked;
- final confidence/policy route.

## 6.6 Apollo-ready output

- fields required to pre-populate the relevant Apollo record;
- parent-child hierarchy;
- associated pack list;
- recommended action;
- evidence links;
- reviewer notes and decision history.

---

# 7. Med Knowledge target model

The matching target is built from the relationships between multiple Med Knowledge reference extracts rather than one flat table.

The detailed German evaluation used six FDB-controlled reference extracts:

| Reference extract | Role |
|---|---|
| Clinical formulations | Defines the principal Generic Product/formulation concepts |
| Clinical formulation ingredients | Ingredient structure |
| Clinical formulation strengths | Structured strengths, units and denominators |
| Medications | Medication-level names and identifiers |
| MEDID-GCN links | Connects medications to GCN concepts |
| Current product-medication links | Product/brand naming and current product evidence |

```mermaid
flowchart LR
    A["Current product and brand names"] --> B["Medication concepts"]
    C["MEDID-GCN relationships"] --> B
    B --> D["Clinical formulation / Generic Product candidates"]
    E["Ingredients"] --> D
    F["Strengths"] --> D
    D --> G["Evidence-rich Med Knowledge hierarchy candidate"]
```

This explains why brand evidence can contribute to a successful Generic Product placement: a German brand can retrieve an existing Med Knowledge medication/current-product relationship that resolves to the appropriate GCN/Generic Product.

---

# 8. Candidate retrieval and matching

## 8.1 Retrieval is separate from acceptance

The matcher should first maximise the chance that the correct Med Knowledge concept is present in a bounded candidate set, then assess whether one candidate is safe to accept.

```mermaid
flowchart LR
    A["Canonical enriched pack record"]
    B["Deterministic retrieval"]
    C["Vector retrieval"]
    D["Candidate union and deduplication"]
    E["Compatibility scoring"]
    F["Selective constrained LLM comparison"]
    G["Policy and confidence"]
    H["Automatic reuse"]
    I["Ranked human review"]
    J["No suitable content"]

    A --> B
    A --> C
    B --> D
    C --> D
    D --> E
    E --> F
    F --> G
    G --> H
    G --> I
    G --> J
```

---

## 8.2 Deterministic retrieval and compatibility checks

Deterministic retrieval exploits explicit evidence such as:

- normalised product and medication names;
- ingredient sets;
- strengths;
- dose forms;
- routes;
- brand/product terms;
- existing product relationships.

Compatibility scoring then evaluates clinically relevant dimensions:

```mermaid
flowchart TD
    A["Candidate"] --> B["Ingredient compatibility"]
    B --> C["Strength compatibility"]
    C --> D["Dose-form compatibility"]
    D --> E["Route compatibility"]
    E --> F["Release profile"]
    F --> G["Component structure"]
    G --> H["Presentation or reconstitution"]
    H --> I["Container/device and pack evidence"]
    I --> J["Conflicts, limitations and final score"]
```

The deterministic layer is important for auditability and for blocking semantically similar but clinically non-equivalent candidates.

---

## 8.3 Vector retrieval

Vector retrieval broadens recall where terminology differs between German source data and Med Knowledge.

The detailed evaluation used a Med Knowledge vector index of approximately **78,981 GCN documents**, embedded using `text-embedding-3-large` at 1,536 dimensions.

Vector retrieval was particularly useful for:

- translation and synonym differences;
- brand recovery;
- alternative pharmaceutical terminology;
- salts and hydrates;
- concentration and total-dose descriptions;
- biologics and complex combinations;
- container-oriented target descriptions.

Its role is candidate generation, not final equivalence. Semantic similarity can retrieve related but non-equivalent products, so explicit compatibility checks remain mandatory.

---

## 8.4 Constrained LLM candidate comparison

The LLM is used only after deterministic and vector retrieval have created a bounded shortlist.

The evaluation deliberately withheld candidate scores/ranks and neutralised identifiers so that the LLM compared the clinical evidence rather than simply endorsing the upstream winner.

Permitted judgements included:

- `SELECT_CANDIDATE`;
- `MULTIPLE_PLAUSIBLE_CANDIDATES`;
- `HUMAN_REVIEW_REQUIRED`;
- `NO_SUITABLE_CANDIDATE`;
- `INSUFFICIENT_SOURCE_EVIDENCE`.

```mermaid
flowchart LR
    A["Bounded shortlist"] --> B["LLM compares source and candidate evidence"]
    B --> C{"Judgement"}
    C -->|One supported target| D["Candidate selection"]
    C -->|Several plausible| E["Ranked human review"]
    C -->|Evidence insufficient| F["Human/source review"]
    C -->|No valid target| G["No suitable candidate"]
```

The LLM is therefore a constrained reviewer, not a free-search engine and not the policy authority.

---

# 9. Product hierarchy and pack assessment

A German pack can be either generic/unbranded or branded. The required Med Knowledge hierarchy differs accordingly.

```mermaid
flowchart TD
    A["German PZN pack"]
    B{"Source product type"}
    C["Generic or unbranded"]
    D["Branded"]
    E{"Generic Product accepted?"}
    F{"Generic Product accepted?"}
    G["Assess Generic Product pack"]
    H{"Brand Product accepted?"}
    I["Assess Brand Product pack"]
    J["Generic Product human work"]
    K["Brand Product human work"]
    L["Pack result"]

    A --> B
    B -->|Generic or unbranded| C
    B -->|Branded| D
    C --> E
    D --> F
    E -->|Yes| G
    E -->|No| J
    F -->|Yes| H
    F -->|No| J
    H -->|Yes| I
    H -->|Candidate or absent| K
    G --> L
    I --> L
```

Pack outcomes should be represented explicitly as:

- required pack present under the correct product;
- required pack missing while other packs exist;
- no relevant packs exist under the expected product;
- equivalent pack exists elsewhere;
- pack hierarchy or measurement requires review;
- pack requirement cannot yet be established from source evidence.

This pack result is operationally meaningful only in the context of the product hierarchy and the confidence of the parent product link.

---

# 10. Confidence model and Apollo routes

A binary `matched / unmatched` flag discards useful work already performed by retrieval.

The production model should preserve graded confidence.

| Route | System conclusion | Human work |
|---|---|---|
| **Automatic reuse** | Existing content supported strongly enough for policy acceptance | None for that hierarchy level |
| **Strong candidate** | One likely existing concept below auto threshold | Confirm or reject candidate |
| **Several plausible candidates** | Multiple credible existing targets | Select/align correct concept |
| **Representation or evidence review** | Candidate may be correct but a specific strength/form/pack issue remains | Resolve identified issue |
| **No suitable candidate** | Existing content not sufficiently supported | Investigate or author new hierarchy |

For conservative planning, all routes below automatic reuse can be treated as human work. For operational costing and workflow design they should remain separate because the effort differs materially.

---

# 11. Validated conventional-medicine routing evidence

The final validated assessment used a purposefully representative assessment population of **2,360 records**, weighted to a wider source population of approximately **108,854 pack records**.

Approximately **34%** of the wider source is estimated to comprise homoeopathic or otherwise non-conventional records. These require a separate onboarding/matching route and should not be counted as failed conventional medicine matches.

Across the estimated **71,800 conventional pack records**, the safety-gated hybrid/selective-LLM model routes:

- **70.77%** to automatic Generic Product placement;
- **22.47%** to human review;
- **6.76%** to a confident no-link route.

The displayed routes sum to 100%.

The automatic-link result should be interpreted at pack-record level:

> For approximately seven in ten incoming conventional German packs, the onboarding process can establish the existing Med Knowledge Generic Product foundation automatically with high confidence.

The complete automatic-link route achieved **89.97% F1** in the validated assessment. No wrong retained automatic links were observed after the safety gate in the validation sample; this is an observed result rather than a guarantee of zero production error.

Of final automatic links:

- **61.35% did not require LLM selection**, equivalent to **43.41% of conventional pack records**;
- **38.65% required LLM selection**, equivalent to **27.35% of conventional pack records**.

The non-LLM automatic route achieved **94.27% precision**, **52.85% recall** and **67.73% F1**. Its lower F1 reflects deliberately narrower coverage rather than low precision.

---

# 12. Brand Product identification within accepted Generic Product placements

The 70.77% automatic route establishes at least the Generic Product foundation. The same evidence is then used to look for the appropriate Brand Product for branded source packs.

Within the explicit accepted automatic-link subset:

- **41.37%** had an existing Brand Product identified;
- **57.04%** had no Brand Product identified/no corresponding commercial content;
- **1.58%** had ambiguous Brand Product alignment.

Applied to the whole conventional pack population, this implies approximately:

| Hierarchy reached | Share of all conventional pack records | Approx. records |
|---|---:|---:|
| Existing Generic Product foundation accepted | **70.77%** | **~50,813** |
| Existing Generic Product plus identified existing Brand Product | **29.28%** | **~21,023** |
| Existing Generic Product but Brand Product not identified | **40.37%** | **~28,985** |
| Existing Generic Product but Brand Product ambiguous | **1.12%** | **~805** |

Brand names can also contribute to retrieval of the correct Generic Product. The 29.28% figure is therefore not the percentage of cases in which brand evidence was used; it is the percentage in which an actual existing Brand Product entity was identified beneath the accepted Generic Product hierarchy.

---

# 13. Integrated Generic Product hierarchy and pack workload

The coverage analysis collapses the incoming PZN-level records into projected distinct Generic Product worklist entities and carries the associated pack presentations beneath each product. This is the most useful operational view because product reuse and pack work are not independent: a Generic Product may be reusable while some or all of its German packs still need human work.

The projection uses the observed product-to-pack relationships from the assessment and scales them to the estimated **71,800 conventional pack population**. These are planning estimates rather than final catalogue counts.

| Generic Product outcome | Projected distinct worklist entities | % of projected Generic Product entities | Associated packs | Packs automatically reusable | Packs requiring human work | Human pack work % |
|---|---:|---:|---:|---:|---:|---:|
| Existing Generic Product with all required packs | **268** | **0.54%** | 268 | 268 | 0 | **0%** |
| Existing Generic Product with some required packs | **447** | **0.89%** | 1,252 | 447 | 805 | **64.29%** |
| Existing Generic Product with confirmed missing packs | **5,904** | **11.81%** | 6,709 | 0 | 6,709 | **100%** |
| Existing Generic Product with equivalent packs elsewhere | **1,879** | **3.76%** | 1,968 | Not counted as automatic reuse | 1,968 | **100% conservative** |
| Existing Generic Product requiring pack review | **179** | **0.36%** | 179 | Not counted as automatic reuse | 179 | **100% conservative** |
| Existing Generic Product with pack requirement unavailable | **25,317** | **50.65%** | 37,573 | Not counted as automatic reuse | 37,573 | **100% conservative** |
| Existing Generic Product with mixed pack outcomes | **1,074** | **2.15%** | 2,863 | Not counted as automatic reuse | 2,863 | **100% conservative** |
| Generic Product requiring human identification or addition | **14,915** | **29.84%** | 20,987 | Not counted as automatic reuse | 20,987 | **100% conservative** |
| **Total** | **~49,983** | **100%** | **71,800 source pack records (projection basis)** | **715 automatically reusable** | — | — |

The product rows are projected independently from collapsed hierarchy relationships, so associated-pack counts should be interpreted within each row rather than summed as a second population estimate.

The automatic-link population corresponds to approximately **35,068 distinct Generic Product worklist entities** whose Generic Product foundation can be reused rather than created from scratch. The downstream pack state then determines whether no further work is needed, only some packs are needed, or a full pack-level investigation remains.

The largest category is **pack requirement unavailable**, not confirmed pack absence. That distinction is critical: it identifies an enrichment problem rather than proving a Med Knowledge content gap.

---

# 14. Integrated Brand Product hierarchy and pack workload

For branded source presentations, the Brand Product assessment is performed beneath the accepted or candidate Generic Product hierarchy. Brand Product reuse should therefore be reported together with the pack work that sits beneath each Brand Product.

| Brand Product outcome | Projected distinct worklist entities | % of projected Brand Product entities | Associated packs | Packs automatically reusable | Packs requiring human work | Human pack work % |
|---|---:|---:|---:|---:|---:|---:|
| Existing Brand Product with all required packs | **447** | **1.12%** | 447 | 447 | 0 | **0%** |
| Existing Brand Product with some required packs | **268** | **0.67%** | 716 | 268 | 447 | **62.5%** |
| Existing Brand Product with confirmed missing packs | **537** | **1.34%** | 537 | 0 | 537 | **100%** |
| Existing Brand Product with equivalent packs elsewhere | **179** | **0.45%** | 179 | Not counted as automatic reuse | 179 | **100% conservative** |
| Existing Brand Product requiring pack review | **179** | **0.45%** | 179 | Not counted as automatic reuse | 179 | **100% conservative** |
| Existing Brand Product with pack requirement unavailable | **13,061** | **32.59%** | 18,965 | Not counted as automatic reuse | 18,965 | **100% conservative** |
| Brand Product absent or not identified | **24,691** | **61.61%** | 28,985 | Not counted as automatic reuse | 28,985 | **100% conservative** |
| Brand Product ambiguous | **716** | **1.79%** | 805 | Not counted as automatic reuse | 805 | **100% conservative** |
| **Total** | **~40,078** | **100%** | **~50,813** | **715 automatically reusable** | — | — |

The first six rows represent approximately **14,671 existing Brand Products** identified within the accepted Generic Product population. Those products can be reused even if their German packs still need confirmation, alignment or creation.

`Brand Product absent or not identified` should remain an operational human-work label rather than a guaranteed new-authoring count. A reviewer may still identify existing content that the automated route could not safely select.

---

# 15. Cross-hierarchy pack roll-up

The integrated product tables above are the primary operational view. A pack-only roll-up is still useful as a reconciliation and capacity-planning control because each incoming PZN is a pack presentation.

| Pack outcome beneath automatically mapped Generic Products | Projected conventional pack presentations | Interpretation |
|---|---:|---|
| Exact required pack obtained free | **~715** | Confirmed existing pack can be reused |
| Required pack confirmed missing | **~8,498** | Strong pack identification/authoring candidate |
| Equivalent pack found elsewhere | **~2,594** | Review reuse, alignment or re-parenting before authoring |
| Pack review required | **~179** | Human pack/hierarchy confirmation |
| Pack requirement unavailable | **~38,826** | Better enriched evidence is needed before coverage can be determined |
| **Total beneath automatically mapped Generic Products** | **~50,812** | |

The 715 packs are the deliberately conservative `automatic reuse` count. Equivalent packs are not counted as automatic reuse because a human still needs to decide whether they can be reused, aligned or re-parented.

The pack requirement unavailable group is not a Med Knowledge absence statistic. More than three quarters of the automatically mapped pack population lacked sufficient pack evidence in the assessment to establish the required presentation confidently. The AMIce, Festbeträge and medizinfuchs.de enrichment path is intended to reduce this uncertainty before a coverage decision is made.

**Management interpretation:** the product and pack conclusions should be read together. Reusing a Generic Product or Brand Product removes product-authoring work even when pack completion remains. Conversely, a pack requiring human work may be a quick confirmation or alignment task rather than a new-authoring task. The Apollo bridge should therefore preserve the hierarchy, confidence and evidence so that these different workloads can be routed and costed separately.

---

# 16. Conservative planning interpretation

The assessment used a deliberately conservative definition of work avoided:

- only accepted high-confidence Generic Product links are credited as automatic product reuse;
- only accepted existing Brand Product identifications are credited as Brand Product reuse;
- only an exact, confirmed required pack is counted as automatic pack reuse;
- equivalent packs, ambiguous candidates, review routes and unavailable evidence are all treated as human work for capacity planning.

This model is intentionally pessimistic. It should not be interpreted as saying that every human-work item requires greenfield authoring. The residual workload contains several materially different effort classes:

1. **candidate confirmation** — a likely existing concept has already been identified;
2. **candidate selection/alignment** — several plausible existing concepts are available;
3. **pack reuse/alignment** — equivalent content may already exist elsewhere;
4. **evidence completion** — the pack requirement itself is not yet sufficiently established;
5. **greenfield authoring** — no suitable existing content can be supported.

Apollo should preserve these distinctions so that planning, prioritisation and review time can be measured accurately.

---

# 17. Apollo bridge and work-package design

Apollo is the operational destination for the remaining coverage delta. The onboarding engine should therefore generate Apollo-ready work packages rather than simply producing a matching report.

## 17.1 Generic Product work package

Where an existing Generic Product is not automatically accepted, the work package should contain:

- source PZN(s);
- original German product name(s);
- original and canonical ingredient structure;
- strength and units;
- dose form;
- route;
- release and relevant presentation characteristics;
- candidate GCN/Generic Products;
- confidence band and compatibility evidence;
- known reasons for non-automatic acceptance;
- source AMIce URL and other provenance;
- downstream Brand Products and required packs;
- requested action: confirm, align or create Generic Product.

## 17.2 Brand Product work package

Where the Generic Product is established but the Brand Product needs work:

- parent Generic Product/GCN;
- German brand/product name;
- manufacturer/marketing information;
- source clinical characteristics;
- ranked Brand Product candidates;
- candidate confidence and conflicts;
- all associated German packs;
- source evidence links;
- requested action: confirm existing, align or create Brand Product.

## 17.3 Pack data collapsed beneath product worklists

Each Generic Product/Brand Product work item should contain its pack children rather than requiring a separate disconnected pack backlog.

For each required pack:

- PZN;
- quantity;
- unit;
- commercial presentation/container where available;
- pack evidence source;
- Med Knowledge pack candidate(s);
- outcome: present, missing, equivalent, review, evidence required;
- requested action: reuse, align, re-parent or create.

```mermaid
flowchart TD
    A["Apollo Generic Product work item"]
    B["Candidate or new Generic Product fields"]
    C["Associated Brand Product work items"]
    D["Pack presentations collapsed under each relevant product"]
    E["AMIce and enrichment evidence"]
    F["Reviewer decision"]
    G["Med Knowledge content updated"]
    H["Decision fed back to onboarding evidence"]

    A --> B
    A --> C
    B --> D
    C --> D
    A --> E
    D --> F
    E --> F
    F --> G
    G --> H
```

---

# 18. Provenance and audit model

Every onboarding decision should remain explainable after the fact.

The audit record should retain:

- source PZN and original German name;
- BfArM DSV source snapshot;
- DSV relationships used to construct the record;
- AMIce document/URL and retrieval time;
- exact-PZN versus fallback status;
- Festbeträge evidence where used;
- medizinfuchs.de pack-reconciliation evidence;
- original and normalised terminology values;
- terminology mapping sources;
- Med Knowledge reference snapshot;
- candidate identifiers and descriptions;
- deterministic and vector ranks;
- scoring components and conflicts;
- LLM model/prompt/schema version where used;
- LLM judgement and issues;
- policy outcome;
- Apollo work item/reference;
- human reviewer decision;
- final content action.

```mermaid
flowchart LR
    A["German source provenance"] --> E["Onboarding evidence record"]
    B["Terminology mappings"] --> E
    C["Med Knowledge snapshot and candidates"] --> E
    D["Policy, LLM and reviewer decisions"] --> E
    E --> F["Audit, validation and future remapping"]
```

The system should not collapse these layers into an unqualified `matched` flag.

---

# 19. Supporting evaluation evidence from the German matching programme

The detailed German assessment provides the evidence for the architecture above.

## 19.1 Independent assessment population

The validated assessment was constructed from:

- 1,161 eligible development records;
- 100 direct tuning records excluded;
- 1,061 development holdout records;
- 1,299 records from the locked evaluation cohort;
- 2,360 unique PZNs in the combined independent assessment;
- no PZN overlap between holdout and locked cohorts.

```mermaid
flowchart LR
    A["1,161 eligible development records"] --> B["Exclude 100 tuning records"]
    B --> C["1,061 development holdout"]
    D["1,299 locked evaluation records"] --> E["Independent assessment"]
    C --> E
    E --> F["2,360 unique PZNs"]
```

The assessment was designed to support validation of pipeline behaviour. It should not be described as proof of the exact national-market distribution. The 71,800/108,854 projections are planning estimates based on the assessed population and source composition.

---

## 19.2 Deterministic assessment

Across the full 2,360-record deterministic assessment, top-10 candidate retrieval was available for every record and evidence-based rescoring produced:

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

Rescoring changed the initially retrieved top candidate for 753 records (31.91%), demonstrating that retrieval and final evidence assessment are materially different steps.

---

## 19.3 Difficult 300-record cohort and vector retrieval

A frozen cohort of 300 difficult conventional records was selected from the low-plausibility/no-plausible-match tail to test retrieval and reranking, not to estimate prevalence.

Hybrid vector retrieval changed the top GCN for 131 records. Manual review of those changes found:

| Conclusion | Count | Share |
|---|---:|---:|
| Confirmed correct improvement | 46 | 35.1% |
| Correct ingredient; presentation review | 21 | 16.0% |
| Better but incomplete combination | 8 | 6.1% |
| Related but not equivalent | 46 | 35.1% |
| Incorrect vector candidate | 8 | 6.1% |
| Insufficient information | 2 | 1.5% |
| **Total** | **131** | **100%** |

This supported vector retrieval as a recall mechanism but not as an acceptance mechanism.

---

## 19.4 Constrained LLM evaluation

Across the 300 difficult conventional records, the constrained LLM made 130 automatic selections:

- 118 substantively correct;
- 11 unresolved after review;
- 1 confirmed incorrect;
- 170 review or abstention outcomes.

The confirmed-correct rate among automatic selections was **90.8%**.

```mermaid
flowchart TD
    A["300 difficult conventional medicines"] --> B["130 automatic selections"]
    A --> C["170 review or abstention outcomes"]
    B --> D["118 substantively correct"]
    B --> E["11 unresolved"]
    B --> F["1 confirmed incorrect"]
```

The principal lesson for the onboarding design is that many failures were **ranking failures rather than retrieval failures**. The correct target was often already present in the candidate set.

This is why Apollo should receive candidate lists and evidence rather than only the final non-automatic classification.

---

# 20. Retrieval failure versus ranking failure

The architecture should preserve this distinction operationally.

```mermaid
flowchart TD
    A["Correct target not selected"] --> B{"Was an acceptable target in the shortlist?"}
    B -->|No| C["Retrieval failure"]
    B -->|Yes| D["Ranking, compatibility or policy failure"]
    C --> E["Improve source normalisation and candidate generation"]
    D --> F["Improve scoring, terminology, LLM comparison or decision policy"]
```

### Retrieval failure remedies

- improve source enrichment;
- improve terminology translation;
- improve aliases and product/brand evidence;
- expand vector recall;
- improve candidate index completeness.

### Ranking/policy failure remedies

- strengthen form/route/release checks;
- improve strength-equivalence logic;
- model concentration versus total dose;
- strengthen partial-combination penalties;
- improve biologic specificity rules;
- use constrained candidate comparison;
- refine policy thresholds.

---

# 21. Main representation differences that the canonical model must handle

## 21.1 Strength representation

Recurring issues include:

- concentration versus total content;
- active moiety versus salt-labelled strength;
- hydrate/salt quantity;
- international units versus mass;
- nominal versus delivered inhaler dose;
- strength per actuation;
- missing denominator;
- missing container volume;
- source title conflicting with structured source strength.

## 21.2 Form and presentation

Examples include:

- tablet versus film-coated tablet;
- capsule versus granules;
- powder versus reconstituted suspension;
- powder for concentrate versus final infusion solution;
- concentrate versus final diluted solution;
- vial, ampoule, syringe, cartridge and pen;
- nebuliser solution versus generic solution;
- injection versus infusion;
- multipart presentations.

## 21.3 Release characteristics

Important differences include:

- immediate versus modified release;
- once-daily versus 12-hour release;
- prolonged versus gastro-resistant release;
- inconsistent encoding of release duration.

## 21.4 Ingredient and biologic nomenclature

Recurring differences include:

- German versus international ingredient names;
- hydroxycarbamide versus hydroxyurea;
- ursodeoxycholic acid versus ursodiol;
- active moiety versus salt;
- biologic suffixes such as `-rpcp`, `-gynx` and `-abda`;
- brand-specific versus generic biologic concepts.

The Flixabi review demonstrated the risk of selecting a more specific biosimilar concept than the German source evidence supports.

## 21.5 Combination and complex products

Complexity arises where:

- source and target ingredient sets use different grouping;
- a source omits a component;
- strengths are incomplete for one or more components;
- multipart products are represented at different granularity;
- vaccines, immunoglobulins, herbal extracts or strain-specific products need specialised logic.

---

# 22. Automatic-selection policy

Automatic acceptance should require more than one favourable signal.

A candidate should be eligible for automatic reuse only where:

- source enrichment is sufficient;
- ingredient identity is exact or controlled-equivalent;
- component count is compatible;
- strength is exact or a recognised representation equivalent;
- dose form and route are compatible;
- release profile is compatible;
- no unresolved biologic, device or presentation issue remains;
- candidate comparison supports one target;
- deterministic evidence contains no material conflict;
- the policy threshold has been validated on an appropriate held-out sample.

Mandatory review should apply where, for example:

- the preferred candidate is broader or narrower than the source;
- device/container/route differences are material;
- release duration is uncertain;
- volume or denominator is missing;
- the medicine is multipart, biologic, vaccine, herbal or otherwise complex;
- several product-level targets remain plausible;
- source evidence is fallback-only or conflicting.

---

# 23. Non-conventional medicines

Approximately **34%** of the wider German source is estimated to be homoeopathic or otherwise non-conventional.

These records can contain:

- dilution/potency notation;
- source substances rather than conventional active ingredients;
- highly diluted multi-component products;
- botanical/mineral/biological source descriptions;
- product semantics that do not align with conventional ingredient-strength-form modelling.

They should be identified early and routed to a separate onboarding policy.

```mermaid
flowchart TD
    A["Incoming German PZN"] --> B{"Conventional medicine route appropriate?"}
    B -->|Yes| C["Conventional enrichment and Med Knowledge matching"]
    B -->|No| D["Non-conventional onboarding route"]
    D --> E["Specialised content policy, explicit non-match or alternative representation"]
```

A no-link for a non-conventional medicine should not automatically be interpreted as matching failure.

---

# 24. Full-formulary projection and boundary

The wider source contains approximately **108,854 pack records**.

The validated conventional route is applied to approximately **71,800 conventional records**. A mechanical extension of conventional rates to all 108,854 records can be used as a sensitivity scenario but should not be used as the expected full-formulary forecast because the non-conventional population has a materially different representation and coverage model.

For example, mechanically applying the conventional automatic-link rate would imply around **77,000** automatically placed pack records across the full population, but this number should be labelled clearly as a scenario rather than a delivery commitment.

The correct production approach is:

```text
108,854 total German pack records
├── conventional medicines -> validated conventional onboarding route
└── non-conventional medicines -> separate enrichment/matching/content route
```

---

# 25. Scalability and selective LLM use

The detailed evaluation demonstrated that the AI components are not likely to be the dominant cost driver.

## 25.1 Vector embeddings

The Med Knowledge vector index contains approximately 78,981 concepts. Planning estimates from the evaluation were:

- 8–32 million tokens to build the Med Knowledge vector index;
- 8–16 million tokens to embed approximately 108,854 German product queries;
- approximately 16–48 million embedding tokens for an initial processing cycle.

The index can be reused and incrementally refreshed.

## 25.2 LLM routing

Across 1,530 LLM-reviewed records in the measured evaluation:

- 6.24 million input tokens;
- 0.47 million output tokens;
- approximately 4,077 input and 307 output tokens per reviewed record.

The existing planning model estimates roughly **32,000 LLM-reviewed records** for a full wider-population run after upstream scope gating and a validated score-threshold bypass, corresponding to approximately **140.3 million total tokens** in that scenario.

These estimates exclude hosting, retries, orchestration and human-review cost. The important architectural point is that LLM selection is **selective**. High-confidence deterministic routes should bypass it, while ambiguous cases receive bounded candidate comparison.

---

# 26. Monitoring and operational metrics

Production monitoring should separate the following metrics rather than reporting one overall match rate.

## Source enrichment

- percentage with exact-PZN AMIce evidence;
- percentage requiring fallback search;
- percentage with structured pack quantity;
- percentage reconciled through medizinfuchs.de;
- terminology normalisation coverage;
- source conflicts and unresolved fields.

## Candidate retrieval

- top-N candidate availability;
- deterministic/vector contribution;
- candidate-set completeness in audited samples;
- retrieval failure rate.

## Product placement

- automatic Generic Product route;
- candidate-review route;
- no-link route;
- Brand Product existing/absent/ambiguous distribution;
- reviewer confirmation rate by confidence band.

## Pack coverage

- exact pack present;
- confirmed missing;
- equivalent elsewhere;
- review required;
- evidence unavailable;
- pack evidence gained through enrichment.

## Apollo workload

- Generic Product confirmation versus new authoring;
- Brand Product confirmation/alignment versus new authoring;
- pack alignment versus new pack authoring;
- average review time by route;
- proportion of candidate tasks resolved without new content;
- reviewer decision feedback captured for future matching.

---

# 27. Engineering priorities

The development priorities arising from the Germany evidence are:

1. build reusable country-source adapter interfaces;
2. implement robust BfArM DSV relationship resolution;
3. productionise AMIce Playwright retrieval, caching and provenance;
4. implement Festbeträge pack/grouping extraction where reliable;
5. productionise medizinfuchs.de pack identification/reconciliation;
6. define the canonical international formulary schema;
7. implement terminology translation/normalisation with source retention;
8. improve pack quantity, container volume and denominator extraction;
9. model total dose versus concentration explicitly;
10. model salt/hydrate/active-moiety relationships;
11. strengthen route, form, release, device and container compatibility;
12. maintain deterministic and vector candidate retrieval;
13. use selective constrained LLM comparison rather than universal LLM routing;
14. define confidence/policy bands and Apollo routing rules;
15. implement Apollo-ready work-package creation;
16. retain full evidence lineage and reviewer feedback;
17. define a separate non-conventional onboarding policy.

---

# 28. Recommended delivery architecture

A practical service decomposition is:

```mermaid
flowchart TB
    A["Country Source Adapter"]
    B["Source Enrichment Service"]
    C["Terminology Normalisation Service"]
    D["Canonical Formulary Store"]
    E["Med Knowledge Candidate Service"]
    F["Compatibility and Evidence Engine"]
    G["Selective LLM Candidate Reviewer"]
    H["Coverage Policy Engine"]
    I["Apollo Bridge"]
    J["Audit and Evidence Store"]
    K["Reviewer Feedback Loop"]

    A --> B --> C --> D
    D --> E --> F --> G --> H
    H --> I
    B --> J
    C --> J
    E --> J
    F --> J
    G --> J
    H --> J
    I --> K
    K --> J
    K --> E
    K --> H
```

Country-specific logic should be concentrated in the source adapter/enrichment layer. The canonical artefact, matching, coverage policy, Apollo bridge and audit model should be reusable internationally.

---

# 29. What can be concluded from the current evidence

The current Germany work supports the following conclusions:

1. an enrichment-first approach materially improves the quality and auditability of matching;
2. deterministic compatibility checks remain essential for safety and explainability;
3. vector retrieval improves recall in difficult conventional cases;
4. constrained LLM comparison can recover correct candidates already present in the shortlist;
5. candidate information has operational value even where automation stops;
6. a large proportion of conventional incoming pack records can have their Generic Product foundation established automatically;
7. existing Brand Product content can also be reused for a meaningful subset;
8. pack-level coverage is much harder to determine without strong pack evidence;
9. the large pack-evidence-unavailable population argues for stronger source enrichment, not immediate pack authoring;
10. Apollo can be fed much richer, pre-populated tasks than a greenfield content request;
11. non-conventional medicines require a separate route.

---

# 30. What remains uncertain

The current work does not establish:

- an exact national-market count of distinct Generic Products or Brand Products;
- final pack coverage across all 108,854 German records;
- how many `absent or not identified` Brand Products will prove to be genuinely new content after human review;
- how many `pack requirement unavailable` records will resolve to existing versus missing packs after improved enrichment;
- the final authoring workload for non-conventional medicines;
- calibrated probabilities of correctness for every confidence band;
- that human review can be eliminated.

The projected distinct-product worklists should therefore be treated as **planning estimates**, while the pack-record routing percentages have the strongest direct relationship to the incoming source population.

---

# 31. Recommended next phase

The next phase should focus on building and validating the onboarding capability rather than extending one-off analysis scripts.

Recommended sequence:

1. freeze the canonical formulary schema and field-level provenance model;
2. productionise BfArM -> AMIce -> Festbeträge/medizinfuchs enrichment;
3. measure how much of the current pack-evidence-unavailable population becomes assessable;
4. implement terminology translation/normalisation as a reusable service;
5. integrate the existing Med Knowledge retrieval/compatibility pipeline against the canonical artefact;
6. define confidence bands and Apollo work-package schemas;
7. demonstrate end-to-end creation of Generic Product, Brand Product and pack worklists with packs collapsed under their parent product;
8. measure reviewer effort by route: automatic audit, single-candidate confirmation, multi-candidate selection, alignment, new authoring;
9. feed reviewer decisions back into retrieval, normalisation and policy;
10. design the separate non-conventional route.

---

# 32. Final conclusion

FDB should build an **international formulary onboarding capability**, with Germany as the first implementation.

The product starts with the external market's source formulary, enriches and normalises it into a canonical evidence-backed medication-and-pack artefact, then uses that artefact to maximise Med Knowledge reuse and to pre-populate the residual coverage work in Apollo.

For conventional German medicines, the current evidence indicates that approximately **70.77% of incoming pack records can have their existing Generic Product foundation established automatically**. Existing Brand Product content can be identified for a substantial subset of those records. The remaining work is not one homogeneous authoring backlog: it includes candidate confirmation, alignment, genuine product gaps, pack gaps and cases where better source evidence is needed.

The key value of the proposed capability is therefore twofold:

1. **avoid authoring content that already exists in Med Knowledge**; and
2. **make the remaining human work materially easier by supplying ranked candidates, pre-populated Apollo fields, complete pack context and auditable source evidence.**

That creates a scalable pattern for Germany and a reusable foundation for future international formulary onboarding.
