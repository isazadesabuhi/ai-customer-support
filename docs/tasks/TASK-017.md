# TASK-017 — Store AI Execution and Usage Metadata

## Task information

| Item | Value |
| --- | --- |
| Project | AI Customer Support Assistant |
| Phase | Phase 3 — AI Workflow |
| Priority | High |
| Prerequisites | TASK-013 and TASK-016 |
| Implementation status | Completed |
| Next task | [TASK-018 — Add Draft Approval and Editing APIs](TASK-018.md) |

## Objective

Persist operational metadata for each attempted workflow stage so developers can diagnose slow and failed jobs and inspect the token usage reported by the provider.

## Scope

- Add an internal execution record linked to the analysis job. Keep the job responsible for overall lifecycle and result state.
- Observe existing workflow stages and persist their metadata without making extra provider requests.
- Keep execution records out of the public job API. Leave cost estimation, dashboards, and cross-provider retry reporting to later work.

## 1. Metadata contract

| Field group | Contents |
| --- | --- |
| Execution | Analysis job, stage, elapsed milliseconds, and recording timestamp |
| Provider | Available prompt version, provider name, model identifier, and provider request ID |
| Usage | Nullable input, output, and total token counts |
| Failure | Safe error code and retryability flag, when available |

Use one row per job and stage. Store zero when the provider reports zero. Keep missing counts null. Use a monotonic clock for durations. Keep customer messages, prompts, drafts, and exception details outside the metadata record.

## 2. Persistence and failure behavior

- Record an attempted stage after it returns or fails while its job is running. Earlier records survive a later failure.
- Configuration failures before the first stage appear on the job. A stage with an invalid or failed response may lack provider or token metadata.
- Skip late records after an abandoned job is retired. Job deletion cascades to its execution records.
- Publish analysis and draft results through the existing job contract. Internal metadata is available for operational inspection in the database.

## 3. Verification and handoff

- Exercise a successful workflow and a failure after an earlier completed stage with a scripted provider. Check stored token counts, null values, safe identifiers, retry flags, and the absence of internal metadata from HTTP responses.
- Run the [job and metadata tests](../development/testing.md#message-analysis-api-tests) and PostgreSQL regressions. Record verified results in the [progress tracker](progress.md).
- Document the [execution contract](../architecture/ai-pipeline.md#execution-and-usage-records), the [data model](../architecture/data-model.md#analysis-jobs-and-stage-executions), and migration requirements.

## Learning goals

Explain the difference between a workflow job, a logical model stage, and a physical provider retry. Show why a missing token count should remain null when a report aggregates measured usage.

### Definition of done

- [ ] Attempted stages produce internal execution records with the available normalized metadata.
- [ ] A later failure preserves earlier records and reports only safe failure details.
- [ ] No new provider calls are introduced by recording usage.
- [ ] Focused tests and the isolated PostgreSQL suite pass.
