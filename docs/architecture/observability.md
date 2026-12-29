# Application observability

The backend provides lightweight operational signals without a hosted monitoring service or a new persistence model. Logs use structured JSON events, each HTTP response carries a server-generated request ID, health routes distinguish process liveness from database readiness, and an operator command summarizes existing AI job and usage records.

```mermaid
flowchart TD
    Request["HTTP request"] --> Middleware["Request ID and safe request event"]
    Middleware --> API["Django and DRF APIs"]
    API --> Jobs["PostgreSQL analysis jobs"]
    Jobs --> Worker["Worker lifecycle events"]
    Worker --> Stages["Persisted stage usage"]
    Provider["LLM adapter retries and failures"] --> Logs["JSON event logs"]
    API --> Logs
    Worker --> Logs
    Stages --> Snapshot["monitoring_snapshot command"]
    Jobs --> Snapshot
    Quotas["Global quota reservations"] --> Snapshot
    Live["Liveness endpoint"] --> API
    Ready["Database readiness endpoint"] --> API
```

## Request correlation

`RequestMonitoringMiddleware` creates a fresh UUID hex value for every request, stores it in a context variable during request handling, and returns it in `X-Request-ID`. Client-supplied values are ignored. API request events include route name, method, status and monotonic elapsed milliseconds; unmatched routes use a constant label. Paths, query strings, headers and bodies are omitted. The header is exposed through the existing CORS policy for browser diagnostics.

Asynchronous events carry the persisted job UUID as a log field, so enqueue, worker, provider-retry and stage events can be searched together. A worker-scoped context adds the job ID to provider events and is cleared even when processing fails. Identifiers are for log correlation only and are not metric dimensions.

## Structured events and privacy

`config.observability.emit_event` provides stable event names and a strict field allowlist. The JSON formatter serializes only event metadata and whitelisted operational fields; it does not serialize arbitrary logging messages or traceback text. Provider prompts, completions, customer data, credentials, cookies and raw provider payloads are excluded. Event emission failures are swallowed so monitoring cannot change application outcomes.

Set `APP_LOG_LEVEL` to `DEBUG`, `INFO`, `WARNING`, `ERROR` or `CRITICAL`. JSON is used at all levels. Retention and access control belong to the deployment log sink; local console logs are not durable.

The default TASK-028 admission limits shown in the snapshot and [`backend/.env.example`](../../backend/.env.example) are five new jobs per user per minute, 20 per user per UTC day, 100 globally per UTC day, and 500,000 reserved output tokens per UTC day. Operators can change these validated environment settings; the quota reservation behavior is described in the [AI workflow architecture](ai-pipeline.md#endpoint-and-persistence). These are request/token guardrails, not a monetary budget.

## Health endpoints

- `GET /api/health/live/` returns `200 {"status":"ok"}` without querying dependencies. It indicates that Django is serving requests.
- `GET /api/health/ready/` executes one read-only `SELECT 1`; it returns a generic ready response or `503` with database marked unavailable. It does not check the worker or contact the AI provider.

These endpoints disclose no internal connection or exception details. The project does not yet implement a worker heartbeat, automated alerts, or a hosted metrics exporter.

## Aggregate operational snapshot

Run `python manage.py monitoring_snapshot` from `backend/`. It aggregates fixed job statuses and workflow stages, queue depth, stale running job count, oldest queue age, stage duration totals, reported versus unknown token counts, and global daily quota counters and configured limits. It does not include user, message, conversation, draft, request, or job IDs. Missing token usage remains unknown; a reported zero remains zero. Monetary spend is not estimated.

The command requires the database and is intended for an operator shell. It is a point-in-time view, not a time-series metrics store. Queue age and stale-job counts help identify stalled work, but without a worker heartbeat they cannot identify process health conclusively.

## Support dashboard

The manager dashboard reports a fixed 30-day UTC period. Event counts include the start and exclude the end. Current conversation statuses apply to the whole workspace. The created count uses each conversation's creation time within the period.

| Metric | Recorded events |
| --- | --- |
| Analysis jobs | Count successful and failed jobs whose `finished_at` is in the period. Withheld drafts are failures with `draft_withheld` and are a subset of failed jobs. Distinct finished retries count as separate jobs. |
| Average processing time | Mean of `finished_at - started_at` among those jobs with nonnegative durations, excluding worker timeouts. |
| Draft decisions | Count approved and rejected drafts whose `reviewed_at` is in the period. |
| Average time to review | Mean of `reviewed_at - created_at` among those decisions with nonnegative durations. |

Both averages are in seconds, rounded to milliseconds, and include their sample counts. An average without samples is unknown. A measured zero is reported as zero. Each metric comes from aggregate database queries over retained records. Only a permitted staff session can access the [dashboard API](../api/endpoints.md#read-the-support-dashboard). Draft and workflow outcomes describe what the system and reviewers recorded. Customer response time, delivery and satisfaction require their own events.

## Operational limitations

Logs can be aggregated by a deployment's existing log collector. This implementation does not provide retention, alerting, trace sampling, external dashboards, or distributed metrics aggregation. Per-process counters are intentionally avoided because they are inconsistent across workers and reset on restart. Database aggregation reports current persisted state; it does not reconstruct events that were never committed.
