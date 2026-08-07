# Executive summary: International Formulary Onboarding — Germany first implementation

## Executive summary

FDB needs a **reusable international formulary onboarding capability**, with Germany as the first implementation. The capability should ingest an external formulary, enrich, translate and normalise the medication and pack metadata needed for safe matching, identify which content already exists in FDB Med Knowledge, and pass only the remaining delta to Apollo for human confirmation, alignment or authoring.

For Germany, the input is a **pack-level formulary**: each PZN represents a marketed pack presentation. The onboarding workflow starts from the BfArM reference DSV files, resolves them into an initial PZN-level record, enriches the record from authoritative and corroborating German sources, and retains the evidence used to derive each value. AMIce supplies the regulatory and clinical product evidence; its URL is retained for validation and audit. Festbeträge can contribute pack quantity/grouping evidence where available, while medizinfuchs.de is used to identify and reconcile the commercial pack information associated with the AMIce product-level record. Medication metadata such as ingredient, strength, dose form, route, units and release characteristics is then translated and normalised using appropriate pharmaceutical and medical reference terminologies.

The core principle is:

> **Enrich once, then use the same evidence both to maximise Med Knowledge reuse and to pre-populate the Apollo work needed to close the remaining coverage gap.**

The resulting artefact is therefore more than a mapping input. It is an evidence-backed representation of the external formulary that supports automated Med Knowledge reuse, graded candidate review, Apollo field population and clinical audit.

---

## Executive takeaways

- **Germany is the first implementation of a reusable international formulary onboarding capability**, not a one-off German matcher.
- The German source is **pack-level**. Each PZN must ultimately be placed into the appropriate Med Knowledge hierarchy: Generic Product, Brand Product where relevant, and pack presentation.
- For conventional medicines, **70.77% of incoming PZN records can be linked automatically to an existing Med Knowledge Generic Product with high confidence**. A further **22.47%** are routed to human review with candidate information available, while **6.76%** have no sufficiently confident Generic Product identified.
- Projecting the validated conventional-medicine assessment across the estimated **71,800 conventional German pack records** suggests that around **35,068 distinct Generic Product worklist entities** can reuse an existing Generic Product foundation rather than being created from scratch.
- Within that automatically mapped population, around **14,671 existing Brand Products** are projected to be identified and reused where appropriate.
- Pack reuse is lower and much more dependent on source enrichment. Under a deliberately conservative rule, around **715 exact required pack presentations** are directly reusable; around **8,498** appear genuinely missing; around **2,594** have potentially reusable equivalent content elsewhere; and around **38,826** could not yet be assessed because the required pack evidence was incomplete.
- The remaining work should not be treated as one homogeneous authoring backlog. The onboarding engine should turn it into **graded Apollo work packages**: confirm a strong candidate, choose from a bounded shortlist, align equivalent content, resolve an evidence issue, or author genuinely missing Generic Product, Brand Product or pack content.
- Apollo should receive **pre-populated fields, product hierarchy, pack details, confidence, candidate Med Knowledge concepts and source evidence including the AMIce URL**, rather than a blank authoring task.
- The full German source contains approximately **108,854 pack records**. Roughly **34% are homoeopathic or otherwise non-conventional** and require a separate onboarding and matching route; the conventional-medicine projections below should not be mechanically treated as the expected workload for that population.

> **Planning note:** the distinct Generic Product and Brand Product figures are projected worklist entities derived from the assessment, not final counts of unique Med Knowledge catalogue concepts.

---

## What needs to be built

The recommended development is an **International Formulary Onboarding and Coverage Engine with an Apollo bridge**.

```mermaid
flowchart LR
    A["1. BfArM reference DSV files"]
    B["2. Resolve DSV relationships and construct initial PZN record"]
    C["3. AMIce enrichment via Playwright: regulatory and clinical evidence"]
    D["4. Festbeträge: pack quantity or grouping evidence where available"]
    E["5. medizinfuchs.de: identify and reconcile commercial pack information for the AMIce product"]
    F["6. Translate and normalise metadata: ingredient, strength, form, route, units, release"]
    G["7. Canonical enriched formulary artefact: source values, canonical values, manufacturer, pack, provenance"]
    H["8. Med Knowledge candidate retrieval: Generic Product, Brand Product and pack"]
    I["9. Compatibility and confidence assessment"]
    J{"10. Coverage decision"}
    K["Reuse existing Med Knowledge"]
    L["Apollo review: confirm, align or select candidate"]
    M["Apollo authoring: create missing hierarchy"]
    N["Complete onboarded formulary coverage"]

    A --> B
    B --> C
    B --> D
    C --> E
    D --> E
    C --> F
    E --> F
    F --> G
    G --> H
    H --> I
    I --> J
    J -->|High-confidence existing content| K
    J -->|Candidate content found| L
    J -->|No suitable existing content| M
    K --> N
    L --> N
    M --> N
```

The important design choice is that **Med Knowledge matching and Apollo authoring consume the same enriched record**. Source investigation should happen once and then be reused throughout matching, review, authoring and audit.

---

## How the German formulary is enriched

### 1. Build the initial PZN-level record from BfArM reference data

The BfArM reference DSV files provide medicinal-product, pharmaceutical-product and substance reference data. The onboarding engine resolves those relationships to construct an initial PZN-level source record rather than assuming all required fields already exist on one source row.

### 2. Enrich the product through AMIce

AMIce supplies product-level regulatory and clinical evidence. Exact-PZN lookup should be attempted first. The URL used to derive the clinical information is retained in the enriched record, giving content and clinical reviewers a direct route back to the German source for validation and audit.

### 3. Establish the pack presentation

Pack information may require more than one source:

- **Festbeträge** can contribute expected pack quantity or grouping evidence where it can be interpreted safely.
- **medizinfuchs.de** is used to identify and reconcile the commercial pack information associated with the AMIce product-level record.

This completes the enriched PZN-level pack representation rather than leaving a clinically enriched product with an unresolved commercial presentation.

### 4. Translate and normalise the medication metadata

The enriched artefact should retain the original German value alongside a canonical representation for fields such as:

- ingredient and ingredient relationships;
- strength, numerator and denominator;
- dose form;
- route;
- release characteristics;
- units;
- manufacturer or marketing information;
- pack quantity and presentation;
- source provenance and confidence.

Appropriate pharmaceutical and medical terminology resources should be used by field — for example EDQM, UCUM, UMLS and other curated reference terminologies — rather than relying on one vocabulary for everything.

---

## How a German pack is placed into the Med Knowledge hierarchy

A PZN may represent either a generic/unbranded presentation or a branded presentation. The route therefore depends on the source product type.

```mermaid
flowchart TD
    A["German PZN pack"]
    B{"Source product type"}
    C["Generic or unbranded presentation"]
    D["Branded presentation"]
    E{"Generic Product candidate accepted?"}
    F{"Generic Product candidate accepted?"}
    G["Assess required Generic Product pack"]
    H{"Brand Product candidate accepted?"}
    I["Assess required Brand Product pack"]
    J["Apollo Generic Product confirmation or authoring"]
    K["Apollo Brand Product confirmation, alignment or authoring"]
    L["Pack outcome: present, missing, equivalent, review or evidence required"]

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

A successful Generic Product placement can therefore save product-authoring work even where the Brand Product or pack still requires human action.

---

## What the Germany assessment indicates about onboarding efficiency

The conventional-medicine assessment provides evidence for how much manual onboarding can be avoided or simplified.

For the estimated **71,800 conventional German PZN records**:

| Generic Product routing outcome | Share of incoming PZN records | Approx. PZN records | Operational meaning |
|---|---:|---:|---|
| Existing Generic Product identified automatically | **70.77%** | **~50,813** | Existing Generic Product foundation can be reused without human product identification |
| Candidate route requiring human confirmation | **22.47%** | **~16,133** | Matching has narrowed the task to review rather than greenfield search |
| No sufficiently confident Generic Product identified | **6.76%** | **~4,854** | Most substantial Generic Product investigation or authoring route |

The 70.77% figure is a **Generic Product linking result measured across incoming PZN records**; it is not a pack-match rate. The enriched evidence is then used to continue the hierarchy through Brand Product and pack coverage.

Within the accepted automatic-link population, an existing Brand Product was identified for **41.37%** of records. Expressed against the whole conventional PZN population, approximately **29.28%** have both an accepted Generic Product foundation and an identified existing Brand Product.

---

## What Med Knowledge reuse buys us

The most useful planning view is hierarchical: how much existing product content can be reused, and what pack work remains underneath it?

### Generic Product reuse and associated pack work

| Generic Product outcome | Estimated distinct worklist entities | % of projected Generic Product entities | Associated packs | Packs already present | Packs needing human work | Operational implication |
|---|---:|---:|---:|---:|---:|---|
| Existing Generic Product — **all required packs present** | **~268** | **0.54%** | ~268 | **268** | 0 | Product and required packs reusable; no further authoring |
| Existing Generic Product — **some required packs present** | **~447** | **0.89%** | ~1,252 | **447** | **805 (64.3%)** | Product reusable; remaining packs need confirmation or authoring |
| Existing Generic Product — **confirmed pack gaps** | **~5,904** | **11.81%** | ~6,709 | 0 | **6,709 (100%)** | Product reusable; pack identification or authoring required |
| Existing Generic Product — **equivalent / review / mixed pack outcomes** | **~3,132** | **6.27%** | ~5,189 | Not counted as automatic reuse | **~5,189** | Product reusable; alignment, confirmation or mixed pack work remains |
| Existing Generic Product — **pack requirement not yet established** | **~25,317** | **50.65%** | ~37,573 | Not counted as automatic reuse | **~37,573** | Product reusable; better pack evidence is required before the delta can be determined |
| Generic Product **not automatically resolved** | **~14,915** | **29.84%** | ~20,987 | Not counted as automatic reuse | **~20,987** | Human Generic Product identification, confirmation or addition required first |
| **Total** | **~49,983** | **100%** | **71,800 source PZN records are the projection basis** | — | — | |

Approximately **35,068 Generic Product worklist entities** sit within the automatic-link population, meaning their Generic Product foundation is reused rather than created from scratch.

### Brand Product reuse and associated pack work

| Brand Product outcome | Estimated distinct worklist entities | % of projected Brand Product entities | Associated packs | Packs already present | Packs needing human work | Operational implication |
|---|---:|---:|---:|---:|---:|---|
| Existing Brand Product — **all required packs present** | **~447** | **1.12%** | ~447 | **447** | 0 | Brand Product and required pack reusable |
| Existing Brand Product — **some required packs present** | **~268** | **0.67%** | ~716 | **268** | **447 (62.5%)** | Brand Product reusable; remaining packs need work |
| Existing Brand Product — **confirmed pack gaps** | **~537** | **1.34%** | ~537 | 0 | **537 (100%)** | Brand Product reusable; pack identification or authoring required |
| Existing Brand Product — **equivalent pack / pack review** | **~358** | **0.89%** | ~358 | Not counted as automatic reuse | **~358** | Brand Product reusable; alignment or confirmation required |
| Existing Brand Product — **pack requirement not yet established** | **~13,061** | **32.59%** | ~18,965 | Not counted as automatic reuse | **~18,965** | Brand Product reusable; pack evidence still required |
| Brand Product **absent or not identified** | **~24,691** | **61.61%** | ~28,985 | Not counted as automatic reuse | **~28,985** | Human Brand Product identification or authoring, followed by pack completion |
| Brand Product **ambiguous** | **~716** | **1.79%** | ~805 | Not counted as automatic reuse | **~805** | Human Brand Product alignment before pack decision |
| **Total** | **~40,078** | **100%** | **~50,813 associated PZN records** | — | — | |

Approximately **14,671 existing Brand Products** are projected to be identified within the automatically mapped population. They do not need to be authored as new Brand Products, although their associated German packs may still need confirmation, alignment or creation.

### Pack roll-up beneath automatically mapped Generic Products

| Pack outcome | Estimated conventional pack presentations | Operational implication |
|---|---:|---|
| Exact required pack already present | **~715** | Reuse; no pack authoring |
| Required pack confirmed missing | **~8,498** | Strong pack identification / authoring candidate |
| Equivalent pack exists elsewhere | **~2,594** | Review reuse, alignment or re-parenting before authoring |
| Pack requires review | **~179** | Human confirmation |
| Pack requirement not yet established | **~38,826** | Further enrichment / evidence required before deciding whether authoring is needed |
| **Total beneath automatically mapped Generic Products** | **~50,812** | |

The pack-evidence gap is particularly important. It is **not evidence that Med Knowledge lacks 38,826 packs**. It shows that the assessment could not establish the required German pack presentation reliably. The production enrichment flow is intended to reduce this uncertainty before Apollo receives the residual work.

---

## How Apollo closes the remaining delta

The onboarding engine should create **structured work packages** rather than disconnected product or pack tasks.

```text
Generic Product work package
└── Brand Product work package(s), where relevant
    └── Required German pack presentation(s)
```

Each package should contain the source values, canonical values, proposed Med Knowledge candidates, confidence, known compatibility issues, manufacturer and pack information, and evidence links.

### Typical work package routes

| Route | What Apollo receives | Human action |
|---|---|---|
| **Strong existing candidate** | Pre-populated source fields + one likely Med Knowledge candidate + evidence | Confirm or reject |
| **Several plausible candidates** | Ranked bounded candidate list + differences + evidence | Select or align correct concept |
| **Existing product, pack gap** | Confirmed parent product + required German pack details | Identify existing pack or author missing pack |
| **Equivalent content elsewhere** | Candidate equivalent pack/product + hierarchy difference | Reuse, align or re-parent where valid |
| **Evidence gap** | Known product hierarchy + missing/uncertain pack evidence + source links | Resolve evidence before authoring decision |
| **No suitable existing content** | Fully enriched source record + required hierarchy + provenance | Author genuinely missing Generic Product, Brand Product and/or pack |

This is where the graded confidence model creates additional value: **human work starts from the best evidence and candidates already found**, rather than from a blank Apollo record.

---

## Scope of the first implementation

The wider German source contains approximately **108,854 pack records**. Roughly **34% are homoeopathic or otherwise non-conventional** and should follow a separate onboarding and matching route rather than being treated as failed conventional matches.

The validated planning model therefore applies primarily to the approximately **71,800 conventional pack records**. A mechanical application of conventional rates to all 108,854 records may be useful as a sensitivity scenario, but should not be presented as the expected full-formulary workload.

---

## Recommended development

Build a reusable **International Formulary Onboarding and Coverage Engine**, with Germany as the first implementation, comprising:

1. source-specific formulary ingestion;
2. regulatory and clinical enrichment;
3. pack identification and reconciliation;
4. terminology translation and normalisation;
5. canonical evidence-backed formulary storage;
6. Med Knowledge candidate retrieval across Generic Product, Brand Product and pack evidence;
7. deterministic compatibility checks and graded confidence;
8. selective LLM candidate comparison where it adds value;
9. policy-driven automatic reuse, review and authoring routes;
10. an Apollo bridge that creates pre-populated, auditable product-and-pack work packages;
11. reviewer feedback capture to improve future onboarding.

The value is not only the content that can be linked automatically. The capability also reduces the effort of the residual workload by delivering **bounded candidates, structured evidence, pre-populated fields and traceable source provenance** for human review and authoring.
