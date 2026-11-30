# Production configuration and deployment boundary

TASK-030 establishes production Django settings but does not select a hosting
provider or deploy the application. TASK-032 must verify real hosting, database
persistence, browser authentication, frontend connectivity, and worker behavior.

## Process topology

Run the applications as separate processes against a private PostgreSQL service:

```mermaid
flowchart LR
    Browser -->|HTTPS| Frontend[Next.js production server]
    Frontend -->|session and CSRF API requests| API[Django WSGI or ASGI server]
    API --> DB[(PostgreSQL with verified TLS)]
    Worker[run_analysis_worker process] --> DB
    Worker -->|bounded configured calls| LLM[Configured LLM provider]
```

The repository does not yet provide production container images, a hosting
provider manifest, a reverse proxy, managed secret integration, or a deployment
pipeline. The local Compose file is for PostgreSQL development and must not be
treated as a production stack.

## Environment configuration

Use [production.env.example](production.env.example) as a variable-name reference,
not as a file to deploy. Inject secrets through the hosting platform's secret
manager. Production requires a generated Django signing key with at least 50
characters and five distinct characters, explicit API hostnames, exact HTTPS frontend origins, PostgreSQL
credentials, a private database host, and TLS verification (`verify-full`,
required in production). Do not place secrets in `NEXT_PUBLIC_` variables or
frontend bundles.

`DJANGO_TRUST_X_FORWARDED_PROTO` defaults to false. Enable it only if the trusted
TLS-terminating proxy strips/replaces client-supplied `X-Forwarded-Proto`; trusting
an untrusted forwarded header can bypass HTTPS redirect or CSRF protections.
The frontend and API should be same-site (for example, sibling subdomains) or
served through a same-origin proxy because session cookies use `SameSite=Lax`.

Production redirects HTTP to HTTPS, sets secure session and CSRF cookies, and
emits one-year HSTS by default. `manage.py check --deploy` can warn that HSTS
subdomains and preload are disabled; these remain deliberate opt-ins because
they can affect other subdomains and browser preload requires a domain-level
commitment. Do not enable HSTS subdomains or preload until
every subdomain is permanently HTTPS. Production PostgreSQL uses persistent
connections with health checks; `DB_CONN_MAX_AGE` accepts 0–3600 seconds.

## Startup and operations

Before serving traffic, install pinned requirements, run `manage.py check
--deploy`, apply reviewed migrations, provision support roles, run `collectstatic
--noinput`, and verify `manage.py check_database`. The platform must serve the
collected static directory if Django admin/static assets are later enabled; the
application does not configure Django's development server as a static server.

Run the API with a production WSGI/ASGI server selected by the deployment
platform. Run the separate worker with:

```text
python manage.py run_analysis_worker
```

The worker uses PostgreSQL job leases and the existing quota reservations. The
LLM settings are validated at Django startup through the existing schema, but the
SDK client remains lazy and startup/readiness do not call the provider. Set
`LLM_PROVIDER`, `OPENAI_API_KEY`, `OPENAI_MODEL`, timeout,
retry, output-token, and `AI_ANALYSIS_*` reservation limits in the worker and API
environments. Quotas are shared in PostgreSQL and are token/request reservations,
not estimated monetary costs. The provider key should be available only to the
processes that need to run AI stages.

The current login-attempt throttle uses a process-local cache. Until that is
replaced by a shared atomic limiter, run a single Django API process (threads in
that process share the local cache) or put a verified shared login-rate limit at
the trusted edge. Do not scale API processes and assume this login limit is
global. AI analysis quotas themselves are PostgreSQL-backed and shared.

`/api/health/live/` reports process liveness. `/api/health/ready/` checks a small
read-only PostgreSQL query and returns a sanitized 503 if the database is
unavailable. Neither endpoint verifies the worker or LLM provider. Structured
logs contain allowlisted operational fields; configure access controls and
retention in the deployment log sink. See [observability](../architecture/observability.md).

## Deployment prerequisites and limitations

- TASK-001 still needs a fresh supported Node.js 24 dependency/runtime audit.
- TASK-002 still needs Docker health and persistence verification for local
  Compose; production PostgreSQL requires independent persistence and restore
  evidence from the chosen host.
- No hosting provider, domain, credentials, deployment URL, or cost budget has
  been authorized or configured.
- TASK-024 accessibility verification and TASK-025 independent evaluation-label
  review remain partial and are not represented as complete here.
- HSTS, reverse-proxy behavior, real browser cookies, database recovery, worker
  restart behavior, and production migrations require verification in TASK-032.

See [TASK-030](../tasks/TASK-030.md) for the configuration scope and
[roadmap](../tasks/roadmap.md) for the deployment sequence.
