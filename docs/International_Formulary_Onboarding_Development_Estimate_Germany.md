# International Formulary Onboarding — Development Estimate (Germany, first implementation)

> **Document status**
> Development estimation document to inform a business case for productionising the International Formulary Onboarding capability, with Germany as the first market. It is derived from the validated Germany Proof of Concept (POC) in this repository, the Executive Summary and Detailed Architecture documents, and a structured requirements-scoping exercise.
>
> The estimate is expressed in **developer-days** assuming **a pair of developers working with agentic coding assistance**. Figures are **planning estimates that incorporate explicit assumptions** (see §3). They are not a fixed-price quotation.

---

## 1. Purpose and scope

FDB is deciding whether to fund the production build of a reusable **International Formulary Onboarding and Coverage Engine**, with Germany as the first delivered market. This document estimates the development effort required.

**In scope**

- A reusable onboarding engine, with the country-specific work separated from the reusable core.
- Germany as the first market, end to end: BfArM ingestion → source enrichment → terminology normalisation → canonical artefact → Med Knowledge candidate retrieval and hybrid matching → graded confidence/policy routing → **a human review and authoring application** → push to Apollo via MCP.
- **Conventional medicines only.**
- An illustrative **marginal cost for a second market**.

**Out of scope (explicitly)**

- The **non-conventional / homoeopathic** onboarding route (~34% of the German source). Deferred to a separate, separately-costed phase of work.
- Any **Apollo-side** development. Apollo is treated purely as the import destination.
- Any **build of the Med Knowledge API/DB** or the **Apollo MCP-import endpoint** — these are FDB-provided prerequisites (see §10).
- **Non-developer effort** — clinical/terminology SME time, dedicated QA, project management. This is a material real cost (see §11) but, per the agreed unit, is **not** included in the developer-day figures.

---

## 2. Basis of estimate (method)

| Parameter | Basis |
|---|---|
| **Unit** | Developer-days. One developer-day = one developer, one working day, **with agentic coding assistance**. |
| **Team model** | Two collaborating developers (parallel work, **not strict pair-programming**) using agentic coding. The agentic-coding productivity uplift is **baked into the "Expected" column** (see A-1). Effort is measured as total person-days and is **independent of team structure**. |
| **Ranges** | Three-point per phase: **Low / Expected / High**. "Low" ≈ strong agentic leverage and few surprises; "High" ≈ closer to traditional throughput and/or dependency friction. |
| **POC posture** | The POC is treated as a **validated reference and specification, not reusable production code**. The estimate assumes a **production rebuild**, but applies a **lower contingency than a cold start** because the POC has de-risked the design and matching approach. |
| **Matching approach costed** | The **recommended hybrid**: deterministic compatibility + vector recall + selective constrained LLM comparison. A sensitivity note covers leaner/richer variants (§9). |
| **Structure** | Phased. Phases 1–6 form the core delivery; Phase 7 (ongoing-operations hardening) is **deferrable**. |

> **Why the "Expected" figures look lower than a traditional estimate.** They already assume agentic-coding throughput. A conventional (non-agentic) estimate for the same scope would be materially higher. The uplift is applied more aggressively to code-heavy work and less to design, clinical/terminology, integration and safety-testing work, which agentic tooling accelerates less.

---

## 3. Key decisions and assumptions (register)

These were settled during requirements scoping and are the foundation of the estimate. If any change, the estimate changes.

| # | Decision / assumption | Impact if wrong |
|---|---|---|
| **A-1** | Agentic-coding uplift is real and sustained; it is baked into "Expected". | Under-uplift pushes actuals toward the "High" column. |
| **A-2** | Reusable engine, Germany first; country logic isolated in adapter/enrichment layer. | Affects the second-market marginal (§8). |
| **A-3** | Conventional medicines only; non-conventional deferred. | Adding non-conventional is separate, additional scope. |
| **A-4** | Apollo is an import sink only; push via **MCP**; our side only. | If FDB must build the Apollo MCP-import endpoint, that is additional and separately owned. |
| **A-5** | **The tool owns human review and authoring** — feedback on automatic matches, confidence-scored candidate selection, and authoring of Apollo-bound fields for new products/packs. This is the largest workstream (Phase 5). | The single biggest driver; de-scoping tiers materially change the total. |
| **A-6** | Relational **system-of-record** with workflow state + append-only audit. | Central to Phases 1 and 5. |
| **A-7** | Med Knowledge accessed via a **live API/DB** provided by FDB. The **vector index remains a built/refreshed artefact** derived from Med Knowledge data (embeddings cannot be served live). | If no live MK access exists, Phase 4 must add an extract-and-load path (net change, roughly cost-neutral to slightly higher). |
| **A-8** | Deployment/orchestration stays on the **existing Orkes Conductor** platform. **Containerisation and CI/CD are net-new** (none exist today) and are built in Phase 1. | A different platform re-bases Phases 1, 2, 4, 7. |
| **A-9** | SSO/identity is **integrated, not built**; RBAC with reviewer / approver / admin roles; modest (low-double-digit) concurrent content users. | Higher concurrency or bespoke identity increases Phase 5. |
| **A-10** | **Pack-information sources are pluggable** (Q19a). A source dying is handled by a developer building a new adapter; **automated source discovery is excluded** from the baseline. | Automated discovery would be a materially larger, research-flavoured build. |
| **A-11** | **DSV files** arrive by email every 15 days and are **manually dropped** into a storage account. There is **no delta** — each drop requires **snapshot diffing** to derive added/changed/withdrawn PZNs. | Snapshot reconciliation and withdrawn-record handling are easy to under-scope; sits in Phase 2 (mechanism) and Phase 7 (operation). |
| **A-12** | **Festbeträge** are public PDFs published every 15 days. The POC parsed **pre-converted markdown**, so **automated PDF→structured extraction is net-new** and fragile to layout drift. | Costed in Phase 2 with elevated contingency. |
| **A-13** | Committed Orkes production credentials must be **rotated**; secret management added in Phase 1. | Security hygiene; small effort, real risk if skipped. |
| **A-14** | Costed with a **two-developer team: 1 senior (£330.93/day) + 1 software developer (£287.35/day)** (collaborating, not strict pair-programming), assuming a roughly **even (50/50) effort split** → **blended £309.14/developer-day** (see §6a). Development build cost only. | If the effort split shifts, the blended rate moves within £287.35–£330.93 (±~7%). Excludes non-dev roles (§12), infrastructure/hosting, LLM run-time and terminology licensing. |

---

## 4. What exists today (POC) versus what must be built

From a structural review of the repository (~50k lines of Python):

- **Production-shaped and tested (~11%, ~6,700 lines):** `bfarm_linker/` + `orchestration/` — BfArM DSV → **AMIce Playwright enrichment** → **deterministic classification** → enriched JSON/CSV, running as an **Orkes Conductor worker**. This is the only genuine end-to-end path today.
- **Research scripts (~80%, ~40k lines):** Med Knowledge candidate indexing, vector retrieval (ChromaDB + Azure embeddings), constrained-LLM rerank (Gemini via Orkes/Vertex), cohort analyses. **Validated as evidence, but not integrated, not tested, driven by loose output files.**
- **Documentation only (no code):** the canonical-artefact schema, coverage/policy routing, and the **Apollo bridge**.
- **Partial clients not wired into the runtime:** `medizinfuchs_client.py`, `shop_apotheke_client.py`, and Festbeträge parsing exist but are invoked only from pilot/analysis scripts.
- **Scaffolding gaps:** no CI, no container, no lint config, undeclared script dependencies, committed production secrets.

**Implication:** the AMIce enrichment path and the deterministic matching core are genuinely de-risked and partly reusable in shape; almost everything else is a build, and the review/authoring application is entirely net-new.

---

## 5. Phase estimates

Each phase is costed in developer-days (Low / Expected / High). Rationale notes what is credited to the POC and what is net-new.

### Phase 1 — Foundations
Canonical formulary schema freeze; relational system-of-record with workflow state model and append-only audit; repository hardening (CI/CD, containerisation, dependency hygiene, secret rotation).

| | Low | Expected | High |
|---|---:|---:|---:|
| Phase 1 | 25 | 35 | 55 |

- Canonical schema is documented but not implemented as a frozen, validated contract — real design work across source/clinical/commercial/evidence/matching/Apollo field groups.
- The system-of-record, workflow state machine and audit trail are net-new and underpin Phase 5.
- Containerisation and CI are net-new (A-8); secret rotation per A-13.

### Phase 2 — Germany source ingestion and enrichment *(elevated contingency)*
BfArM DSV resolution; **DSV manual-drop ingestion + snapshot-diff/change-detection** (A-11); AMIce enrichment hardened into the runtime; **pluggable pack-source adapter layer** (A-10) wiring medizinfuchs / shop-apotheke and future sources into runtime reconciliation; **Festbeträge PDF fetch + structured extraction** (A-12); resilience and caching.

| | Low | Expected | High |
|---|---:|---:|---:|
| Phase 2 | 40 | 55 | 85 |

- AMIce Playwright path and deterministic parsing are partly reusable in shape (credited) — but productionising, caching and resilience remain.
- DSV snapshot diffing (no delta feed) and withdrawn-record handling are net-new.
- The pluggable pack-source interface + moving reconciliation from pilot scripts into the runtime is net-new.
- Festbeträge PDF→structured extraction is net-new (POC used pre-converted markdown) and fragile — the main reason for elevated contingency, alongside three scraped sites with no APIs.

### Phase 3 — Terminology normalisation service
Integrate EDQM (dose form/route), UCUM (units), UMLS and curated references; build the **FDB mapping/curation layer**; retain original source values alongside canonical values.

| | Low | Expected | High |
|---|---:|---:|---:|
| Phase 3 | 28 | 40 | 65 |

- POC has inventory/template builders only — no unified normaliser.
- Genuine clinical-informatics complexity: salts/hydrates/active moiety, strength representation (concentration vs total dose, per-actuation, denominators), dose-form/route mapping. The architecture doc flags these as recurring hard cases.

### Phase 4 — Med Knowledge retrieval and hybrid matching
Live MK API/DB client + query-time snapshotting (A-7); deterministic compatibility engine (partly exists); vector index build/refresh as an Orkes task; selective constrained LLM comparison; graded confidence/policy routing.

| | Low | Expected | High |
|---|---:|---:|---:|
| Phase 4 | 42 | 60 | 95 |

- Deterministic checks (`matching.py`, `pack_matching.py`) are partly reusable (credited).
- Vector retrieval and LLM rerank exist only as evaluation scripts + an Orkes workflow — consolidation into production modules/tasks is net-new.
- MK live-access client depends on FDB providing suitable access (dependency D-2, §10).
- Policy/confidence routing (auto-reuse vs review vs no-link) is documented but not built.

### Phase 5 — Review and authoring application *(largest workstream)*
The tool's core human surface (A-5): feedback on automatically identified matches; presentation of confidence-scored Med Knowledge candidates for selection/alignment; authoring of Apollo-bound fields for new products and packs; work queue; inline source-evidence display (AMIce URL, pack sources, compatibility findings); SSO + RBAC (A-9); reviewer-feedback capture.

| | Low | Expected | High |
|---|---:|---:|---:|
| Phase 5 (tier b baseline) | 65 | 90 | 140 |

- Entirely net-new — the POC has no UI.
- Full-stack internal web application: backend API over the system-of-record, multiple route-specific screens, authoring forms with validation, audit capture, SSO integration.
- Optional **tier (c) ergonomics** — terminology pickers, side-by-side candidate diffing, bulk actions, assignment/collaboration — is itemised separately below and **not** in the baseline total.

| De-scopable increment | Low | Expected | High |
|---|---:|---:|---:|
| Phase 5c — clinical authoring ergonomics | 30 | 40 | 55 |

### Phase 6 — Apollo MCP bridge
Work-package/content schema mapping; MCP transport; validation; idempotency. **Our side only** (A-4).

| | Low | Expected | High |
|---|---:|---:|---:|
| Phase 6 | 18 | 25 | 40 |

- Documented design only today. Depends on the Apollo MCP-import contract existing (dependency D-1, §10).

### Phase 7 — Ongoing-operations hardening *(deferrable)*
15-day scheduled refresh cadence; operationalise DSV and Festbeträge change-detection; monitoring/alerting across the architecture's metric set; scraping-breakage detection and graceful degradation.

| | Low | Expected | High |
|---|---:|---:|---:|
| Phase 7 | 20 | 30 | 50 |

- Can be deferred if the first goal is a one-off initial German load; required for sustainable 15-day operation.

---

## 6. Summary

All figures in developer-days.

| Phase | Low | Expected | High |
|---|---:|---:|---:|
| 1 — Foundations | 25 | 35 | 55 |
| 2 — Germany ingestion & enrichment | 40 | 55 | 85 |
| 3 — Terminology normalisation | 28 | 40 | 65 |
| 4 — MK retrieval & hybrid matching | 42 | 60 | 95 |
| 5 — Review & authoring app (baseline) | 65 | 90 | 140 |
| 6 — Apollo MCP bridge | 18 | 25 | 40 |
| **Core delivery (Phases 1–6)** | **218** | **305** | **480** |
| 7 — Ongoing-ops hardening *(deferrable)* | 20 | 30 | 50 |
| **Core + ongoing-ops (1–7)** | **238** | **335** | **530** |
| *5c — authoring ergonomics (optional increment)* | *30* | *40* | *55* |
| **Full scope (1–7 + 5c)** | **268** | **375** | **585** |

### Elapsed-time view (two collaborating developers)

Developer-days are **total effort** (person-days), not calendar time, and are **independent of team structure** — they measure the work content, not how it is shared. Two developers working **largely in parallel and collaborating (not strict pair-programming)** achieve roughly **÷1.8 effective parallelism**; task dependencies within a phase and coordination/integration/review overhead prevent a full ÷2.

| Scenario | Expected dev-days | Approx. elapsed (two devs) |
|---|---:|---:|
| Core delivery (1–6) | 305 | ~8 months |
| Core + ongoing-ops (1–7) | 335 | ~9 months |
| Full scope (1–7 + 5c) | 375 | ~10 months |

*Elapsed = effort ÷ 1.8 ÷ ~21 working days/developer/month; assumes no extended dependency stalls. Strict pair-programming would lengthen this and raise effort (a "pairing tax") — parallel collaboration is assumed instead.*

---

## 6a. Indicative cost (blended day rate)

Costed at the FDB rate card with a **two-developer team (1 senior + 1 developer)** (A-14):

- Senior developer: **£330.93/day**
- Software developer: **£287.35/day**
- Even (50/50) effort split → **blended £309.14 per developer-day**

All figures GBP, **development build cost only**, indicative, rounded to the nearest pound; day rates taken as quoted (assumed exclusive of VAT). **Excludes** clinical/terminology SME, QA and PM effort (§12), infrastructure/hosting, LLM run-time (token) cost, and any terminology licensing.

### Cost by scenario

| Scenario | Low | Expected | High |
|---|---:|---:|---:|
| Core delivery (Phases 1–6) | £67,393 | **£94,288** | £148,387 |
| Core + ongoing-ops (1–7) | £73,575 | **£103,562** | £163,844 |
| Full scope (1–7 + 5c) | £82,850 | **£115,928** | £180,847 |

### Expected cost by phase

| Phase | Expected dev-days | Expected cost |
|---|---:|---:|
| 1 — Foundations | 35 | £10,820 |
| 2 — Germany ingestion & enrichment | 55 | £17,003 |
| 3 — Terminology normalisation | 40 | £12,366 |
| 4 — MK retrieval & hybrid matching | 60 | £18,548 |
| 5 — Review & authoring app (baseline) | 90 | £27,823 |
| 6 — Apollo MCP bridge | 25 | £7,729 |
| **Core delivery (1–6)** | **305** | **£94,288** |
| 7 — Ongoing-ops hardening *(deferrable)* | 30 | £9,274 |
| *5c — authoring ergonomics (optional)* | *40* | *£12,366* |

---

## 7. First-market split: reusable core vs Germany-specific

To show the reuse premium, the core-delivery Expected figure is apportioned by how country-agnostic each workstream is.

| Workstream | Nature | Approx. share of core Expected (305 dd) |
|---|---|---:|
| Foundations, canonical model, SoR/audit (P1) | Reusable core | ~35 |
| MK retrieval & hybrid matching (P4) | Reusable core | ~60 |
| Review & authoring app (P5) | Reusable core | ~90 |
| Apollo MCP bridge (P6) | Reusable core | ~25 |
| Terminology service (P3) | Mostly reusable core + per-market mappings | ~30 core / ~10 DE-specific |
| Germany ingestion & enrichment (P2) | **Germany-specific adapter** | ~55 |
| **Totals** | | **~240 reusable core / ~65 Germany-specific** |

Roughly **four-fifths of the first-market build is reusable** across future markets. The country-specific cost concentrates in ingestion/enrichment (P2) and a slice of terminology mappings (P3).

---

## 8. Second-market marginal cost (illustrative)

For a **generic comparable EU-style market**, reusing the canonical model, matching, policy, review/authoring application and Apollo bridge, the marginal build is dominated by a new source adapter + enrichment + market-specific terminology mappings.

| Component | Low | Expected | High |
|---|---:|---:|---:|
| New country source adapter + enrichment (pluggable pack sources) | 30 | 45 | 70 |
| Market-specific terminology mappings & curation | 12 | 20 | 32 |
| Matching/policy tuning & validation for the new market | 10 | 15 | 25 |
| Integration, config, regression | 6 | 10 | 18 |
| **Second-market marginal** | **58** | **90** | **145** |

At the blended **£309.14/day**: **£17,930 / £27,823 / £44,825** (low / expected / high).

**≈ 90 dev-days expected vs ≈ 305 for the first market** — the payoff of the reusable-core investment. This is strongly dependent on the second market's source-data quality, availability and whether it is pack-level or product-level; a market with clean APIs would trend to the low end, one requiring heavy scraping to the high end.

---

## 9. Sensitivity — matching-approach variants

The estimate costs the recommended hybrid. The unsettled matching decision affects **Phase 4 only**:

| Variant | Phase 4 Expected | Δ vs hybrid | Trade-off |
|---|---:|---:|---|
| **Leaner** — deterministic + vector, **no LLM** | ~45 | −15 dd | Loses the LLM's recovery of correctly-retrieved-but-mis-ranked candidates (the POC's main uplift); more items fall to human review. |
| **Hybrid (costed)** | 60 | — | Validated approach: ~90% confirmed-correct on automatic LLM selections in the POC. |
| **Richer** — broader LLM use across more of the population | ~75 | +15 dd | Higher run-time token cost and less determinism/auditability; the POC evidence favours *selective*, not universal, LLM use. |

The hybrid is the recommended and validated middle path. The variance here is small relative to Phase 5.

---

## 10. Dependencies and prerequisites (FDB-provided, out of dev scope)

| # | Dependency | Risk if not ready |
|---|---|---|
| **D-1** | **Apollo MCP-import endpoint / contract.** Phase 6 costs our side only. | If Apollo cannot receive via MCP or has no defined import contract, Phase 6 is blocked and additional (Apollo-side) work is required, separately owned. |
| **D-2** | **Med Knowledge live API/DB access** (A-7). | If unavailable, Phase 4 must add an extract-and-load path; roughly cost-neutral-to-higher and adds a data-refresh dependency. |
| **D-3** | **Reliable 15-day DSV email → storage-account drop** (A-11). | Manual drop is a human process; missed/late drops stall the 15-day cadence. |
| **D-4** | **SSO/identity provider** to integrate against (A-9). | Absence forces a bespoke auth build, increasing Phase 5. |

---

## 11. Risks (for the business case, not costed as dev-days)

| # | Risk | Notes / mitigation |
|---|---|---|
| **R-1** | **Scraped-source volatility & ToS.** Enrichment depends on Playwright scraping BfArM AMIce, medizinfuchs.de and shop-apotheke.com — no APIs. Sites change markup, rate-limit, block, and **may be withdrawn**. | **Business go/no-go input, not a dev line.** Requires a ToS/legal review of each scraped source. Mitigated technically by the pluggable pack-source adapter (A-10) and elevated Phase 2 contingency. Recommend confirming legal basis before committing. |
| **R-2** | **Pack-source disappearance** (Festbeträge, shop-apotheke). | Adapter architecture (A-10) means replacement is a scoped dev task, not a re-architecture — but a replacement source must be *found* (manual) and *onboarded*. |
| **R-3** | **Festbeträge PDF layout drift** every 15 days (A-12). | Automated extraction is net-new and fragile; captured in Phase 2 contingency and Phase 7 monitoring. |
| **R-4** | **DSV snapshot reconciliation** complexity (A-11) — deriving change with no delta, handling withdrawals. | Easy to under-scope; explicit Phase 2 line. |
| **R-5** | **Clinical safety of automatic matching.** Wrong automatic links carry clinical risk. | The POC observed no wrong retained auto-links after the safety gate, but this is not a guarantee. Requires clinical SME validation (see §12) and conservative policy thresholds. |
| **R-6** | **Committed production secrets** (A-13). | Rotate Orkes credentials and add secret management in Phase 1. |
| **R-7** | **Non-developer effort excluded** (see §12). | The developer-day totals will understate true delivery cost and duration if read in isolation. |

---

## 12. Honesty note — effort excluded from the developer-day totals

Per the agreed unit, the figures above are **developer-days only**. A safe, clinically credible delivery of this system will also require, and the business case should budget separately for:

- **Clinical / terminology SME input** — curating the FDB mapping layer, defining acceptable clinical equivalence, and validating matching safety. This is substantial and on the critical path for Phases 3, 4 and 5.
- **Dedicated QA / validation** beyond developer testing — especially safety testing of the automatic-acceptance policy.
- **Project management / delivery coordination** across a ~6–8 month, multi-dependency programme.

These are real costs. They are flagged here rather than folded into the developer-day figures so the business case can add them explicitly.

---

## 13. Headline for the business case

- **Core delivery (Phases 1–6): ~305 developer-days expected → ~£94,000 (range £67k–£148k).**
- **Add ongoing-operations hardening (Phase 7): ~335 expected → ~£104,000 (£74k–£164k).**
- **Add optional authoring ergonomics (5c): ~375 expected → ~£116,000 (£83k–£181k).**
- **~80% of the first-market build is reusable**; a **second comparable market ≈ 90 developer-days → ~£28,000**.
- Costed at a **two-developer team (1 senior + 1 developer)** (blended **£309.14/day**); figures **assume agentic coding**, treat the **POC as a validated reference (not reusable code)**, and cost the **recommended hybrid** matching approach.
- **Development build cost only.** Excluded and to be budgeted separately: clinical/terminology SME time, dedicated QA, project management, infrastructure/hosting, LLM run-time cost, terminology licensing, and any Apollo-side or Med-Knowledge-side work (FDB-provided prerequisites).
