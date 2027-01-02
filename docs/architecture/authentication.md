# Authentication and authorization

The `accounts` app uses Django's configured User model, username and password authentication, and database-backed sessions. The `support` app checks explicit permissions on each API operation. Both use DRF Session Authentication. The database stores users, password hashes, group membership, grants, and session records. The browser carries a host-only session cookie with an opaque identifier.

```mermaid
sequenceDiagram
    participant Client as Browser or HTTP client
    participant API as Django API
    participant DB as PostgreSQL
    Client->>API: GET /api/auth/csrf/
    API-->>Client: CSRF cookie and masked token in JSON
    Client->>API: POST /api/auth/login/ with credentials, cookie, and X-CSRFToken
    API->>DB: Verify password and support role
    API->>DB: Establish authenticated session
    API-->>Client: User summary, session cookie, rotated CSRF cookie
    Client->>API: GET /api/auth/csrf/ for a fresh token
    API-->>Client: Masked token for the new CSRF cookie
    Client->>API: GET /api/auth/me/ or GET /api/conversations/ with session cookie
    API->>DB: Load session, user, and grants
    API-->>Client: Profile or permitted support data
    Client->>API: POST /api/auth/logout/ with cookies and X-CSRFToken
    API->>DB: Delete the session
    API-->>Client: 204 and session cookie deletion
```

## Credentials and session lifecycle

Login checks CSRF before processing a credential submission. Django checks the password using its configured hashers and rejects inactive accounts. The API checks role eligibility before calling Django `login()`. Django rotates an existing anonymous session key when it authenticates the session and flushes a session when switching identities. It also rotates the CSRF cookie secret on login. The client fetches a fresh masked token before its next write.

Sessions expire after eight hours by default. A fresh request checks the server-side session and current account state. An expired session, deactivated account, or changed password denies access. Role and permission changes apply to subsequent requests. An authenticated user whose role was removed can still log out. Django `logout()` flushes the session, and the response clears the session cookie. [Django authentication and sessions](https://docs.djangoproject.com/en/5.2/topics/auth/default/)

## Roles and permissions

Run `python manage.py provision_support_roles` after `migrate`. Django installs default model permissions during `post_migrate`. The command can then synchronize the exact grants on the `Support Agent` and `Support Manager` groups. The command preserves memberships and unrelated groups. An authorized operator assigns group membership separately.

| Operation | Required grant | Support Agent | Support Manager | Active superuser |
| --- | --- | --- | --- | --- |
| View conversations or detail | `support.view_conversation` | Yes | Yes | Yes |
| Create a conversation | `support.add_conversation` | Yes | Yes | Yes |
| List a conversation's messages | `support.view_conversation` and `support.view_message` | Yes | Yes | Yes |
| Add an agent message | `support.view_conversation` and `support.add_message` | Yes | Yes | Yes |
| Analyze a customer message | Read the conversation and message, and add and view both analysis and draft artifacts. See the [API grant list](../api/endpoints.md#support-endpoint-authorization). | Yes | Yes | Yes |
| Poll an analysis job | Read the conversation, message, analysis, and draft. | Yes | Yes | Yes |
| List or read drafts | Read the conversation, message, and draft. | Yes | Yes | Yes |
| Edit a pending draft | Draft read grants and `support.change_draftresponse`. | Yes | Yes | Yes |
| Approve or reject a pending draft | Draft read grants and `support.review_draftresponse`. | No | Yes | Yes |
| Read own support profile | Support role or active superuser | Yes | Yes | Yes |

If a user belongs to both groups, the profile reports `support_manager`. An active superuser is explicitly eligible and reports `superuser`. The profile lists the supported permission codes the current account holds. Unassigned users, including ordinary staff, are denied even if they have direct grants. The group assignments never set `is_staff`, and the built-in staff flag does not determine support access. Individual endpoints still require their mapped permissions. A nested route checks the parent conversation and scopes messages to it. In shared mode, roles and permissions apply within the database selected for the [company workspace](workspaces.md).

## Verified customer lookup

The internal lookup service requires a live Django session carrying a customer lookup grant and an active `CustomerAccountLink`. An operator provisions the one-to-one link only after verifying ownership through an authoritative account record. An email match, a submitted order number, and an existing conversation cannot establish this link. Support-role accounts, Django staff, and superusers are ineligible even if a link exists.

The trusted customer sign-in flow calls `grant_customer_lookup_session(request)` after authenticating and signing in the account with Django. Django stores the grant in the server-side session and binds it to the verified link and customer. Existing staff sign-in does not issue this grant. Relinking requires a fresh customer sign-in.

Call `support.customer_lookup.lookup_customer(request)` with a Django request processed by session middleware to read the linked customer's display name. Call `lookup_order(request, reference)` to read the status and source timestamp for one exact reference within that customer's scope. Both return `None` if they cannot supply facts. Use that result for the same generic fallback regardless of whether a reference is unknown, belongs to another customer, or the source is unavailable. The application rechecks the live session, account and link after the order source returns.

The PostgreSQL source reads trusted records provisioned outside the lookup. A future adapter can implement `OrderSource.lookup(customer_id=..., reference=...)`, which must scope its lookup to the verified owner and translate expected provider errors to `OrderSourceUnavailable`. The service validates the returned owner, reference, status and timestamp before exposing minimal order facts. Keep source records and failure details out of logs. Customer session issuance and public use of this service belong to TASK-047 and TASK-050. See the [lookup data model](data-model.md#verified-customer-lookup).

### Configure a workspace order adapter

In trusted Django settings, map a database alias to an `OrderBinding` in `SUPPORT_ORDER_CONNECTORS`. For example, `{"workspace_alpha": OrderBinding("workspace_alpha", adapter)}` selects a server-provided adapter for that workspace. Supply its credential through `SUPPORT_ORDER_TOKEN_WORKSPACE_ALPHA` in the backend process. A standalone binding uses the alias `default`. An absent entry uses the existing local order source. Setting `enabled=False` on an entry disables that connector. Replace bindings when changing their configuration and restart processes when rotating environment secrets. No provider bindings ship enabled.

Implement `OrderTransport.lookup` and `healthy` with bounded read-only calls. Honor the supplied timeout in seconds and disable transport-level retries. Return an `OrderRecord` or `None` from lookup. Raise `TransientReadError` only for a safe repeat. The framework attempts an order read at most twice, rechecking the grant and binding. Other errors and malformed results end the operation. Health makes at most one read-only probe and reports `reachable`, `unconfigured`, or `unavailable`. It is an internal operator function. The `connector.operation` event contains the workspace alias, operation, outcome and attempt. A returned row still goes through customer authorization and validation before any facts reach the caller.

Postmark uses the shared server-side credential reader with its existing deployment token. The email delivery worker retains sole responsibility for retries and uncertain sends. Inbound email continues to verify and deduplicate its own events.

## CSRF, cookies, and origins

On unsafe requests Django verifies the CSRF cookie, the `X-CSRFToken` header, and the request origin when present. The login endpoint applies Django’s `csrf_protect` to anonymous requests. DRF Session Authentication enforces CSRF on authenticated writes and logout. The bootstrap endpoint returns the masked token and marks the response private and uncached. JavaScript can keep the token in memory and fetch a fresh one from the bootstrap endpoint after login. [Django CSRF protection](https://docs.djangoproject.com/en/5.2/ref/csrf/) · [DRF Session Authentication](https://www.django-rest-framework.org/api-guide/authentication/#sessionauthentication)

| Cookie | HttpOnly | SameSite | Secure |
| --- | --- | --- | --- |
| `sessionid` | Yes | `Lax` | Enabled outside `DJANGO_ENV=development` |
| `csrftoken` | Yes | `Lax` | Enabled outside `DJANGO_ENV=development` |

HttpOnly prevents JavaScript from reading either cookie. The browser still sends them automatically under its cookie policy. The two local URLs `http://localhost:3000` and `http://localhost:8000` share a site and have distinct origins. For cross-origin requests, use `fetch(url, { credentials: "include" })`. Write requests also send `X-CSRFToken`, plus `Content-Type: application/json` when there is a JSON body. Keep session identifiers and passwords out of browser storage.

`DJANGO_FRONTEND_ORIGINS` configures exact credentialed CORS origins under `/api/` and Django's trusted CSRF origins. The default development origin is `http://localhost:3000`. Outside development the allowlist defaults to empty and explicit origins must use HTTPS. CORS controls browser access to cross-origin responses. CSRF validation and backend authorization protect the operation itself. [django-cors-headers configuration](https://pypi.org/project/django-cors-headers/4.9.0/#configuration)

For deployment, use a same-origin HTTPS reverse proxy or same-site HTTPS application and API subdomains. With subdomains, add the exact frontend origin and ensure Django sees the request as HTTPS through a correctly configured, trusted proxy. Cross-site deployment would require a separate cookie and browser security review, including `SameSite=None; Secure` requirements and browser restrictions on third-party cookies.

## Limits

The login throttle allows ten CSRF-valid submissions per 60-second window per company database and direct peer IP, counting successful, invalid, and malformed submissions. It uses a bounded process-local cache. A restart or eviction clears counters. Accounts behind the same peer address in a company share a quota, and a reverse proxy can make those requests appear to come from one peer. Production abuse defenses require shared limits and trusted client-IP handling at the deployment boundary. MFA, SSO, user administration, and customer self-service are future scope. See the [API reference](../api/endpoints.md) and [local verification procedure](../development/setup.md#inspect-the-api-locally).
