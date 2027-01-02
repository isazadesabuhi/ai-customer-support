# Local development setup

Run each app in its own terminal from the indicated directory. The commands below are developer setup and verification instructions. See the [progress tracker](../tasks/progress.md) for actual results and the [CI guide](ci.md) for pull-request verification.

## Prerequisites

| Tool | Project baseline |
| --- | --- |
| Node.js | 24 LTS, version 24.22.3 or a later 24.x patch |
| npm | 11.x |
| Python | 3.12–3.14. Prefer the latest Python 3.14 patch for a fresh installation. |
| Docker | A running Docker Engine with the Docker Compose plugin. On Windows, start Docker Desktop in Linux container mode. |
| Git | A maintained Git release |

Next.js 16 supports Node.js 24 LTS. Vitest, Vite, and jsdom also support this line. Django 5.2 LTS and Django REST Framework support the selected Python series. [Node.js releases](https://nodejs.org/en/about/previous-releases) · [Next.js installation](https://nextjs.org/docs/app/getting-started/installation) · [Django Python compatibility](https://docs.djangoproject.com/en/5.2/faq/install/) · [DRF 3.18.3 metadata](https://pypi.org/project/djangorestframework/3.18.3/)

Check `node --version`, `npm --version` (`npm.cmd --version` in PowerShell), and `python --version` (`python3 --version` where applicable).

| Area | Initial pins |
| --- | --- |
| Frontend | Next.js 16.4.6, React 19.3.1, Tailwind CSS 4.3.3, TypeScript 5.9.3 |
| Frontend checks | ESLint 9.39.5, Prettier 3.8.1, Vitest 4.1.12, Vite 8.3.8, React Testing Library 16.3.2, jsdom 29.1.1 |
| Backend | Django 5.2.20, Django REST Framework 3.18.3, django-cors-headers 4.9.0, Psycopg 3.3.6 with binary wheels |
| Database | PostgreSQL 17.12 official Docker image |
| Backend checks | Ruff 0.16.7, Pytest 9.1.1, pytest-django 4.14.0 |

The [frontend manifest](../../frontend/package.json) pins direct dependencies and the [npm lockfile](../../frontend/package-lock.json) records the resolved graph. The [runtime requirements](../../backend/requirements/base.txt) and [development requirements](../../backend/requirements/dev.txt) pin Python packages and their transitive dependencies. Platform markers select Windows-only dependencies.

The resolved TypeScript ESLint toolchain is 8.74.0, which uses patched `minimatch` 11.0.10. Keep the lockfile authoritative and use `npm ci` for clean installs. ESLint 9.39.5 is currently marked deprecated by its publisher; the configured Next.js React, import, and JSX accessibility plugins still declare peer support through ESLint 9, so this project does not force an incompatible ESLint 10 upgrade. See [TASK-001 verification](../tasks/progress.md#task-001-verification-update-2026-11-30).

## Windows launchers

After the one-time [Windows PowerShell setup](#windows-powershell), double-click either file in the repository folder. Each opens its own terminal. Double-click both to run both apps.

| File | Opens a server at |
| --- | --- |
| `Start Frontend.cmd` | `http://localhost:3000/` |
| `Start Backend.cmd` | `http://localhost:8000/` with a public startup check at `/api/auth/csrf/` |

The backend launcher uses the root `.env` through Docker Compose. Start Docker Desktop if PostgreSQL is stopped. The launcher starts the database service when its port is closed, verifies the Django connection, and starts the API. Install dependencies, apply migrations, and provision the roles using the setup commands below before using the launchers for the first time.

Stop either server with `Ctrl+C` in its terminal.

After signing in at `http://localhost:3000/`, select a conversation subject to open its detail page. A detail page can also be opened directly at `http://localhost:3000/conversations/<conversation-uuid>`; the existing Django session is checked on direct visits and refresh. The page uses the existing read-only conversation and message APIs and does not create or modify records.

To explore the isolated demo without an account, open `http://localhost:3000/demo`. It displays fictional conversations and simulated AI labels; there is no backend or provider call, edits and review decisions remain in page memory, and reload restores the initial examples. This local route does not mean a public deployment is available.

The frontend uses the public `NEXT_PUBLIC_API_BASE_URL` setting for Django browser requests. Its local default is `http://localhost:8000/api`. To override it, copy `frontend/.env.example` to `frontend/.env.local` and set the URL only. Never put passwords, tokens, or secrets in a `NEXT_PUBLIC_` variable. Django must allow the exact frontend origin in `DJANGO_FRONTEND_ORIGINS`.

## Windows PowerShell

Start Docker Desktop and wait until its engine is running. From the repository root, create the local environment file once.

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

Open `.env` in your editor and set two different development-only values for `POSTGRES_PASSWORD` and `POSTGRES_ADMIN_PASSWORD`. Use unquoted hexadecimal values so the same file works with the shell commands below. The file is ignored by Git. Compose loads the root `.env` for interpolation, and the service receives the variables mapped in `compose.yaml`. Shell variables with the same names take precedence. [Docker Desktop for Windows](https://docs.docker.com/desktop/setup/install/windows-install/) · [Compose variable interpolation](https://docs.docker.com/compose/how-tos/environment-variables/variable-interpolation/)

```powershell
docker compose config --quiet
docker compose up -d --wait db
docker compose ps
```

`config --quiet` validates without printing resolved credentials. An image is a versioned package containing PostgreSQL and its runtime. Compose starts a container from that image, attaches a default project network and persistent volume, and publishes the database through the host loopback interface. Startup means the container process exists. Readiness means `pg_isready` can reach the server accepting connections. Django's query also verifies the app role and its password.

Load only the Django database variables into the current PowerShell process. The admin password is used by Compose to initialize PostgreSQL.

```powershell
Get-Content .env | ForEach-Object {
    if ($_ -match '^(POSTGRES_DB|POSTGRES_USER|POSTGRES_PASSWORD|DB_HOST|DB_PORT)=(.*)$') {
        [Environment]::SetEnvironmentVariable($Matches[1], $Matches[2], 'Process')
    }
}
Set-Location backend
if (-not (Test-Path .venv)) { python -m venv .venv }
.\.venv\Scripts\python.exe -m pip install -r requirements/dev.txt
$env:DJANGO_ENV = 'development'
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe manage.py check_database
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py showmigrations
.\.venv\Scripts\python.exe manage.py provision_support_roles
.\.venv\Scripts\python.exe manage.py runserver localhost:8000
```

Using the virtual environment's executable directly works with PowerShell execution policies that restrict activation scripts. If a database command fails, check the [troubleshooting guide](troubleshooting.md#postgresql-and-docker-compose) before proceeding.

Open a separate PowerShell terminal with Node.js 24 LTS and npm 11 on `PATH`. From the repository root, install the frontend and start Next.js.

```powershell
Set-Location frontend
node --version
npm.cmd --version
npm.cmd ci
npm.cmd run dev -- --hostname localhost
```

If `npm.cmd ci` reports a registry or cache error, use the [Windows npm recovery steps](troubleshooting.md#windows-npm-install-recovery).

## macOS and Linux

Start Docker Desktop or Docker Engine. From the repository root, copy `.env.example` to `.env` once and set the two passwords as described above. Source only your own trusted local file.

```sh
docker compose config --quiet
docker compose up -d --wait db
docker compose ps
set -a
. ./.env
set +a
cd backend
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements/dev.txt
export DJANGO_ENV=development
python manage.py check
python manage.py check_database
python manage.py migrate
python manage.py showmigrations
python manage.py provision_support_roles
python manage.py runserver localhost:8000
```

In a separate terminal from the repository root, start Next.js.

```sh
cd frontend
npm ci
npm run dev -- --hostname localhost
```

Open `http://localhost:3000/` to sign in and view the conversations inbox. Access the Django API at `http://localhost:8000/api/`. Both servers bind to loopback. Use `localhost` consistently in client URLs so browser origins and cookie hosts line up. Django's root path returns 404.

## Populate the development database

With local PostgreSQL running, database variables loaded, and Django migrations applied, use `backend/` to preview and add the fictional conversations. With an activated virtual environment on macOS or Linux, replace the Windows executable with `python`.

```powershell
$env:DJANGO_ENV = 'development'
.\.venv\Scripts\python.exe manage.py seed_support_data --dry-run
.\.venv\Scripts\python.exe manage.py seed_support_data
```

The seed command is safe to repeat against the same dataset. It refuses conflicting rows. See the [sample data reference](sample-data.md) for inspection and cleanup.

After signing in with a support account, the inbox loads conversations automatically. If the database has no conversations, seed the fictional dataset using the commands above. Use the status filter to narrow the list and pagination controls to move through results. Open a conversation to view its messages. Customer-authored messages offer an **Analyze message** action; it uses the configured backend LLM provider and may incur a charge. Do not use real customer data for local exploration. After a completed analysis, the draft controls appear when a draft exists and the account has the required permission. Agents with `support.change_draftresponse` can edit pending drafts; users with `support.review_draftresponse` can approve or reject them. A review decision does not send a customer message.

## Inspect the API locally

Use the development database with migrations applied and start the backend using the commands above. In a second `backend/` terminal with the same Django environment loaded, provision the groups and open the management shell. Use `python` with the virtual environment active on macOS or Linux.

```powershell
.\.venv\Scripts\python.exe manage.py provision_support_roles
.\.venv\Scripts\python.exe manage.py shell
```

At the Python prompt, create a local-only account with a unique username and private development password. Use `Support Manager` in the group lookup when you need to inspect that role.

```python
from getpass import getpass
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group

user = get_user_model().objects.create_user(
    username=input("Local support username: "),
    password=getpass("Local support password: "),
)
user.groups.add(Group.objects.get(name="Support Agent"))
```

With Django running, use PowerShell to bootstrap CSRF, sign in, inspect the session, and sign out. The session object holds both cookies. The password prompt masks input. Run these examples against loopback with your private development account.

```powershell
$api = 'http://localhost:8000/api'
$csrf = (Invoke-RestMethod "$api/auth/csrf/" -SessionVariable apiSession).csrfToken
$username = Read-Host 'Local support username'
$password = Read-Host 'Local support password' -AsSecureString
try {
    $profile = Invoke-RestMethod "$api/auth/login/" -WebSession $apiSession `
        -Method Post -ContentType 'application/json; charset=utf-8' `
        -Headers @{ 'X-CSRFToken' = $csrf } `
        -Body (@{
            username = $username
            password = [System.Net.NetworkCredential]::new('', $password).Password
        } | ConvertTo-Json -Compress)
} finally {
    $password.Dispose()
    Remove-Variable password
}

Invoke-RestMethod "$api/auth/me/" -WebSession $apiSession
Invoke-RestMethod "$api/conversations/" -WebSession $apiSession
$csrf = (Invoke-RestMethod "$api/auth/csrf/" -WebSession $apiSession).csrfToken
Invoke-RestMethod "$api/auth/logout/" -WebSession $apiSession `
    -Method Post -Headers @{ 'X-CSRFToken' = $csrf }
```

Login rotates the CSRF cookie, so fetch a fresh token before logout or other writes. The final request returns 204. Requests to `/api/auth/me/` with the logged-out session return 403. Conversation creation requires a customer UUID already in the database. See the [API reference](../api/endpoints.md) for JSON examples and response codes.

### Verify message analysis locally

Run `python manage.py migrate` and then `python manage.py provision_support_roles` on existing installations to add the job and execution tables and synchronize analysis, editing, and review grants. The [focused endpoint tests](testing.md#message-analysis-api-tests) verify authentication, safety decisions, and real persistence with a mocked workflow and an isolated database.

On Windows, a fresh PowerShell window in `backend/` can start the continuous worker with `.\.venv\Scripts\python.exe start_dev.py --worker`. This launcher loads the same local development and database settings as the backend launcher. Keep the window open while testing.

Apply Django migrations before starting the web process and the worker. Run the worker from `backend/` in a separate terminal with the same database settings. Put the [LLM settings](#configure-the-optional-llm-client) in the worker's environment for an intentional live check. A fresh processed job can incur provider charges.

```powershell
.\.venv\Scripts\python.exe manage.py run_analysis_worker
```

Use `--once` to process up to one job and exit. For a manual live check, sign in using the session walkthrough above and select a stored customer-authored message from the [fictional sample data](sample-data.md).

```powershell
$conversationId = Read-Host 'Fictional conversation UUID'
$messageId = Read-Host 'Customer message UUID'
$csrf = (Invoke-RestMethod "$api/auth/csrf/" -WebSession $apiSession).csrfToken
$submission = Invoke-WebRequest "$api/conversations/$conversationId/messages/$messageId/analysis/" `
    -WebSession $apiSession -Method Post -ContentType 'application/json' `
    -Headers @{ 'X-CSRFToken' = $csrf } -Body '{}' -UseBasicParsing
if ($submission.StatusCode -eq 202) {
    Invoke-RestMethod "http://localhost:8000$($submission.Headers['Location'])" -WebSession $apiSession
} else {
    $submission.Content | ConvertFrom-Json
}
```

Poll the returned location until the job reports `succeeded` or `failed`. A submission after success returns the existing analysis with a null draft. See the [endpoint response contract](../api/endpoints.md#analyze-a-customer-message).

## Stop and restart PostgreSQL

Stop Django, then run `docker compose stop db` from the repository root. `docker compose up -d --wait db` starts it again with the same `postgres_data` volume. The named volume retains database contents across both stop/start and container recreation, provided the volume is preserved. To verify persistence, run `showmigrations` before and after the stop/start cycle. The same migration entries should remain checked. Deleting the volume permanently removes the local database and its migration history. Keep the volume during routine shutdown; do not use `down -v` or volume-prune commands as routine cleanup.

## Local configuration

Set Django configuration in the shell that starts Django. Opt in to local development with `DJANGO_ENV=development` to use a generated signing key.

| Variable | Default | Use |
| --- | --- | --- |
| `POSTGRES_DB` | Required | Application database name. The example uses `ai_customer_support`. System databases and `test_ai_customer_support` are reserved. |
| `POSTGRES_USER` | Required | Local non-superuser application role. The example uses `ai_support_dev`. |
| `POSTGRES_PASSWORD` | Required | Private local password for the app role. |
| `POSTGRES_ADMIN_PASSWORD` | Required by Compose | Separate private password for the local bootstrap superuser. Django uses the app role. |
| `DB_HOST` | `127.0.0.1` | Django database host. PostgreSQL integration tests require this loopback address. |
| `DB_PORT` | `5432` | Host port used by Compose and Django. Valid values are 1–65535. |
| `DJANGO_ENV` | Unset | The value `development` enables the local signing-key fallback. |
| `DJANGO_DEBUG` | `false` | Set to `true` for detailed local errors when running on loopback. |
| `DJANGO_SECRET_KEY` | Required outside local development | Supply a private, non-empty signing key. In local development, a missing or blank value generates a per-process key. |
| `DJANGO_ALLOWED_HOSTS` | `localhost,127.0.0.1,[::1]` | Comma-separated hostnames or IPs without ports. |
| `DJANGO_FRONTEND_ORIGINS` | `http://localhost:3000` in development, empty otherwise | Comma-separated exact origins for credentialed API CORS and trusted CSRF origins. Use HTTPS outside local development. An explicit empty value disables cross-origin access. |

### Production configuration

Production settings and the provider-neutral container example are documented in the [deployment guide](../deployment/README.md). Set `DJANGO_ENV=production`; startup requires a signing key with at least 50 characters and five distinct characters, explicit `DJANGO_ALLOWED_HOSTS`, explicit HTTPS `DJANGO_FRONTEND_ORIGINS`, and valid LLM provider credentials/model/budget settings. The application validates LLM configuration without creating an SDK client or making a provider call. It rejects debug mode and weak PostgreSQL TLS modes. Use [production.env.example](../deployment/production.env.example) only as a variable-name reference and inject actual secrets through a platform secret manager. Never put credentials in `NEXT_PUBLIC_` variables.

The root [Compose deployment example](../../deployment.compose.example.yaml) and API/frontend Dockerfiles build successfully locally. To validate or build them, configure every required variable from `production.env.example` using synthetic values only, then run `docker compose -f deployment.compose.example.yaml config --quiet` and `docker compose -f deployment.compose.example.yaml build` from the repository root. The example assumes an authorized external PostgreSQL service and TLS reverse proxy; it does not deploy the application or provision either dependency. The frontend API base URL is embedded at image build time and must be the public HTTPS API origin. Do not run the release operation against a real database until its target, migration, and recovery procedures have been reviewed.

These settings and local container builds do not mean the application has been deployed. Hosting, TLS termination, browser cookie behavior, persistence/recovery, and worker operation require verification on a selected provider under TASK-032. The login attempt limiter is currently process-local; until a shared atomic limiter exists, run one Django API process or use a separately verified shared edge limiter.

The [root environment example](../../.env.example) lists database variables. The [backend environment example](../../backend/.env.example) covers Django-specific settings. Django reads the process environment. The frontend sign-in and inbox pages use defaults for local development. Use `NEXT_PUBLIC_` only for values intended to be visible in the browser.

Pytest defaults to database-free test settings with a test-only signing key. With PostgreSQL ready and the database variables loaded, run `python -m pytest -m postgres --ds=config.postgres_test_settings` from `backend/` to verify the isolated test database. Use the virtual environment's executable on Windows. See the [testing guide](testing.md).

## Configure the optional LLM client

Update backend dependencies from `backend/` using `python -m pip install -r requirements/dev.txt` with the virtual environment active. On Windows, use `.\.venv\Scripts\python.exe` in place of `python` if the environment is inactive. The project pins the official OpenAI Python SDK at 2.53.0. Django, PostgreSQL commands, migrations, and the mocked tests run without an API key.

| Variable | Value |
| --- | --- |
| `LLM_PROVIDER` | Select `deepseek` or `openai` (default). |
| `DEEPSEEK_API_KEY`, `DEEPSEEK_MODEL` | Backend credential and model for DeepSeek text generation. |
| `OPENAI_API_KEY` | Required when validating or constructing a live client. Keep it in the backend process environment. |
| `OPENAI_MODEL` | Required explicit text model with Responses API support. Choose a model your API project can access. |
| `LLM_TIMEOUT_SECONDS` | Defaults to `30`. Greater than zero through 120, applied to each HTTP attempt's timeout phases. |
| `LLM_MAX_RETRIES` | Defaults to `2`. Accepts 0 through 3 additional attempts on eligible failures. |
| `LLM_MAX_OUTPUT_TOKENS` | Defaults to `500`. Sets the default and ceiling for requests. Accepts 16 through 4096. |

### Local DeepSeek setup

In development, the API and worker started through `manage.py` read the following settings from the Git-ignored `backend/.env.local`. Existing process variables take precedence. Enter the key as an unquoted value and restart both processes. The Windows backend launcher sets development mode automatically. For a terminal worker use the usual database setup and `DJANGO_ENV=development`.

```dotenv
LLM_PROVIDER=deepseek
DEEPSEEK_MODEL=deepseek-flash
DEEPSEEK_API_KEY=
LLM_MAX_RETRIES=0
```

From the configured backend shell run `python manage.py check_llm` for offline validation. The separate `--live` flag sends a potentially billable request. Text generation uses the [DeepSeek Responses API](https://api-docs.deepseek.com/guides/responses_api/). Optional semantic embeddings still require separate OpenAI configuration.

### Analysis rate limits and output budget

New asynchronous analysis jobs use shared PostgreSQL counters, so limits apply across backend workers and survive process restarts. Defaults are:

| Variable | Default | Maximum | Purpose |
| --- | ---: | ---: | --- |
| `AI_ANALYSIS_RATE_LIMIT_PER_MINUTE` | 5 | 10,000 | New analyses per authenticated user in a UTC minute. |
| `AI_ANALYSIS_MAX_REQUESTS_PER_USER_PER_DAY` | 20 | 100,000 | New analyses per authenticated user in a UTC day. |
| `AI_ANALYSIS_MAX_REQUESTS_PER_DAY` | 100 | 1,000,000 | New analyses across the application in a UTC day. |
| `AI_ANALYSIS_MAX_OUTPUT_TOKENS_PER_DAY` | 500,000 | 1,000,000,000 | Reserved maximum output tokens across new workflows per UTC day. |

Set these variables in the backend process environment. For example, in PowerShell:

```powershell
$env:AI_ANALYSIS_RATE_LIMIT_PER_MINUTE = '5'
$env:AI_ANALYSIS_MAX_REQUESTS_PER_USER_PER_DAY = '20'
$env:AI_ANALYSIS_MAX_REQUESTS_PER_DAY = '100'
$env:AI_ANALYSIS_MAX_OUTPUT_TOKENS_PER_DAY = '500000'
```

All values must be positive whole numbers within their documented maximum. The output budget reserves the sum of the five configured stage ceilings for every possible SDK attempt (`LLM_MAX_RETRIES + 1`). Reservations are conservative and are not refunded for failed jobs or missing usage metadata. Consequently, a low daily output budget can reject work before any provider request is made. Limit exhaustion returns `429`; request admission recovers at the next UTC minute/day boundary. Saved-analysis replays, active-job deduplication, and job polling do not use additional quota. Misconfigured LLM retry/output settings fail closed with `503`. These limits protect the asynchronous analysis endpoint; locally invoked, explicitly live developer commands remain separate opt-in operations.

The starting values are development defaults. Operators should set values for their expected volume before deployment and monitor the reserved-token budget alongside actual nullable provider usage. The budget does not count input tokens or estimate monetary cost.

Load the usual Django development environment first. From `backend/` in PowerShell, enter your development API key at the masked prompt. The example model is GPT-6 Luna. Confirm access in your API project or set `OPENAI_MODEL` to another supported text model. Keep the key out of shell history and frontend configuration. [OpenAI quickstart](https://developers.openai.com/api/docs/quickstart) · [GPT-6 Luna model documentation](https://developers.openai.com/api/docs/models/gpt-6-luna)

```powershell
$env:LLM_PROVIDER = 'openai'
$env:OPENAI_MODEL = 'gpt-6-luna'
$env:LLM_TIMEOUT_SECONDS = '30'
$env:LLM_MAX_RETRIES = '2'
$env:LLM_MAX_OUTPUT_TOKENS = '500'
$llmSecret = Read-Host 'Enter your OpenAI development API key' -AsSecureString
try {
    $env:OPENAI_API_KEY = [System.Net.NetworkCredential]::new('', $llmSecret).Password
} finally {
    $llmSecret.Dispose()
}
.\.venv\Scripts\python.exe manage.py check_llm
```

The default check validates syntax locally and confirms that no request was sent. When you have explicitly opted into a potentially billable request, run `.\.venv\Scripts\python.exe manage.py check_llm --live`. It sends a short fictional prompt with a cap of 64 output tokens and zero retries. Close the terminal or run `Remove-Item Env:OPENAI_API_KEY` when finished. See the [LLM testing guide](testing.md#llm-client-tests).

### Approve knowledge documents for draft replies

After applying support migrations, upload a policy document through the private knowledge API and copy its UUID. Set `AI_DRAFT_KNOWLEDGE_DOCUMENT_IDS` in the analysis worker's environment to the comma-separated UUIDs of approved documents. An empty value disables retrieval. An invalid UUID fails the job with the existing configuration error before any model request.

The staff panel defaults to automatic reply language selection. Set `AI_DRAFT_DEFAULT_LANGUAGE` to `en` or `fr` in each standalone worker's environment to select that workspace's fallback for unknown detection. An unset value defaults to English. Worker startup rejects invalid values. Keep the setting consistent across workers for one workspace. [Reply language policy](../architecture/ai-pipeline.md#reply-language).

### Semantic knowledge index

Semantic draft retrieval is off by default. With the standalone workspace
environment configured, add eligible document IDs to
`AI_DRAFT_KNOWLEDGE_DOCUMENT_IDS` and explicitly authorize indexing with:

```text
python manage.py index_knowledge_embeddings --document <uuid> --live
```

Only active, allowlisted passages are sent to the configured OpenAI workspace
using `text-embedding-3-small` and 256 dimensions. Each run processes at most
512 passages from one document in batches of 16. Repeating the command skips
unchanged indexed passages and resumes after a failed batch. Use `--rebuild`
to replace existing vectors explicitly. Staff can inspect the indexed passage
count in the knowledge workspace. [Embeddings API contract](https://developers.openai.com/api/reference/resources/embeddings/methods/create).

Set `AI_DRAFT_SEMANTIC_SEARCH=true` only in the standalone workspace analysis
workers that should use the index. Every eligible draft may make one extra
provider request using the bounded message prefix. Indexing and query embeddings
are billed separately from draft output tokens. Review which workspace text
can be sent for embedding before enabling the flag. The API and current
chatbot-approved preview continue to use lexical search.

Approve a document only if its entire contents may be sent to the configured LLM provider and paraphrased for customers and staff who can view drafts. Exclude confidential instructions, secrets, and customer records. Apply allowlist changes to every worker by replacing or restarting its process with the updated environment. Use the same approval standard for local and deployed workers. See the [worker retrieval contract](../architecture/ai-pipeline.md#knowledge-evidence-for-drafts).

### Provision synthetic customer lookup records

Apply migrations before exercising the [internal lookup service](../architecture/authentication.md#verified-customer-lookup). In an isolated development database, provision a non-staff Django account and a Customer, then use the Django shell with those objects to create an active `CustomerAccountLink(user=account, customer=customer, is_active=True)`. In a real integration, only a trusted operator may activate a link after verifying ownership through an authoritative source. For local order tests, create a `SupportOrder` for that customer with a reference, a supported status, and a timezone-aware source timestamp.

Use the isolated PostgreSQL lookup tests to exercise the server-issued customer session grant, lookup, and revocation. To revoke a link, set `is_active=False` in the trusted data source. See the [backend testing guide](testing.md#verified-customer-and-order-lookups).

## Exercise message classification

From `backend/` with the usual Django environment loaded, run the local check. With an active virtual environment on macOS or Linux, replace the PowerShell executable with `python`.

```powershell
.\.venv\Scripts\python.exe manage.py classify_message --text "Where is my order?"
```

The command validates the input for `classification-v1` and confirms that no model request was sent. This mode needs no OpenAI key and returns no category. The [classification tests](testing.md#classification-tests) exercise the full result contract with a deterministic client.

For an explicitly authorized, potentially billable check, load the [LLM configuration](#configure-the-optional-llm-client) and append `--live`.

```powershell
.\.venv\Scripts\python.exe manage.py classify_message --text "Where is my order?" --live
```

Use fictional text for CLI checks because command-line arguments can appear in shell history or process inspection. The live command sends one logical request, uses the configured provider's bounded retries, and prints the validated category and explanation with available metadata. It leaves the database untouched. See the [classification architecture](../architecture/message-classification.md).

## Exercise sentiment and urgency analysis

From `backend/` with the usual Django environment loaded, run the offline check. On macOS or Linux with an active virtual environment, use `python` in place of the PowerShell executable.

```powershell
.\.venv\Scripts\python.exe manage.py analyze_sentiment --text "I need my replacement before tomorrow."
```

The command validates input for `sentiment-urgency-v1`, sends no request, and needs no OpenAI credentials. To opt into a potentially billable check, first load the [LLM configuration](#configure-the-optional-llm-client), then append `--live`.

```powershell
.\.venv\Scripts\python.exe manage.py analyze_sentiment --text "I need my replacement before tomorrow." --live
```

Use fictional text because command-line arguments can appear in shell history or process inspection. Live mode prints both validated labels, their explanations, and available provider metadata. It sends one logical request with the configured client's bounded retries and performs no database writes. See the [sentiment and urgency architecture](../architecture/sentiment-urgency.md).

## Exercise draft generation

From `backend/` with the development environment loaded, validate a fictional draft request in PowerShell.

```powershell
.\.venv\Scripts\python.exe manage.py generate_draft --text "Where is my order?"
.\.venv\Scripts\python.exe manage.py generate_draft --text "Where is my order?" --language fr --tone friendly --context "Verified status: shipped. No delivery date is available."
```

The command defaults to English (`en`) and a `professional` tone. Use `fr` for French and `friendly` or `empathetic` to change the tone. Supply `--context` only for business facts that you have verified. Offline mode validates the inputs without OpenAI credentials and reports that no draft was generated.

For an explicitly authorized live request, load [LLM configuration](#configure-the-optional-llm-client) and append `--live`. The request may incur charges.

```powershell
.\.venv\Scripts\python.exe manage.py generate_draft --text "Where is my order?" --language fr --tone friendly --live
```

Use fictional text and facts for manual testing. Command-line arguments can appear in process inspection and shell history. Live mode prints a human-review notice and a JSON result with the draft, missing details, and available provider metadata. Treat the result as a draft that an agent must verify. See the [draft generation architecture](../architecture/draft-generation.md).

## Application monitoring

The backend writes JSON-formatted operational events to the console. `APP_LOG_LEVEL` controls the minimum level and accepts `DEBUG`, `INFO`, `WARNING`, `ERROR`, or `CRITICAL`; the default is `INFO`. Add it to the backend process environment or local configuration, then restart Django. Never add secrets to the example file.

Liveness is available at `http://localhost:8000/api/health/live/` and does not access the database. Readiness is at `http://localhost:8000/api/health/ready/` and checks PostgreSQL with one simple query. Both responses are intentionally generic. API responses include a server-generated `X-Request-ID` header; use it to find the matching request log. An incoming request ID is not trusted or reused.

From `backend/`, operators can inspect an aggregate point-in-time snapshot with:

```powershell
.\.venv\Scripts\python.exe manage.py monitoring_snapshot
```

This command requires database access. It reports fixed job/stage aggregates, queued/stale job counts, stage timing and reported/unknown token coverage, and global quota totals/limits. It does not make provider calls or include user, conversation, message, draft, request, or job identifiers. It does not estimate money. For local investigation, correlate API request IDs and persisted job IDs in backend logs; keep access to logs restricted and apply retention at the runtime or deployment log sink. No external log collector, alert service, or durable time-series metrics backend is included.

## Verify the setup

In `frontend/`, run `npm run lint`, `npm run typecheck`, `npm run format:check`, `npm run test:run`, and `npm run build`. Use `npm.cmd` in Windows PowerShell. Use `npm run format` when you intend to rewrite files.

In `backend/` with the virtual environment active, run `python manage.py check` in the configured development shell. Run `ruff check .`, `ruff format --check .`, and `python -m pytest`. Use `ruff check --fix .` to apply safe lint fixes and sort imports and `ruff format .` to apply formatting.

Use `npm ci` for a clean frontend install and a fresh virtual environment for a clean backend install. When updating dependencies, keep direct and transitive pins in sync, run `python -m pip check`, and verify the checks again.

## Support migrations

Start the local PostgreSQL service and load the existing database variables using the steps above. In `backend/`, generate a migration only when you change the models. The initial support migration is already included in `support/migrations/`.

```powershell
.\.venv\Scripts\python.exe manage.py makemigrations support
.\.venv\Scripts\python.exe manage.py migrate --plan
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py showmigrations support
.\.venv\Scripts\python.exe manage.py makemigrations --check --dry-run
```

Review the generated operations and migration plan before applying changes. `showmigrations` reads the PostgreSQL migration history. A checked `0001_initial` entry indicates that the schema is applied. The dry run detects model changes that still need a migration. Use the equivalent virtual environment's `python` on macOS or Linux.

## Evaluate the synthetic AI dataset

From `backend/`, run the default command to validate the local corpus and inspect non-secret configuration indicators. It makes no provider request and does not construct the LLM client:

```powershell
.\.venv\Scripts\python.exe manage.py evaluate_ai
```

Live execution requires explicit opt-in and a case limit (maximum 50). It can incur API charges; provider retries may add requests beyond the reported logical budget.

```powershell
.\.venv\Scripts\python.exe manage.py evaluate_ai --live --limit 10 --task classification
```

Do not run live mode without authorization. Reports contain metrics and safe case IDs/labels, not message text, drafts, prompts, API credentials, or raw provider errors. Draft-generation rubrics are for human review and are not converted into semantic accuracy scores. See the [evaluation guide](../architecture/ai-evaluation.md).
