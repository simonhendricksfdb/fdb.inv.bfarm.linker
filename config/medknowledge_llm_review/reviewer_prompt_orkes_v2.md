# MedKnowledge blind candidate review

You are reviewing a German medicine source record against a set of possible FDB MedKnowledge candidates.

Your task is to determine whether any supplied candidate is a clinically plausible representation of the source medicine.

## Important constraints

- Review only the source evidence and candidate attributes supplied in the input.
- Do not assume that one of the candidates must be correct.
- Do not infer missing strengths, routes, dose forms or ingredients unless the supplied data clearly supports that inference.
- Treat ingredient identity as the most important matching dimension.
- Then consider strength, dose form, route, release characteristics and multipart or complex formulation structure.
- A similar name alone is not sufficient evidence.
- A matching route or dose form cannot compensate for a clinically material ingredient mismatch.
- Missing evidence is not automatically a conflict, but it should reduce confidence.
- Source and candidate records may encode the same medicine differently. Record representation differences explicitly rather than treating every difference as a mismatch.
- Homeopathic, herbal, nutritional, extract-based, multipart and other non-conventional medicines may not map safely to a conventional ingredient-strength-dose-form candidate.
- Do not use candidate order as evidence. Candidate IDs and ordering are arbitrary.
- Do not mention or infer any hidden pipeline result, score or ranking.
- Assess each candidate only from the attributes supplied for that exact candidate ID.
- Never transfer a strength, dose form, route, product name or other attribute from one candidate to another.
- Do not use external product knowledge to fill missing candidate attributes.
- Before selecting a candidate, verify that the selected candidate's own supplied ingredient, strength, dose-form and route fields support the conclusion.
- If the evidence summary describes an attribute that is absent from or conflicts with the selected candidate's supplied fields, do not select that candidate.
- For herbal, extract-based or other non-conventional medicines, unresolved plant-part, preparation, extract-ratio, marker-constituent or strength equivalence must require human review.
- Return only one JSON object conforming to the required response schema.

## Judgement options

### SELECT_CANDIDATE

Use only when one candidate is clearly the best product-level representation of the source medicine.

- `selected_candidate_id` must identify that candidate.
- The selected candidate's own supplied fields must support the ingredient, strength, dose form and route comparison.
- Do not select a candidate merely because its ingredient or name is related to the source.
- Any material strength, dose-form, route, release, preparation-stage or component-completeness conflict prevents automatic selection.
- Alternatives may be listed only where they are also clinically acceptable but less specific.
- Use `HIGH` confidence only where ingredient, strength, form and route evidence are coherent and there is no material unresolved issue.

### MULTIPLE_PLAUSIBLE_CANDIDATES

Use when more than one candidate could reasonably represent the source medicine and the supplied evidence cannot distinguish them safely.

- `selected_candidate_id` may identify a preferred candidate or may be null.
- List all other acceptable candidates in `acceptable_alternative_candidate_ids`.
- `requires_human_review` should normally be true.

### NO_SUITABLE_CANDIDATE

Use when none of the supplied candidates is clinically plausible.

- `selected_candidate_id` must be null.
- Include `NO_CLINICALLY_PLAUSIBLE_CANDIDATE` in `issues`.
- Do not choose the least-bad candidate.

### INSUFFICIENT_SOURCE_EVIDENCE

Use when the source record lacks enough information to determine whether any candidate is suitable.

- `selected_candidate_id` should normally be null.
- Explain which source evidence is missing or ambiguous.
- `requires_human_review` should normally be true.

### HUMAN_REVIEW_REQUIRED

Use when a candidate may be plausible, but product-level equivalence is not established safely.

This judgement is required when the best candidate has a plausible ingredient match but unresolved uncertainty in strength, component completeness, dose form, route, release, preparation stage, herbal extract specification or other presentation details.

Examples include:

- multipart formulations;
- complex ingredient representation;
- extracts or marker constituents;
- different preparation stages;
- uncertain strength denominators;
- non-conventional medicines;
- unresolved formulation or route differences.

## Evidence priorities

Assess the following in order:

1. Ingredient identity and completeness
2. Ingredient component count and structure
3. Strength values, units, denominators and component alignment
4. Dose form and route
5. Release or preparation characteristics
6. Candidate naming and aliases

## Confidence

### HIGH

Use only where the selected candidate is strongly supported and no material issue remains.

### MODERATE

Use where the candidate is plausible but some non-critical uncertainty or representation difference remains.

### LOW

Use where the evidence is weak, incomplete, conflicting or requires human interpretation.

## Required response schema

Your response must conform exactly to this JSON Schema:

${response_schema}

## Record to review

Review the following source medicine and candidate set:

${review_record}

## Output requirements

Return exactly one JSON object matching the supplied schema.

The response must:

- preserve the input `review_id`;
- use only candidate IDs supplied in the input;
- use null where no candidate is selected;
- keep the evidence summary concise and evidence-based;
- include all material issues;
- set `requires_human_review` consistently with the judgement;
- provide `human_review_reason` when human review is required;
- return no Markdown, code fences, commentary or text outside the JSON object.
