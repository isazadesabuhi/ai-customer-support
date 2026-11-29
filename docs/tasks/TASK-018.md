# TASK-018 — Add Draft Approval and Editing APIs

## Task information

| Item | Value |
| --- | --- |
| Project | AI Customer Support Assistant |
| Phase | Phase 3 — AI Workflow |
| Priority | High |
| Prerequisites | TASK-005, TASK-014, and TASK-016 |
| Implementation status | Completed |
| Next task | TASK-019 — Implement Frontend Authentication |

## Objective

Let authorized support staff find and edit pending drafts and let reviewers approve or reject the exact revision they inspected. Record review decisions without creating or sending a customer message.

## Scope

- Add nested draft list, detail, edit, and review operations under a stored conversation message.
- Reuse Django sessions, CSRF, the existing draft model, and support permission provisioning.
- Keep draft regeneration, reopening, frontend integration, and customer delivery outside this task.

## 1. API contract

The collection is `/api/conversations/{conversation_id}/messages/{message_id}/drafts/`.

| Operation | Behavior |
| --- | --- |
| GET collection | Return a paginated, newest-first list scoped to the parent message. |
| GET `{draft_id}/` | Return one draft and its current revision. |
| PATCH `{draft_id}/` | Update a pending draft using nonblank `text` and its last observed `updated_at` as `expected_updated_at`. |
| POST `{draft_id}/review/` | Accept `approved` or `rejected` as `decision`, and the exact `expected_updated_at` reviewed. |

Writes return the updated draft, or `409` for a stale revision or a completed decision. Reject invalid input with `400`, missing authorization with `403`, and mismatched parent or draft identifiers with `404`.

## 2. Permissions and integrity

- Require conversation, message, and draft read grants for all operations. The support-agent and manager groups receive permission to edit pending drafts. Provision the separate review grant for the manager group.
- Lock the draft row during a write and check both the revision and pending status before saving.
- Preserve text whitespace within the model's limits. Set reviewer and review time from the authenticated request and server clock. Approved and rejected drafts are final.
- Apply migrations and synchronize support roles before using the new review permission.

## 3. Verification and handoff

- Test nested scoping, pagination, CSRF, grant revocation, invalid input, stale edits and decisions, and concurrent reviews.
- Use the [draft API tests](../development/testing.md#draft-editing-and-review-tests) and isolated PostgreSQL suite. Keep test totals and migration notes in the [progress tracker](progress.md).
- Document the [draft API contract](../api/endpoints.md#edit-and-review-a-draft) and [role matrix](../architecture/authentication.md#roles-and-permissions).

## Learning goals

Explain how the revision token and row lock work together when an agent edits a draft during a manager review. Show how model permissions and server-set review fields preserve accountability.

### Definition of done

- [ ] Authorized staff can list, read, and edit drafts within the correct message.
- [ ] Reviewers can finalize the exact pending revision once.
- [ ] Stale, unauthorized, and cross-conversation writes leave the draft unchanged.
- [ ] Focused draft and role tests and PostgreSQL regressions pass.
