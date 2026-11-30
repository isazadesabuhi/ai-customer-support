# TASK-029 — Add Application Monitoring

## Overview

| Item | Value |
| --- | --- |
| Phase | Phase 5 — Quality and Security |
| Priority | High |
| Status | Completed |
| Dependencies | TASK-014, TASK-016, TASK-017, TASK-028 |
| Related documents | [Backend architecture](../architecture/backend.md), [AI pipeline](../architecture/ai-pipeline.md), [API endpoints](../api/endpoints.md), [development setup](../development/setup.md), [testing guide](../development/testing.md) |

## Context

The Django API and asynchronous AI worker currently emit only a small number of free-form error messages. Analysis jobs and stage usage are persisted, but operators lack a consistent correlation identifier, request/job lifecycle events, basic health endpoints, and a safe summary of queue and execution state. The frontend uses existing fetch-based API clients and does not have a telemetry service.

## Objective

Provide useful local and deployable operational diagnostics without requiring a third-party monitoring service, recording customer content, changing support workflows, or adding a new metrics database.

## Mandatory Scope

- Emit structured, low-cardinality API request and backend operation events.
- Generate a server-owned request ID, include it in API response headers, and carry it into request logs.
- Log job and stage lifecycle events with a stable job ID so worker events can be joined to submission logs.
- Provide public liveness and database-readiness checks with safe response bodies.
- Provide an operator-invoked summary of persisted job, stage, usage, and quota metrics without per-user or per-message labels.
- Document configuration, event fields, interpretation, and operational limitations.

## Optional Improvements

- Integration with a hosted log collector, metrics backend, tracing system, or alert manager.
- Browser telemetry beyond the response request ID visible to authorized developers in browser network diagnostics.
- Worker heartbeat persistence and automated alert delivery.

## Out of Scope

- Paid monitoring services, analytics/tracking scripts, distributed tracing SDKs, Prometheus exporters, dashboards, alert delivery, and log retention infrastructure.
- Changes to authentication, permissions, CSRF, support APIs, or AI workflow behavior.
- Provider health checks that make paid requests.
- Claiming a healthy Django process means the AI provider or worker is healthy.

## Functional Requirements

| ID | Requirement |
| --- | --- |
| FR-01 | Every API response includes a fresh server-generated `X-Request-ID`; untrusted incoming values are ignored. Request logs include the same ID, route name (or a fixed unmatched value), method, status, and elapsed milliseconds, without raw path, query, headers, or body. |
| FR-02 | Structured logs use stable event names, severity, UTC timestamp, logger, request ID when available, and a strict allowlist of operational fields. Unexpected log payloads and exception details are not serialized. |
| FR-03 | New analysis admission, job reuse, rate/budget rejection, job start/success/failure/expiry, AI stage completion/failure, and provider retry/failure outcomes emit safe events. Job IDs may correlate event records but must not become metric labels. |
| FR-04 | `GET /api/health/live/` returns a minimal success response without database access. `GET /api/health/ready/` performs one bounded read-only database query and returns generic `503` when the database is unavailable. Neither endpoint reveals credentials or internal exception details. |
| FR-05 | `python manage.py monitoring_snapshot` reports low-cardinality job status/backlog/staleness, stage counts/durations and reported token coverage, and current global quota reservations. Missing provider usage remains explicitly unknown, not zero. |
| FR-06 | Logging or snapshot formatting failures do not alter API responses, job transitions, or provider retry behavior. Monitoring performs no provider calls and creates no support records. |
| FR-07 | Events and snapshots exclude passwords, tokens, cookies, CSRF values, API keys, request bodies, customer text, prompts, completions, draft contents, raw provider payloads, and per-customer labels. |

## Technical Requirements

- Use the Python standard logging package and a small JSON formatter with an explicit field allowlist. Do not add a logging or metrics dependency unless evidence shows the standard library cannot meet these requirements.
- Keep request correlation in a context variable scoped to the request. Generate a new UUID-based ID rather than accepting client-supplied IDs.
- Expose `X-Request-ID` through the existing CORS configuration without allowing clients to supply it as a trusted identifier.
- Reuse persisted `AnalysisJob`, `AIStageExecution`, and global `AIAnalysisQuota` data for snapshots. Aggregate by fixed status/stage values only.
- Keep database readiness to a single `SELECT 1`. Liveness must not query the database or provider.
- Keep health bodies generic and public. The monitoring snapshot is a local management command, not an unauthenticated API endpoint.
- Use monotonic time for request and operation durations. Never log raw exception text or stack traces in application events.
- JSON is the default runtime format. Any configurable log level/format must be validated and safe; local development must remain readable.
- No new database model is required unless implementation evidence demonstrates existing persisted sources are insufficient.

## Data Contracts

API responses carry an opaque 32-character server-generated hexadecimal UUID in `X-Request-ID`. The request identifier is observational metadata and is not an authentication or authorization token. Request method labels are restricted to standard methods, with all other values collapsed to `OTHER`.

Liveness response:

```json
{"status":"ok"}
```

Readiness responses:

```json
{"status":"ready","checks":{"database":"ok"}}
```

```json
{"status":"not_ready","checks":{"database":"unavailable"}}
```

The snapshot contains aggregate counts, fixed workflow stage names, durations, reported/unknown token counts, and global daily quota totals only. It must not contain user, message, conversation, draft, request, or job identifiers.

## Edge Cases and Failure Behavior

- Invalid, oversized, or malicious incoming correlation headers are ignored; each response still gets a fresh server-generated ID.
- Unmatched routes use a fixed route label and never log the raw URL.
- Database outage returns safe readiness `503`; liveness remains successful if Django is serving requests.
- A snapshot database failure exits nonzero with a sanitized management-command error.
- If worker heartbeat is not implemented, diagnostics must not claim the worker process is alive; report queued and stale-running jobs only.
- Missing token counts remain unknown. Reported zero values remain zero.
- Logging sink/formatter exceptions must not fail the request or job.

## Acceptance Criteria

- [x] API request IDs are generated, returned, and present in safe structured request logs (FR-01).
- [x] Structured events cover API outcomes, analysis admission, job/stage lifecycle, retries, and quota rejections without sensitive payloads (FR-02, FR-03, FR-07).
- [x] Liveness avoids the database; readiness uses one safe database check and handles outages (FR-04).
- [x] The operator snapshot accurately aggregates job, queue, stale-job, stage-duration, token-coverage, and global quota data without high-cardinality identifiers (FR-05).
- [x] Monitoring failures do not disrupt core work; no provider request or new persistence is added (FR-06).
- [x] Django, backend tests, PostgreSQL regressions, Ruff, migration, dependency, and applicable frontend checks pass.
- [x] Architecture, setup, testing, troubleshooting, progress, and roadmap documentation reflect verified behavior.

## Test Plan

- Unit-test JSON event fields, allowlisting, sensitive-data exclusion, and formatter fallback.
- Request tests verify generated IDs, ignored client headers, response propagation, route/status/duration events, and no raw URL/body logging.
- API exception and permission tests verify only safe status/category metadata is emitted.
- Health tests assert liveness never touches the database and readiness returns generic success/failure bodies.
- PostgreSQL tests verify aggregate snapshot values, token unknown-versus-zero handling, queue depth, stale jobs, and quota summaries.
- Worker tests verify lifecycle/stage events, provider failure/retry event classifications, and that a logging failure does not alter job outcomes.
- Run existing API, auth, worker, quota, and frontend regression suites. No live provider calls are permitted.

## Verification

| Check | Working directory | Command or procedure | Expected result |
| --- | --- | --- | --- |
| Django checks and migration state | `backend/` | `python manage.py check`; `python manage.py makemigrations --check --dry-run` | Pass; no unplanned migration drift |
| Database-free tests | `backend/` | `python -m pytest -m "not postgres"` | Pass |
| PostgreSQL regression | `backend/` | `python -m pytest -m postgres --ds=config.postgres_test_settings` | Pass on isolated PostgreSQL |
| Quality/dependencies | `backend/` | `ruff check .`; `ruff format --check .`; `python -m pip check` | Pass |
| Frontend regression | `frontend/` | lint, typecheck, tests, format check, and build | Run if frontend files change |
| Repository hygiene | repository root | `git diff --check`; local Markdown link verification | Pass |

## Documentation

Update the backend and AI pipeline architecture, API reference, setup, testing, troubleshooting, environment examples, progress tracker, and roadmap. Document JSON event fields, health URLs, snapshot command, privacy boundaries, and the absence of external aggregation/alerting.

## Dependencies and Follow-up Tasks

TASK-028 supplies global quota reservations and task 017 supplies stage usage records. TASK-030 covers deployment configuration. External collection, retention, alerting, and worker process heartbeat remain future operational work.
