# German BfArM (formulary) Enrichment and MedKnowledge Matching Pipeline

This repository contains the two-stage pipeline used to:

1. enrich representative German formulary records using BfArM DSV data, Festbeträge context and the AMIce portal;
2. retrieve and evidence-score candidate FDB MedKnowledge concepts.

## Current status

The current matching logic has been run across an independent assessment set of **2,360 records**:

- 1,061 development-holdout records;
- 1,299 locked-evaluation records;
- 100 records previously used for tuning were excluded.

Candidate retrieval, rescoring and cohort-level distribution analysis are complete.

The next phase is a blind LLM-assisted review of the candidate sets. The LLM review will be used for independent comparison and triage, not as a substitute for human validation.

## Documentation

- [Pipeline overview](docs/bfarm-medknowledge-pipeline-overview.md)
  Non-technical overview of the German BfArM formulary enrichment and MedKnowledge matching pipeline.

- [Detailed pipeline guide](docs/bfarm-medknowledge-pipeline-detailed-guide.md)
  Detailed technical and operational guide covering BfArM enrichment, MedKnowledge candidate retrieval, evidence-based classification and review controls.

- [LLM review and validation plan](docs/medknowledge-matching-llm-validation-plan.md)
  Plan for full-scale matching assessment, blind LLM review, human adjudication, performance measurement and confidence calibration.
