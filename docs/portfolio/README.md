# Engineering overview

This guide describes the main engineering decisions behind the [AI Customer Support Assistant](../../README.md). The [architecture index](../architecture/overview.md) and [API reference](../api/endpoints.md) document the implementation in more detail.

## Architecture

```mermaid
flowchart TD
    Agent["Support agent or reviewer"] --> Workspace["Next.js support workspace"]
    Workspace -->|"Session cookie, CSRF, enqueue, poll, edit, review"| API["Django REST API"]
    API --> Auth["Django sessions and scoped permission checks"]
    Auth -->|"Reserve quota for a new job"| Jobs
    Auth -->|"Read data or update a pending draft"| Records

    subgraph DB["PostgreSQL"]
        Jobs["Analysis jobs and quota reservations"]
        Records["Conversations, messages, analyses, drafts"]
        Usage["Stage execution and reported usage"]
    end

    Worker["Separate analysis worker"] -->|"Claims queued jobs with row locks"| Jobs
    Worker --> Classify["Classify the customer message"]
    Classify --> Tone["Assess sentiment and urgency"]
    Tone --> Draft["Generate a candidate reply"]
    Draft --> Check["Check candidate safety and quality"]
    Check -->|"Pass: save analysis and pending draft"| Records
    Check -->|"Otherwise: withhold the draft"| Jobs
    Worker --> Usage

    Classify -.-> Client["Shared LLM client interface"]
    Tone -.-> Client
    Draft -.-> Client
    Check -.-> Client
    Client --> Provider["OpenAI Responses API adapter"]

    API --> Logs["Structured logs, request and job IDs"]
    Worker --> Logs
    API --> Health["Liveness and database readiness"]
    DB --> Snapshot["Operator monitoring_snapshot command"]
    Visitor["Portfolio visitor"] --> Demo["Local simulated demo with fictional fixtures"]
```

The Django apps separate session sign-in and account profiles (`accounts`), support records, route permissions, and job processing (`support`), and model-facing logic (`ai`). PostgreSQL stores the support domain and coordinates jobs. The browser uses the Django API for reads and changes. The worker runs as a separate process. [Backend architecture](../architecture/backend.md) · [Data model](../architecture/data-model.md)

## From message to review

1. The API checks session authentication, CSRF for writes, the required grants, and conversation and message scope. It creates a queued job or returns an existing job or analysis. The browser polls job state for a queued submission.
2. The worker claims a job with PostgreSQL row locks and runs model calls outside the claim transaction. It classifies the customer message, estimates sentiment and urgency, generates a candidate, and checks its safety and quality.
3. If the checker passes and the worker's lease and input snapshot are still valid, the worker stores the analysis and pending draft and completes the job in a single transaction. Failed or withheld drafts stay out of the review API.
4. An authorized agent can edit a pending draft. A user with the review grant checks the final text, including any human edits, and can approve or reject it. Revision checks and row locks prevent stale updates and conflicting reviews. Approval and rejection record the decision. Delivery to customers is outside the workflow.

[AI workflow and persistence](../architecture/ai-pipeline.md#endpoint-and-persistence) · [Authentication](../architecture/authentication.md) · [Draft API](../api/endpoints.md#edit-and-review-a-draft)

## Design choices and trade-offs

| Concern                    | Implementation and trade-off                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                        |
| -------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Bounded work and failure   | PostgreSQL handles job claims, deduplication, and durable queue state. A running job has a lease, and late workers cannot publish results. The worker currently has no heartbeat or automatic job retry. [AI workflow](../architecture/ai-pipeline.md#endpoint-and-persistence)                                                                                                                                                                                                                                                                                     |
| Model output and grounding | The signed-in workflow supplies the target message and bounded earlier turns as untrusted content, separate from application instructions. The reusable services can also accept verified facts from a caller. The signed-in workflow currently has no business-data lookup. Strict JSON validation rejects invalid outputs, and safety checks can withhold drafts. Factual accuracy and live prompt-injection resistance remain unverified. [Draft safety](../architecture/draft-safety.md) · [Output validation](../architecture/structured-output-validation.md) |
| Usage controls             | New jobs reserve against transactional per-user and shared request limits and a shared daily output-token budget. Polling, active-job reuse, and saved results do not reserve again. The app records reported usage and leaves missing counts unknown. Reservations represent a token ceiling. [Rate limits and output budget](../development/setup.md#analysis-rate-limits-and-output-budget)                                                                                                                                                                      |
| Troubleshooting            | Allowlisted JSON events link requests and jobs. Log events exclude customer messages, draft text, prompts, and secrets. Liveness checks the API process, readiness checks the database, and a management command returns aggregate job, stage, and quota data. [Observability](../architecture/observability.md)                                                                                                                                                                                                                                                    |
| Human control              | Role grants, nested resource scoping, CSRF checks, and server-side revision validation protect draft edits and decisions. Passing the automated checker produces a pending draft. [Draft review contract](../api/endpoints.md#edit-and-review-a-draft)                                                                                                                                                                                                                                                                                                              |

## What has been verified

- The [testing guide](../development/testing.md) covers Pytest without PostgreSQL, isolated PostgreSQL integration, frontend component tests, and fake-provider AI tests. [GitHub Actions CI](../development/ci.md) runs those suites along with quality, build, migration, dependency, and secret checks. Use the [dated progress entries](../tasks/progress.md) for run results and test counts.
- TASK-001 toolchain verification and TASK-002 local PostgreSQL persistence verification are complete. Production-host durability and restore remain separate [deployment acceptance checks](../tasks/TASK-032.md#acceptance-criteria).
- The [TASK-025 audit](../tasks/progress.md#task-025-follow-up-audit--2026-12-01) records 38 synthetic cases in dataset `1.2.0`. Automated checks verify schema and reference isolation. All reference annotations still await [independent human adjudication](../evaluation/TASK-025-review-guide.md). Fake responses exercise application behavior. Live model accuracy remains unverified.
- The accessibility work under review in [PR #10](https://github.com/isazadesabuhi/ai-customer-support/pull/10) has additional browser evidence on its branch. [TASK-024](../tasks/TASK-024.md) remains partially complete, with full manual and screen-reader verification outstanding.

## Try it locally

Follow the [project quick start](../../README.md#quick-start) to run `/demo` without the backend. The demo uses developer-authored drafts and fictional conversations. The browser stores edits and review decisions in page memory. Reloading resets the demo. Visitors can explore the review flow without provider calls or customer communication.

The [deployment guide](../deployment/README.md) describes the production container and release configuration. Hosted deployment, public demo reachability, and recovery on the selected platform remain unverified. Planned retrieval, external tools, analytics, and multi-company support are listed in the [roadmap](../tasks/roadmap.md).
