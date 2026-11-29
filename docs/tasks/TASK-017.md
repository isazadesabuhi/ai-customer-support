# TASK-017 — Store AI Execution and Usage Metadata

## Overview

| Item | Value |
| --- | --- |
| Phase | Phase 3 — AI Workflow |
| Priority | High |
| Status | Completed |
| Dependencies | TASK-013, TASK-016 |
| Related documents | [Execution records](../architecture/ai-pipeline.md#execution-and-usage-records), [support data model](../architecture/data-model.md#analysis-jobs-and-stage-executions) |

## Context

Terminal job status describes the overall result. Individual stages also supply timing, usage, and failure information that can help diagnose a slow or failed job.

## Objective

Persist internal per-stage measurements using existing normalized provider metadata.

## Scope

Stage observation, elapsed time, normalized metadata, code-owned errors, and independent commits for completed records.

## Out of Scope

Cost estimation, dashboards, per-physical-retry accounting, and exposing metadata through support APIs.

## Functional Requirements

| ID | Requirement |
| --- | --- |
| FR-01 | Record at most one execution per job and stage using monotonic elapsed time. |
| FR-02 | Preserve available identifiers and three token counts, including zero. Store null for an unknown count. |
| FR-03 | Keep completed stage records after subsequent failures. Exclude raw prompts, customer text, draft content, and exception details from the ledger and public response. |

## Technical Requirements

Enforce a unique job/stage pair. Validate identifier syntax and length before persisting, and use normalized failure codes and a retryability flag. Check the live lease under lock before inserting. Cascade execution records when a job is deleted.

## Data Contracts

`AIStageExecution` links to the job and stores stage, duration in milliseconds, timestamp, nullable prompt version, provider, model, request ID, input/output/total tokens, nullable error code, and retryability.

## Edge Cases and Failure Behavior

Configuration errors before the first stage appear on the job. Failed stages can lack provider metadata. If recording a successful stage fails, its insert rolls back and the job fails with `internal`. Earlier committed records remain. Expired jobs cannot add stage records.

## Acceptance Criteria

- [x] Success and failure preserve durations, nulls, zeroes, and normalized identifiers (FR-01, FR-02).
- [x] Failed or expired workers keep prior committed records private and publish no incomplete artifact pair (FR-03).

## Test Plan

Test successful and failed stages, sanitized identifiers, a rolled-back stage insert, late lease expiration, no extra provider calls, and omission from polling.

## Verification

From `backend/`, run `python -m pytest -m postgres --ds=config.postgres_test_settings support/tests/test_api_message_analysis.py support/tests/test_analysis_review_flow.py`. See the [original verification](progress.md#task-017-verification) and [audit results](progress.md#task-012-through-task-018-audit).

## Documentation

[Usage persistence](../../backend/support/analysis_usage.py), [stage timing](../../backend/ai/workflow/service.py), and [model](../../backend/support/models.py).

## Dependencies and Follow-up Tasks

TASK-028 can use the recorded usage for cost controls. TASK-029 can build operational visibility around queue and stage failures.

## Implementation Notes

Usage describes available typed stage responses. A crash or provider failure can leave missing usage, and physical retries are outside this ledger.
