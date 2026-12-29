# TASK-063 — Implement data retention and privacy controls

| Item | Value |
| --- | --- |
| Phase | 11 — Commercial Launch |
| Status | Partially Completed |
| Dependencies | TASK-040, TASK-047, TASK-054, TASK-060 and TASK-066 through TASK-072, per the [commercial delivery plan](commercial-delivery-plan.md) |
| Objective | Let authorized staff export or erase a customer's attributable support data and apply a reviewed retention policy within one workspace. Give the operator a verifiable account of what was removed, retained or still needs action. |

## Current behavior and data inventory

Workspace routing selects a PostgreSQL database before authentication. Conversations and orders protect their customer foreign keys. A profile deletion alone therefore cannot implement erasure. Some derived records also carry identifiers outside foreign keys, including draft source references and usage admission IDs. Review the [data model](../architecture/data-model.md), [workspace isolation](../architecture/workspaces.md) and [usage report](TASK-062.md) when tracing these relationships.

| Category | Required disposition |
| --- | --- |
| Customer profile, identity links, orders and verified chat access | Export approved customer fields and attributable local order facts. Revoke proofs, links and session access on erasure. Address protected order and conversation references explicitly. A shared email address, free-text mention or external identifier alone cannot establish ownership. |
| Conversations, messages, channel envelopes, deliveries and feedback | Cover customer-visible history, staff-only content, delivery identifiers, invitations, ratings and free-text comments. Use an export field allowlist and exclude staff-only material from the customer-facing export. Include internal copies in the erasure inventory. |
| AI and worker data | Trace analyses, drafts, summaries, evidence references, queued work, stage records and usage attempts. Remove attributable contents or document a policy-approved exception. Preserve valid company-level quota and cost accounting without retaining a recoverable customer link. |
| Knowledge documents, passages and embeddings | Treat a workspace document as shared unless ownership is established. Support document-scoped removal of source content and derived search data. Route ambiguous or mixed-subject material to staff review. Withdrawing publication alone leaves stored copies. |
| Operational records and external copies | Classify audit events, logs, backups, email already delivered, model-provider copies and any connector records. Record who controls each copy, how expiry or removal is verified and what remains outstanding. Keep staff credentials, invitation secrets, session tokens and provider payloads out of exports and audit evidence. |

## Mandatory operations and acceptance criteria

- [ ] **Policy and retention.** Record a versioned workspace policy with the data category, action, retention duration, UTC age anchor, owner and approved exceptions for each category. Use explicit synthetic durations in tests. With no approved policy, automatic expiry is disabled. Preview lists counts by category, active exceptions and the exact cutoff. Execution processes bounded batches using the same eligibility rules. Test records on either side of the cutoff, a changed policy and a second run.
- [ ] **Authorization and identity.** Require an authenticated staff session with explicit permission for the operation. Enforce CSRF on mutations. Resolve the workspace through existing routing and the subject through verified workspace-local evidence. Recheck permissions before execution and export retrieval. An agent's profile-read permission, a visitor token or a matching UUID from another workspace must confer no access. Return the same missing-target response for absent and inaccessible subjects.
- [ ] **Export.** Given a verified local customer UUID, produce a versioned machine-readable export with a UTC snapshot time and a manifest of included categories and omissions. Return only allowlisted fields from that customer's records. Deliver through an authenticated, non-cacheable response. If an artifact is stored, bind access to the workspace and authorized requester, expire it under the policy and invalidate it on erasure. A failed or partial export cannot be downloaded as complete.
- [ ] **Erasure and recovery.** Separate preview from execution. Bind confirmation to the workspace, target, policy version and reviewed scope. A stale preview requires a fresh preview. Repeating an execution request must return the original operation and outcome. Revoke applicable grants and fence queued or in-flight analysis, summaries, replies, indexing and deliveries so that a late result cannot republish erased data. Test worker completion racing erasure, failure mid-batch and restart. Expose unresolved external actions and policy exceptions in the result.
- [ ] **Audit and restore.** Record operation ID, authorized actor reference, timestamps, policy version, action, category counts and outcome in restricted audit storage. Keep customer content and credentials out of audit records and application logs. Give recovery evidence its own access and expiry policy. Restore a synthetic backup taken before an erasure into isolation, reapply subsequent erasures from a separately retained record, and verify absence through profile, transcript and retrieval interfaces before enabling access or workers.

### Operation contract

The staff interface must support export, erasure preview, confirmed erasure, and status by opaque operation ID. Retention preview and execution may use a standalone workspace management command. Document the concrete routes or commands in the [API reference](../api/endpoints.md) and operator guide during implementation. For asynchronous work return a stable operation ID and distinguish pending, running, completed, partial and failed outcomes. Report counts and outstanding categories without returning deleted content. Reject malformed inputs before work starts, reject stale or conflicting confirmations with a conflict response, and keep a retryable failure available for recovery. Never accept a database alias or connection string as the requested workspace.

## Dependency and release boundaries

The existing application can implement and test the workspace-local controls now. [TASK-054](TASK-054.md) is still Not Started. Once its framework exists, inspect its actual bindings, stored identifiers, retries and audit records, add them to the inventory and verify their disposition using a fake connector. Keep this dependency visible if local controls ship first. A local deletion cannot attest to deletion by an external service. A dashboard UI is optional.

Before any real-data pilot, obtain client-specific review of export fields, retention periods, exceptions, external processors, backup expiry and restore procedures. Record approval and outstanding actions outside source control where sensitive. Synthetic test values do not set a customer's policy. The production security review and pilot remain TASK-064 and TASK-065.

## Verification gates

1. Seed two isolated PostgreSQL workspaces with overlapping identifiers, distinct content, linked orders, shared documents and both completed and pending AI work. Verify export contents, permission revocation, expired retrieval, tenant isolation, duplicate execution, concurrent writes and failure recovery through the normal entry points.
2. After erasure, check customer lookup, chat history and proofs, feedback, staff views, keyword and semantic retrieval, and pending worker outputs. Verify another customer, another workspace and approved aggregate accounting remain correct. Inspect audit and logs for seeded sensitive strings. Record the synthetic backup restore exercise and any provider-controlled copies separately.
3. From `backend/`, run Ruff lint and format checks, Django system and migration drift checks, and both database-free and PostgreSQL suites under the [testing guide](../development/testing.md). Include profile, knowledge, workspace isolation, reporting and worker regressions. Run frontend gates if staff UI changes. Use fake providers and mocked transports.
4. Record implementation evidence, independent review, remaining dependency gates and release-only approvals separately in the [progress tracker](progress.md).

## Delivered workspace scope

The [operator guide](../architecture/workspace-privacy.md) describes the versioned policy, disabled-by-default retention, staff export and erasure APIs, audit records, exceptions, and signed restore receipts. The workspace implementation includes all five local control areas above. Restore rehearsal and independent review evidence are in the [tracker](progress.md#task-063--workspace-privacy-controls).

The integration inventory and verification remain open until TASK-054 supplies actual connector bindings and records. Client-specific policy approval, processor disposition, hosted backup expiry and recovery procedures remain gates before real data. Local erasure returns explicit follow-up categories for these responsibilities.
