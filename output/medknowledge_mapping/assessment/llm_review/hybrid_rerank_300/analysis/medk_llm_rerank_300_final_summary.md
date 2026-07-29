# MedKnowledge constrained LLM reranking: full 300-record summary

## Cohort design

- Changed hybrid-top cohort: 131 records
- Unchanged deterministic/hybrid-top cohort: 169 records
- Combined difficult-medicine cohort: 300 records

## Changed 131-record cohort

- Automatic selections: 62
- Substantively correct: 54
- Unresolved: 8
- Confirmed incorrect: 0
- Review or abstention: 69
- Confirmed-correct rate among automatic selections: 87.1%

## Unchanged 169-record cohort

- Automatic selections: 68
- Automatic selections agreeing with the shared top: 42
- Automatic selections differing from the shared top: 26
- Review or abstention: 101

### Adjudication of all 68 automatic selections

- Substantively correct: 64
- Human review still required: 3
- Confirmed incorrect: 1
- Confirmed-correct rate among automatic selections: 94.1%

### Shared-top selections

- Reviewed: 42
- Substantively correct: 42
- Unresolved: 0
- Confirmed incorrect: 0

### Selections differing from the shared top

- Reviewed: 26
- Substantively correct: 22
- Human review still required: 3
- Confirmed incorrect: 1
- Confirmed correct recoveries: 15

## Combined 300-record headline

- Automatic selections: 130
- Substantively correct: 118
- Human review still required: 11
- Confirmed incorrect: 1
- Review or abstention: 170
- Confirmed-correct rate among automatic selections: 90.8%

## Interpretation

All 130 automatic LLM selections across the frozen 300-record difficult-medicine cohort were manually adjudicated.

The LLM produced 118 substantively correct automatic selections, 11 selections that remained unresolved after review, and one confirmed incorrect selection.

The unchanged cohort demonstrated that deterministic and hybrid agreement was not sufficient evidence of correctness. The LLM selected a different GCN in 26 cases; 22 were judged substantively correct, three remained unresolved, and one was confirmed incorrect.

The confirmed-correct rate applies only to manually adjudicated automatic selections within this frozen difficult-medicine cohort. It should not be presented as accuracy across the complete German medicine population. The review was targeted candidate-level adjudication rather than independent external blinded clinical validation.
