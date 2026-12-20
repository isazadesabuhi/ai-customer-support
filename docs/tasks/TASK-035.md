# TASK-035 — Implement document upload and ingestion

## Overview

| Item | Value |
| --- | --- |
| Phase | Phase 7 — Advanced Features |
| Priority | Prerequisite for knowledge-base search |
| Status | Completed |
| Dependencies | TASK-002 PostgreSQL, TASK-004 support REST API, TASK-005 support roles and sessions |
| Related documents | [API reference](../api/endpoints.md), [support data model](../architecture/data-model.md), [roadmap](roadmap.md) |

## Context and objective

The support workspace has a shared PostgreSQL data model and permission-gated REST API. Managers need to register internal reference documents so future search can index persisted, normalized text. The current workspace has a single access boundary. Local development and synthetic test data are sufficient for this task.

## Mandatory scope

- Add a manager-facing API to ingest one bounded UTF-8 text or Markdown file per request and list document metadata.
- Store normalized source text and provenance in PostgreSQL with atomic, repeatable submission.
- Keep uploaded text private and untrusted. Use the existing session authentication, CSRF, support permissions, and JSON response conventions.

## Optional improvements and out-of-scope work

Archives, PDF, Office files, image extraction, HTML rendering, a management UI, and public or customer access are outside the initial text ingestion scope. TASK-036 owns search indexing and chunking, TASK-037 owns retrieval in AI responses, TASK-040 owns tenant isolation, and TASK-063 owns retention and privacy controls. No file is sent to an external provider.

## Functional requirements

| ID | Requirement |
| --- | --- |
| FR-01 | Support Managers granted the corresponding document permissions and superusers may upload or list documents. Agents and other users receive HTTP 403. Uploads require valid session CSRF. |
| FR-02 | Upload accepts a raw `application/octet-stream` request body of up to 256 KiB and one `.txt` or `.md` filename in an attachment Content-Disposition header. Reject unsupported media, oversized bodies, invalid names, invalid UTF-8, unusable control characters, and whitespace-only content. |
| FR-03 | Decode UTF-8 with an optional leading BOM and normalize CRLF and CR to LF. Persist one row per filename and normalized content pair. An identical retry, including concurrent retries, returns the original record. A different filename or changed content creates a distinct record. |
| FR-04 | Return only document ID, filename, and creation timestamp on upload and paginated listing. Order the list by descending creation time with an ID tie-breaker. Keep content, digest, and uploader internal. |

## Technical and data contracts

- `POST /api/knowledge-documents/` accepts `Content-Disposition: attachment; filename="policy.md"` and the file bytes. A filename must be a basename with a non-blank stem and at most 200 characters. Reject path separators, colon, control characters, and leading or trailing whitespace. Match supported extensions case-insensitively.
- PostgreSQL stores the UUID, filename, normalized plain text, SHA-256 digest of normalized UTF-8 content, optional uploader reference after account deletion, and creation time. A unique constraint on filename and digest supports atomic deduplication. Retain the original uploader and creation time on replay.
- The response is `{"id": "<uuid>", "filename": "policy.md", "created_at": "<ISO 8601 timestamp>"}`. Return 201 for a new record and 200 for a replay. `GET /api/knowledge-documents/` wraps the same metadata in the [standard pagination envelope](../api/endpoints.md#shared-conventions).
- Limit application-level reads to the maximum body size plus one byte. Reject declared bodies above the limit, and apply the same bound to bytes read. Reject partial reads when a declared length is available. Use the established no-cache response and safe exception handling. Uploaded text and filenames must not appear in error messages or application events.

## Failure behavior

Return 400 for missing, empty, or invalid text or filename, 413 for a body larger than 256 KiB, and 415 for a non-empty body with an unsupported request media type. Rejected requests create no row. A failed write returns the established sanitized server error. A caller can retry after a transient error using the same filename and bytes. A deployment proxy should enforce its own request-body limit before buffering.

## Acceptance criteria and test plan

- [x] FR-01 is verified with authenticated Manager, Agent, unassigned, and anonymous requests, explicit grant revocation, and CSRF success and failure.
- [x] FR-02 is verified at the byte limit and one byte beyond, with unsafe filenames, invalid encoding, empty content, and wrong media type.
- [x] FR-03 is verified on PostgreSQL for normalization, an identical replay, competing uploads, distinct sources, and a failed write with a safe retry.
- [x] FR-04 is verified with redacted paginated metadata and the existing pagination contract.
- [x] Migrations and existing backend checks pass. API, architecture, and progress documents reflect the delivered behavior and verification.

## Verification

| Check | Working directory | Command or procedure |
| --- | --- | --- |
| Backend quality | `backend/` | `ruff check .`, `ruff format --check .`, `python manage.py makemigrations --check --dry-run --settings=config.test_settings` |
| Database-free regression | `backend/` | `python -m pytest -m "not postgres"` |
| PostgreSQL integration and regression | `backend/` | `python -m pytest -m postgres --ds=config.postgres_test_settings` |
| Git hygiene | Repository root | `git diff --check` and review the task diff against acceptance criteria |

See the [progress tracker](progress.md#task-035--document-upload-and-ingestion) for the recorded results and review.

## Documentation

Update the [API reference](../api/endpoints.md), [data model](../architecture/data-model.md), [testing guide](../development/testing.md), and [progress tracker](progress.md).
