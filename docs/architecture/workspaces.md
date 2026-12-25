# Company workspaces

The shared HTTP application selects a PostgreSQL database from an explicit hostname map before it loads Django sessions. Each company uses the existing schema, including its own accounts, sessions, conversations, drafts, jobs, customer records, knowledge passages and quotas. Superuser permissions apply inside the selected database. URLs and API payloads remain the same for each company.

## Provision and route a workspace

1. Provision a separate PostgreSQL database and dedicated application role for the company. Confirm that its role can connect to its own database and is denied access to the other company databases. Use a migration role as appropriate. Use an empty database for a new company. An existing standalone database can become one configured workspace without copying its records or sessions to a second company.
2. With the existing standalone environment pointed at the company database, run `python manage.py migrate` and `python manage.py provision_support_roles`. Provision the company's staff accounts there. Repeat with each company's own settings.
3. Inject `SUPPORT_WORKSPACE_DATABASES` into the shared API process through the deployment secret manager. Each key is a stable workspace alias, and each entry supplies one distinct lowercase hostname and its own database configuration. The shared process derives its allowed hosts from the map and requires debug mode to be off. Leave `DJANGO_FRONTEND_ORIGINS` unset for this process.
4. Route the frontend and `/api/` through the same HTTPS origin for each company. Build the frontend with `NEXT_PUBLIC_API_BASE_URL=/api`. Configure the trusted proxy to preserve and validate the incoming `Host`, and forward HTTPS information according to the existing proxy settings. Limit direct API listener access to that proxy.
5. Start one or more analysis workers per company using the standalone environment for that database. Leave `SUPPORT_WORKSPACE_DATABASES` unset in each worker and use that company's provider credentials and `AI_DRAFT_KNOWLEDGE_DOCUMENT_IDS` approval list. Keep the worker's request timeout, transport retries and output-token settings compatible with the shared API's quota reservations. Quota counters are stored in the company database.

Use the same `AI_DRAFT_DEFAULT_LANGUAGE` setting across a company's workers. It accepts `en` or `fr` and defaults to `en` when unset. Other workspaces can use a different fallback. Worker startup rejects an invalid value.

The following JSON is the shape of the secret value. Supply actual database passwords through the secret manager. `DB_SSLMODE` uses the ordinary Django database setting rules.

```json
{
  "alpha": {
    "hostname": "alpha.support.example",
    "database": {
      "DB_HOST": "db.internal.example",
      "POSTGRES_DB": "support_alpha",
      "POSTGRES_USER": "support_alpha_app",
      "POSTGRES_PASSWORD": "<alpha database password>"
    }
  },
  "beta": {
    "hostname": "beta.support.example",
    "database": {
      "DB_HOST": "db.internal.example",
      "POSTGRES_DB": "support_beta",
      "POSTGRES_USER": "support_beta_app",
      "POSTGRES_PASSWORD": "<beta database password>"
    }
  }
}
```

## Verify the boundary

Check `/api/health/ready/` at each configured company origin. Sign in with an account created for that company and check that its inbox, job status, draft review, knowledge search, and dashboard report its own records. Use synthetic data to check that a session or record identifier from one company gives no access on another hostname. Test the listener's rejection of unconfigured hosts and cross-origin credentialed requests. Run the operator snapshot and other database administration commands separately with each company's standalone environment.

The shared API uses request-local ORM routing and binds transactions and commit callbacks to the same database. All company databases need the same application migrations before enabling their hostnames. The shared HTTP process has no default database and rejects worker startup. Existing standalone deployments use their original configuration when the workspace map is unset. See the [release and deployment guide](../deployment/README.md) and [TASK-040](../tasks/TASK-040.md).

The pilot chat API first selects the workspace by the same hostname map, then validates the exact installation origin in that workspace. Staff routes remain same-origin in shared mode.

Keep application logs in the operator's deployment environment and verify access controls before using real company data. Company-specific branding, prompt identity and automated onboarding remain follow-up work.
