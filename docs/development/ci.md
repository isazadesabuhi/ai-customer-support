# Continuous integration

The [CI workflow](../../.github/workflows/ci.yml) runs for pull requests targeting `main`, updates to `main`, and manual dispatch. It does not deploy the application.

## Checks

| Job                               | Verification                                                                                               |
| --------------------------------- | ---------------------------------------------------------------------------------------------------------- |
| Backend (Python 3.12, 3.13, 3.14) | Install pinned requirements, Ruff lint/format, Django system checks, database-free pytest suite            |
| Backend (PostgreSQL 17)           | PostgreSQL readiness, migration consistency, marked integration tests against an isolated service database |
| Backend dependency audit          | `pypa/gh-action-pip-audit` against pinned development requirements                                         |
| Frontend (Node.js 24.22.3)        | `npm ci`, ESLint, Prettier, TypeScript, Vitest, production build, and npm advisory audit                   |
| Secret scan                       | Gitleaks scans repository history; the job does not post comments or upload artifacts                      |
| All checks                        | Fails unless every verification and audit job succeeds; stable context is `CI / All checks`                |

The Python test matrix follows the 3.12–3.14 baseline in [local setup](setup.md#prerequisites). PostgreSQL integration runs once on Python 3.12 to limit redundant service use. Jobs use synthetic credentials and fake LLM clients. Provider keys are neither needed nor provided.

## Local verification

From `backend/`:

```powershell
..\.venv\Scripts\python.exe -m ruff check .
..\.venv\Scripts\python.exe -m ruff format --check .
..\.venv\Scripts\python.exe manage.py check
..\.venv\Scripts\python.exe -m pytest -m "not postgres"
```

Run PostgreSQL tests and `python manage.py makemigrations --check --dry-run` using the [database test setup](testing.md#database-backed-tests). From `frontend/`, run `npm.cmd ci`, followed by `npm.cmd run lint`, `format:check`, `typecheck`, `test:run`, and `build`. Dependency scans require access to the Python package advisory service and npm registry; CI audit findings remain visible in their job logs.

## Workflow security

Workflows use `pull_request` for pull-request validation, read-only repository permissions, full-SHA-pinned actions, and no provider or deployment secrets. The PostgreSQL service receives disposable CI-only values. Secret scanning disables PR comments and artifact uploads. CI does not check out pull-request code under a write-capable token or use `pull_request_target`.

The frontend npm audit currently fails on high-severity or greater advisories. Lower-severity findings are still reported; the existing moderate development dependency advisory is tracked under TASK-001. The Python audit action fails when its audit reports vulnerabilities or cannot complete. A failed or skipped audit is not a clean audit.

## Merge protection

The workflow publishes a stable `CI / All checks` status, but marking it as required is a repository-level branch-protection or ruleset setting. Verify the `main` ruleset in GitHub before claiming that checks are mandatory for merge. If repository administration settings are unavailable, CI still runs on pull requests, but merge enforcement must be reported as unverified.

Current GitHub Actions results and the branch-protection verification status are recorded in [task progress](../tasks/progress.md#task-031-configure-continuous-integration).
