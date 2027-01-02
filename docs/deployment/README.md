# Production configuration and deployment boundary

For the API-only Render topology, see the [Render deployment guide](render.md).

TASK-030 establishes production Django settings. TASK-032 adds provider-neutral
container images and an example single-host Compose topology. No hosting provider
has been selected and no live deployment has been performed. Real hosting,
database persistence, browser authentication, frontend connectivity, and worker
behavior still require verification in an authorized environment.

## Process topology

The API image writes the response status and duration in microseconds to Gunicorn's access log. Django's structured request event supplies the route name and request ID. Configure the external proxy's logging separately before exposing a deployment.

Run the applications as separate processes against a private PostgreSQL service:

```mermaid
flowchart LR
    Browser -->|HTTPS| Frontend[Next.js production server]
    Frontend -->|session and CSRF API requests| API[Django WSGI or ASGI server]
    API --> DB[(PostgreSQL with verified TLS)]
    Worker[run_analysis_worker process] --> DB
    Worker -->|bounded configured calls| LLM[Configured LLM provider]
```

The repository includes [backend](../../backend/Dockerfile) and
[frontend](../../frontend/Dockerfile) production images and an illustrative
[Compose topology](../../deployment.compose.example.yaml). It runs the API,
worker, migration operation, and frontend against an externally managed
PostgreSQL database. The example binds published application ports to host
loopback and assumes a separately configured TLS reverse proxy. It is not a
provider deployment manifest, secret manager, backup policy, or public TLS
configuration, and must not be treated as a deployed production stack.

The images use non-root runtime users and immutable base-image digests. The API
image's health check verifies process liveness using a local TCP connection;
the Compose API health check verifies PostgreSQL readiness through Django. The
frontend health check requests its local page. None of these checks confirms
that the worker is processing jobs or that the LLM provider is available.

## Environment configuration

Use [production.env.example](production.env.example) as a variable-name reference,
not as a file to deploy. Inject secrets through the hosting platform's secret
manager. Production requires a generated Django signing key with at least 50
characters and five distinct characters, explicit API hostnames, exact HTTPS frontend origins, PostgreSQL
credentials, a private database host, and TLS verification (`verify-full`
by default). The API-only Render guide describes a narrowly scoped internal
PostgreSQL exception. Do not place secrets in `NEXT_PUBLIC_` variables or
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

## Shared company workspaces

The Compose example below configures a standalone workspace. For a shared HTTP application, use the [company workspace deployment procedure](../architecture/workspaces.md) to provision each database, bind exact company hostnames at the proxy, and run migrations and workers with the corresponding standalone environment. Send requests to each hostname's readiness path to verify its database connection. Build the frontend with a same-origin API path and keep provider credentials in company worker environments.

## Build and release example

Builds require Docker and a Node.js API base URL at frontend build time. Compose
requires the production variables listed in
[production.env.example](production.env.example). Use the file as a names and
defaults reference only; inject actual secret values through the target
platform's secret facility or a protected deployment environment. Do not copy
real credentials into a committed `.env` file.

The example also accepts these deployment-specific variables:

| Variable | Requirement | Purpose |
| --- | --- | --- |
| `NEXT_PUBLIC_API_BASE_URL` | Required; exact public HTTPS API base URL | Embedded in the frontend image at build time; public browser configuration, never a secret. |
| `DEPLOY_API_PORT` | Optional; defaults to `8000` | Host loopback port forwarded to the API container. |
| `DEPLOY_FRONTEND_PORT` | Optional; defaults to `3000` | Host loopback port forwarded to the frontend container. |

The root environment reference supplies the database name/user/password and
host, production Django security settings, LLM model settings, and TASK-028
request/token limits. Required values have no insecure Compose defaults. The
provider key is required only for the worker service in this example.

From the repository root, render and build with the deployment environment
configured:

```powershell
docker compose -f deployment.compose.example.yaml config --quiet
docker compose -f deployment.compose.example.yaml build
```

Run the explicit release operation only after reviewing the migration plan and
confirming the target database and backup/recovery procedure:

```powershell
docker compose -f deployment.compose.example.yaml --profile release run --rm migrate
```

The release command applies migrations, provisions the support roles, and
collects Django static files into the named `staticfiles` volume. Then start the
API, worker, and frontend services on the private Compose network:

```powershell
docker compose -f deployment.compose.example.yaml up -d api worker frontend
```

For the TASK-066 upgrade, pause analysis submissions, allow in-flight jobs to
finish, and stop workers before applying the migration in every workspace
database. Bring up the matching API
and worker versions before resuming submissions so quota reservations include
the detection stage. Jobs already queued can resume with their original
English target and reservation. Set the optional worker fallback through
`AI_DRAFT_DEFAULT_LANGUAGE` in each workspace's environment.

For TASK-067, apply migration 0011 and run `provision_support_roles` in each
workspace database before serving the summary endpoint. Restart each standalone
analysis worker on the upgraded version so it also processes the summary queue.
The shared API serves summary state and admits work. Provider calls use the
workspace worker's existing configuration.

For TASK-068, rerun `provision_support_roles` in each workspace database to
grant profile read, create, and edit access to the existing staff groups.

For TASK-069, apply migration 0012 and rerun `provision_support_roles` so
Support Managers can update document publication. Restart the API and worker on
the upgraded version so both enforce withdrawal.

For TASK-070, apply migration 0013 and deploy the API image with the pinned PDF
parser. Set the upload body limit in the trusted proxy to allow up to 1 MiB if
staff need binary uploads. The extractor runs for up to 10 seconds in a separate
process before any database write. Linux also applies a 384 MiB child address
space limit. [Supported formats and error responses](../api/endpoints.md#upload-and-list-knowledge-documents).

For TASK-071, apply migration 0014 before deploying the upgraded API and worker.
The release keeps lexical retrieval until a workspace explicitly indexes
allowlisted documents and enables semantic draft retrieval on its worker.
[Semantic index setup](../development/setup.md#semantic-knowledge-index).

For TASK-041 and TASK-042, apply migrations 0015 and 0016 in each workspace
and rerun `provision_support_roles` to grant staff ticket workflow updates.

Arrange external routing through the authorized TLS proxy. If Django admin
static files are exposed, make the shared volume available to the trusted proxy
or a dedicated static server. The example does not provision PostgreSQL, TLS, a
domain, backups, or a service manager. Do not run these commands against
production before an authorized target exists and release procedures are
reviewed.

## Startup and operations

Before serving traffic, run `manage.py check --deploy`, apply reviewed
migrations, provision support roles, run `collectstatic --noinput`, and verify
`manage.py check_database`. The example release operation runs those database
and static collection commands. The application does not configure the Django
development server as a static server; if the admin/static interface is
exposed, configure the trusted proxy or a dedicated static server to serve the
collected directory.

The example API image uses Gunicorn with one process and four threads, matching
the documented constraint that the login-attempt throttle is process-local.
Run the separate worker with:

```text
python manage.py run_analysis_worker
```

The worker uses PostgreSQL job leases and the existing quota reservations. The
LLM settings are validated at Django startup through the existing schema, but the
SDK client remains lazy and startup/readiness do not call the provider. Set
`LLM_PROVIDER`, `OPENAI_MODEL`, timeout, retry, output-token, and `AI_ANALYSIS_*`
reservation limits in the worker and API environments. The Compose example
places the real `OPENAI_API_KEY` only in the worker; API and release commands use
a non-secret startup-validation placeholder because current production settings
require a nonempty key in every Django process. No LLM client is constructed in
those processes by the deployment example. Quotas are shared in PostgreSQL and
are token/request reservations, not estimated monetary costs.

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

## Postmark inbound email

For each standalone workspace, provision its original receiving address with `python manage.py configure_postmark_mailbox --recipient <address>`. Supply `POSTMARK_WEBHOOK_SECRET` from the deployment secret manager for the command invocation. Run the same command to rotate the secret or add `--disable` to stop accepting events. Use the actual address Postmark supplies in `OriginalRecipient`, which can be a forwarding destination.

Point Postmark at the workspace HTTPS host and `/api/email/postmark/inbound/`. The normalized mailbox address is the Basic authentication username. Percent-encode the credentials when entering the webhook URL in Postmark. Redact the URL's user information and Authorization header from request logs. Allow JSON requests up to 1 MiB at the proxy and forward the Authorization header. [Postmark webhook authentication](https://postmarkapp.com/developer/webhooks/webhooks-overview)

The inbox retains plain text up to the message limit. HTML and attachments are omitted. Automatic messages and mail from configured receiving or sending addresses are ignored. [Postmark inbound event format](https://postmarkapp.com/developer/webhooks/inbound-webhook)

To enable outgoing replies, add `--outbound-sender <verified-sender>` when configuring the mailbox and supply `POSTMARK_SERVER_TOKEN` to the standalone worker. Enable delivery and bounce webhooks for the server's outbound stream at `/api/email/postmark/delivery/` with the same mailbox authentication. Use a separate Postmark server or stream for each mailbox integration so events reach the associated workspace. [Postmark send API](https://postmarkapp.com/developer/api/email-api) · [Delivery events](https://postmarkapp.com/developer/webhooks/delivery-webhook) · [Bounce events](https://postmarkapp.com/developer/webhooks/bounce-webhook)

Staff queue a reply with **Send email reply** after draft approval. A reply is marked delivered when the receiving server accepts it. An uncertain reply can be confirmed by a webhook or investigated in Postmark using the delivery metadata. The worker retries confirmed rate-limit responses up to a total of three attempts. `--disable-outbound` stops new queue entries and workers skip provider calls for that mailbox.

To opt a mailbox into automatic analysis, run `python manage.py configure_inbound_analysis --recipient <address> --actor-id <support-user-id>` with standalone workspace settings. Choose a designated active support account with analysis permission. The same command with `--disable` stops automatic admission and invalidates queued work that has yet to complete. Automatic requests use the workspace and account quotas. Staff can still read messages when analysis is unavailable and initiate analysis manually where permitted.

Support managers can open **Automation settings** in the workspace to control automatic analysis and drafting, category-based routing, escalation, and separate draft approval and sending. Routing only assigns unassigned open or pending tickets. Escalation keeps existing staff escalations. If the approval rule changes before dispatch, a blocked email can be queued again by a different authorized sender. The workspace database records changes and decisions in `support_automationaudit` and ticket actions in `support_ticketevent`.

## Chat pilot provisioning

For an authorized pilot environment, run `python manage.py configure_chat_widget --origin <site-origin> --enable` with that workspace's standalone configuration. Record the resulting public widget UUID. Enable the process-level `CHAT_PILOT_ENABLED=true` setting in the pilot API process. To disable a widget, rerun the command with its `--widget-id` and omit `--enable`. Keep the pilot switch disabled on public production infrastructure until the roadmap release gates pass.

After authenticating a customer through an authorized channel, an operator can run `python manage.py issue_chat_proof --session <visitor-session-id> --verified-link <active-link-id>` with standalone workspace settings. Transfer the one-time output directly to the authenticated customer through the authorized channel. Treat the proof as a credential. It expires in five minutes and a new proof replaces any unused proof for that session.

Add the following script on a site listed in the widget's approved origins. Replace the illustrative host and UUID. Serve the static widget files and proxy `/api/chat/v1/` on the same workspace host. If the storefront sets a Content Security Policy, allow that workspace origin for the widget's scripts, styles, and network connections.

```html
<script
  defer
  src="https://support.example.test/support-chat.js"
  data-widget="00000000-0000-0000-0000-000000000000"
></script>
```

The [external site example](../../frontend/public/support-chat-example.html) can be served from an approved origin using its own HTTP server. The launcher creates a session on open. The widget keeps the token in memory for the page lifetime and uses the existing session for retries. Visitors can copy the chat reference from the verification form when working with an authorized operator.

Support managers can create disabled widgets or update existing installations from **Chatbot settings**. Office hours use the configured IANA timezone and selected weekdays. An empty weekday list means all hours. Customers can choose any enabled language, and the widget uses the installation default if a previous preference is removed.

Automatic chat replies require the widget's separate opt-in and `CHAT_PILOT_ENABLED=true` on both the pilot API and its standalone worker. The worker uses only chatbot-approved documents for public answers and the existing curated semantic index where available. Each widget admits up to 100 reply jobs per UTC day and each visitor session up to 10. Visitors can ask `order <reference>` or `commande <reference>` for status from their verified account. The application returns the recorded status and source timestamp and keeps private messages restricted to the verified customer.

Production chat also requires `CHAT_PUBLIC_RELEASE_APPROVED=true` and HTTPS. Keep release approval off until the project's privacy, security, and operational gates pass. Restrict direct API listener access and configure the trusted TLS proxy to overwrite forwarding headers. Cap chat request bodies at 16 KiB and configure upstream connection, timeout, and request-rate limits, including for unavailable origins and widget IDs. [Django proxy settings](https://docs.djangoproject.com/en/5.2/ref/settings/#secure-proxy-ssl-header) · [OWASP resource consumption guidance](https://api-security.owasp.org/editions/2023/en/0xa4-unrestricted-resource-consumption/)

The application limits approved-origin traffic to 1,500 requests per workspace, 180 per peer, 36 writes per peer, 75 per visitor session, and five verification attempts per visitor session in each UTC minute. The workspace shares a budget of 200 automatic reply jobs per UTC day. Duplicate message retries still use the original client identifier. Disabling a widget or changing its allowed origins requires visitors to obtain fresh sessions.

The server uses the direct peer by default. If a privately reachable reverse proxy must pass the browser's address, set `CHAT_TRUSTED_PROXIES` to its exact IP address or comma-delimited addresses and configure it to overwrite `X-Real-IP` with exactly one client address. Other forwarding headers are ignored for these limits. Run `python manage.py prune_chat_limits` daily per standalone workspace to remove counters older than two days. [MDN guidance on trusted forwarding headers](https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/X-Forwarded-For)

For a resolved email ticket, use **Create feedback link** and share it with the customer through an approved email reply. Treat the link as a customer credential. Host the feedback page on the workspace frontend and use the same API host mapping as the inbox. Resolved chats can present an optional rating in the widget while the visitor session remains active. **Chatbot analytics** shows email and chat response rates and CSAT separately.

## Deployment prerequisites and limitations

- TASK-001's Node.js 24 runtime is exercised by hosted CI. Its outstanding
  development dependency advisory remediation and fresh audit remain tracked.
- TASK-002 still needs Docker health and persistence verification for local
  Compose; production PostgreSQL requires independent persistence and restore
  evidence from the chosen host.
- No hosting provider, domain, deployment credentials, deployment URL, or cost
  budget has been authorized or configured. Therefore the example images and
  Compose topology are locally verified preparation only.
- TASK-024 accessibility verification and TASK-025 independent evaluation-label
  review remain partial and are not represented as complete here.
- HSTS, reverse-proxy behavior, real browser cookies, database recovery, worker
  restart behavior, public reachability, and production migrations remain
  unverified until an authorized host is available. Production settings still
  validate a nonempty LLM key at startup for each Django process; the example
  limits the actual provider credential to the worker and supplies non-secret
  placeholders to the API and release operation. Revisit this workaround if
  runtime configuration validation is later separated from provider access.

See [TASK-030](../tasks/TASK-030.md) for the configuration scope and
[roadmap](../tasks/roadmap.md) for the deployment sequence.
