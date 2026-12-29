# TASK-067 — AI conversation summaries

## Overview

| Item | Value |
| --- | --- |
| Phase | Phase 7 — Advanced Features |
| Status | Completed |
| Dependencies | Completed TASK-015 through TASK-018, TASK-021, and TASK-040 |
| Related documents | [Commercial delivery plan](commercial-delivery-plan.md), [AI pipeline](../architecture/ai-pipeline.md), [Workspace architecture](../architecture/workspaces.md), [API reference](../api/endpoints.md) |

## Context and objective

Staff currently read paginated messages to recover a conversation's issue, unanswered questions, and prior actions. Add an on-demand summary to the authorized conversation detail view so staff can resume work and inspect the original messages alongside it.

## Mandatory scope

- Summarize a bounded, deterministic selection of customer and human agent messages in English for the staff workspace.
- Record the source revision, ordered source message IDs, coverage and generation time. Display coverage and prompt staff to refresh after a source change.
- Separate recorded conversation status and source coverage from AI descriptions of reported facts and actions. Treat the latter as advisory.
- Run provider requests in the existing standalone workspace worker and share the existing PostgreSQL-backed AI admission limits.

## Functional requirements

| ID | Requirement |
| --- | --- |
| FR-01 | Authorized staff can read the summary state and request generation from the conversation detail page. The customer message history stays available. Empty conversations show that there are no eligible messages. |
| FR-02 | The worker uses at most the 12 most recent customer and agent messages, up to 8,000 content characters in total, in chronological order. Order by timestamp and UUID. Use a prefix of the newest message when it alone exceeds the character budget. Exclude system messages and signal when the source window is incomplete. |
| FR-03 | Return a structured customer issue, reported facts, unresolved questions, and recent actions. Model text attributes claims and actions to the speaker and uses empty lists when evidence is absent. Show conversation status and coverage from database records. Preserve the existing source text. |
| FR-04 | A completed result is current only while its bounded source snapshot matches the recorded revision. When the latest source changes, do not return the stale summary text. Staff can request a refresh. Saved and active requests for the same conversation reuse their current result or active work. |
| FR-05 | Timeout, malformed output, lost access, changed sources, and expired worker claims have sanitized outcomes. Failed or expired work can be retried subject to quota. Concurrent admission and finalization preserve one active request and prevent an older worker from publishing over a newer request. |

## Technical requirements

- The API uses the existing workspace host routing, session authentication, private cache headers, and CSRF enforcement. Require conversation, message, and summary read grants. POST additionally requires the summary generation grant. Provision those grants for existing support roles. The worker rechecks requester permissions before inference and finalization.
- Use a workspace-scoped one-to-one summary record that can also hold queue and lease state. Reuse the standalone worker command and keep inference outside database transactions. A short worker claim transaction and a claim identifier fence stale workers. Preserve other analysis work and the command's one-job behavior for `--once`.
- Reuse the provider-neutral client, structured-output validators, and transactional AI quota counters. Reserve one bounded stage's worst-case output and configured attempts. Treat all conversation text as untrusted. Do not send customer profiles, identity links, approved documents, prior summaries, staff IDs, or system messages.
- Compute a deterministic revision from the exact selected message IDs, order, senders and content excerpts, coverage, and prompt version. Check it at admission, before inference, during finalization, and on reads. Bound the source read even for large conversations.

## Data contracts and failure behavior

| Boundary | Contract |
| --- | --- |
| `GET /api/conversations/{id}/summary/` | `200` with `status` of `empty`, `missing`, `queued`, `running`, `current`, `stale`, or `failed`. Only `current` returns the summary content. Return recorded conversation status and a safe failure code when applicable. |
| `POST /api/conversations/{id}/summary/` | Omit the body or submit `{}`. Returns `202` for newly queued or active work or `200` for current results. Respond with `409` when no eligible messages exist and use existing quota and authentication responses. The client polls GET. |
| Summary payload | `customer_issue` is bounded nonblank plain text. `reported_facts`, `unresolved_questions`, and `recent_actions` are lists of at most four bounded nonblank plain-text entries. Also return generated time, source count, and whether source coverage is incomplete. |
| Failure behavior | Provider failures and malformed output produce a failed request and publish no candidate. Changes to the selected source or loss of requester access before finalization prevent publication. Expired claims are eligible for replacement. Unauthorized cross-workspace requests follow the existing routing and permission rules. |

## Acceptance criteria and verification

- [x] Authorized staff can queue, read, and refresh a structured result and see the original conversation. Verified with a local browser using synthetic data and fake responses.
- [x] Tests cover scope and permissions, snapshot limits and changes, output validation, provider failure, resubmission, concurrent requests, lease expiry, and isolation across workspace databases.
- [x] The database-free and isolated PostgreSQL suites, Ruff, Django checks, migration drift checks, and frontend lint, formatting, types, tests and production build passed.
- [x] The API, source and refresh policy, and workspace upgrade steps are documented. Live provider evaluation remains outside these gates.

See the [implementation and review evidence](progress.md#task-067--ai-conversation-summaries).

## Follow-up

Background automatic refresh, customer-facing summaries, analytics, translation of the staff application, and use of summaries as grounding for future drafts belong to future work.
