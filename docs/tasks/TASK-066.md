# TASK-066 — Automatic language detection and multilingual support

## Overview

| Item | Value |
| --- | --- |
| Phase | Phase 7 — Advanced Features |
| Priority | Before the customer communication and chatbot phases |
| Status | Completed |
| Dependencies | Completed TASK-008 through TASK-012 and TASK-013 through TASK-018 for AI processing and staff review, plus [TASK-037](TASK-037.md) for grounding and [TASK-040](TASK-040.md) for workspace isolation |
| Related documents | [Commercial delivery plan](commercial-delivery-plan.md), [AI pipeline](../architecture/ai-pipeline.md), [Workspace architecture](../architecture/workspaces.md), [API reference](../api/endpoints.md) |

## Context

The staff analysis endpoint queues a stored customer message. The worker classifies it, analyzes sentiment and urgency, generates a draft, and runs an advisory safety check. Classification and sentiment prompts already accept multilingual text. Draft generation and safety accept English and French, but the worker uses English by default and the staff panel submits an empty request. A successful job saves the analysis and pending draft together.

## Objective

Select the reply language automatically for the existing staff workflow, let an authorized agent choose the language for a new analysis, and show staff which language was detected and used when they review the result.

## Mandatory scope

- Detect English, French, or unknown from the current stored customer message during queued staff analysis.
- Use one resolved language for draft generation and safety review. Carry that language through the saved result and staff review UI.
- Provide a per-workspace fallback and a per-request agent override. Keep the existing review and grounding rules.

## Out of scope

- Additional reply languages require client requirements and validation data. Translation of the staff application and translation of stored messages are outside this task.
- Chatbot language settings and multilingual replies belong to TASK-049 and TASK-050. Automatic analysis on message arrival belongs to TASK-045.
- Reprocessing completed analyses and bulk language detection for historical messages are outside this task.

## Functional requirements

| ID | Requirement |
| --- | --- |
| FR-01 | Detect the language of the current customer message independently of its topic, classification, or requested reply language. Use `und` for unsupported languages, insufficient evidence, and mixed-language messages without a clear dominant supported language. Prior turns, approved knowledge, and agent preferences do not influence detection. |
| FR-02 | Resolve the reply language in this order: explicit agent selection, detected supported language, workspace fallback. The workspace fallback defaults to English. Detect language even when the agent supplies an override. The workspace fallback is an operator setting on the standalone workspace worker. |
| FR-03 | Pass the same resolved language to generation and safety. Preserve customer text, existing label keys, and approved grounding inputs. A language mismatch identified during safety review withholds the draft under the existing safety policy. A passing candidate enters pending human review. Review decisions create no customer message. |
| FR-04 | Persist the detected language on the saved analysis and the selected generation language on the generated draft. Return these values on authenticated analysis and draft reads. Preserve them across retries of reads and human edits. The draft language records the generation target. |
| FR-05 | The staff analysis panel offers Automatic, English, and French before submission. Automatic is the default. The completed result shows the detected language and, when available, the draft language. Draft review shows the generation language on reload. Use accessible labels and identify unknown detection separately from missing historical metadata. |
| FR-06 | Preserve active-job reuse and the existing saved-analysis response. The accepted language choice belongs to the job that won admission. A replay with a different choice still returns the existing job or analysis and does not change the result or consume quota. |

## Technical requirements

- Use the existing provider-neutral LLM client and structured-output validators for a bounded detection step. Send only the target text as untrusted data and request the allowlisted language result. Keep the provider call inside the existing workspace worker and analysis lease. Account for the new call in output reservations, retry budgets, and stage execution metadata. Keep raw text and provider output outside logs and safe API errors.
- Reuse the standalone worker's workspace environment for the default reply language. Validate the setting as `en` or `fr`, with `en` when unset. Document worker startup validation and use a consistent default across workers for one workspace. Verify that distinct workspaces can use different defaults with the shared API.
- Persist the accepted override at queue admission and apply the existing authorization, CSRF, object and workspace checks. Save successful language metadata with the existing atomic analysis and draft transaction after the current message and lease checks. Keep detection and draft metadata subject to the same visibility rules as their parent records.
- Keep standalone AI service and management command defaults and explicit language arguments compatible. Document a coordinated rollout that brings workspace schemas, shared API quota reservations, and worker behavior into sync before resuming job processing.

## Data contracts

| Boundary | Contract |
| --- | --- |
| Analysis POST | An omitted body or `{}` requests automatic selection. `{"language":"en"}` and `{"language":"fr"}` request an override. The endpoint still accepts only its documented JSON shape and rejects invalid, null, or extra fields. |
| Detection result | The structured result has one `language` field, exactly `en`, `fr`, or `und`. Invalid provider output uses the workflow's safe failure contract. |
| Saved analysis | Add nullable `detected_language` to the analysis representation in job and saved-analysis responses. A new successful analysis stores `en`, `fr`, or `und`. `null` identifies absent legacy metadata. |
| Generated draft | Add nullable `language` to draft representations in job results and on draft list and detail. New generated drafts store `en` or `fr`. Existing drafts can have `null`. The field is read-only. |

Migration must preserve existing records and their result status. Previously queued jobs keep their English reply target. Clients must tolerate absent additive response fields during a frontend rollout.

## Edge cases and failure behavior

- Short but clear messages can produce a supported code. Empty or otherwise ineligible messages follow existing target validation. Ambiguous fragments, identifiers, emoji-only eligible inputs, or instructions embedded in customer text must not be treated as an explicit reply preference.
- A timeout, unavailable provider, malformed result, or unsupported result token uses the applicable existing sanitized job failure. `und` is a valid result and uses the configured fallback when no override is present.
- Withheld drafts, stale leases, changed targets, and lost authorization follow the existing workflow rules. A failed job writes neither a successful analysis nor a draft. An eligible resubmission after failure may use a new preference under the existing quota rules.
- Concurrent submissions with different preferences must commit at most one active job and a single reservation. Polling, completed replay, and draft edits must preserve the committed metadata.

## Acceptance criteria

- [x] English, French, unknown, and explicit override scenarios exercise FR-01 through FR-03 in the worker. Generation and safety receive the same resolved language.
- [x] Saved results, legacy records, pending draft review, and staff controls satisfy FR-04 and FR-05.
- [x] Replays, concurrent submissions, authorization failures, provider failures, and stale jobs satisfy FR-06 and preserve quota, workspace, and persistence boundaries.
- [x] Required local verification passes and the API, architecture, and setup guides describe the resulting behavior.

## Test plan

- Use synthetic English and French messages, ambiguous and mixed messages, unsupported messages, and text containing a false instruction about reply language. Inspect detector input and validate output handling with fake clients. Cover successful detection, unknown, malformed or missing output, timeout, and provider failure. Use a mocked safety finding to verify draft withholding.
- Use isolated PostgreSQL with fake providers to exercise real endpoint, queue, worker, polling, and draft review paths. Cover both override values, conflicting detection and override, each configured fallback, migration of legacy records and queued jobs, changed message, expired lease, and concurrent replay with different preferences. Verify quota math and workspace isolation.
- Use frontend tests for request payloads, response parsing, legacy payloads, selection before submission, and language display in analysis and draft review. Check keyboard operation and accessible names for the new control.

## Verification

| Check | Working directory | Command or procedure | Expected result |
| --- | --- | --- | --- |
| Backend regression | `backend/` | `python -m pytest -m "not postgres"` and `python -m pytest -m postgres --ds=config.postgres_test_settings` | Both suites pass, including workspace and migration coverage. |
| Backend quality | `backend/` | `ruff check .`, `ruff format --check .`, `python manage.py check --settings=config.test_settings`, and `python manage.py makemigrations --check --dry-run --settings=config.test_settings` | Clean lint, format, Django, and migration checks. |
| Frontend | `frontend/` | `npm run lint`, `npm run format:check`, `npm run typecheck`, `npm run test:run`, and `npm run build` | All checks pass. |
| Staff workflow | Local isolated workspace | With synthetic data and fake responses, use the reply language control by keyboard and open a saved draft in the review panel. | The selection is operable, the outcome is visible, and the draft is pending human review. |
| Documentation | Repository root | Verify local links and run `git diff --check`. | Links resolve and the diff has no whitespace errors. |

Fake responses verify request construction, selection, and policy behavior. Live detection accuracy and draft quality require authorized evaluation with representative messages and should be recorded separately in the progress tracker.

See the [implementation and review evidence](progress.md#task-066--automatic-language-detection-and-multilingual-support).

## Documentation and follow-up

Update the API reference, AI pipeline and data model documentation, workspace setup and rollout guidance, and the progress tracker. TASK-049 can build on the fallback policy for chatbot settings. TASK-050 can reuse the detection and selection rules once the public chatbot authorization and publication boundaries are in place.
