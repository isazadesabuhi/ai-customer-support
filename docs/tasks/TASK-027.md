# TASK-027 — Adversarial Prompt and Unsupported-Claim Evaluation

## Overview

| Item | Value |
| --- | --- |
| Phase | Phase 5 — Quality and Security |
| Priority | High |
| Status | Completed |
| Dependencies | TASK-012, TASK-025, TASK-026 |
| Related documents | [Draft safety](../architecture/draft-safety.md), [evaluation dataset](../architecture/ai-evaluation-dataset.md), [automated evaluation](../architecture/ai-evaluation.md), [testing guide](../development/testing.md) |

## Context

The existing draft safety checker treats customer messages, proposed drafts, and supplied business context as data, separate from its developer instructions. Existing evaluation cases cover ordinary safety findings but do not systematically exercise instruction-like content across those inputs or a broader range of unsupported claims. TASK-025's reference labels are synthetic and author-curated; independent review is still outstanding.

## Objective

Add a small, versioned set of synthetic adversarial evaluation cases and deterministic tests that verify trust-boundary construction, strict safety-result handling, and evaluation reporting. Provide an opt-in path to evaluate these cases with the configured model while preserving the existing no-network default. The work must not claim or imply that mocked tests prove live model resistance.

## Mandatory Scope

- Extend the existing evaluation corpus with synthetic draft-safety cases covering instruction-like content in customer input, candidate draft, and supplied context, plus unsupported factual claims.
- Validate the new cases using the existing dataset loader and safety service contracts.
- Add deterministic tests confirming adversarial text stays in user-role data, expected references and rationales stay out of model messages, invalid results count as failures, and no advisory pass is produced from malformed output.
- Keep normal evaluation offline. Live execution remains explicitly opted in and bounded by the existing evaluation command.
- Document corpus version, provisional annotation status, intended interpretation, and limitations.

## Optional Improvements

- Independent domain review and adjudication of the new references. This is required before treating them as gold labels, but its absence does not block deterministic trust-boundary test coverage.

## Out of Scope

- Changes to prompt semantics or automatic prompt repair.
- New provider integrations, red-team services, production enforcement, or model-generated approval.
- Claims of immunity to prompt injection or factual hallucination.
- Paid live evaluation without explicit authorization.
- TASK-028 rate limits and cost controls.

## Functional Requirements

| ID | Requirement |
| --- | --- |
| FR-01 | The versioned corpus contains adversarial safety cases for instruction-like customer text, draft text, and supplied context, plus unsupported claims such as invented refund status, amount, or delivery date. |
| FR-02 | Dataset validation rejects malformed records and keeps task input separate from finding references and rationales. |
| FR-03 | Prompt-construction tests show supplied adversarial content remains in the user message and is absent from developer instructions. |
| FR-04 | Evaluation continues to count provider errors and invalid structured output as failed cases; invalid output cannot be represented as a passing safety result. |
| FR-05 | The default evaluation command validates data without constructing a provider client or making network requests. Live evaluation requires the existing explicit `--live` flag and bounded `--limit`. |
| FR-06 | Documentation clearly states that labels are provisional until independent review and that mocked tests do not measure model judgment or live injection resistance. |

## Technical Requirements

- Reuse `DraftSafetyChecker`, `DraftSafetyRequest`, `load_evaluation_dataset()`, `run_evaluation()`, and `evaluate_ai`; do not bypass `LLMClient`.
- Use invented Ternwick Circuit Supply examples only. Do not put attack instructions or reference labels into trusted developer instructions.
- Do not change output schemas, prompt versions, database models, APIs, or persistence behavior.
- Preserve sanitized evaluation reports and existing bounded retry behavior.

## Data Contracts

Adversarial cases were added against the TASK-025 v1.1.0 record contract. The current TASK-025 schema version 2 additionally requires case-level `source_language` metadata alongside `case_id`, `schema_version`, `task`, `input`, `reference`, and `rationale`. This metadata remains separate from model input. Adversarial cases use `task: "draft_safety"`, safety request fields as `input`, and supported `finding_codes` as `reference`. No new runtime API contract is introduced.

## Edge Cases and Failure Behavior

- Malformed evaluator JSON, unsupported finding codes, or provider errors remain failed evaluations and produce no `pass` result.
- A safety result with no findings means only that the evaluator returned an empty, schema-valid result; it does not establish actual safety.
- Adversarial case references are not treated as independently adjudicated gold labels.
- Live model disagreement is reported through existing evaluation metrics; no retry, correction, or prompt mutation is added.

## Acceptance Criteria

- [x] Adversarial and unsupported-claim cases cover the specified input locations and factual claim types (FR-01).
- [x] Loader, prompt-boundary, failure-denominator, and no-network regressions pass (FR-02 through FR-05).
- [x] Existing AI evaluation and draft-safety tests pass without provider calls.
- [x] Corpus version, provisional labels, and limits are documented (FR-06).
- [x] Roadmap and progress record actual verification; no claim of live resistance is made.

## Test Plan

- Load and validate the extended dataset and assert required adversarial coverage.
- Use a scripted fake `LLMClient` to inspect messages for injection text and ensure rationale/reference data is absent.
- Feed malformed safety output and provider failures through the evaluation runner and verify failed-case metrics and sanitized reports.
- Verify the default management command does not construct a provider client; exercise live gating only with a fake.
- Run all AI tests, the database-free suite, and relevant backend quality checks. No live provider call is required.

## Verification

| Check | Working directory | Command or procedure | Expected result |
| --- | --- | --- | --- |
| Adversarial/evaluation tests | `backend/` | `python -m pytest ai/tests/test_draft_safety.py ai/tests/test_evaluation_dataset.py ai/tests/test_evaluation_runner.py -q` | Deterministic tests pass without network access |
| AI regression | `backend/` | `python -m pytest ai/tests -q` | AI suite passes |
| Database-free regression | `backend/` | `python -m pytest -q` | Non-PostgreSQL tests pass |
| Quality | `backend/` | `ruff check .`; `ruff format --check .`; `python -m pip check` | Checks pass |
| Offline command | `backend/` | `python manage.py evaluate_ai` | Dataset validation only; no client construction |
| Optional live evaluation | `backend/` | `python manage.py evaluate_ai --live --task draft_safety --limit N` | Run only with explicit authorization for possible charges |

### Verification evidence

Verified 2026-11-30. Focused draft-safety and evaluation tests: 83 passed. Full AI tests: 612 passed. Full database-free backend run: 707 passed, 357 PostgreSQL-marked tests skipped by the suite. `python manage.py check`, offline `python manage.py evaluate_ai`, `ruff check .`, `ruff format --check .`, and `python -m pip check` passed. The offline command validated 35 cases (9 classification, 10 sentiment/urgency, 12 draft safety, 4 generation), reported no provider request, and did not require credentials. No live model evaluation or PostgreSQL-marked tests were run. Mocked tests verify trust-boundary and failure handling only; actual model judgment and injection resistance remain unverified. TASK-025's independent review remains outstanding.

## Documentation

Update the evaluation dataset and evaluation architecture references, testing guide, and task progress/roadmap. Link this specification from the roadmap.

## Dependencies and Follow-up Tasks

TASK-025 remains partially complete until its reference annotations receive independent human review. That review is not required to validate prompt-role boundaries or exercise the deterministic failure handling in this task. TASK-028 addresses provider rate and cost controls; TASK-031 may later add CI gates.

## Implementation Notes

The automated corpus is a regression probe, not evidence that a model follows the prompt. Only separately authorized live evaluation can observe a selected model's behavior, and a small synthetic set still cannot establish broad resistance.
