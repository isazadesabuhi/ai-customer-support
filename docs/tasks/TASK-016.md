# TASK-016 — Implement Asynchronous AI Processing

## Task information

| Item | Value |
| --- | --- |
| Project | AI Customer Support Assistant |
| Phase | Phase 3 — AI Workflow |
| Priority | High |
| Prerequisites | TASK-013 through TASK-015 |
| Implementation status | Completed |
| Next task | [TASK-017 — Store AI Execution and Usage Metadata](TASK-017.md) |

## Objective

Move AI inference out of the authenticated HTTP request. Save a durable analysis job, let a separate worker process it, and let clients poll for its status and result.

## Scope

- Reuse the existing analysis submission route, support permissions, session authentication, and CSRF checks.
- Add an analysis job model and migration, a nested status endpoint, and a Django worker command. Use the existing PostgreSQL database as the queue.
- Keep stage-level usage records in TASK-017 and draft edits and decisions in TASK-018.

## 1. Submission and polling

- `POST /api/conversations/{conversation_id}/messages/{message_id}/analysis/` authorizes the stored customer message and accepts an empty request. A fresh submission returns `202`, job status, and a relative `Location` header. A repeated submission reuses the active job. If an analysis already exists, return it with `200`.
- GET the nested job URL to read `queued`, `running`, `succeeded`, or `failed`. Check that the job belongs to the named message and conversation. Polling needs read grants for the target and result records.
- A successful job exposes its analysis and pending draft. A failed job exposes a safe error code instead of provider details. The worker can process a new attempt after an authorized resubmission.

## 2. Worker and persistence

Use `run_analysis_worker` as a separate process. Claim queue rows with PostgreSQL row locks and `SKIP LOCKED`. Commit the claim before calling the workflow. Load bounded history for the authorized target and recheck the target and running job when inference returns.

Save the analysis, draft, and successful job state in one transaction. A missing or changed target, withheld draft, provider error, or failed write must leave the result pair absent. An expired running job becomes failed when a worker polls, and its late result cannot be published. Queued jobs survive restarts.

## 3. Verification and handoff

- Exercise concurrent submissions and workers, status scoping, CSRF, replay, failed writes, expired jobs, and late completion.
- Run the [message analysis API tests](../development/testing.md#message-analysis-api-tests) and isolated PostgreSQL regressions with mocked inference. Record the verified counts in the [progress tracker](progress.md).
- Apply the job migration before starting the API and worker. See the [setup instructions](../development/setup.md#verify-message-analysis-locally) and [API contract](../api/endpoints.md#analyze-a-customer-message).

## Learning goals

Explain how committing a job claim before inference keeps network latency outside database transactions. Show how a unique active-job rule, row locks, and a terminal status prevent duplicate publication.

### Definition of done

- [ ] Submitting analysis returns a pollable job without running inference in the request.
- [ ] Concurrent submissions share one active job and workers finalize one result pair.
- [ ] Failed and expired jobs leave no published analysis or draft.
- [ ] Isolated PostgreSQL tests and backend checks pass.
