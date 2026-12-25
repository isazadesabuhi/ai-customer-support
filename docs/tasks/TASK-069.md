# TASK-069 — Knowledge-base management

## Overview

| Item | Value |
| --- | --- |
| Phase | Phase 7 — Advanced Features |
| Status | Completed |
| Dependencies | Completed TASK-035 through TASK-037 and TASK-040 |
| Related documents | [Commercial delivery plan](commercial-delivery-plan.md), [API reference](../api/endpoints.md), [AI pipeline](../architecture/ai-pipeline.md) |

## Objective

Give authorized staff a workspace to upload, browse, search and inspect knowledge documents, control chatbot approval, and withdraw outdated sources.

## Requirements

| ID | Behavior |
| --- | --- |
| FR-01 | Support Managers and superusers with document read access can open the management workspace. Upload one supported text or Markdown file using the existing ingest API when upload permission is present. Show validation and processing outcomes. |
| FR-02 | List document status, paginate and inspect source passages as plain text. Search active documents or preview only chatbot-approved documents. Preserve the existing upload, list and search contracts for current clients. |
| FR-03 | With the document change grant and session CSRF, set visibility to internal, chatbot-approved, or withdrawn. Legacy and new sources start as internal. Require the exact last-observed revision and reject conflicting changes. |
| FR-04 | Withdrawn documents stay available for authorized inspection and are excluded from future lexical search and draft retrieval. Draft finalization rechecks visibility. The existing worker allowlist continues to control which active documents reach staff draft prompts. |
| FR-05 | Preserve role, permission and per-workspace boundaries. Chatbot approval supports an authenticated management preview and provides no anonymous access. |

## Contracts

- The existing list accepts `management=1` for metadata including `publication`, `updated_at`, `passage_count` and `index_status`. The detail endpoint returns the same metadata. Status is `ready` when searchable passages exist or `unsearchable` otherwise.
- `GET /api/knowledge-documents/{id}/passages/` provides a paginated, zero-based position and text. `PATCH /api/knowledge-documents/{id}/` accepts `publication` and `expected_updated_at`. An outdated revision returns `409`.
- Existing search accepts optional `scope` of `active` or `chatbot_approved`. The default covers active documents. Both modes require a staff session, permission and CSRF.
- Permanent deletion, public retrieval endpoints, new source formats, and semantic indexing are follow-up work.

## Verification

- [x] API and worker tests cover role, workspace, CSRF, revision conflicts, passage pagination, publication filtering, withdrawal and existing upload/search compatibility.
- [x] Component and Chrome checks verified upload, inspection, search, publication changes, and actionable error display.
- [x] Local regressions, quality checks, migration verification and production build passed. See the [verification record](progress.md#task-069--knowledge-base-management).
