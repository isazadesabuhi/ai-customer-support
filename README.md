# AI Customer Support Assistant

AI Customer Support Assistant helps support teams triage customer messages and prepare replies for review. Agents use a Next.js workspace to browse conversations, identify urgent issues, and edit AI-generated drafts. An authorized reviewer approves or rejects the draft. For configured email conversations, an authorized staff member can then send an approved reply through a separate action. [Outbound email](docs/tasks/TASK-044.md)

**Try the local demo** with fictional conversations and simulated results. [Quick start](#quick-start) · [Engineering overview](docs/portfolio/README.md)

## What the app does

- Uses Django sessions, CSRF protection, and role permissions to protect conversations, analysis, and draft review.
- Shows a paginated, filterable inbox and conversation history. The [seed command](docs/development/sample-data.md) creates fictional local records for exploration.
- Queues analysis in PostgreSQL. A separate worker detects the message language, classifies the request, assesses sentiment and urgency, generates a candidate reply, and checks it for issues such as unsupported claims.
- Publishes a pending draft only when automated checks pass. Authorized users can edit, approve, or reject it. Revision checks and row locks protect against stale and conflicting updates.
- Applies shared request quotas and output-token reservations to new analysis jobs. Structured logs, request and job IDs, health endpoints, and an operator command help diagnose failures.

The [engineering overview](docs/portfolio/README.md#architecture) shows how the browser, API, worker, PostgreSQL, and model provider fit together. For implementation details, see the [API reference](docs/api/endpoints.md), [data model](docs/architecture/data-model.md), and [AI workflow](docs/architecture/ai-pipeline.md).

## Technology stack

| Area               | Technologies                                                                                                     |
| ------------------ | ---------------------------------------------------------------------------------------------------------------- |
| Web                | Next.js App Router, React, TypeScript, Tailwind CSS                                                              |
| API                | Python, Django, Django REST Framework                                                                            |
| Data and jobs      | PostgreSQL, Django migrations, row-level locking                                                                 |
| AI                 | OpenAI Responses API through a provider-independent Python client, versioned prompts, and validated JSON outputs |
| Development and CI | Docker Compose, GitHub Actions, Pytest, Vitest, React Testing Library, Ruff, ESLint, Prettier, and Gitleaks      |

## Quick start

Use Node.js 24 LTS and npm 11 for the frontend. The full workspace also needs Python 3.12–3.14 and Docker with Compose. The [setup guide](docs/development/setup.md#prerequisites) lists the supported versions.

### Try the simulated demo

From the repository root, install the frontend and start Next.js. In Windows PowerShell, use `npm.cmd` if `npm` is blocked by the execution policy.

```sh
cd frontend
npm ci
npm run dev -- --hostname localhost
```

Open [the local demo](http://localhost:3000/demo). It uses fictional conversations, developer-authored drafts, and simulated AI labels. Try editing, saving, or reviewing a draft. Actions stay in page memory, and reloading restores the original examples. The demo needs no backend, account, database, or API key. It sends no messages and makes no live model calls.

### Run the support workspace

1. Copy the root `.env.example` to `.env`, set the local database passwords, and start PostgreSQL with `docker compose up -d --wait db`.
2. Load the Django environment, create the Python virtual environment, and install `backend/requirements/dev.txt`. From `backend/`, run `python manage.py migrate`, `python manage.py provision_support_roles`, and `python manage.py runserver localhost:8000`.
3. [Seed fictional conversations](docs/development/setup.md#populate-the-development-database), [create a support account](docs/development/setup.md#inspect-the-api-locally), and start Next.js as above. Sign in at [the local workspace](http://localhost:3000/).
4. To run live analysis, [configure the provider](docs/development/setup.md#configure-the-optional-llm-client) and [start the analysis worker](docs/development/setup.md#verify-message-analysis-locally). Live requests may incur charges.

Follow the full [Windows](docs/development/setup.md#windows-powershell) or [macOS and Linux](docs/development/setup.md#macos-and-linux) setup instructions for environment loading, credentials, and exact commands.

## Verification

Run the [testing guide](docs/development/testing.md) commands from the relevant app directory. Pytest covers database-free logic and PostgreSQL integration, including authorization, job concurrency, and draft review. Vitest and React Testing Library cover components and API client behavior. Automated AI tests use fakes or mocked transports. GitHub Actions runs lint, formatting, type checks, production builds, migration checks, dependency audits, and secret scanning. [CI guide](docs/development/ci.md) · [Recorded results](docs/tasks/progress.md)

## Current status

- **Deployment and demo hosting.** The production images build and the simulated demo works locally. Hosted HTTPS, session behavior, worker recovery, database backup and restore, and public demo reachability remain unverified. [Deployment verification](docs/tasks/progress.md#task-032-build-context-verification)
- **Accessibility.** The Chromium keyboard workflow and axe scans passed for the audited states. The hands-on accessibility review and screen-reader checks remain open. [TASK-024 verification](docs/tasks/progress.md#task-024-follow-up-browser-verification)
- **AI evaluation.** Dataset `1.2.0` includes 38 synthetic cases. The reference annotations still need independent human adjudication. Live-model accuracy and resilience to prompt injection remain unverified. [Dataset and review process](docs/architecture/ai-evaluation-dataset.md)

The repository includes knowledge ingestion and retrieval, authorized customer and order lookups, support and chatbot analytics, and hostname-based workspace isolation. [Roadmap](docs/tasks/roadmap.md) · [Workspace architecture](docs/architecture/workspaces.md)

[Documentation index](docs/README.md) · [Engineering overview](docs/portfolio/README.md) · [Setup](docs/development/setup.md) · [Progress tracker](docs/tasks/progress.md)
