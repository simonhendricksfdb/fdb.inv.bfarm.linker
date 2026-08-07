# International Formulary Onboarding and Med Knowledge Coverage

This repository contains the Germany implementation of a proposed reusable **International Formulary Onboarding and Coverage** capability.

The aim is to take an external formulary, enrich and normalise its medication and pack data, maximise reuse of existing FDB Med Knowledge content, and pass the remaining coverage delta to Apollo as structured human review or authoring work.

Germany is the first implementation.

## What the pipeline does

For Germany, the input is a **pack-level formulary** in which each PZN represents a marketed pack presentation.

The current workflow:

1. ingests BfArM reference DSV data;
2. resolves medicinal-product, pharmaceutical-product and substance relationships into an initial PZN-level record;
3. enriches regulatory and clinical product evidence from AMIce;
4. uses Festbeträge where it provides reliable pack/grouping evidence;
5. uses medizinfuchs.de to identify and reconcile commercial pack information associated with the AMIce product record;
6. translates and normalises medication metadata including ingredient, strength, dose form, route, units and release characteristics;
7. creates a canonical evidence-backed formulary artefact;
8. retrieves and assesses candidate FDB Med Knowledge Generic Product, Brand Product and pack content;
9. applies deterministic compatibility checks, vector retrieval and selective constrained LLM comparison where useful;
10. automatically reuses sufficiently supported existing Med Knowledge content;
11. converts the residual gap into Apollo-ready confirmation, alignment and authoring work packages.

The core principle is:

> **Enrich once, then use the same evidence both to maximise Med Knowledge reuse and to pre-populate the Apollo work needed to close the remaining coverage gap.**

## Current Germany evidence

The validated assessment used **2,360 PZN records** and supports a planning model for approximately **71,800 conventional German pack records**.

At Generic Product level:

- **70.77%** of incoming conventional PZN records can be linked automatically to an existing Med Knowledge Generic Product with high confidence;
- **22.47%** are routed to human review with candidate information available;
- **6.76%** have no sufficiently confident Generic Product identified.

Projecting the observed hierarchy relationships across the conventional population suggests approximately:

- **35,068 distinct Generic Product worklist entities** can reuse an existing Generic Product foundation;
- **14,671 existing Brand Products** can be identified within the automatically mapped population;
- **715 exact required pack presentations** can be credited as directly reusable under the conservative assessment rule;
- **8,498 pack presentations** appear confirmed missing;
- **2,594** have potentially reusable equivalent content elsewhere;
- **38,826** could not yet be assessed because the required pack evidence was incomplete.

These are planning projections rather than final catalogue counts. In particular, `Brand Product absent or not identified` and `pack requirement unavailable` should not be interpreted directly as new-authoring counts.

The full German source contains approximately **108,854 pack records**. Around **34%** are estimated to be homoeopathic or otherwise non-conventional and require a separate onboarding and matching route rather than being treated as failed conventional matches.

## Architecture

The recommended architecture is layered:

```text
External formulary
    |
    v
Country-specific ingestion and enrichment
    |
    v
Canonical evidence-backed formulary artefact
    |
    v
Med Knowledge candidate retrieval
    |
    v
Compatibility and confidence assessment
    |
    +--> Automatic Med Knowledge reuse
    |
    +--> Apollo confirmation / alignment
    |
    +--> Apollo authoring
```

For Germany, the country-specific enrichment layer is currently based on:

```text
BfArM DSVs
    |
    v
Initial PZN-level record
    |
    +--> AMIce regulatory / clinical enrichment
    |
    +--> Festbeträge pack / grouping evidence
    |
    +--> medizinfuchs.de commercial pack reconciliation
    |
    v
Terminology translation and normalisation
    |
    v
Canonical enriched formulary record
```

Country-specific source logic should remain concentrated in the ingestion and enrichment layer. The canonical representation, Med Knowledge matching, confidence policy, Apollo bridge and audit model should be reusable across future markets.

## Human review and Apollo

The remaining workload should not be treated as one homogeneous authoring backlog.

The pipeline preserves graded outcomes so that Apollo can receive work packages such as:

- confirm a strong existing Generic Product candidate;
- select from several plausible candidates;
- confirm or align an existing Brand Product;
- reuse, align or re-parent equivalent pack content;
- resolve missing source or pack evidence;
- author genuinely missing Generic Product, Brand Product or pack content.

Each work package should retain the relevant source evidence, normalised fields, product hierarchy, associated packs, candidate concepts, confidence and provenance, including the AMIce source URL where applicable.

## Documentation

- [Executive summary](docs/International_Formulary_Onboarding_Executive_Summary_Germany.md)
  Director- and executive-facing summary covering the international onboarding proposition, Germany evidence, Med Knowledge reuse, residual Apollo workload and recommended development.

- [Detailed architecture and evaluation](docs/International_Formulary_Onboarding_Detailed_Architecture_Germany.md)
  Full technical, clinical and product reference covering German source enrichment, terminology normalisation, Med Knowledge retrieval and matching, validated routing evidence, Generic Product/Brand Product/pack coverage, Apollo work-package design, audit and implementation architecture.

- [LLM review and validation plan](docs/medknowledge-matching-llm-validation-plan.md)
  Historical validation plan covering blinded LLM review, human adjudication, performance measurement and confidence calibration.

## Important interpretation boundary

The **70.77%** result is a Generic Product linking result measured across incoming conventional PZN records. It is **not an exact-pack match rate**.

Product reuse and pack coverage must be interpreted separately:

- a Generic Product may already exist while some or all required German packs still need work;
- a Brand Product may already exist while the required pack presentation is missing;
- an apparent pack gap may actually be an evidence gap until enrichment is complete.

This distinction is central to both capacity planning and the Apollo workflow.
