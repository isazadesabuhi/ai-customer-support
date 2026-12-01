# Prepare the Django API for Render

This procedure prepares one Docker Web Service for the Django API and an existing Render PostgreSQL database. Use the same Render workspace and region for both. The API can serve its health and support endpoints without a frontend or analysis worker. TASK-032 remains partially complete until hosting, recovery, and application behavior are verified. See [Render Postgres connections](https://render.com/docs/postgresql-creating-connecting#internal-connections).

## Web Service fields

Use the following fields when you are authorized to configure the service. Keep automatic deployment off while confirming the database, release procedure, and verification checks.

| Render field | Setting |
| --- | --- |
| Repository | `isazadesabuhi/ai-customer-support` |
| Branch | `feat/render-backend-deployment` for an authorized preview after CI passes. Use `main` once the change is merged and approved for release. |
| Language / Runtime | Docker |
| Region | The existing PostgreSQL database's region |
| Root Directory | `backend` |
| Dockerfile Path | `Dockerfile` relative to the root directory (`backend/Dockerfile` in Git) |
| Docker Build Context Directory | `.` relative to the root directory |
| Docker Command | Leave blank to use the Dockerfile CMD. |
| Port | Set environment variable `PORT=8000`. Gunicorn and the image probe both use port 8000. |
| Health Check Path | `/api/health/ready/` |
| Pre-Deploy Command | Leave blank until database initialization is authorized. See the procedure below. |

The image uses Gunicorn with one process and four threads as UID/GID `10001`. It starts the server directly and handles the service stop signal. The startup command runs no migrations. Keep a single API process and instance for this setup because login throttling uses a process-local cache. See [Docker on Render](https://render.com/docs/docker), [monorepo path rules](https://render.com/docs/monorepo-support), and [web service ports](https://render.com/docs/web-services#port-binding).

## Environment variables

Use Render's Environment settings. Copy the individual **internal** connection values from the existing PostgreSQL database's Info or Connect panel. Django reads individual variables. It does not read `DATABASE_URL`.

| Variable | Value or source |
| --- | --- |
| `PORT` | `8000` |
| `DJANGO_ENV`, `DJANGO_DEBUG` | `production`, `false` |
| `DJANGO_SECRET_KEY` | Securely generate a private key with at least 50 characters and at least five distinct characters. Keep it in the service environment. |
| `DJANGO_ALLOWED_HOSTS` | The actual Render Web Service hostname shown in its dashboard, plus any verified API custom hostnames. Use comma-separated hostnames without schemes, ports, or wildcards. |
| `DJANGO_FRONTEND_ORIGINS` | `https://` followed by that same actual service hostname, with no trailing slash. This is the API's own HTTPS origin and can be used until an authorized frontend exists. |
| `DJANGO_SECURE_SSL_REDIRECT` | `true` |
| `DJANGO_TRUST_X_FORWARDED_PROTO` | Set to `true` only after confirming the proxy boundary described below. Defaults to `false`. |
| `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` | Database name and credentials for the authorized non-superuser role. The release identity needs schema migration permissions. |
| `DB_HOST`, `DB_PORT` | Use the bare primary hostname from the **Internal Database URL** and `5432`. |
| `DB_CONNECTION_PROFILE`, `DB_SSLMODE` | `render-internal`, `require` for this internal endpoint. Render provides `RENDER=true` to the service automatically. |
| `DB_SSLROOTCERT`, `PGSSLROOTCERT`, `PGHOSTADDR`, `PGSERVICE` | Leave unset for the internal profile. These can override certificate handling or the connection address. |
| `LLM_PROVIDER`, `OPENAI_MODEL` | `openai`, with a valid model identifier. Use `gpt-4o-mini` as a syntactically valid example for API startup. |
| `OPENAI_API_KEY` | For this API service use the non-secret placeholder `startup-validation-only-no-provider-access`. Django validates its format at startup. The API and health checks make no provider request. |

Keep the HSTS, logging, connection reuse, and quota defaults unless you need a specific change. See the [production environment reference](production.env.example). Add only the real frontend's exact HTTPS origin when it is available. The session cookie uses `SameSite=Lax`, so a separate frontend needs a same-site domain or same-origin routing for cookie authentication.

### PostgreSQL TLS

The normal production profile sets `sslmode=verify-full` by default, requesting both certificate chain and hostname validation for TLS. Use it for every external PostgreSQL connection, including the public Render endpoint. Set `DB_SSLROOTCERT=system` with a supported libpq and a trusted system CA store, or provide a verified CA bundle. [Render Postgres TLS](https://render.com/docs/postgresql-creating-connecting#ssl-modes-for-internal-connections) · [libpq TLS](https://www.postgresql.org/docs/current/libpq-ssl.html)

The `render-internal` profile additionally requires production mode, the Render runtime marker, and `DB_SSLMODE=require`. It accepts a single `dpg-<service ID>-a` hostname label and port 5432, based on the primary internal endpoint format. The label check accepts service IDs of 18 to 22 lowercase alphanumeric characters. Copy the exact hostname from the database dashboard. If Render supplies a different format, verify it before extending the accepted range. The format is a guard against configuring an external host, IP address, connection URL, or arbitrary alias. The network boundary comes from the same-workspace, same-region Render private network and the operator's confirmed database target. `require` encrypts the connection and prevents plaintext fallback. It does not authenticate the server certificate or hostname. [Render private network](https://render.com/docs/private-network)

### HTTPS and forwarding headers

Render terminates TLS at the edge and forwards HTTP to the container. Render documents `X-Forwarded-Proto` for the original scheme. Before enabling Django's opt-in to trust that header, confirm that the edge removes any incoming client values and sets its own value, including for duplicate or comma-separated values. Ensure there is no separate route that can reach Gunicorn while bypassing that edge. Keep Gunicorn's forwarded-IP defaults and avoid granting header trust to all addresses. Django keeps HTTPS redirection and secure session and CSRF cookies enabled. [Render web service TLS behavior](https://render.com/tutorials/web-service-vs-static-site/web-services#rule-2-tls-terminates-at-the-edge---speak-plain-http) · [Django proxy header requirements](https://docs.djangoproject.com/en/5.2/ref/settings/#secure-proxy-ssl-header)

During an authorized staging check, verify that normal HTTPS requests reach both health endpoints without a redirect, HTTP redirects to HTTPS, and client-supplied forwarding headers do not change the result. Repeat with conflicting and repeated `X-Forwarded-Proto` values and verify an unlisted `Origin` receives no CORS allow header. If the header policy or network boundary cannot be confirmed, keep trust disabled and stop deployment until there is a trusted HTTPS path. Render counts redirects as successful HTTP health probes. Independently confirm that readiness returns HTTP 200 and the expected JSON before relying on the dashboard's health result. [Render HTTP health checks](https://render.com/docs/health-checks#http-health-checks-web-services-only)

## One-time database initialization

Wait for authorization to change the database. Verify the workspace, region, database name, host, user, and the target's backup and recovery plan. Confirm the application is pointed at the intended new Render database, including by querying its name and session user. The following commands run in the API image with its production environment loaded:

```sh
python manage.py check
python manage.py check_database
python manage.py shell -c 'from django.db import connection; print(connection.settings_dict["HOST"]); cursor = connection.cursor(); cursor.execute("SELECT current_database(), current_user, (SELECT ssl FROM pg_stat_ssl WHERE pid = pg_backend_pid())"); print(cursor.fetchone()); cursor.close()'
python manage.py migrate --plan
```

Review that output and the migration plan before running any writes. After confirmation and authorization, run the release serially and stop on the first failure:

```sh
python manage.py migrate --noinput && \
  python manage.py provision_support_roles && \
  python manage.py collectstatic --noinput && \
  python manage.py migrate --check && \
  python manage.py showmigrations && \
  python manage.py check_database
```

- **Free Web Service:** Render does not offer a pre-deploy command, dashboard shell, SSH, or one-off jobs for this tier. If database access is separately approved, run the same backend image from an authorized operator machine through the **external** database endpoint, with a connection restricted to that machine and `DB_CONNECTION_PROFILE=verified`, `DB_SSLMODE=verify-full`, and trusted CA settings. Use a protected local environment file outside the repository. If the public path cannot be safely authorized or verified, defer initialization. [Free services](https://render.com/docs/free) · [Shell availability](https://render.com/docs/ssh)
- **Already authorized paid Web Service:** Run the commands in the service shell or after review as a pre-deploy step. Run the preflight against the exact release environment and keep the release separate from Gunicorn startup. Pre-deploy filesystem changes do not transfer to the runtime container. This API has no static asset serving requirement for the JSON endpoints. If static files become necessary, publish them through a separate approved build or storage path. [Render pre-deploy commands](https://render.com/docs/deploys#pre-deploy-command)

After initialization and an authorized deployment, GET `https://<actual-api-host>/api/health/live/` and `https://<actual-api-host>/api/health/ready/`. Expect HTTP 200 on both. Liveness returns `{"status":"ok"}` and readiness includes `"database":"ok"`. Neither makes an LLM request.

## Operations and rollback

- **HTTP 301 on HTTPS or cookie secure flag problems:** check the Render edge, header handling, configured hostname, and Django proxy setting. Keep redirects and secure cookies enabled.
- **Port or startup failures:** check Render's deploy logs for the Gunicorn bind on `0.0.0.0:8000` and the required environment variables. Free services can spin down when idle. [Free service behavior](https://render.com/docs/free#spinning-down-on-idle)
- **Readiness 503:** verify same workspace and region, the database role, the exact internal hostname, and the TLS profile. Check `check_database` output and sanitized application events. Keep database passwords and connection strings out of logs and issue reports.
- **Pending analysis:** analysis submissions can queue in PostgreSQL. There is no worker in this topology to process jobs or generate new drafts. Keep analysis traffic out of the API preview until a separately authorized worker is available. Health success verifies only the API and database connection.
- **Rollback:** record the deployed commit and a compatible restore point before release. If verification fails, pause further releases and roll back the Web Service to an approved previous deploy after confirming schema and environment compatibility. Restore saved configuration separately if it changed. Render service rollback does not revert database changes. Use an approved backup and restore plan before any destructive recovery or reverse migration. [Render rollbacks](https://render.com/docs/rollbacks)
