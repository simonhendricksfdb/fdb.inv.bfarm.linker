# Executive summary: German medicine-to-Med Knowledge matching

## Executive summary

This assessment shows that the strongest operating model is a **layered matching approach** rather than an LLM-first process. Deterministic enrichment establishes the German product, deterministic and vector retrieval maximise candidate recall, deterministic checks assess equivalence, and constrained LLM selection is used only where it adds measurable value.

### Headline findings

- Approximately **34% of the wider source population** should first be routed separately as homoeopathic or other non-conventional products.
- Across the estimated **71,800 conventional products**, the final approach routes **70.77%** to automatic linking, **6.76%** to a confident no-link decision and **22.47%** to human review.
- Of the final automatic links, **61.35% do not require LLM selection** and **38.65% do**.
- Selective LLM use is expected to avoid around **1,600 LLM calls**, **7.0 million tokens** and **$13 per full run** compared with applying the LLM after the scope gate alone, while improving determinism, reproducibility and auditability.
- At full-population scale, the approach is projected to increase confirmed automatic links from around **33,400 to 47,900** and reduce products requiring review from around **27,500 to 16,100**.


## TL;DR

- **Objective:** Determine whether Germany’s national formulary of approximately **108,900 marketable medicines** can be linked safely and efficiently to FDB Med Knowledge concepts.
- **Source preparation:** Start with the BfArM DSV formulary, enrich it using AMIce regulatory product information, and create a structured English medicine artefact covering ingredients, pharmaceutical forms, routes, strengths and units. The normalisation approach draws on recognised terminology sources including **WHO INN, EDQM Standard Terms, UCUM, WHO ATC and UMLS**.
- **Scope:** Approximately **34%** of products—mainly homoeopathic and other non-conventional medicines—should be identified and excluded before conventional Med Knowledge mapping because equivalent Med Knowledge concepts and associated drug decision-support coverage are limited.
- **Matching approach:** Use deterministic rules to retrieve and score candidates by ingredient set, strength, form, route, release characteristics, presentation and normalised product text. Add vector retrieval where terminology or representation differs, then use deterministic compatibility checks and a constrained LLM only where no clear winner remains, followed by a safety gate. The deterministic baseline incorporates findings from earlier GenAI-assisted investigation as explicit, reproducible rules.
- **Viability and benefit:** Across the estimated **71,800 conventional medicines**, the final approach routes **70.77%** to automatic linking (**94.21% precision; 89.97% F1**), **6.76%** to confident no-link decisions (**100% observed correct in the validated no-link set**) and **22.47%** to graded human review. Compared with the deterministic baseline, confirmed automatic links rise from approximately **33,400 to 47,900**, while review falls from approximately **27,500 to 16,100**.
- **Cost and operating model:** A full single-pass run is estimated at approximately **$262 in model costs**, excluding infrastructure, orchestration and human review. Additional AI evaluation or second-pass checking could increase model usage by around **2–3 times or more**; this is a planning assumption, not a measured result. In production, each fortnightly DSV release should normally be **delta-processed**, with only new or changed products re-enriched and re-matched. The next step is a controlled production-scale run to confirm change detection, operational reliability, review effort and true end-to-end cost.

> **Interpretation note:** The 100% no-link result is based on a relatively small validated no-link set and should not be treated as proof of perfect production performance.


---

## Purpose

This work assessed how German PZN-level medicine records could be linked to the most appropriate FDB Med Knowledge concept.

The evaluation used **2,360 independently assessed products**. The figures below are scaled to the wider source population of approximately **108,854 products** for planning purposes.

> The assessment set was purposefully constructed to be statistically representative of the wider German formulary across key characteristics, including pharmaceutical form, product type, single- and multi-ingredient products, parenteral products, and complex strength and presentation patterns. The scaled figures can therefore be used as estimates for the approximately 108,854-product population, subject to normal sampling uncertainty and the assumption that the wider source population has not materially changed.

---

## The matching does not start from raw German product names

Before matching begins, the German formulary is enriched and converted into a structured English representation.

This preparation stage uses **no GenAI**. It combines:

- BfArM DSV product, pharmaceutical-product and substance data;
- AMIce regulatory evidence, searched first by exact PZN;
- labelled product-name fallback where exact-PZN evidence is unavailable;
- deterministic German-to-English lookups for ingredients, dose forms and routes;
- deterministic strength and unit normalisation;
- supplementary pack-level and grouping evidence from the Festbeträge PDF, available for roughly one-third of products and used only where quantity and unit can be interpreted safely.

For every product in the enriched German list, the record also retains hyperlinks to the underlying AMIce source documents—principally the German SmPC-equivalent regulatory product information from which most of the enrichment is derived. These links give the clinical team direct access to the source evidence for clinical review, traceability and audit assurance.

```mermaid
flowchart LR
    A["German PZN source data"] --> B["BfArM DSV normalisation"]
    B --> C["AMIce enrichment<br/>exact PZN first"]
    B --> P["Festbeträge PDF<br/>pack-level context for ~1/3 of products"]
    C --> D["German-to-English lookups<br/>ingredient · form · route"]
    P --> D
    D --> E["Strength and unit normalisation"]
    E --> F["Structured English<br/>source representation"]
    F --> G["Med Knowledge matching"]
```

AMIce enrichment currently relies partly on **Playwright-driven web extraction**. This provides useful regulatory evidence, but it is potentially brittle: changes to the website, page structure or access behaviour could disrupt the process. It should be treated as an operational dependency requiring monitoring, caching and a fallback plan.

Festbeträge is a separate **PDF source** used to add pack-level context for the subset of products it covers—approximately one-third of the population. It can support comparison of pack quantity and unit where these can be interpreted reliably; otherwise it is retained as contextual evidence rather than used as a deterministic matching rule.

---

## Three matching approaches were compared

### 1. Deterministic baseline

Deterministic retrieval creates a bounded candidate list. Explicit compatibility checks and scoring then compare ingredient, strength, form, route and presentation before the decision policy assigns an automatic link, no-link or review outcome.

### 2. Hybrid retrieval

Vector retrieval is added alongside deterministic retrieval to improve candidate recall. The combined candidate list is still evaluated using the same deterministic compatibility checks and scoring rules.

### 3. Hybrid retrieval + selective LLM selection

The same hybrid retrieval process creates the bounded candidate list. Deterministic compatibility checks and scoring identify a narrow, high-confidence subset that can bypass the LLM. All remaining cases proceed to constrained LLM selection or abstention.

The initial bypass rule is:

> **Hybrid overall score ≥0.90**

Applied to the final validated automatic-link route, this rule contributed a further **2.21% of conventional products**, equivalent to **3.13% of final automatic links**, without requiring LLM selection. All 11 qualifying validation records held the accepted GCN (**100% observed precision**). This remains a candidate production rule and should be validated on a larger held-out sample before being treated as a permanent threshold.

```mermaid
%%{init: {
  "themeVariables": {
    "fontSize": "18px"
  },
  "flowchart": {
    "htmlLabels": true,
    "nodeSpacing": 35,
    "rankSpacing": 45
  }
}}%%
flowchart LR
    A["<b>Structured English<br/>German product</b>"]

    subgraph L1["<b>APPROACH 1<br/>DETERMINISTIC BASELINE</b>"]
        direction TB
        B1["Deterministic retrieval"]
        B2["Bounded candidate list"]
        B3["Deterministic compatibility checks<br/>and scoring"]
        B4{"Decision policy"}
        B5["Automatic-link route<br/><b>Coverage: 53.7%</b><br/>Quality: <b>F1 71%</b>"]
        B6["No-link route<br/><b>Coverage: 8.0%</b><br/>Quality: <b>F1 14%</b>"]
        B7["Human review<br/><b>Coverage: 38.3%</b>"]

        B1 --> B2 --> B3 --> B4
        B4 -->|Supported| B5
        B4 -->|No suitable target| B6
        B4 -->|Uncertain| B7
    end

    subgraph L2["<b>APPROACH 2<br/>HYBRID RETRIEVAL</b>"]
        direction TB
        C1["Deterministic retrieval"]
        C2["Vector retrieval"]
        C3["Combined bounded candidate list"]
        C4["Same deterministic compatibility checks<br/>and scoring"]
        C5{"Decision policy"}
        C6["Automatic-link route<br/><b>Coverage: 56.0%</b><br/>Quality: <b>F1 73%</b>"]
        C7["No-link route<br/><b>Coverage: 4.5%</b><br/>Quality: <b>F1 13%</b>"]
        C8["Human review<br/><b>Coverage: 39.5%</b>"]

        C1 --> C3
        C2 --> C3
        C3 --> C4 --> C5
        C5 -->|Supported| C6
        C5 -->|No suitable target| C7
        C5 -->|Uncertain| C8
    end

    subgraph L3["<b>APPROACH 3<br/>HYBRID + SELECTIVE LLM + SAFETY GATE</b>"]
        direction TB
        D1["Deterministic retrieval"]
        D2["Vector retrieval"]
        D3["Combined bounded candidate list"]
        D4["Deterministic compatibility checks<br/>and scoring"]
        D5{"Hybrid overall score<br/><b>≥0.90?</b>"}
        D6["Automatic link<br/>without LLM selection"]
        D7["Constrained LLM selection<br/>or abstention"]
        D8["Safety gate"]
        D9{"Decision policy"}
        D10["Automatic-link route<br/><b>Coverage: 70.77%</b><br/>Quality: <b>F1 89.97%</b><br/><b>61.35%</b> without LLM selection<br/><b>38.65%</b> with LLM selection"]
        D11["Confident no-link<br/><b>Coverage: 6.76%</b><br/>Quality: <b>F1 100% observed*</b>"]
        D12["Human review<br/><b>Coverage: 22.47%</b>"]

        D1 --> D3
        D2 --> D3
        D3 --> D4 --> D5
        D5 -->|Yes| D6 --> D8
        D5 -->|No| D7 --> D8
        D8 --> D9
        D9 -->|Supported| D10
        D9 -->|No suitable target| D11
        D9 -->|Uncertain or complex| D12
    end

    A --> B1
    A --> C1
    A --> C2
    A --> D1
    A --> D2

    L1 ~~~ L2
    L2 ~~~ L3
```


The diagram separates **candidate retrieval** from **candidate selection**:

- deterministic retrieval establishes the baseline candidate set;
- vector retrieval broadens that candidate set;
- deterministic compatibility checks assess product-level equivalence;
- the existing stable-high route and the validated score-threshold route can produce links without LLM selection;
- the LLM is reserved for the remaining candidate-selection and abstention decisions;
- the safety gate and decision policy determine whether the result can be automated, declared a confident no-link or sent for human review.

Across final automatic links, **61.35% do not require LLM selection** and **38.65% do**. The non-LLM route covers **43.41% of conventional products**, with **94.27% precision**, **52.85% recall** and **67.73% F1**. Its lower F1 reflects deliberately narrower coverage rather than poor precision.

\*The 100% observed no-link result is based on a relatively small manually validated genuine no-link set.

A **confirmed automatic link** means that manual validation agreed the chosen Med Knowledge concept was correct and safe to use without further review.

---


## First separate products outside the conventional matching scope

Approximately **34%** of the evaluated population was classified as `OUT_OF_SCOPE_NON_CONVENTIONAL`. Manual review showed that this group was overwhelmingly homoeopathic, with a small number of anthroposophic or other non-conventional products.

```mermaid
flowchart LR
    A["Wider source population<br/><b>~108,854 products</b>"] --> B{"Scope gate"}
    B -->|Out of scope| C["Exclude or route separately<br/><b>~37,000 · 34%</b><br/>mainly homoeopathic"]
    B -->|In scope| D["Conventional medicines<br/><b>~71,800 · 66%</b>"]
```

The operational flow starts with the whole population, but matching performance is assessed on the in-scope conventional medicines. Approximately 34% of products are expected to be routed separately before conventional matching.

---

## What each approach delivers for conventional medicines

The evaluation considers two decision types:

1. **Confident automatic links** — a suitable Med Knowledge concept can be assigned automatically.
2. **Confident no-link decisions** — the system can conclude that no suitable Med Knowledge concept is present.

Anything that cannot be resolved safely is routed to human review.

### Confident automatic links

| Measure | Deterministic | Hybrid retrieval | Hybrid + LLM + safety gate |
|---|---:|---:|---:|
| **Confirmed automatic links** | **46.5%** | **48.9%** | **66.7%** |
| **Automatic-link F1** | **71%** | **73%** | **90%** |

**Confirmed automatic links** shows the proportion of conventional medicines that could be linked correctly without further review.

**F1** is a single quality measure balancing how often automatic links are correct with how many genuinely automatable links the system finds.

No wrong retained automatic links were observed in the validation sample after applying the safety gate. This is an observed validation result, not proof of a zero production error rate.

### Confident no-link decisions

| Measure | Deterministic | Hybrid retrieval | Hybrid + LLM + safety gate |
|---|---:|---:|---:|
| **Confirmed no-link decisions** | **1.1%** | **0.7%** | **6.8%** |
| **No-link F1** | **14%** | **13%** | **100% observed** |

The deterministic and hybrid approaches were poor at distinguishing a genuine absence from Med Knowledge from an unresolved or weakly matched case.

The final approach was much better at making explicit no-link decisions. However, the **100% observed** no-link result is based on a relatively small number of manually confirmed genuine no-link cases and should not be interpreted as proven perfect production performance.

All remaining conventional products are routed to human review: **38.3%** for the deterministic approach, **39.5%** for hybrid retrieval and **22.47%** for the final safety-gated approach.

## Indicative AI processing and cost

### Vector candidate retrieval

The Med Knowledge index contains approximately **78,981 concepts** and uses `text-embedding-3-large`.

Planning estimates from the architecture work are:

- **8–32 million tokens** to build the Med Knowledge vector index;
- **8–16 million tokens** to embed approximately 108,854 German product queries;
- **16–48 million embedding tokens** for an initial full processing cycle, with a central estimate near **24 million**.

The index can normally be reused and refreshed incrementally. At a public list price of **$0.13 per million embedding tokens**, the initial full embedding cycle is estimated at approximately **$2–$6**, with a central estimate of about **$3**. Subsequent runs should cost less where the index is reused and only new or changed products are embedded; Azure pricing and infrastructure costs may differ.

### LLM candidate selection

Gemini 2.5 Pro was the model used in the evaluation and is therefore the basis for the token and cost estimates below. The architecture is model-neutral, but any replacement model would require revalidation of selection quality, abstention behaviour and safety-gate performance.

The larger representative experiment used:

- 6.24 million input tokens;
- 0.47 million output tokens;
- approximately 6.71 million tokens across 1,530 LLM-reviewed records.

At indicative Gemini 2.5 Pro rates of **$1.25 per million input tokens** and **$10 per million output tokens**, that experiment cost approximately **$12.50**, or **$0.0082 per LLM-reviewed product**.

The validated processing split shows that **61.35% of final automatic links do not require LLM selection**, while **38.65% do**. The non-LLM share comprises:

- **58.22% of final automatic links** from the retained stable-high route; and
- a further **3.13% of final automatic links** from the hybrid-score ≥0.90 bypass.

These percentages describe the processing route for **final automatic links only**. They should not be applied directly to the whole conventional population to estimate LLM usage, because the LLM is also used for cases that ultimately become confident no-links or human-review decisions.

For token and cost planning, the relevant denominator is therefore the subset of products that actually passes through LLM candidate selection. The representative experiment averaged approximately **4,077 input tokens** and **307 output tokens** per LLM-reviewed product, or about **4,384 tokens in total**.

The new score-threshold bypass represents **2.21% of conventional products**. Applied at the estimated wider-population scale, this is approximately **1,600 products per run** that could avoid an LLM call in addition to the existing stable-high route.

| Planning scenario | Approximate products sent to Gemini | Estimated input tokens | Estimated output tokens | Indicative cost per wider-population run |
|---|---:|---:|---:|---:|
| Existing routing before an upstream scope gate | ~70,600 | ~287.8m | ~21.7m | **~$575** |
| Scope gate applied before matching | ~33,600 | ~137.0m | ~10.3m | **~$275** |
| Scope gate plus validated score-threshold bypass | ~32,000 | ~130.5m | ~9.8m | **~$262** |

The final row is the current best estimate of the recurring LLM workload: approximately **32,000 products**, **140.3 million total tokens** and **$262 per full wider-population run**. It reflects only the subset expected to pass through LLM candidate selection after both the upstream scope gate and the validated score-threshold bypass. It does not assume that all conventional products, or all final automatic links, receive an LLM call.

The estimated reduction from the score-threshold bypass is approximately **1,600 LLM calls**, **7.0 million tokens** and **$13 per full run** relative to applying the scope gate alone. This is not only a cost optimisation: every case removed from LLM selection is resolved through an explicit, reproducible rule, increasing determinism, auditability and consistency between runs.

In practical terms, the selective-LLM design therefore provides three linked benefits:

- **lower recurring AI usage** — fewer LLM calls, tokens and model charges;
- **greater determinism** — more links are produced by fixed retrieval, scoring and threshold rules rather than probabilistic model selection;
- **better operational control** — deterministic decisions are easier to reproduce, explain, test and monitor for change.

Production savings and the observed quality of the bypass should be reconfirmed after the rule is validated on a larger held-out sample and applied to the full operational population.

These figures assume similar prompts and token use per product. They exclude hosting, storage, retries, orchestration, human review and any second-pass AI evaluation.

---

## Recommended operating model

The recommended method maximises deterministic, reproducible processing while reserving the LLM for cases where it adds selection value.

```mermaid
%%{init: {
  "themeVariables": {
    "fontSize": "18px"
  },
  "flowchart": {
    "htmlLabels": true,
    "nodeSpacing": 35,
    "rankSpacing": 45
  }
}}%%
flowchart LR
    A["German source feeds"] --> B["Deterministic enrichment<br/>and English normalisation"]
    B --> C{"Conventional<br/>product?"}
    C -->|No| D["Separate non-conventional route<br/><b>~34%</b>"]
    C -->|Yes| E["Deterministic retrieval"]
    C -->|Yes| F["Vector retrieval"]
    E --> G["Combined bounded<br/>candidate list"]
    F --> G
    G --> H["Deterministic compatibility<br/>checks and scoring"]
    H --> I{"Existing stable-high route<br/>or hybrid score ≥0.90?"}
    I -->|Yes| J["Automatic link<br/>without LLM selection<br/><b>43.41% of conventional products</b><br/><b>61.35% of final automatic links</b><br/>Precision: <b>94.27%</b><br/>F1: <b>67.73%</b>"]
    I -->|No| K["Constrained LLM selection<br/>or abstention"]
    J --> L["Safety gate"]
    K --> L
    L --> M{"Decision policy"}
    M -->|Supported| N["Automatic-link route<br/><b>Coverage: 70.77%</b><br/>Quality: <b>F1 89.97%</b><br/><b>61.35%</b> without LLM selection<br/><b>38.65%</b> with LLM selection"]
    M -->|No suitable target| O["Confident no-link<br/><b>Coverage: 6.76%</b><br/>Quality: <b>F1 100% observed*</b>"]
    M -->|Uncertain or complex| P["Human review<br/><b>Coverage: 22.47%</b>"]
```

The final routing outcomes total **100.00%** of conventional products: **70.77% automatic links**, **6.76% confident no-link decisions** and **22.47% human review**.

Within the final automatic-link route:

- **61.35%** of automatic links do not require LLM selection, equivalent to **43.41% of conventional products**;
- **38.65%** of automatic links require LLM selection, equivalent to **27.35% of conventional products**;
- the complete automatic-link route achieves **89.97% F1**;
- the non-LLM subset achieves **94.27% precision**, **52.85% recall** and **67.73% F1**.

The non-LLM subset consists of two components:

| Non-LLM component | % of conventional products | % of final automatic links | Observed precision |
|---|---:|---:|---:|
| Retained stable-high route | **41.20%** | **58.22%** | **93.97%** |
| Hybrid score ≥0.90 bypass | **2.21%** | **3.13%** | **100% observed** |
| **All links without LLM selection** | **43.41%** | **61.35%** | **94.27%** |

The score-threshold result is based on 11 final automatic-link records in the validation sample. It should therefore be treated as promising evidence for a narrow bypass rule, not as proof of perfect production performance.

### Safety gate detail

```mermaid
flowchart LR
    A["Proposed automatic link"] --> B{"Higher-risk or<br/>complex source?"}
    B -->|No| C["Continue to<br/>decision policy"]
    B -->|Yes| D["Human review"]
    E1["Multiple strengths,<br/>forms or routes"] --> E["Risk signals"]
    E2["Release mismatch"] --> E
    E3["Multipart product"] --> E
    E4["Parenteral or<br/>intraocular presentation"] --> E
    E --> B
```

In validation, the safety gate intercepted **all observed wrong retained links** while retaining approximately **89.5% of genuinely automatable links**. This is an observed validation result rather than a guarantee of zero production error.

The resulting operating principle is:

> Use deterministic and vector retrieval for all in-scope products; produce links without LLM selection where the retained stable-high route or a validated high-confidence score threshold supports this; reserve the LLM for the remaining selection and abstention decisions; and use the safety gate to divert complex or higher-risk results to review. This reduces token use and cost while increasing the proportion of decisions made through reproducible, auditable rules.
