# TASK-014 — Create the AI Analysis Endpoint

## Task information

| Item | Value |
| --- | --- |
| Project | AI Customer Support Assistant |
| Phase | Phase 3 — AI Workflow |
| Priority | Critical |
| Prerequisites | TASK-002 through TASK-005, TASK-010 through TASK-013 |
| Implementation status | Not Started |
| Next task | [TASK-015 — Add Conversation Context](TASK-015.md) |

## Objective

Expose one authenticated support operation that runs the TASK-013 workflow for a stored customer message. Persist the validated analysis and pending draft only after all required stages pass. Keep failed, invalid, and flagged candidates out of the database and API response.

Before editing, inspect [endpoint conventions](../api/endpoints.md), [authentication and authorization](../architecture/authentication.md), existing role provisioning, the [support data model](../architecture/data-model.md), and the implemented TASK-013 result and errors. Verify Git status and database access.

## Scope

- Add a single synchronous JSON endpoint and a small application boundary for coordinating workflow execution and persistence.
- Reuse Django session authentication and CSRF, support role provisioning, existing DRF conventions, `AIAnalysis`, and `DraftResponse`.
- Keep model schema changes out of scope. Preserve existing public endpoints and registrations.
- Exclude conversation history, async jobs, new usage storage, regeneration, draft editing, approval, sending, and frontend changes.

## 1. HTTP contract

`POST /api/conversations/{conversation_id}/messages/{message_id}/analysis/`

Use UUID paths with trailing slashes. Accept an empty body or an empty JSON object. Reject extra fields and non-object JSON. Read the stored message once the caller and target are authorized. The client cannot provide message text, facts, prompt settings, statuses, identifiers in the body, or provider configuration. Use workflow defaults for this first endpoint. Restrict analysis to customer-authored messages.

| Result | Status | Contract |
| --- | --- | --- |
| New analysis and pending draft created | `201` | Return the allowlisted analysis and draft fields for an internal reviewer. |
| Analysis already exists | `200` | Return the existing analysis with `draft: null`. Make no new provider request on a sequential replay. |
| Invalid request or ineligible sender | `400` | Return a sanitized validation error. |
| Missing authentication, CSRF, role, or permission | `403` | Reject before evaluating or exposing records. |
| Conversation or message missing, or message belongs to a different conversation | `404` | Use the same generic response for missing and mismatched targets. |
| Target changed during inference | `409` | Ask the caller to refresh and retry. Discard the stale result. |
| Candidate withheld by safety check | `422` | Return a stable application code and a short generic message. |
| Provider returns invalid structured output | `502` | Return a generic upstream-output failure. |
| Provider configuration, authentication, rate limit, or transient service failure | `503` | Return a generic temporarily unavailable response. |
| Provider timeout | `504` | Return a generic timeout response. |

Preserve existing `405`, `415`, and generic `500` conventions. Apply private, no-store caching. Use explicit serializers for the API result. Return analysis ID, target message ID, category, sentiment, urgency, and nullable confidence. For a newly checked draft, return ID, text, status, and `requires_human_review: true`. The current schema does not identify which draft was produced and checked alongside an existing analysis, so replay returns `draft: null`. Future draft endpoints belong to TASK-018. Omit raw model explanations, checker details, prompts, usage, and provider request IDs from this initial API response.

Illustrative response for a newly created analysis:

```json
{
  "analysis": {
    "id": "a9778490-e7a6-45dd-8ace-bdff9510eb7a",
    "message_id": "67b34060-17ea-4c60-92cb-0f3c1d62157f",
    "category": "shipping",
    "sentiment": "neutral",
    "urgency": "normal",
    "confidence": null
  },
  "draft": {
    "id": "83f6545f-13ab-4709-a133-8f5086c1b3cf",
    "text": "Could you share your order reference so we can check?",
    "status": "pending",
    "requires_human_review": true
  }
}
```

## 2. Access model

Require an active support role or active superuser and explicit permissions for reading the target and creating and returning analysis and draft records. Reuse `support.view_conversation`, `support.view_message`, and the existing Django add and view permissions for `AIAnalysis` and `DraftResponse`. Update both support groups through the existing idempotent provisioning command. Keep role membership and model permissions as independent requirements. Do not grant change or delete rights for this endpoint.

Apply parent authorization before processing the target, and resolve message ID with an explicit conversation filter. Retain CSRF checks for authenticated POST requests. Cover HEAD and OPTIONS behavior where the shared support permission class maps methods differently. No provider client should be built on a failed authorization, invalid request, or existing-result replay.

## 3. Persistence and replay

1. Read the authorized target and check for existing analysis before calling the workflow. An analysis from a previous run or fixture fences reprocessing.
2. Run the workflow outside database transactions and row locks. On flagged results or workflow failure, write neither record.
3. On success, open a short atomic write transaction, lock and re-read the target message, and recheck for an existing analysis. Verify that the target is still eligible and its content is unchanged. Translate a deleted target to `404` and a changed target to a safe `409`.
4. Save the validated analysis and pending draft together. Map category, sentiment, and urgency directly from typed stage results. Leave confidence unset because no calibrated source exists. Keep the reason blank for this initial API to avoid retaining generated explanation text. Use a documented valid model identifier from normalized metadata or trusted client configuration. If neither is available, fail safely before saving. Use model validation and existing constraints.
5. Keep draft review fields null and status pending. Do not create an agent message or change the conversation. Roll back both writes if either fails.

Test lost races and rollback. The existing one-to-one analysis relation and target lock prevent duplicate successful writes. Simultaneous requests can still both incur provider calls before one wins the write. Document this limitation and defer distributed in-flight deduplication and global cost controls to later tasks.

## 4. Automated tests

- Use actual authenticated sessions, CSRF-enabled POSTs, and injected fake workflows. Cover support agents and managers, superusers, anonymous access, inactive users, unassigned staff, and revoked model permissions.
- Verify UUID routing, same- and cross-conversation lookups, server-sourced text, customer-only eligibility, empty bodies, extra fields, invalid JSON, unsupported media types, and HTTP response schemas.
- Test persistence and rollback on the isolated PostgreSQL database. Include no writes on unsafe drafts or upstream failure, pending-only drafts, sequential replay without LLM calls, concurrent requests, and target deletion or change.
- Verify sanitized errors, allowlisted response fields, no draft on flagged results, no extra provider requests, and no regression in existing support endpoints.

## 5. Verification and handoff

Run targeted API and persistence tests, all AI tests, the database-free suite, and `python -m pytest -m postgres --ds=config.postgres_test_settings`. Follow the [isolated database setup](../development/testing.md). Run Django system and database checks, migration synchronization, Ruff lint and formatting, dependency checks, and `git diff --check`. Use mocks for external inference and record actual results.

Document the endpoint and permissions in the [API reference](../api/endpoints.md), the workflow and transactional boundary in architecture docs, and a local walkthrough using mock-compatible or offline verification steps. Update the [progress tracker](progress.md) and [roadmap](roadmap.md) after checks pass.

## Learning goals and completion report

Explain how nested authorization, CSRF, and explicit permissions protect a paid write operation. Use a failed draft save to illustrate atomic rollback. Explain why two concurrent requests may pay for two workflows even though only one pair is persisted.

Report the final route and response contract, permissions and provisioning, transaction and replay semantics, significant changes, actual test counts and blockers, and the TASK-015 handoff.

### Definition of done

- [ ] Authorized staff can analyze an eligible stored customer message through one endpoint.
- [ ] A passing workflow creates one valid analysis and one pending draft atomically.
- [ ] Replays avoid new writes and sequential provider calls.
- [ ] Invalid and unauthorized requests, failed stages, and withheld drafts leave data unchanged.
- [ ] Real PostgreSQL tests verify permissions, rollback, and concurrency with no live charges.
