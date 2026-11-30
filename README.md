# AI Customer Support Assistant

This project is a production-oriented portfolio application for learning practical LLM engineering. The planned workspace will help support agents understand incoming messages and review AI-assisted draft responses before approving them. Human review is central to the workflow. The foundation keeps the UI, API, and future AI services in defined modules so each can evolve independently.

## Current status

The frontend provides Django session sign-in, a status-filtered paginated inbox, read-only conversation details, and an unauthenticated deterministic demo at `/demo`. The demo uses fictional scenarios and simulated AI labels; it makes no backend or model requests, persists no edits, and cannot send messages. The backend serves role-protected conversation and message APIs over PostgreSQL. Docker Compose defines the local database service. See the [API reference](docs/api/endpoints.md), [authentication architecture](docs/architecture/authentication.md), [frontend architecture](docs/architecture/frontend.md), [support data model](docs/architecture/data-model.md), and [progress tracker](docs/tasks/progress.md).

| Area | In the repository | Planned |
| --- | --- | --- |
| Frontend | Next.js App Router, React, TypeScript, Tailwind CSS, ESLint, Prettier, Vitest, React Testing Library, session sign-in, conversations inbox and detail, isolated simulated demo route | Full manual accessibility verification, broader browser suite |
| Backend | Django REST Framework, session authentication, support roles, conversation and message APIs, PostgreSQL analysis queue and worker, draft editing and review APIs, fictional sample data, rate limits and monitoring | Hosted deployment |
| AI | OpenAI text client, classification, sentiment and urgency, shared output validation, draft generation and safety checks, orchestration, internal execution metadata | Independent evaluation-label review and live accuracy evaluation |

## Repository

- `frontend/` contains the Next.js app and component tests.
- `backend/` contains the Django project configuration, Python requirements, and framework smoke tests.
- `compose.yaml` and `docker/postgres/` define the local database service and app role.
- `docs/` contains architecture, development, API, AI, and project records.

## Getting started

Follow the [local setup guide](docs/development/setup.md) to install dependencies, start PostgreSQL and both applications, and run the checks.

On Windows, double-click `Start Frontend.cmd` and `Start Backend.cmd` in the repository folder after completing the [one-time setup](docs/development/setup.md#windows-powershell).

Populate a local database with the [fictional support dataset](docs/development/sample-data.md) to inspect the conversation API.

Visitors can explore the local [simulated support demo](http://localhost:3000/demo) without signing in. Its canned labels are illustrative, its review actions exist only in page memory, and reloading resets them. The application has not been publicly deployed; see the [deployment guide](docs/deployment/README.md).

The backend can validate the optional OpenAI configuration locally and has an opt-in live check. See the [LLM setup guide](docs/development/setup.md#configure-the-optional-llm-client).

Use the [classification command](docs/development/setup.md#exercise-message-classification) to validate a fictional message locally or explicitly opt into a live request.

The [sentiment and urgency command](docs/development/setup.md#exercise-sentiment-and-urgency-analysis) follows the same offline-first workflow.

The [draft generation command](docs/development/setup.md#exercise-draft-generation) validates a fictional request offline and supports explicitly opted-in live generation for human review. All three services apply the [shared structured-output rules](docs/architecture/structured-output-validation.md) before returning typed results.

Production-aware Django settings and provider-neutral container images are available. The [deployment guide](docs/deployment/README.md) includes an example Compose topology and the remaining requirements for a real hosted deployment; no public deployment is currently claimed.

## Roadmap and documentation

See the [canonical roadmap](docs/tasks/roadmap.md), [task specification and development workflow](docs/tasks/README.md), and [documentation index](docs/README.md).

## Security

Keep credentials in local process variables or ignored environment files. Version only the example files and keep secrets out of browser-exposed configuration.

## License

The project uses the [MIT License](LICENSE).
