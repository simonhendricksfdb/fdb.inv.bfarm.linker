# MedKnowledge Hybrid Vector Retrieval Evaluation

## Purpose

This evaluation tested whether vector retrieval could improve MedKnowledge candidate recall for conventional medicines that remained difficult after deterministic retrieval and rescoring.

The hybrid design retained the deterministic scoring layer as the final safety and decision mechanism.

## Cohort

The evaluation cohort contained 300 conventional medicines:

- 157 `LOW_PLAUSIBILITY`
- 143 `NO_PLAUSIBLE_MATCH`

Homoeopathic-like records were excluded from the main evaluation cohort and had already been assessed separately as negative controls.

## Method

For each source medicine:

1. Retrieve the existing deterministic top 10 candidates.
2. Retrieve the vector top 50 candidates from the MedKnowledge Chroma index.
3. Combine and deduplicate both candidate sets.
4. Reapply the unchanged deterministic scorer.
5. Compare the baseline and hybrid top candidate and decision.
6. Manually review every record whose top GCN changed.

The vector store contained 78,981 MedKnowledge GCN documents embedded using the Azure OpenAI `text-embedding-3-large` deployment at 1,536 dimensions.

## Automated results

Across the 300-record cohort:

- 131 records changed top GCN: 43.7%
- 94 records improved automated decision category: 31.3%
- 37 records changed GCN but retained the same decision: 12.3%
- 169 records were unchanged: 56.3%
- 0 records regressed by automated decision category

The hybrid outcomes were:

- 151 `LOW_PLAUSIBILITY`
- 86 `NO_PLAUSIBLE_MATCH`
- 38 `REVIEW_REQUIRED`
- 13 `REVIEW_MISSING_OR_PARTIAL_STRENGTH`
- 12 `HIGH_CONFIDENCE_CANDIDATE`

`NO_PLAUSIBLE_MATCH` fell from 143 records to 86, a reduction of 39.9%.

## Manual-review results

All 131 changed top candidates were manually reviewed.

| Conclusion | Count | Share |
|---|---:|---:|
| Confirmed correct improvement | 46 | 35.1% |
| Correct ingredient; presentation review needed | 21 | 16.0% |
| Better but incomplete combination | 8 | 6.1% |
| Related but not equivalent | 46 | 35.1% |
| Incorrect vector candidate | 8 | 6.1% |
| Insufficient information | 2 | 1.5% |
| **Total** | **131** | **100%** |

Useful candidate recoveries were defined as:

- confirmed correct improvements;
- correct ingredient candidates requiring presentation review;
- better but incomplete combination candidates.

This gave:

- 75 useful recoveries from 131 changed candidates: 57.3%
- 46 confirmed correct matches from 131 changed candidates: 35.1%
- 75 useful recoveries across the full cohort: 25.0%
- 46 confirmed correct matches across the full cohort: 15.3%

## Interpretation

Vector retrieval materially improved candidate recall for medicines that deterministic retrieval struggled to retrieve.

The strongest gains included:

- exact brand or formulation recovery;
- correct ingredient combinations;
- recognition of extended-release products;
- recovery of biologics and complex electrolyte combinations;
- recovery of total-dose and concentration-equivalent products.

The deterministic scorer remained essential. It prevented many semantically related but non-equivalent candidates from being treated as confirmed matches.

## Main failure themes

The manual review identified recurring weaknesses in presentation-level discrimination:

- capsule versus granules;
- drops versus syrup;
- solution versus lotion;
- cartridge versus ampoule, syringe or vial;
- once-daily versus 12-hour modified release;
- total dose versus concentration;
- base versus salt strength expression;
- partial ingredient-combination matches;
- incomplete biologic or immunoglobulin composition;
- vaccine variant specificity;
- herbal extract, bacterial strain and host-tree specificity.

A smaller number of outright ingredient errors remained, particularly where semantic similarity was strong but the active ingredient differed.

## Conclusion

The experiment supports a hybrid retrieval architecture:

> Vector retrieval improves candidate recall, while deterministic ingredient, strength, dose-form and route checks remain the final safety layer.

For the 300 difficult conventional medicines:

- one quarter gained a useful better candidate;
- 15.3% gained a confirmed correct match;
- no automated decision-category regressions occurred;
- most false improvements were contained within review or low-plausibility categories.

## Recommended engineering next steps

1. Strengthen presentation compatibility rules.
2. Add explicit modified-release duration checks.
3. Improve total-dose versus concentration comparison.
4. Normalise base versus salt strength expressions.
5. Penalise partial combination matches more strongly.
6. Add biologic, vaccine, herbal and strain-specific matching rules.
7. Correct or alias known terminology issues such as `tilidate` versus `tilidine`.
8. Re-run the frozen 300-record cohort after these changes to measure improvement against the current validated baseline.
