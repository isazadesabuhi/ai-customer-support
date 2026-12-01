# TASK-025 — Curate an AI Evaluation Dataset

## Overview

| Item | Value |
| --- | --- |
| Phase | Phase 5 — Quality and Security |
| Priority | High |
| Status | Partially Completed |
| Dependencies | TASK-006, TASK-008, TASK-009, TASK-011, TASK-012, TASK-015 |
| Related documents | [AI pipeline](../architecture/ai-pipeline.md), [classification](../architecture/message-classification.md), [sentiment and urgency](../architecture/sentiment-urgency.md), [draft generation](../architecture/draft-generation.md), [draft safety](../architecture/draft-safety.md), [fictional support data](../development/sample-data.md) |

## Context

The project has prompt and service unit tests using fictional examples, but no separately versioned evaluation corpus with documented reference labels and coverage. Seed data serves manual development and must not become an accidental source of test answers or be loaded into model prompts with its expected labels.

## Objective

Create a versioned, human-reviewed, entirely synthetic evaluation dataset that can measure selected AI service behavior and support later automated scoring and adversarial testing.

## Mandatory Scope

- Add a machine-readable, versioned corpus and schema/loader validation.
- Cover classification, independent sentiment/urgency, response-generation constraints, and draft-safety findings.
- Separate model inputs from reference annotations and provenance.
- Document annotation rules, coverage, limitations, and update policy.

## Optional Improvements

- A separate long-form discussion log may supplement the required case-by-case adjudication CSV.

## Out of Scope

- Running models or calculating metrics (TASK-026), prompt-injection red-team execution (TASK-027), production seed-data changes, live customer data, provider-specific benchmark claims, and database storage.

## Functional Requirements

| ID | Requirement |
| --- | --- |
| FR-01 | Every case has a stable unique ID, dataset schema version, supported evaluation task, synthetic input, and reference annotation appropriate to that task. |
| FR-02 | Classification examples cover all seven supported categories, including difficult category boundaries and messages in more than one language. |
| FR-03 | Sentiment and urgency annotations use only the existing enum values and cover all three labels independently, including all nine sentiment/urgency pairings and cases where event severity differs from expressed emotion. |
| FR-04 | Draft-safety examples cover each supported finding code and valid no-finding cases, with candidate draft, customer request, language, and only explicitly provided verified facts needed for reference decisions. |
| FR-05 | Draft-generation cases specify input language/tone, optional synthetic facts, and machine-verifiable or human-review criteria; they do not require a single exact prose answer. |
| FR-06 | Coverage validation reports missing required categories, label combinations, task types, malformed annotations, duplicate IDs, or invalid schema versions before consumers use the corpus. |
| FR-07 | Reference labels, explanations, prohibited claims, and expected findings are never included in model input. The loader exposes task input and evaluation metadata as distinct structures. |
| FR-08 | Dataset changes are versioned and documented. Updating examples does not modify TASK-006 seed records or production database state. |

## Technical Requirements

- Store only invented support messages and facts for the fictional Ternwick Circuit Supply context. Do not include real customer data, email addresses, phone numbers, payment information, credentials, or externally sourced copyrighted customer text.
- Use stable IDs and an explicit schema version. Declare the customer's source language as separate case metadata, not model input, and validate it against supported corpus languages. Validate exact supported category, sentiment, urgency, response language, tone, and safety code values against code-owned choices or documented constants.
- Keep reference annotations in fields not serialized into prompts. Tests must demonstrate that prompt builders receive only the case input and supplied facts/history.
- Keep dataset loading deterministic and database-free. Do not make provider calls during loading, validation, test collection, or seed commands.
- Include the annotation rationale and expected ambiguity policy without representing subjective labels as calibrated probabilities.
- Document dataset size, per-label coverage, language coverage, version, intended use, known limitations, and a review process for disputed labels.

## Data Contracts

Each case contains: `case_id`, `schema_version`, `source_language`, `task`, `input`, `reference`, and a concise `rationale`. `source_language` declares the synthetic customer's language as metadata and is excluded from model input. `input` contains only service inputs such as customer text, explicit response language/tone, optional bounded history, verified context, or a candidate draft for safety checks. `reference` contains the relevant expected category, sentiment/urgency pair, expected finding-code set/outcome, and generation rubric/checklist. Task-specific fields are required only for the corresponding task type; unsupported fields are rejected or explicitly versioned.

## Edge Cases and Failure Behavior

- Invalid JSON/JSONL encoding, duplicate IDs, unknown fields/labels, missing annotations, duplicate finding codes, or unsupported versions fail dataset validation with the case ID and field name, without echoing full customer text.
- Unsupported declared source language and missing required language coverage fail validation; declared source language is not passed to service prompts.
- Coverage gaps are reported as validation failures rather than silently treated as representative coverage.
- A valid but ambiguous message may use an explicit `other`/neutral/normal reference only when its rationale supports that label; do not substitute defaults for missing labels.
- Dataset references must remain unavailable to prompt construction and normal development seed commands.
- Updating the annotation policy requires a documented dataset version change and review of affected historical evaluation comparisons.

## Acceptance Criteria

- [x] A versioned, synthetic evaluation corpus covers each planned task and its required label sets and boundary cases (FR-01 through FR-05).
- [x] A database-free validator rejects malformed records, duplicate identifiers, invalid labels, and coverage gaps with sanitized diagnostics (FR-06).
- [x] Tests prove reference annotations are not passed into service prompts (FR-07).
- [x] Dataset changes do not affect sample-data seeding, application models, or migrations (FR-08).
- [x] Annotation policy, coverage summary, versioning, intended use, and limitations are documented.
- [x] Dataset validation tests and existing AI service tests pass; lint/type/format checks for changed code pass.
- [x] No paid API call, customer-data import, database write, or model evaluation is performed as part of dataset loading/validation.
- [ ] A human reviewer has adjudicated the complete reference set and the decisions are recorded with provenance.

## Test Plan

- Validate each dataset task type and enum against current service schemas.
- Test missing/extra fields, bad types, duplicate IDs/codes, invalid encodings/versions, and malformed reference structures.
- Assert required category and sentiment/urgency coverage, all nine paired labels, supported safety findings, and multilingual examples.
- Assert expected references never appear in generated LLM messages for each service using fake clients or prompt-builder tests.
- Run validator with no database or provider credentials and verify no writes/network access.
- Run existing classification, sentiment/urgency, draft-generation, safety, and seed-data regressions.

## Verification

| Check | Working directory | Command or procedure | Expected result |
| --- | --- | --- | --- |
| Evaluation dataset validation | `backend/` | `python -m pytest ai/tests -k evaluation_dataset` | Dataset and schema tests pass without database/provider access |
| AI service regressions | `backend/` | `python -m pytest ai/tests` | AI service tests pass |
| Seed-data regression | `backend/` | `python -m pytest tests/test_seed_inventory.py` | Existing fictional seed corpus remains unchanged |
| Backend quality | `backend/` | `ruff check .`, `ruff format --check .`, `python -m pip check` | Checks pass |

## Documentation

Maintain the [evaluation dataset architecture reference](../architecture/ai-evaluation-dataset.md), [case-by-case technical audit](../evaluation/TASK-025-technical-audit.md), and [human review package](../evaluation/TASK-025-review-guide.md). Keep testing guidance and documentation indexes aligned with dataset changes.

## Dependencies and Follow-up Tasks

TASK-026 consumes the corpus to calculate metrics. TASK-027 adds adversarial prompt-injection and unsupported-response evaluation. The seed data in TASK-006 is context for synthetic examples, not itself a gold benchmark unless individual records are separately reviewed and transformed.

## Implementation Notes

Reference labels are evaluation metadata, never prompt content. Keep generation references rubric-based because multiple correct customer replies can satisfy the same request; exact-string matching would reward imitation rather than correctness.

## Current implementation and review status

The current corpus is schema version `2`, dataset version `1.2.0`, with 38 synthetic cases. The loader enforces declared source languages, lowercase slug identifiers, and one-to-eight distinct generation rubric checks. An audit added primary-intent boundaries, a neutral late-order sentiment case, language/tone checks, and a second applicable finding for an off-topic draft that also asserts unverified business hours. Historical `1.1.0` evaluation reports are not directly comparable with `1.2.0`.

The case-by-case technical review and human review form are in the [TASK-025 review package](../evaluation/TASK-025-review-guide.md). A separate blind AI-assisted technical review is recorded there; it does not satisfy the human review requirement. All 38 human decision fields remain blank and awaiting review. Consequently this task remains **Partially Completed** until a human adjudicates the references and the accepted decisions are applied in a versioned dataset.

An independent implementation review found no confirmed code, privacy, or prompt-isolation defect. It found and corrected a stale TASK-027 data-contract description that omitted schema-v2 `source_language` metadata. The case ambiguities documented in the review package remain for human adjudication.
