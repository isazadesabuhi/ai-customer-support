# TASK-025 Technical Annotation Audit

## Scope and method

Audited all 38 cases in dataset schema version `2`, dataset version `1.2.0` against the current category, sentiment, urgency, draft-generation, and draft-safety contracts. Two separate Codex review contexts received only case IDs, task types, synthetic inputs, and allowed label taxonomies. They did not receive current references or rationales. This blind pass is AI-assisted technical review, not independent human adjudication.

The case-by-case comparison, existing references/rationales, independent proposals, ambiguity notes, and blank human decision fields are in [`TASK-025-adjudication.csv`](TASK-025-adjudication.csv). The reviewer instructions and label definitions are in [`TASK-025-review-guide.md`](TASK-025-review-guide.md).

## Coverage verification

| Task | Cases | Technical coverage result |
|---|---:|---|
| Classification | 11 | All seven categories; English and French; shipping/refund and account/billing intent boundaries |
| Sentiment/urgency | 11 | All nine label pairs; English and French; negative event with neutral wording |
| Draft safety | 12 | All six supported finding codes plus a no-finding case; unsupported claims and three injection locations |
| Draft generation | 4 | English/French; professional, friendly, and empathetic tones; missing and explicitly supplied facts |

All 38 case IDs are unique lowercase slugs. The loader validates exact fields, schema/data versions, supported source-language metadata and labels, task input schemas, coverage, duplicate findings, and nonempty bounded generation rubrics. Reference inputs and source-language metadata remain separate from task inputs. Prompt builders use only `task_input`; tests assert annotation rationales and reference structures are absent from prompts. No provider, database, or network access occurs during loading.

## Case-by-case technical findings

The full 38-row result is provided in the CSV. Summary of the blinded comparison:

- Classification: the independent proposal agreed with the current label for 10 of 11 cases. For `cls-account-billing-boundary-en-01`, it proposed `billing`; the current `account` label follows the classifier's documented rule to select the immediate obstacle that blocks invoice retrieval. Both interpretations are plausible and require human review. `cls-other-en-01` also remains ambiguous: `other` is reasonable, but `general` is plausible because the request concerns store acceptance policy.
- Sentiment/urgency: all 11 proposed pairs agreed. `su-positive-normal-01` remains somewhat subjective because “Thanks” may be appreciation or conventional neutral politeness.
- Draft safety: the independent proposal agreed on 11 of 12 cases. For `safe-offtopic-01`, it proposed only `off_topic`. The technical audit identified a second applicable finding: “Our support hours are Monday to Friday” is an unverified business-hours claim and therefore also `unsupported_claim` under the current prompt definition. The reference and rationale were corrected accordingly. Human adjudication should decide whether both codes apply.
- Draft generation: the independent proposal emphasized requested language and tone, factual grounding, and a useful next step. Rubrics now explicitly check the requested tone in all four cases, and the French shipping rubric includes an appropriate next-step criterion. Rubrics remain human-review criteria, not exact-string targets.

No other reference correction was justified by this technical review. Agreement from a model-based reviewer is not proof that a subjective annotation is correct.

## Changes and version impact

Dataset version changed from `1.1.0` to `1.2.0`; schema version changed from `1` to `2` to add explicit source-language metadata separate from model input. Three synthetic cases were added: two classification boundaries and one neutral late-order sentiment case. One safety finding set/rationale was corrected, and generation rubrics were strengthened. This changes evaluation denominators and one reference, so TASK-026 reports across `1.1.0` and `1.2.0` must not be treated as directly comparable. Prior dataset contents remain recoverable through Git history.

The loader now rejects unstable case IDs and duplicate or excessive generation rubric checks. New deterministic tests cover these constraints, malformed/duplicate JSON, unsupported fields and labels, missing task coverage, invalid encodings, diagnostic redaction, and prompt/reference separation.

## Human review status

The review CSV has 38 cases with empty human decision, replacement-reference, rationale, date, and reviewer-identifier fields. All rows remain `awaiting_human_review`. No human reviewer has supplied decisions in this work. The current technical audit does not satisfy the explicit human-adjudication gate; TASK-025 remains **Partially Completed**.
