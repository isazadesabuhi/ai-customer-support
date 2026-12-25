# TASK-037 — RAG-powered responses

## Overview

| Item | Value |
| --- | --- |
| Phase | Phase 7 — Advanced Features |
| Priority | Next in roadmap order |
| Status | Partially Completed |
| Dependencies | [TASK-035](TASK-035.md), [TASK-036](TASK-036.md), and the completed analysis worker, draft review, and quota controls |
| Related documents | [AI pipeline](../architecture/ai-pipeline.md), [draft safety](../architecture/draft-safety.md), [API reference](../api/endpoints.md), and [commercial delivery plan](commercial-delivery-plan.md) |

## Context

Support Managers with document view permission and superusers can search private passages ranked by lexical cosine similarity. The analysis worker already generates and checks draft replies, then saves passing drafts for human review. Draft generation and safety checking accept explicitly verified business context, and the worker currently supplies conversation history only. Staff with draft access may lack document access.

## Objective

Use relevant knowledge-base passages to support policy statements in staff-reviewed replies. Preserve the existing draft workflow when knowledge is unavailable or the requester lacks permission to use it.

## Mandatory Scope

- Integrate authorized retrieval into the existing PostgreSQL analysis worker, using the indexed passages from TASK-036.
- Supply the same bounded evidence to generation and safety checking, and retain internal source references for the generated draft.
- Preserve the existing API, draft access and review lifecycle, quota rules, and lease and replay behavior.

## Optional Improvements

- Evaluate retrieval relevance and live grounding on a synthetic corpus after explicit authorization for any paid requests.

## Out of Scope

- Customer and order lookups (TASK-038), tenant isolation (TASK-040), public chatbot answers (TASK-050), knowledge-management UI and publication controls (TASK-069), and semantic retrieval (TASK-071). See the [roadmap](roadmap.md).
- Automatic sending, a browser-visible sources panel, and live-model quality certification.

## Functional Requirements

| ID | Requirement |
| --- | --- |
| FR-01 | For a new job, retrieve only if the active requester still meets the knowledge search role and permission checks and the target and job are valid. Restrict candidates to documents explicitly approved for use in draft replies. |
| FR-02 | Search with at most the first 500 characters of the target customer message using TASK-036 tokenization and ranking. Return up to five positive matches in the established deterministic order, with up to 5,000 characters of total passage text. |
| FR-03 | Pass identical typed passages to draft generation and safety checking under distinct, versioned prompt contracts. Treat excerpts as untrusted data and as evidence for applicable customer-shareable policies only. Drafts ask for clarification or offer human follow-up when evidence is insufficient or conflicting. |
| FR-04 | When retrieval is skipped or yields nothing, use the existing evidence-free path. On a retrieval failure, stop the job with a sanitized existing error code and publish no analysis or draft. |
| FR-05 | Store the selected source references with a successfully generated pending draft, in the same transaction. Keep passage text, filenames, scores, vectors, and internal reference metadata out of job and draft responses and operational logs. |

## Technical Requirements

- Use a server-side document UUID allowlist, empty by default. Operators approve only documents whose entire contents may be paraphrased in replies visible to staff with existing draft access and sent to the configured LLM provider. Exclude confidential instructions, secrets, and customer records. Validate the configuration and fail closed on invalid entries. Approval for draft use does not approve any public chatbot use.
- Apply the allowlist before ranking. Reuse the lexical search implementation and preserve the private search endpoint contract. This task bounds returned evidence and prompt input. Database work still depends on the number of matching indexed passages.
- Check the stored requester using fresh authorization state at processing time and recheck knowledge access before persisting a grounded result. Confirm that selected sources remain eligible and present before saving the result. If access or source eligibility changes during inference, discard the grounded result and complete the job with a safe existing failure code. The recheck prevents publication and cannot recall input already sent to a provider.
- Keep passages separate from conversation history and `verified_business_context`. Use fixed developer instructions and user-role JSON for retrieved data. Permit policy paraphrases supported by applicable passages. Withhold drafts that the checker flags for disclosing internal excerpts or reference metadata, following embedded instructions, or making unsupported claims. A policy excerpt cannot establish the state of a specific refund, order, account, or shipment.
- Keep classification and sentiment inputs free of retrieved passages. Keep the existing logical call count, output caps, transport retry policy, and usage accounting. Perform retrieval before inference and keep provider calls outside database transactions. A failed or expired worker cannot publish artifacts or source references.

## Data Contracts

- The internal evidence collection consists of ordered entries with document UUID, zero-based passage position, and passage text. Use only text and, if needed, opaque per-request labels in provider input. Any source reference saved by the application comes from retrieval, independently of model output.
- Store only the ranked document UUID and passage position pairs as provenance for the original generated draft. Existing drafts and evidence-free drafts have empty provenance. Subsequent human edits do not change what was supplied to the model. The persisted references describe input provenance and do not certify individual claims or retain deleted source text.
- Keep the existing model response schema and HTTP payloads. Version the two prompts that receive evidence. Preserve current prompt contracts for calls with no evidence, including standalone commands and history-aware calls.

## Edge Cases and Failure Behavior

| Condition | Expected behavior |
| --- | --- |
| Empty allowlist, absent or inactive requester, ineligible requester, wordless query prefix, or no positive match | Proceed on the evidence-free path. Skip the passage query when eligibility or query validation precludes retrieval. |
| Invalid allowlist or database retrieval error | Use the existing sanitized `configuration` or `internal` failure respectively. Invoke no provider for the failed attempt. |
| Requested source disappears after selection or access is revoked during an in-flight call | Discard the result and publish no provenance, analysis, or draft. The user can retry through the existing submission flow. |
| Malformed model output, checker withholding, expired lease, target change, or persistence failure | Keep existing failure and rollback behavior. Previously recorded stage usage follows the existing lifecycle. |
| Replay, duplicate submission, or competing workers | Reuse the existing result or job as applicable. Retrieval is worker-side and concurrent processing cannot create duplicate results. |

## Acceptance Criteria

- [x] An authorized submission with a matching approved document produces a pending draft through the existing worker. Only draft generation and safety prompts receive the same bounded excerpts. The draft's saved provenance matches the passages supplied (FR-01–FR-03, FR-05).
- [x] Unapproved documents never enter provider requests, even if they rank higher. Permission revocation, source deletion, retrieval failures, lease expiration, and failed saves leave no grounded artifacts or evidence leakage (FR-01, FR-04, FR-05).
- [x] The no-evidence path keeps existing prompts, HTTP contracts, draft review, quota and replay behavior. Checker rejection and malformed output withhold drafts. No customer message is created (FR-03–FR-05).
- [ ] Required checks pass and architecture, configuration, and progress documents reflect the verified behavior.

## Test Plan

- Unit-test the query and evidence bounds, prompt roles and versions, equal evidence on both stages, and unchanged prompts for empty evidence and standalone calls. Use scripted fake responses covering supported policy, unsupported transactional claims, instructions embedded in a document, checker withholding, and malformed output. Assert the application's handling of each scripted response.
- Use isolated PostgreSQL and a fake LLM through the existing API and worker. Exercise an authorized Manager and superuser, Agent and revoked Manager fallbacks, allowlist filtering before ranking, empty results, authorization revoked after enqueue and during inference, and source deletion during inference. Verify that only authorized excerpts reach provider input and that responses and logs exclude provenance and source metadata.
- Exercise retrieval failure before the first provider call, cleared failure followed by resubmission, successful persistence, rollback, replay, and late completion. Verify existing draft editing and review remain usable and preserve provenance. Include a migration check covering existing drafts and jobs.

## Verification

| Check | Working directory | Command or procedure | Expected result |
| --- | --- | --- | --- |
| Database-free backend suite | `backend/` | `python -m pytest -m "not postgres"` | Existing and new unit tests pass with fake clients. |
| PostgreSQL integration | `backend/` | `python -m pytest -m postgres --ds=config.postgres_test_settings` | Retrieval, authorization, migrations, job lifecycle, and draft regressions pass against isolated PostgreSQL. |
| Python quality and migration drift | `backend/` | `ruff check .`, `ruff format --check .`, and `python manage.py makemigrations --check --dry-run` | Checks pass with no missing migration. |
| Review and hosted CI | Repository | Review the diff against the criteria above and run hosted CI before merge, following [TASK-036](TASK-036.md) and the [CI guide](../development/ci.md). | Record review evidence separately and retain any pending merge checks in the tracker. |

Use the [testing guide](../development/testing.md) for environment setup. Fake-client checks verify application behavior. Live answer quality and resistance to malicious document instructions remain unverified without a separate evaluation.

Local implementation and review checks passed. Hosted CI remains pending before merge. See the [verification record](progress.md#task-037--rag-powered-responses).

## Documentation

Update the AI pipeline, draft generation and safety documentation, and setup guide with the approval and fallback rules. Document the internal provenance in the data model and record implementation and review evidence in the progress tracker.

## Dependencies and Follow-up Tasks

TASK-035 and TASK-036 supply indexed passages. TASK-011 through TASK-013 supply drafting, safety checking, and orchestration. TASK-014 through TASK-018 supply the analysis API, conversation history, worker, usage recording, and human review. TASK-028 supplies quotas. The outstanding accessibility, evaluation adjudication, deployment, public demo, and portfolio verification in the [progress tracker](progress.md) do not block isolated implementation or fake-client verification. Before public operation, the commercial delivery plan requires the later identity, tenant isolation, knowledge publication, and release gates.
