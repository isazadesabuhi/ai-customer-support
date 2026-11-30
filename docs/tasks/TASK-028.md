# TASK-028 — Implement Rate Limiting and Cost Controls

## Overview

| Item | Value |
| --- | --- |
| Phase | Phase 5 — Quality and Security |
| Priority | High |
| Status | Completed |
| Dependencies | TASK-014, TASK-016, TASK-017, TASK-026 |
| Related documents | [AI pipeline](../architecture/ai-pipeline.md), [LLM integration](../architecture/llm-integration.md), [data model](../architecture/data-model.md), [API endpoints](../api/endpoints.md), [testing guide](../development/testing.md) |

## Context

The authenticated analysis endpoint creates or reuses a persistent PostgreSQL job. A worker executes four provider-backed stages through `LLMClient`; each call already has an output-token ceiling and bounded retries. There is no application-wide or per-user submission budget. Provider token usage is recorded when returned, but it is incomplete and is not a billing ledger.

## Objective

Limit new AI analysis work and its maximum configured output-token exposure using shared, durable counters. Keep existing job deduplication, permissions, provider retries, and polling contracts intact.

## Mandatory Scope

- Enforce a per-user submission rate, per-user daily request budget, and global daily request and output-token budgets for new analysis jobs.
- Persist counters in PostgreSQL and reserve them atomically with job creation.
- Derive the maximum output-token reservation from all four workflow stage caps and the configured maximum provider retries.
- Return a sanitized `429` with a retry hint when a configured limit is exhausted.
- Preserve accepted usage reservations when jobs fail or provider usage metadata is absent; do not estimate monetary cost.
- Configure finite limits through validated environment-backed Django settings and document defaults.

## Optional Improvements

- Provider-specific monetary cost estimates after an authoritative pricing source and complete usage accounting are separately designed.

## Out of Scope

- Limits for read-only job polling or ordinary support APIs.
- Provider billing, invoices, refunds, or dashboards.
- New public quota-inspection endpoints, distributed cache infrastructure, Celery, or another job system.
- Limiting non-analysis LLM calls such as local manual commands or explicitly opted-in evaluation; those remain separately bounded by their own command policies.

## Functional Requirements

| ID | Requirement |
| --- | --- |
| FR-01 | An authorized request for an existing analysis or an active job returns the existing result/job without incrementing a quota or creating another job. |
| FR-02 | A genuinely new analysis request is accepted only when the user's minute and daily counters and the global daily request and output-token budgets have capacity. |
| FR-03 | Counter reservation and new job creation commit or roll back together; concurrent requests cannot exceed configured limits. |
| FR-04 | A limit rejection returns HTTP `429`, a stable sanitized error code/message, and `Retry-After`; it creates no job and invokes no LLM workflow. |
| FR-05 | Counters are shared across backend processes through PostgreSQL. Polling, authorization failures, invalid requests, and deduplicated submissions do not consume a new request unit. |
| FR-06 | Accepted submissions consume their reserved request/output budget even when a later worker or provider stage fails or token usage is missing. Daily period rollover restores capacity without manual counter reset. |
| FR-07 | Configuration rejects non-integer, non-positive, and over-maximum values without exposing the supplied value. Existing per-call output-token ceilings and bounded retries remain in force. |
| FR-08 | API responses and logs do not expose quota counters, user identifiers beyond existing contracts, provider credentials, prompts, or customer text. |

## Technical Requirements

- Use row-locked PostgreSQL quota records with a unique constraint per scope and UTC day. A per-user minute window is stored on that user's daily row to bound record growth.
- Acquire global and user quota locks in a consistent order inside the existing `enqueue_analysis()` transaction. Use atomic updates and database constraints to handle concurrent first-row creation safely.
- Check existing completed analysis and active jobs before quota reservation to preserve idempotent replay behavior.
- Reserve output tokens as `sum(min(configured LLM output ceiling, each workflow stage cap)) × (configured max retries + 1)`. This is an output-token upper bound, not an exact count of physical billed tokens.
- Do not reconcile or release a reservation based on incomplete provider metadata. This intentionally favors preventing overspend over returning capacity for uncertain calls.
- Keep authentication and permission checks ahead of quota operations. Do not throttle GET/HEAD polling.
- Add a database migration for the quota counter and its uniqueness/check constraints. No frontend changes are required.

## Data Contracts

Environment settings and defaults:

| Variable | Default | Meaning |
| --- | ---: | --- |
| `AI_ANALYSIS_RATE_LIMIT_PER_MINUTE` | `5` | New analyses per authenticated user in the current UTC minute |
| `AI_ANALYSIS_MAX_REQUESTS_PER_USER_PER_DAY` | `20` | New analysis jobs per user per UTC day |
| `AI_ANALYSIS_MAX_REQUESTS_PER_DAY` | `100` | New analysis jobs globally per UTC day |
| `AI_ANALYSIS_MAX_OUTPUT_TOKENS_PER_DAY` | `500000` | Globally reserved maximum output-token capacity per UTC day |

Limit responses use HTTP `429`, the existing API JSON error style, a stable code (`analysis_rate_limit_exceeded` or `analysis_budget_exhausted`), a generic retry message, and a `Retry-After` header. Existing success, replay, job-polling, and validation schemas remain unchanged.

## Edge Cases and Failure Behavior

- If the provider is unavailable after a job is accepted, the quota remains consumed; a retry is a new accepted job and is subject to limits.
- A duplicate submission for a queued/running job or a message with a saved analysis does not consume budget again.
- A rate-limited request may retry after the minute window; daily exhaustion retries after the UTC day boundary. Global request or output budget exhaustion returns the same safe response class.
- Missing, null, or partial token usage does not reduce the reserved output-token budget.
- Database errors or invalid limit configuration fail closed: no job is accepted without a successful reservation. Routine API errors remain sanitized by the established exception handler.
- Invalid input, CSRF failure, anonymous access, and missing authorization are rejected before quota reservation.
- Requests for other users and read-only polling do not mutate quota rows.

## Acceptance Criteria

- [x] New jobs reserve per-user rate/daily and global daily request/output budgets atomically (FR-02, FR-03).
- [x] Deduplicated jobs and existing results consume no additional quota; polling is unaffected (FR-01, FR-05).
- [x] Exhaustion returns a sanitized `429` and `Retry-After` with no job or model work (FR-04).
- [x] Configured output reservation includes all workflow stages and maximum retry attempts; missing usage cannot bypass it (FR-06, FR-07).
- [x] PostgreSQL concurrency tests prove the counters cannot exceed their configured limits.
- [x] Authorization, validation, migration, API, worker, and failure regressions pass; no paid provider request is made.
- [x] Environment setup, architecture, API behavior, task status, and limitations are documented accurately (FR-08).

## Test Plan

- Unit-test settings boundaries and output-reservation arithmetic, including retry-count changes.
- PostgreSQL-test first counter creation races, same-user concurrent submissions, global-budget races across users, deduplication, transaction rollback, UTC rollover, failed jobs, and missing usage.
- Verify rejected submissions create no job, no stage execution, and no workflow invocation; authorized polling remains available after submission limits are exhausted.
- Run existing session, CSRF, role, object-scoping, asynchronous worker, usage-metadata, evaluation, and API tests.
- Use fake workflows/LLM clients only; no live provider calls.

## Verification

| Check | Working directory | Command or procedure | Expected result |
| --- | --- | --- | --- |
| Django and migration checks | `backend/` | `python manage.py check`; `python manage.py makemigrations --check --dry-run` | Pass; generated migration matches model state |
| Focused PostgreSQL tests | `backend/` | `python -m pytest -m postgres --ds=config.postgres_test_settings support/tests/test_api_message_analysis.py -q` | Quota and existing worker/API concurrency tests pass on isolated PostgreSQL |
| Backend regression | `backend/` | `python -m pytest -q` and PostgreSQL-marked suite | All applicable tests pass; skips are recorded |
| Quality/dependencies | `backend/` | `ruff check .`; `ruff format --check .`; `python -m pip check` | Pass |
| Frontend | `frontend/` | Existing lint, typecheck, test, and build scripts | Run if API response behavior requires frontend changes; otherwise record as not affected |

## Documentation

Update the AI pipeline and API references, development setup and testing guides, environment examples, roadmap, and progress tracker with the actual configured values and verification evidence.

## Dependencies and Follow-up Tasks

TASK-025's independent annotation review and TASK-024's manual accessibility review do not block this backend infrastructure task. Preserve their Partially Completed status. TASK-029 adds monitoring and should not be implemented here.

## Implementation Notes

The daily output-token counter is deliberately a reservation budget, not provider-reported usage or a dollar estimate. A newly accepted workflow consumes a conservative maximum allowance across its four calls and retry ceiling even if it later fails early. This avoids relying on incomplete usage metadata to make spending appear lower than it may be.

## Verification evidence

Verified 2026-11-30 on `feature/task-028-rate-limits-cost-controls`. A first attempt ran the database-free and PostgreSQL suites concurrently and hit Windows pytest temporary-directory access errors. Both suites were rerun sequentially with separate `--basetemp` paths and passed.

| Check | Command | Result |
| --- | --- | --- |
| Focused unit checks | `python -m pytest tests/test_analysis_limit_settings.py ai/tests/test_workflow_budget.py -q` | 12 passed. |
| Quota/PostgreSQL tests | `python -m pytest -m postgres --ds=config.postgres_test_settings support/tests/test_analysis_quotas.py -q -p no:cacheprovider` | 10 passed, including same-user and cross-user concurrent admission. |
| Database-free regression | `python -m pytest -q --basetemp=.pytest-task028-dbfree -p no:cacheprovider` | 719 passed, 367 PostgreSQL-marked tests skipped. |
| PostgreSQL regression | `python -m pytest -m postgres --ds=config.postgres_test_settings -q --basetemp=.pytest-task028-pg -p no:cacheprovider` | 367 passed, 719 deselected. |
| Django checks | `python manage.py check`; `python manage.py check_database` | Passed; no system issues, PostgreSQL query succeeded. |
| Migration synchronization | `python manage.py makemigrations --check --dry-run` | Passed; no changes detected after migration creation. |
| Ruff | `ruff check .`; `ruff format --check .` | Passed; all files clean. |
| Dependencies | `python -m pip check` | Passed; no broken requirements. |
| Diff whitespace | `git diff --check` | Passed. |
| Frontend regression | Not run | Backend-only schema/API changes; successful API contracts are unchanged. |
| Live provider request | Not run | No paid request was authorized or needed. |

The PostgreSQL suite used the isolated test database. A same-session critical review inspected the transaction boundaries, lock order, deduplication order, throttle behavior, settings, migration, and concurrency regressions. TASK-001, TASK-002, TASK-024, and TASK-025 retain their prior partial status; TASK-025 still requires independent human annotation review.
