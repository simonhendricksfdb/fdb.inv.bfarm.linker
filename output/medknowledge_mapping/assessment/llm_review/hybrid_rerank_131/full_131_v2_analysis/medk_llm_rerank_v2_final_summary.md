# MedKnowledge LLM reranking v2 evaluation

## Experiment

- Cohort: **131** changed hybrid-retrieval records
- Model: **gemini-2.5-pro**
- Prompt: **medknowledge-blind-candidate-review-orkes-v2**
- Workflow version: **2**
- Valid responses: **131**
- Export failures: **0**

## LLM outcomes

| Judgement | Records |
|---|---:|
| SELECT_CANDIDATE | 62 |
| MULTIPLE_PLAUSIBLE_CANDIDATES | 30 |
| HUMAN_REVIEW_REQUIRED | 25 |
| NO_SUITABLE_CANDIDATE | 13 |
| INSUFFICIENT_SOURCE_EVIDENCE | 1 |
| **Total** | **131** |

## Automatic selections

- Automatic selections: **62**
- Agreed with the hybrid-top GCN: **28**
- Differed from the hybrid-top GCN: **34**
- Differed from both the hybrid and baseline top GCNs: **18**

### Candidate-level validation

- Existing human-confirmed hybrid selections: **28**
- Fresh non-hybrid selections reviewed: **34**
- Confirmed correct non-hybrid recoveries: **26**
- Non-hybrid selections retained for further review: **8**
- Confirmed incorrect automatic selections: **0**

### Confirmed automatic-selection performance

- Confirmed correct automatic selections: **54 / 62**
- Confirmed-correct rate among automatic selections: **87.1%**
- No automatic selection chose the same hybrid GCN where the existing human review had judged that GCN incorrect, incomplete or non-equivalent.

## Non-hybrid review conclusions

| Conclusion | Records |
|---|---:|
| CONFIRMED_CORRECT_RECOVERY | 26 |
| CORRECT_INGREDIENT_REVIEW_PRESENTATION | 1 |
| CORRECT_INGREDIENT_REVIEW_STRENGTH | 1 |
| CORRECT_PRODUCT_REVIEW_STRENGTH | 2 |
| HUMAN_REVIEW_REQUIRED | 4 |

## Review and abstention behaviour

- Review or abstention outcomes: **69**
- These outcomes were not counted as automatic mappings.
- They include ambiguous presentations, incomplete combinations, uncertain strength representations and cases with insufficient source evidence.

## Operational execution

- Initial workflows submitted: **131**
- Initial executions that stalled: **10**
- Successful retry executions: **10**
- Canonical successful executions: **131**
- Total workflow executions started: **141**

## Token usage

- Prompt tokens: **623692**
- Completion tokens: **47196**
- Total tokens: **670888**

## Interpretation

The constrained LLM reranker added value beyond the deterministic and hybrid top-ranking methods. It retained 28 already human-confirmed hybrid selections and recovered 26 additional correct candidates from elsewhere in the bounded shortlist.

Eight non-hybrid selections were not confirmed automatically because the available source evidence did not fully resolve strength, presentation or formulation details. These remain review cases rather than confirmed errors.

The evaluation therefore supports the LLM as a bounded candidate reranker with explicit abstention and human-review outcomes, rather than as an unconstrained medicine-matching mechanism.
