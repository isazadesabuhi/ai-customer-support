# TASK-016 — Implement Asynchronous AI Processing

## Overview

| Item | Value |
| --- | --- |
| Phase | Phase 3 — AI Workflow |
| Priority | High |
| Status | Completed |
| Dependencies | TASK-013 through TASK-015 |
| Related documents | [Worker and persistence](../architecture/ai-pipeline.md#endpoint-and-persistence), [job API](../api/endpoints.md#analyze-a-customer-message) |

## Context

Running inference inside an HTTP request tied request duration and concurrent submissions to model latency. A PostgreSQL job makes the request durable and lets a separate worker execute it.

## Objective

Accept analysis quickly, coordinate concurrent submissions and workers, and atomically publish successful results.

## Scope

Job submission, the polling contract, worker claims, stale leases, failure recording, and final result publication.

## Out of Scope

Distributed scheduling, automatic retries, lease renewal, usage aggregation, draft editing, and delivery.

## Functional Requirements

| ID | Requirement |
| --- | --- |
| FR-01 | Return a pollable job for a fresh request. Reuse an active job for the same target, or replay stored analysis. |
| FR-02 | Claim queued jobs with row locks and `SKIP LOCKED` and run inference after committing the claim. |
| FR-03 | Allow only a live job to record stage results or publish artifacts. Retire expired jobs as `worker_timeout` and allow authorized resubmission. |

## Technical Requirements

Use PostgreSQL for durable job state and the partial unique constraint for one active job per message. Coordinate submission and publication with the message row lock. Acquire the job row lock for terminal updates and stage observation. Keep provider calls outside database transactions. Scope polling by conversation and message and require the target and artifact read grants.

## Data Contracts

`AnalysisJob` uses `queued`, `running`, `succeeded`, and `failed`. Polling returns timestamps, a safe error code on failure, and allowlisted nested results on success. `run_analysis_worker --once` processes up to one queued job. The lease lasts 45 minutes from `started_at`.

## Edge Cases and Failure Behavior

Polling is read-only. A crashed worker leaves a running job until a subsequent worker claim sweep or authorized resubmission retires it. Stage recording and result finalization also enforce the deadline without a sweep. A provider call already in flight can finish after expiry. Its result is discarded and the workflow stops.

## Acceptance Criteria

- [x] Concurrent submissions and workers share one active job and persist one successful pair (FR-01, FR-02).
- [x] An expired unswept job cannot publish a draft or late stage record, and a new authorized request can replace it (FR-03).

## Test Plan

Exercise simultaneous submissions and worker claims, restart-safe queued records, status authorization, late results with and without a sweep, failure handling, and rollback with PostgreSQL and fake inference.

## Verification

From `backend/`, run `python -m pytest -m postgres --ds=config.postgres_test_settings support/tests/test_api_message_analysis.py support/tests/test_analysis_review_flow.py`. See the [original verification](progress.md#task-016-verification) and [audit results](progress.md#task-012-through-task-018-audit).

## Documentation

[Queue operations](../../backend/support/analysis_jobs.py), [worker command](../../backend/support/management/commands/run_analysis_worker.py), and [job schema](../architecture/data-model.md#analysis-jobs-and-stage-executions).

## Dependencies and Follow-up Tasks

[TASK-017](TASK-017.md) records stage metadata. TASK-028 and TASK-029 cover operational controls and monitoring.

## Implementation Notes

The lease is a publication deadline, independent of provider cancellation. Worker availability determines queue and abandoned-job recovery latency.
