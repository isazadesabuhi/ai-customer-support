# AI Customer Support Assistant

A full-stack portfolio project exploring how a support team can use language models to understand customer inquiries and prepare responses while keeping a human in control. The system combines a Next.js workspace, a Django REST API, PostgreSQL-backed asynchronous processing, and provider-independent AI services.

This repository is a development and portfolio project. It is **not currently deployed to a public production environment**. The local demo uses simulated results and is not a live model demonstration.

## The problem

Support teams need to understand incoming requests, prioritize time-sensitive issues, and write consistent replies. AI can assist with that work, but model output may be wrong or unsupported by verified business facts. This project explores an advisory workflow: analyze a message, create a candidate reply, check it, then leave editing and review to authorized support staff. Approval does not send a customer message.

## What is implemented

- Session-based Django authentication, CSRF protection, and role-based permissions.
- A paginated support inbox and conversation history in the Next.js frontend.
- Asynchronous analysis jobs persisted in PostgreSQL and processed by a separate worker.
- AI classification into seven support categories, sentiment and urgency labels, and draft response generation.
- Shared strict JSON parsing and service-specific validation for model outputs.
- Draft safety findings, human editing and review, optimistic revision checks, and explicit no-send behavior.
- Per-user and shared request quotas plus reserved output-token budgets for analysis jobs.
- Privacy-filtered structured logs, request/job correlation, health checks, and aggregate operational snapshots.
- A deterministic local demo route with synthetic scenarios and simulated AI labels; it makes no backend or provider requests and stores no visitor changes.

## Architecture

```mermaid
flowchart LR
    Agent["Support agent"] --> UI["Next.js workspace"]
    Visitor["Portfolio visitor"] --> Demo["Local simulated demo"]
    UI -->|"Session cookie + CSRF"| API["Django REST API"]
    API --> Auth["Django sessions and role grants"]
    API --> DB[("PostgreSQL")]
    API -->|"Create or reuse job"| Jobs["Analysis jobs"]
    Jobs --> Worker["Separate AI worker"]
    Worker --> Workflow["Classify → sentiment/urgency → draft → safety check"]
    Workflow --> LLM["Provider-independent LLM client"]
    LLM --> Provider["OpenAI Responses API"]
    Worker -->|"Persist safe analysis and pending draft"| DB
    UI -->|"Edit/review; never sends"| API
```

The demo is deliberately isolated from the authenticated API and model provider. In the authenticated path, the browser submits an analysis request and polls persisted job state; the request handler does not run inference. See the [architecture overview](docs/architecture/overview.md) and [AI workflow](docs/architecture/ai-pipeline.md).

## Technology stack

| Area                             | Technologies                                                              |
| -------------------------------- | ------------------------------------------------------------------------- |
| Frontend                         | Next.js App Router, React, TypeScript, Tailwind CSS                       |
| Backend                          | Python, Django, Django REST Framework                                     |
| Persistence and job coordination | PostgreSQL, Django migrations, row-level locking                          |
| AI integration                   | Official OpenAI Python SDK behind a provider-independent client interface |
| Quality                          | Pytest, Vitest, React Testing Library, Ruff, ESLint, Prettier, TypeScript |
| Local infrastructure             | Docker Compose                                                            |

Pinned versions and supported runtimes are documented in the [development setup guide](docs/development/setup.md) and package manifests.

## Data and access boundaries

The support data model includes customers, conversations, messages, AI analyses, draft responses, analysis jobs, and stage-execution metadata. A local seed command supplies fictional Ternwick Circuit Supply examples; the sample records are for development and are not real customer data. See the [data model](docs/architecture/data-model.md) and [sample data guide](docs/development/sample-data.md).

The frontend uses Django sessions with HttpOnly cookies and CSRF-protected writes. API access is protected by explicit role permissions and scoped to conversations and messages. Draft changes use revision checks; approval and rejection update review state but do not deliver a reply. See [authentication and authorization](docs/architecture/authentication.md) and the [API reference](docs/api/endpoints.md).

## AI workflow and safeguards

The asynchronous workflow processes a customer message through four services:

1. **Classification** chooses one support category.
2. **Sentiment and urgency** independently describe expressed tone and time sensitivity.
3. **Draft generation** prepares a candidate reply from the supplied message and bounded context.
4. **Draft safety checks** identify configured response risks before a candidate can be offered for review.

Customer text is treated as untrusted content, separate from application instructions. Model output is parsed and validated against strict schemas. A passing automated check is not human approval, and no stage sends a message. Prompt rules and validators reduce integration risks but do not guarantee factual accuracy or immunity to prompt injection. See [LLM integration](docs/architecture/llm-integration.md), [structured output validation](docs/architecture/structured-output-validation.md), [draft safety](docs/architecture/draft-safety.md), and the [evaluation approach](docs/architecture/ai-evaluation.md).

## Cost controls and monitoring

New analysis jobs reserve against configurable per-user and shared request quotas and a shared daily output-token ceiling. The current documented defaults are 5 new submissions per user per minute, 20 per user per day, 100 total per day, and 500,000 reserved output tokens per day. Reservations are conservative request ceilings, not measured usage or monetary cost estimates. See [rate-limit configuration](docs/development/setup.md#analysis-rate-limits-and-output-budget).

Operational visibility includes allowlisted structured events, server-generated request IDs, job correlation, health/readiness routes, and a restricted aggregate monitoring snapshot. Logs intentionally exclude raw message text, prompts, draft contents, credentials, and high-cardinality customer identifiers. See [observability architecture](docs/architecture/observability.md).

## Explore the local demo

Start only the frontend to use the deterministic demo; no Django server, database, account, or LLM key is required:

```powershell
cd frontend
npm ci
npm run dev
```

Open `http://localhost:3000/demo`. The three fictional examples show simulated labels and canned drafts. Editing and review actions exist only in the current page; reload resets them. No customer message is sent. **There is no verified public demo URL yet.** The route is implemented on this task branch and is not evidence that the site has been hosted.

## Run the application locally

Follow the [local setup guide](docs/development/setup.md) for supported runtimes, Docker/PostgreSQL initialization, Django migration and role provisioning, and both app processes. The guide uses `localhost` browser URLs and keeps secrets in ignored local configuration. The [testing guide](docs/development/testing.md) documents database-free, PostgreSQL, frontend, and AI test commands. Automated AI tests use fakes and do not make paid provider requests.

The task tracker records the exact verification results and their scope. The latest demo-specific frontend verification is recorded under [TASK-033 progress](docs/tasks/progress.md); earlier backend and CI evidence is attached to its respective tasks and should not be read as a test of every current branch change.

## Deployment status

The repository includes production-aware Django settings, provider-neutral API/worker/frontend container images, and an example single-host Compose topology using an external PostgreSQL service. The example has been built and locally smoke-tested. A hosting provider, domain, production database, deployment credentials, and cost boundary are not configured. TLS/session behavior, worker operations, durability and recovery, quota behavior in a hosted environment, rollback, and public reachability therefore remain unverified. See the [deployment guide](docs/deployment/README.md) and [TASK-032 progress](docs/tasks/progress.md).

## Current limitations and roadmap

- The application has not been deployed publicly; the local demo is deterministic and simulated.
- Full manual keyboard, viewport, zoom, and screen-reader accessibility verification remains outstanding.
- The evaluation reference labels still require independent human review; mocked evaluations do not establish model accuracy.
- Live model accuracy, model variability, and prompt-injection resistance have not been established by the automated fake-client tests.
- The current data model is single-company; multi-tenant SaaS behavior is not implemented.

The [roadmap](docs/tasks/roadmap.md) is canonical. TASK-032 and TASK-033 remain partially complete; TASK-034 documents the project but does not close their deployment and public-verification requirements. Later roadmap work includes document ingestion, retrieval-augmented responses, authorized lookup tools, quality reporting, and multi-company support.

## Documentation

- [Portfolio engineering overview](docs/portfolio/README.md)
- [Architecture overview](docs/architecture/overview.md) and [support data model](docs/architecture/data-model.md)
- [API endpoints](docs/api/endpoints.md) and [authentication](docs/architecture/authentication.md)
- [AI workflow](docs/architecture/ai-pipeline.md), [LLM integration](docs/architecture/llm-integration.md), and [AI evaluation](docs/architecture/ai-evaluation.md)
- [Setup](docs/development/setup.md), [testing](docs/development/testing.md), and [troubleshooting](docs/development/troubleshooting.md)
- [Deployment preparation](docs/deployment/README.md)
- [Task roadmap](docs/tasks/roadmap.md) and [verified progress](docs/tasks/progress.md)
