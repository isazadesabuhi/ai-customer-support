# Engineering overview

This note gives reviewers a guided tour of the design decisions behind the AI Customer Support Assistant. The [root README](../../README.md) is the project introduction; detailed contracts live in the linked architecture and API references.

## System boundary

The frontend is a Next.js App Router application. The Django REST API owns session authentication, authorization, validation, and support data access. PostgreSQL stores conversations, messages, AI analyses, drafts, jobs, and execution metadata. An independent worker claims and processes analysis jobs. The local `/demo` route is separate: it uses fixed fictional fixtures and simulated results without API, provider, or persistence access.

```mermaid
flowchart TD
    Agent["Support agent"] --> Browser["Next.js workspace"]
    Visitor["Portfolio visitor"] --> LocalDemo["Fictional local demo"]
    Browser -->|"Session + CSRF"| API["Django REST API"]
    API --> Permission["Session and role grants"]
    API --> PostgreSQL[("PostgreSQL")]
    API --> Job["Persisted analysis job"]
    Job --> Worker["Separate worker"]
    Worker --> Classify["Classification"]
    Classify --> Tone["Sentiment and urgency"]
    Tone --> Draft["Draft generation"]
    Draft --> Check["Safety and quality checks"]
    Check --> Candidate["Pending draft for human review"]
    Classify -.-> LLM["Provider-independent LLM client"]
    Tone -.-> LLM
    Draft -.-> LLM
    Check -.-> LLM
    LLM --> Provider["OpenAI Responses API"]
    Candidate --> PostgreSQL
    Browser -->|"Scoped editing/review APIs"| PostgreSQL
```

## Why the workflow is asynchronous

An analysis request can require several provider operations and may exceed a typical browser request duration. The API validates access and reserves configured quotas, then creates or reuses a database-backed job. The worker claims jobs with PostgreSQL coordination, runs stages outside long database transactions, and atomically persists the successful analysis and pending draft. The client polls job state. See the [AI pipeline](../architecture/ai-pipeline.md#endpoint-and-persistence).

This design keeps work recoverable across API process restarts and shares admission controls across workers. The current worker lease has no heartbeat or automatic retry; those operational limits are documented rather than hidden. The system does not use a distributed broker in the current project stage.

## Human review and data safety

Generated text is a candidate, not an outbound message. Drafts remain pending until an authorized person edits, approves, or rejects them. Revision checks and database row locks prevent stale or conflicting review decisions. The review APIs update draft state only; no mail, chat, or customer-message delivery integration exists.

Customer text and conversation history are untrusted content. Application instructions are kept separate from user data, and provider responses pass through strict JSON and service-specific validation. A separate safety checker can withhold a candidate when it reports blocking findings. These measures reduce classes of integration errors but do not make generation factually reliable or prompt-injection-proof. Independent reference-label review and live-model evaluation remain outstanding.

Relevant references: [authentication and permissions](../architecture/authentication.md), [draft safety](../architecture/draft-safety.md), [structured output validation](../architecture/structured-output-validation.md), [conversation history](../architecture/ai-pipeline.md#conversation-history), and [API contracts](../api/endpoints.md).

## Cost limits and observability

Analysis submission uses transactional per-user and shared request quotas plus a shared reserved-output-token budget. Reservations are conservative ceilings, not a prediction of provider billing. Retry attempts are bounded by the provider client. Missing token usage remains unknown; the application does not fabricate usage or dollar cost.

Operational logs use allowlisted JSON events and request/job correlation IDs without logging message bodies, prompts, draft content, secrets, or authorization headers. Health/readiness endpoints and an operator snapshot provide basic diagnostic data. Metrics avoid customer-specific labels. See [rate-limit setup](../development/setup.md#analysis-rate-limits-and-output-budget) and [monitoring architecture](../architecture/observability.md).

## Engineering challenges and choices

| Challenge                                           | Project approach                                                                                       | Reference                                                                                                                   |
| --------------------------------------------------- | ------------------------------------------------------------------------------------------------------ | --------------------------------------------------------------------------------------------------------------------------- |
| Keep access checks consistent                       | Django session and role grants guard scoped conversation, analysis, and draft operations.              | [Authentication](../architecture/authentication.md)                                                                         |
| Avoid long HTTP inference calls                     | Persist jobs in PostgreSQL and process them in a separate worker.                                      | [AI pipeline](../architecture/ai-pipeline.md)                                                                               |
| Handle unreliable model output                      | Normalize provider responses and share strict JSON parsing while keeping labels service-specific.      | [LLM integration](../architecture/llm-integration.md), [structured output](../architecture/structured-output-validation.md) |
| Reduce unsupported replies                          | Pass explicit verified facts to generation and run a separate draft safety check; keep drafts pending. | [Draft generation](../architecture/draft-generation.md), [draft safety](../architecture/draft-safety.md)                    |
| Control cost without guessed prices                 | Use request quotas and reserved output-token budgets; retain provider usage only when reported.        | [TASK-028](../tasks/TASK-028.md), [AI pipeline](../architecture/ai-pipeline.md)                                             |
| Diagnose operations without retaining customer text | Use sanitized structured events, correlation IDs, health checks, and aggregate monitoring.             | [Observability](../architecture/observability.md)                                                                           |
| Demonstrate the flow safely                         | Use an isolated local demo with synthetic fixtures and no network, persistence, or live inference.     | [TASK-033](../tasks/TASK-033.md)                                                                                            |

## Verification and limitations

The repository includes database-free Pytest tests, isolated PostgreSQL integration tests, frontend Vitest tests, lint, formatting, type checks, production builds, migration checks, and GitHub Actions CI. The progress tracker distinguishes verified evidence from checks that were not possible. It is the source for exact run dates and counts: [task progress](../tasks/progress.md).

The frontend development checks for TASK-033 passed locally on Node.js 25.2.1, while the repository baseline is Node.js 24 LTS. The Windows browser automation bridge was unavailable, so real-browser interaction, screen-reader, zoom, and viewport checks are not claimed here. The production container topology has been built and locally smoke-tested, but the application has no verified public host or public demo URL. See [TASK-032](../tasks/TASK-032.md) and [TASK-033](../tasks/TASK-033.md).

Other open limitations include incomplete Docker persistence verification, outstanding independent review of AI evaluation annotations, no verified live-model accuracy, single-company data boundaries, and a worker lease without heartbeat/automatic retry. See the [roadmap](../tasks/roadmap.md) before treating these as resolved.

## Local review path

Start with the [local setup guide](../development/setup.md). The demo can run with only the frontend and is available at `http://localhost:3000/demo`; this address is local to the developer's machine, not a public URL. Use the README links to inspect the support workflow, then the progress tracker and task specifications for implementation evidence.
