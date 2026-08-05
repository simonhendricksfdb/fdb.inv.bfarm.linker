# German BfArM Formulary Enrichment and MedKnowledge Matching Pipeline

This repository contains the pipeline used to:

1. enrich German formulary records using BfArM DSV data, Festbeträge context and AMIce regulatory evidence;
2. normalise the source products into a structured English representation;
3. retrieve and assess candidate FDB MedKnowledge concepts using deterministic and vector methods;
4. apply selective LLM candidate selection where it adds value;
5. route higher-risk or unresolved cases to human review.

## Current status

The matching approach has been evaluated across an independent representative assessment set of **2,360 products**:

- 1,061 development-holdout records;
- 1,299 locked-evaluation records;
- 100 records previously used for tuning were excluded.

The final recommended approach is a layered model combining deterministic enrichment, deterministic and vector candidate retrieval, deterministic compatibility checks, selective LLM candidate selection and a safety gate.

Homoeopathic and other non-conventional products are identified and excluded before conventional MedKnowledge mapping rather than being treated as failed matches.

On the representative validation set, the final safety-gated approach routes:

- **70.77%** of conventional products to automatic linking;
- **6.76%** to a confident no-link decision;
- **22.47%** to human review.

Of the final automatic links:

- **61.35%** do not require LLM selection;
- **38.65%** require LLM selection.

The non-LLM automatic-link route covers **43.41%** of conventional products and achieved:

- **94.27% precision**;
- **52.85% recall**;
- **67.73% F1**.

These are observed validation results and should not be interpreted as guarantees of production performance.

## Documentation

- [Executive summary](docs/Germany_medknowledge_matching_exec_summary_final.md)  
  Business-facing summary of the assessment, headline findings, operating model, expected automation and indicative AI costs.

- [Detailed evaluation and architecture guide](docs/german-medk-matching-detailed-evaluation-and-architecture-final.md)  
  Technical and methodological reference covering enrichment, retrieval, adjudication, weighting, safety gates, performance results and architecture.

- [LLM review and validation plan](docs/medknowledge-matching-llm-validation-plan.md)  
  Original validation plan covering blind LLM review, human adjudication, performance measurement and confidence calibration.
