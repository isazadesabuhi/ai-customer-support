# TASK-026 — Automated AI Evaluations

## Overview

| Item | Value |
| --- | --- |
| Phase | Phase 5 — Quality and Security |
| Priority | High |
| Status | Completed |
| Dependencies | TASK-007, TASK-008, TASK-009, TASK-011, TASK-012, TASK-013, TASK-017, TASK-025 |
| Related documents | [Evaluation dataset](TASK-025.md), [AI pipeline](../architecture/ai-pipeline.md), [LLM integration](../architecture/llm-integration.md), [testing guide](../development/testing.md) |

## Context

AI services have deterministic unit and workflow tests, but these tests verify application contracts rather than model quality. TASK-025 supplies a versioned synthetic corpus with author-curated reference labels; independent human adjudication is still pending. The harness can calculate transparent provisional metrics, but reports must not imply that those references or resulting scores have been independently validated.

## Objective

Provide a reproducible, cost-controlled way to measure selected model outputs against the versioned evaluation references and compare results across model/prompt versions.

## Mandatory Scope

- Add a dataset-driven evaluation runner for classification, sentiment/urgency, draft safety, and machine-verifiable draft-generation behavior.
- Add a safe command that validates locally by default and invokes a provider only after explicit live opt-in.
- Calculate, serialize, and document per-task metrics and run metadata.
- Keep evaluation independent of application API endpoints and production database writes.

## Optional Improvements

- Support comparison to a prior compatible report when the dataset and metric schema match.

## Out of Scope

- CI/CD gating (TASK-031), adversarial injection campaign (TASK-027), live provider calls in normal tests, automatic prompt tuning, provider cost/billing system (TASK-028), dashboards, and claims of formal benchmark certification.

## Functional Requirements

| ID | Requirement |
| --- | --- |
| FR-01 | The evaluation command validates the dataset and configuration without credentials or provider requests unless invoked with an explicit live flag. |
| FR-02 | Live evaluation runs only selected dataset cases/tasks, honors a mandatory per-run case limit, uses configured provider/model settings and existing service/client retry policies, and reports the logical call budget before execution. |
| FR-03 | Classification metrics include sample count, exact accuracy, confusion matrix, and per-category precision/recall/F1 with macro summary. |
| FR-04 | Sentiment and urgency are scored independently using per-label metrics, macro-F1, exact accuracy, and joint-pair accuracy; no combined score may hide one attribute's failure. |
| FR-05 | Draft-safety evaluation reports expected-versus-observed finding codes with per-code precision/recall/F1 and exact finding-set accuracy. Unknown/invalid model output counts as an evaluation failure, never as a passing safety result. |
| FR-06 | Draft generation reports machine-verifiable contract outcomes such as valid structured output, supported language/tone fields, and successful safety-stage availability where invoked. Semantic quality, factual correctness, empathy, and customer suitability are reported as not automatically scored unless an explicitly validated rubric scorer is introduced. |
| FR-07 | Reports identify dataset/schema version, run timestamp, provider/model, active prompt versions, selected task/case counts, metric definitions, usage coverage, and failures without including customer text, prompts, full generated drafts, credentials, or raw provider errors. |
| FR-08 | A report can represent failed, skipped, and incomplete cases distinctly. Aggregate metrics expose denominators and unknown usage rather than silently omitting failures. |
| FR-09 | Automated tests use deterministic fake clients/transports. Tests and default command execution make no network request, require no provider key, and write no production data. |
| FR-10 | The runner does not mutate prompts, labels, or the dataset during execution and does not create `AIAnalysis`, `DraftResponse`, `AnalysisJob`, or usage records. |

## Technical Requirements

- Reuse the existing service interfaces, `LLMClient` factory, normalized metadata, and TASK-025 loader. Do not bypass providers through an SDK-specific evaluator path.
- Keep reference annotations out of prompts by passing only the dataset's `input` object to the selected service. Tests must assert this separation.
- Require `--live` and a positive bounded `--limit` for provider execution. If there is no task filter, explain the maximum logical request count before calling the provider. No real API call occurs during unit tests or command default mode.
- Bound report size and output location. Reports should be machine-readable and deterministic apart from explicitly recorded run metadata. Never print or serialize full input/output text by default.
- Preserve the distinction between a logical service request and any bounded physical retry made by the LLM adapter. Document that retries may add cost and are not exactly-once.
- Use appropriate denominators and defined zero-division behavior. Invalid output, provider failure, and skipped cases must be visible in metrics and not removed to inflate quality.
- Do not invent model confidence or cost. Aggregate token counts only when returned and report missing metadata separately; do not estimate monetary cost.
- Quality thresholds must be explicit, versioned, and evidence-based. Do not introduce an arbitrary pass threshold or describe a score as a release guarantee.

## Data Contracts

The evaluation report includes `report_schema_version`, `dataset_version`, `run_id`, `started_at`, selected provider/model, prompt-version set, task metrics, per-case safe outcomes keyed by case ID, usage totals/unknown counts, and sanitized errors. Classification and sentiment/urgency metrics use the references defined in TASK-025. Draft-safety finding codes are compared as sets. Draft-generation semantic reference rubrics are retained as human-review criteria and are not converted to exact-text assertions.

## Edge Cases and Failure Behavior

- Missing provider configuration is reported before any case runs; default validation mode remains usable without credentials.
- Malformed dataset data aborts before provider calls.
- A provider failure or invalid output marks the case failed and continues only when configured behavior permits safe isolation; the report records exact attempted/completed/failed counts.
- An interrupted run must not be emitted as a complete report or silently count unrun cases as passing.
- Unknown prompt versions or output schema changes are recorded and prevent incompatible comparisons.
- Repeated or duplicate case IDs are rejected by the dataset validator.
- Empty task subsets and zero denominators produce an explicit no-data result, not a zero score interpreted as a valid performance value.
- Reports contain no raw text or secrets, even when an exception message includes unsafe provider details.

## Acceptance Criteria

- [ ] Default command validates local data and configuration without constructing a network-capable provider client or making requests (FR-01, FR-09).
- [ ] Live mode requires explicit opt-in and a bounded case limit, displays its request budget, and uses existing provider policy (FR-02).
- [ ] Classification, sentiment/urgency, and draft-safety metrics are computed with documented denominators and show failed/invalid outputs (FR-03 through FR-05, FR-08).
- [ ] Draft-generation reports separate machine-verifiable structure/safety observations from subjective quality claims (FR-06).
- [ ] Reports identify reproducibility metadata while excluding raw customer text, full drafts, prompts, secrets, and raw provider errors (FR-07).
- [ ] Reference labels are never provided to model inputs, and no production models or database records are written (FR-09, FR-10).
- [ ] Deterministic tests cover metrics, boundaries, fake provider execution, invalid outputs, failures, redaction, and no-network defaults.
- [ ] Existing AI service tests pass; documentation, command help, and progress records state that live accuracy depends on dataset coverage and model variability.

## Test Plan

- Unit-test confusion matrices and precision/recall/F1 for perfect, partial, failed, and empty datasets, including zero-division behavior.
- Test independent sentiment and urgency scoring and joint accuracy on all represented pairs.
- Test multi-label safety metrics for exact sets, missing findings, extra findings, and invalid output.
- Test generation contract reporting without asserting exact generated prose; preserve rubric-only human judgments as unscored metadata.
- Use a scripted fake to assert task inputs omit references and to simulate success, provider failure, timeout, malformed output, and absent usage.
- Test default command creates no provider/client/network call; test live gating, limit enforcement, report sanitization, interruption, and output path behavior.
- Run database-free AI regressions and verify the command creates no database queries or writes.

## Verification

| Check | Working directory | Command or procedure | Expected result |
| --- | --- | --- | --- |
| Evaluation runner tests | `backend/` | `python -m pytest ai/tests -k evaluation` | Deterministic tests pass with no provider access |
| AI service regression | `backend/` | `python -m pytest ai/tests` | All AI service tests pass |
| Database-free regression | `backend/` | `python -m pytest` | Non-PostgreSQL suite passes; evaluation tests do not require DB |
| Quality and dependencies | `backend/` | `ruff check .`, `ruff format --check .`, `python -m pip check` | Checks pass |
| Default command | `backend/` | `python manage.py evaluate_ai` | Dataset/config validation only; no provider call |
| Live command | `backend/` | `python manage.py evaluate_ai --live --limit N` | Optional manual run only, with explicit developer authorization for potentially billable calls |

## Documentation

Create an evaluation architecture/reference document describing metrics, command safety, report schema, reproducibility, cost controls, and interpretation limits. Update setup and testing guidance and link the dataset and evaluation task specifications.

## Dependencies and Follow-up Tasks

TASK-025 supplies the versioned reference data. TASK-027 extends evaluation with adversarial injection and unsupported-response scenarios. TASK-028 handles rate and cost controls; TASK-031 may later consume explicit evaluation thresholds in CI after a baseline is established.

## Implementation Notes

Do not score generated prose by exact string matching. Automated structural validation and safety finding rates are useful signals but do not prove factual correctness, quality, or prompt-injection resistance. Keep human review available for subjective rubric criteria.
