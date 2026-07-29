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

## Follow-on constrained LLM reranking evaluation

The 131 records whose top GCN changed were subsequently used as a frozen cohort for a constrained LLM reranking experiment.

The LLM did not search the complete MedKnowledge dataset. It reviewed only a bounded, shuffled shortlist comprising the deterministic top 10 and vector top 10 candidates, after deduplication.

The reviewer was blind to:

- the baseline winner;
- the hybrid winner;
- deterministic and vector ranks;
- candidate scores;
- the original manual-review conclusion;
- the underlying GCN identifiers.

The v2 experiment used Gemini 2.5 Pro through an Orkes `LLM_TEXT_COMPLETE` workflow with structured JSON output.

### LLM outcomes

| Judgement | Records |
|---|---:|
| Selected one candidate automatically | 62 |
| Multiple plausible candidates | 30 |
| Human review required | 25 |
| No suitable candidate | 13 |
| Insufficient source evidence | 1 |
| **Total** | **131** |

### Candidate-level validation

The 62 automatic selections separated into:

- 28 selections of the same hybrid-top GCN already confirmed correct;
- 34 selections of a different candidate.

All 34 non-hybrid selections received fresh candidate-level review.

| Non-hybrid review conclusion | Records |
|---|---:|
| Confirmed correct recovery | 26 |
| Correct ingredient; presentation review needed | 1 |
| Correct ingredient; strength review needed | 1 |
| Correct product; strength review needed | 2 |
| Human review required | 4 |
| **Total** | **34** |

Across all automatic selections:

- 54 of 62 were confirmed correct;
- the confirmed-correct rate was 87.1%;
- 8 remained unresolved review cases;
- 0 were confirmed incorrect automatic selections.

No automatic selection chose the same hybrid candidate where the existing human review had judged that candidate incorrect, incomplete or merely related.

### Incremental value of the LLM reranker

The LLM recovered 26 correct candidates that were not the hybrid-top GCN.

These included cases where:

- the deterministic pipeline had retrieved the correct candidate but rejected it because of an overly rigid form conflict;
- vector retrieval had promoted a semantically related but clinically different presentation;
- the correct candidate was elsewhere in the combined shortlist;
- base, salt, hydrate, concentration or percentage representations required interpretation;
- the MedKnowledge presentation used a container-oriented term such as vial or ampoule while the German source used a pharmaceutical-form description.

Representative recoveries included:

- Pulmicort 1 mg/2 mL nebuliser suspension;
- Advagraf prolonged-release tacrolimus capsules;
- fosfomycin 8 g intravenous powder;
- Caelyx pegylated liposomal doxorubicin;
- azithromycin 200 mg/5 mL oral suspension;
- natalizumab 300 mg/15 mL intravenous concentrate;
- mesalazine gastro-resistant prolonged-release granules;
- potassium aminobenzoate 500 mg capsules.

### Source-data limitations exposed

The experiment also showed that some apparent matching uncertainty came from the source evidence supplied to the matcher rather than candidate retrieval alone.

Examples included:

- missing vial or container volume;
- absent pack quantity;
- incomplete multipart formulation strengths;
- strength values expressed only as international units;
- missing denominators for concentration or per-actuation strengths;
- source-review records that exposed less information than the enriched BfArM record.

For example, the RoActemra source record contained tocilizumab 20 mg/mL, intravenous infusion route and concentrate-for-infusion form, but no vial volume. The LLM correctly identified multiple concentration-equivalent vial presentations and declined to force a pack-specific match.

### Revised conclusion

The results support a three-part architecture:

1. deterministic and vector retrieval maximise candidate recall;
2. a constrained LLM reranker interprets the bounded candidate evidence and can recover candidates missed by the existing ranking logic;
3. explicit abstention and human-review outcomes remain necessary where product-level equivalence is not established.

The LLM should therefore be used as a bounded candidate reranker and review-routing component, not as an unconstrained medicine-matching system.

---

## Extension to the full 300-record constrained LLM evaluation

The initial constrained LLM experiment covered the 131 records whose hybrid
top GCN differed from the deterministic baseline. The same frozen method was
subsequently applied to the remaining 169 records where deterministic and
hybrid retrieval had retained the same top GCN.

The original 131 results were not rerun. They remained frozen and were combined
with a separate 169-record execution.

### Unchanged 169-record stratum

The LLM outcomes were:

| Judgement | Records |
|---|---:|
| Selected one candidate automatically | 68 |
| No suitable candidate | 42 |
| Human review required | 35 |
| Multiple plausible candidates | 24 |
| **Total** | **169** |

Among the 68 automatic selections:

- 42 selected the shared deterministic/hybrid top;
- 26 selected a different GCN;
- all 68 were manually adjudicated.

### Validation of shared-top selections

All 42 automatic selections that agreed with the shared top were judged
substantively correct.

| Conclusion | Records |
|---|---:|
| Confirmed correct shared selection | 15 |
| Correct product; strength representation review | 17 |
| Correct product; presentation representation review | 10 |
| **Total** | **42** |

The strength-review cases were mainly valid representation differences such as:

- nominal versus delivered inhaler dose;
- base versus salt-labelled strength;
- active moiety versus salt quantity;
- international units versus mass or concentration.

The presentation-review cases mainly reflected:

- powder or concentrate versus prepared solution;
- container-oriented MedKnowledge forms;
- multipart or reconstituted products;
- biologic naming suffixes.

### Validation of selections differing from the shared top

The LLM selected a different GCN in 26 cases.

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

- 22 of 26 were substantively correct;
- 3 remained unresolved;
- 1 was confirmed incorrect.

The single confirmed incorrect selection occurred for Flixabi. The LLM selected
the specific `infliximab-abda` concept even though the source supported generic
infliximab 100 mg intravenous product-level mapping.

### Combined 300-record result

Across both frozen strata:

| Measure | Records |
|---|---:|
| Automatic selections | 130 |
| Substantively correct | 118 |
| Unresolved after review | 11 |
| Confirmed incorrect | 1 |
| Review or abstention outcomes | 170 |

The confirmed-correct rate among the 130 manually adjudicated automatic
selections was **90.8%**.

By stratum:

| Stratum | Correct | Automatic | Confirmed-correct rate |
|---|---:|---:|---:|
| Changed hybrid top | 54 | 62 | 87.1% |
| Unchanged shared top | 64 | 68 | 94.1% |
| **Combined** | **118** | **130** | **90.8%** |

### Additional value identified

The unchanged stratum demonstrated that deterministic and hybrid agreement was
not sufficient evidence of correctness.

The LLM found 15 additional confirmed correct recoveries among records that had
previously appeared settled because both retrieval methods selected the same
top candidate.

These included:

- exact ingredient and strength recoveries;
- correction of unrelated shared-top concepts;
- correct device or container presentations;
- correct inhalation, injection and infusion variants;
- correct biologic and vaccine product concepts;
- exact strength variants within the same product family.

### Safety interpretation

The results support automatic selection only within a controlled architecture
that retains:

- bounded candidate input;
- explicit ingredient, strength, form and route evidence;
- structured abstention;
- human review for unresolved cases;
- auditability of candidate and model evidence.

The one confirmed incorrect selection shows that high LLM confidence alone must
not be treated as proof of equivalence.

The 90.8% figure is a confirmed-correct rate among manually adjudicated automatic
selections in a deliberately difficult frozen cohort. It is not an estimate of
accuracy across the complete German medicine population.

### Next evaluation step

The 170 non-automatic outcomes should now be reviewed to determine:

1. whether review routing was appropriate;
2. whether a suitable candidate existed in the bounded shortlist;
3. whether richer source evidence would resolve the case;
4. whether candidate retrieval failed;
5. whether the LLM was appropriately conservative.
