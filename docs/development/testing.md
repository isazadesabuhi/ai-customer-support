# Testing

Small automated checks catch configuration and rendering regressions before a developer has to run both apps. Formatting checks keep layout consistent, linting flags problematic patterns, and type checking validates TypeScript contracts. Tests exercise behavior.

The [GitHub Actions CI workflow](ci.md) runs backend checks on Python 3.12–3.14, a separate PostgreSQL suite, frontend checks on Node.js 24.22.3, and dependency and secret scans for pull requests targeting `main`. It uses synthetic database credentials and fake LLM clients. The workflow does not make checks mandatory by itself; that is controlled by repository branch-protection settings.

## Runtime configuration tests

From `backend/`, run `python -m pytest tests/test_secret_key.py tests/test_browser_security.py tests/test_database_settings.py` for environment validation, production HTTPS/host/origin policy, PostgreSQL TLS/connection reuse, and local development compatibility. Production checks use synthetic values; never print or commit real keys. `python manage.py check --deploy` may warn that HSTS subdomains and preload are disabled. Those flags remain deployment-specific opt-ins because enabling them affects subdomains and browser preload commitments.

| Scope | Command | Coverage |
| --- | --- | --- |
| Frontend | `npm run test:run` | Vitest covers session API requests, CSRF headers, authentication states, safe errors, and logout with mocked fetch. |
| Backend database-free | `python -m pytest -m "not postgres"` | Tests environment parsing, signing keys, CSRF bootstrap, CORS, the connectivity command with a mocked cursor, and Django smoke checks. |
| PostgreSQL integration | `python -m pytest -m postgres --ds=config.postgres_test_settings` | Runs model and constraint tests, conversation and message APIs, and authentication, roles, and session security checks. |
| Analysis quotas | `python -m pytest -m postgres --ds=config.postgres_test_settings support/tests/test_analysis_quotas.py` | Verifies shared transactional request/token reservations, user rate limits, replays, polling, authorization, UTC rollover, and concurrent admission using real isolated PostgreSQL. |

Run each command from its app directory. Use `npm.cmd` and `.\.venv\Scripts\python.exe` in Windows PowerShell. Use `npm run test` for interactive frontend watch mode.

The frontend and database-free suites run without services or database credentials. Plain `python -m pytest` uses a dummy database backend and skips the marked PostgreSQL tests. Run `ruff check .` and `ruff format --check .` alongside the backend tests.

## Deployment image checks

From the repository root, render the example deployment Compose configuration and build the API/worker and frontend images with synthetic values for every required variable. Never put real secrets in a committed file or print resolved configuration. `docker compose -f deployment.compose.example.yaml config --quiet` validates interpolation; `docker compose -f deployment.compose.example.yaml build` builds the image targets. Local container smoke tests can confirm a non-root runtime and health probe, but cannot verify a real TLS proxy, production database, session cookies, worker recovery, quota enforcement, backup/restore, or public reachability. Those checks require the authorized target and are tracked in [TASK-032](../tasks/TASK-032.md).

## Frontend authentication tests

The `/demo` component tests are included in `npm.cmd run test:run`. They cover fictional scenario selection, explicit simulation labeling, draft editing/save/discard, the unsaved-edit review guard, in-memory approve/reject status, and that demo interactions do not call `fetch`. These component tests do not establish that the route is hosted publicly or certify accessibility; browser verification depends on an available browser and a running frontend.

From `frontend/`, run `npm.cmd run test:run`. Mocked fetch tests cover the Django CSRF bootstrap, credentialed login and current-user requests, anonymous versus unavailable session checks, malformed responses, CSRF failures, retries, logout outcomes, and the sign-in component states. These tests do not require a Django server, real credentials, or a session cookie. They verify the browser request contract, while the backend session and CSRF behavior remains covered by the [authentication tests](../../backend/accounts/tests/test_session_security.py).

When browser automation is available, add or run a browser-to-Django test using the documented `http://localhost:3000` frontend and `http://localhost:8000` API origins. It should verify that the browser retains and sends the session cookie, submits CSRF-protected login and logout requests, refreshes the authenticated page, and ends the session on logout. The current environment has no usable browser automation bridge or configured browser test runner, so this cross-origin browser flow remains unverified. The Django HTTP session test and mocked frontend tests are separate coverage and are not represented as a real browser integration test.

## Conversations inbox tests

From `frontend/`, run `npm.cmd run test:run` to test the typed conversation API client and inbox component. The tests cover all supported status query values, page query construction, validation of conversation summaries and pagination metadata, empty/loading states, navigation, filter resets, retry behavior, permission-versus-expired-session handling, and stale request races. They mock `fetch` and do not require a browser session or database. Run the backend API contract tests from `backend/` with isolated PostgreSQL:

```powershell
.\.venv\Scripts\python.exe -m pytest -m postgres --ds=config.postgres_test_settings support/tests/test_api_conversations.py support/tests/test_api_permissions.py
```

These backend tests verify the existing filter, pagination, response shape, and permission contract consumed by the frontend. The inbox does not add or change an endpoint.

## Conversation detail tests

From `frontend/`, `npm.cmd run test:run` also covers the direct detail view: validated summary and message payloads, credentialed read-only requests, text rendering, empty history, pagination, not-found and malformed IDs, permission-denied versus expired-session handling, retry, stale-page recovery, and ignored stale responses. The inbox link and the `AuthPanel` session gate are covered with Vitest and React Testing Library. The detail page adds no backend endpoints or writes. Use the PostgreSQL command above to verify the existing detail, message, and permission API contracts.

The same frontend suite covers the message analysis API client and panel: CSRF bootstrap, credentialed submission, existing-analysis responses, strict job/message validation, terminal results, explicit retry behavior, withheld-draft messaging, and ensuring draft text is not rendered. Tests use mocked fetch or injected fake API responses; they do not call an LLM. Run `python -m pytest -m postgres --ds=config.postgres_test_settings support/tests/test_api_message_analysis.py support/tests/test_api_permissions.py` from `backend/` to check the existing authorization and persistence contract.

Draft UI tests validate scoped list responses, exact fractional-second revision round-tripping, CSRF-protected PATCH/review requests, explicit permission-gated buttons, server-confirmed terminal state, conflict reload, and no-send messaging. Backend regression covers the existing concurrency and review contracts with PostgreSQL: `python -m pytest -m postgres --ds=config.postgres_test_settings support/tests/test_draft_api.py support/tests/test_analysis_review_flow.py`.

Accessibility regression uses React Testing Library accessible-role/name queries and checks keyboard focus on interactive analysis controls, associated draft-editor help text, busy/announcement states, and review permission gating. The development environment did not expose the Windows Computer Use browser pipe, so browser-only keyboard, viewport/200% zoom, and screen-reader checks were not verified in this run. The project has no configured axe/Playwright accessibility scan; the automated checks are focused component assertions, not a WCAG conformance claim.

The versioned synthetic evaluation corpus is validated without PostgreSQL or provider credentials by `python -m pytest ai/tests/test_evaluation_dataset.py -q` from `backend/`. The tests check task/label coverage, uniqueness, schema-version rejection, sanitized validation failures, and separation of reference annotations from service prompt inputs. See the [evaluation dataset reference](../architecture/ai-evaluation-dataset.md). This validates dataset structure, not model accuracy.

The automated evaluation runner is covered by `python -m pytest ai/tests/test_evaluation_runner.py -q`. Its default `python manage.py evaluate_ai` mode must not construct a provider client; tests patch the factory to fail if it is called. Live command tests use a scripted fake provider and make no network call. Do not run `--live` without deliberate approval for potentially billable provider use. See the [evaluation runner guide](../architecture/ai-evaluation.md).

The integration command requires a healthy local Compose database and the variables from the [setup guide](setup.md#windows-powershell). The dedicated settings require IPv4 loopback and reserve `test_ai_customer_support`. Django uses the server's `postgres` maintenance database to create the test database, applies framework migrations to the test database, and drops the test database after a normal run. The local non-superuser role has `CREATEDB` for this lifecycle. Development tables remain outside the test database, which keeps tests repeatable and protects working data.

Support model tests live in `support/tests/`. Run that directory with the same `--ds=config.postgres_test_settings` option to focus on the support app. Validation tests call `full_clean()`. Constraint tests write invalid data directly through the ORM and expect `IntegrityError`. They use an inner `transaction.atomic()` savepoint so a rejected write can roll back without breaking the test's connection. Test fixtures are isolated per test.

## Conversation and message API tests

From `backend/` with the virtual environment and local PostgreSQL settings loaded, run the full PostgreSQL suite above. Add `-k test_api` to select the API tests.

The tests use DRF's `APIClient` to send requests through URL routing, permission checks, serializers, and PostgreSQL. Most payload and query tests use `force_authenticate` to focus on API behavior. Role-matrix tests use sessions for support roles, ordinary staff, and superusers. A regression case verifies that Basic credentials are rejected.

The suite tests the response field lists, pagination limits and ordering, status filters, rejected writes, and parent conversation isolation. Permission tests compare denied responses for existing, missing, and malformed UUIDs. The query tests assert upper bounds with several records, so a per-row lookup would fail the test without requiring an exact query count. See the [API reference](../api/endpoints.md).

## Authentication security tests

Add `accounts/tests` to the PostgreSQL command to focus on authentication. The test database fixtures provision groups and generate test-only accounts. `APIClient(enforce_csrf_checks=True)` exercises real Django login with CSRF cookies and headers, then verifies session rotation, permission revocation, expiry, logout, and replay rejection. Forced authentication skips credentials, cookies, and CSRF, so it fits serializer tests where those concerns have separate coverage.

The `test_live_session.py` check uses a Django loopback server and an HTTP client with a cookie jar. It runs login, profile and conversation reads, a write with and without CSRF, logout, and stale-cookie rejection against the isolated PostgreSQL database. Database-free tests cover allowed and rejected origins and environment defaults. PostgreSQL tests verify the actual cookie flags. See the [authentication architecture](../architecture/authentication.md).

## Sample data tests

Run these commands from `backend/` with the virtual environment active. The first suite checks the dataset and verifies refusal of unapproved targets with no PostgreSQL connection. The second requires the local PostgreSQL service and the database variables from the [setup guide](setup.md#windows-powershell).

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_seed_inventory.py
.\.venv\Scripts\python.exe -m pytest support/tests/test_seed_support_data.py -m postgres --ds=config.postgres_test_settings
```

The PostgreSQL tests verify deterministic timestamps and identity, idempotency, conflicts, dry-run SQL, rollback after failed inserts or deletes, and refusal to cascade into manually added records. They run in the dedicated pytest database. Authenticated API cases use the existing Agent and Manager roles and check filters, pagination, details, and message ordering. Anonymous and unassigned requests must still be rejected. See the [sample data reference](sample-data.md).

## LLM client tests

Run `python -m pytest ai/tests` from `backend/` with the virtual environment active. Provider tests use the real SDK with `httpx.MockTransport`. They cover the rendered request body, timeout settings, response parsing, error mapping, and bounded retry schedules. A transport guard fails tests that try to use the standard HTTP transport. Retry tests inject a recorder so there is no sleep or network traffic.

Use `FakeLLMClient(LLMResponse("Ready", "fake", "test-model"))` when testing a future service that accepts the `LLMClient` protocol. Inspect `fake.calls` to check the messages and parameters. Supply a normalized error to exercise a failure path. The fake can also return empty text or missing usage so callers can test their own handling. The command tests inject the fake for `--live` and verify that default mode creates no client.

`python manage.py check_llm` validates the environment locally. `python manage.py check_llm --live` is a manual, potentially billable connectivity check for an explicitly authorized operator. It uses zero retries and accepts any usable completed text. Account access needs live verification. See the [configuration instructions](setup.md#configure-the-optional-llm-client).

## Classification tests

From `backend/`, run the classification tests with the virtual environment active.

```powershell
.\.venv\Scripts\python.exe -m pytest ai/tests -k 'classification or classify_message'
```

`FakeLLMClient` supplies predetermined responses for the fictional seed cases and records the messages sent. Tests verify that the trusted prompt and original customer text occupy separate roles. The cases also cover Unicode, multilingual input, overlapping intents, prompt-like user content, strict JSON parsing, provider errors, and the absence of classification repair retries. They run without PostgreSQL, credentials, or outbound HTTP.

Mocked outputs verify what the application accepts and rejects. Accuracy, model variability, and resistance to prompt injection require separate live evaluation. The optional local command validates inputs offline by default. Its explicitly opted-in live path is mocked in automated tests. See the [local command](setup.md#exercise-message-classification).

## Sentiment and urgency tests

From `backend/`, run the new service and command tests with the virtual environment active.

```powershell
.\.venv\Scripts\python.exe -m pytest ai/tests -k sentiment_urgency
```

The parser cases cover all nine sentiment and urgency combinations, exact keys and enums, independent explanation validation, and duplicate or malformed JSON. The service cases inject `FakeLLMClient` to check original-text handling, metadata, and one logical call. Tests simulate authentication, rate-limit, timeout, connection, invalid-request, and provider errors. Prompt tests check that instruction-like customer text stays in the `user` role. These tests require no network, API key, or database connection.

The offline command checks input without constructing a provider client. Automated tests also exercise the live command path with a fake. Any manual live check requires explicit opt-in and may incur charges. Fake tests establish the application contract. Live accuracy and injection resistance require separate evaluation. See the [local command](setup.md#exercise-sentiment-and-urgency-analysis).

## Structured-output validation tests

From `backend/` with the virtual environment active, run the shared parser, field helper, and compatibility tests.

```powershell
.\.venv\Scripts\python.exe -m pytest ai/tests -k structured
```

Parser cases exercise JSON syntax, non-finite numbers, nested duplicate keys, size and depth boundaries, and safe error messages. Field cases cover exact shapes, code-owned choices, Unicode, and output text limits. Compatibility cases inject the existing fake client into both services and check public results, metadata, prompt versions, one logical call, and error translation without leaking customer text or synthetic credentials. Run `python -m pytest ai/tests` for the full set of service and LLM regressions. See the [structured-output architecture](../architecture/structured-output-validation.md).

## Draft generation tests

From `backend/` with the virtual environment active, run the draft-specific tests.

```powershell
.\.venv\Scripts\python.exe -m pytest ai/tests -k draft_generation
```

Input cases cover Unicode, limits, optional facts, languages, and tones. Prompt cases check which facts and settings reach the user-role JSON and that instruction-like customer or context text stays outside the developer message. Parsing cases exercise exact fields, printable text, Boolean and array types, duplicates, and missing-information consistency. The fake client records the single logical request and supplies predictable successes and failures. Tests run with no database access and use the shared test fixture that blocks real provider HTTP requests.

Command tests exercise offline validation and the live path with a fake. Mocked examples verify request construction and result handling. Live language, tone, factual accuracy, and resistance to prompt injection require separate evaluation. Manual live verification is opt-in and potentially billable. See the [local command](setup.md#exercise-draft-generation).

## Draft safety tests

From `backend/`, run `python -m pytest ai/tests/test_draft_safety.py ai/tests/test_evaluation_dataset.py ai/tests/test_evaluation_runner.py -q` with the project virtual environment active. Tests use fake provider results to check local validation, prompt-role boundaries, strict finding schemas, advisory outcomes, provider failures, and malformed output accounting. Dataset version 1.2.0 contains the 1.1.0 synthetic injection and unsupported-claim probes, adds primary-intent and neutral-event boundary cases, and corrects one safety reference. Tests verify content stays in user data and references/rationales stay out of prompts. References remain provisional pending human adjudication; mocked tests do not establish semantic accuracy or live prompt-injection resistance. An optional bounded provider evaluation uses `python manage.py evaluate_ai --live --task draft_safety --limit N`; it can incur charges and was not run as part of routine tests. See [draft safety architecture](../architecture/draft-safety.md), [evaluation architecture](../architecture/ai-evaluation.md), and [TASK-027](../tasks/TASK-027.md).

## AI workflow tests

Run `python -m pytest ai/tests/test_workflow.py` from `backend/`. Injected stage doubles verify ordering, input routing, and stopping behaviour. A scripted fake client also runs through the real stage constructors and checks that each stage respects the configured output-token limit and retains optional metadata. The suite covers candidate withholding even when a finding quotes the proposed draft, and verifies safe error information when later stages fail. Tests require no provider credentials or database access. See the [AI workflow](../architecture/ai-pipeline.md).

## Message analysis API tests

With the local PostgreSQL settings described above, run the focused suite from `backend/`:

```powershell
.\.venv\Scripts\python.exe -m pytest -m postgres --ds=config.postgres_test_settings support/tests/test_api_message_analysis.py
```

The suite uses authenticated sessions, real CSRF checks, and the isolated database. It exercises queue submission, status polling, and worker execution using a mocked workflow. Tests cover concurrent submissions and workers, one saved pair, timeout and late results, replay, access controls, and atomic rollback. The metadata tests invoke the real workflow with a scripted provider and verify that execution records persist across a later stage failure and stay out of HTTP responses. Tests run without provider credentials or charges.

## Conversation context tests

Run the AI prompt and workflow tests from `backend/`:

```powershell
.\.venv\Scripts\python.exe -m pytest ai/tests/test_conversation_context.py ai/tests/test_workflow.py
```

For the PostgreSQL history query and authenticated endpoint:

```powershell
.\.venv\Scripts\python.exe -m pytest -m postgres --ds=config.postgres_test_settings support/tests/test_conversation_context.py support/tests/test_api_message_analysis.py
```

The tests check stable timestamp and UUID ordering, one bounded query, isolation from other conversations, the character budget, same-history routing, v1 compatibility, and no history reads on replay or unauthorized requests. The stage fixtures check how untrusted earlier turns reach the prompt. They do not measure live inference quality. See the [history contract](../architecture/ai-pipeline.md#conversation-history).

## Draft editing and review tests

Run `python -m pytest -m postgres --ds=config.postgres_test_settings support/tests/test_draft_api.py` from `backend/`. The suite checks nested scoping, pagination, real CSRF-protected sessions, grant revocation, draft validation, stale revision handling, and concurrent review decisions. Approved or rejected drafts remain drafts and create no messages.

The conversation-detail component test also starts with an empty read-only draft result, simulates a queued analysis completing successfully, and verifies that a second draft GET displays the new persisted draft. It asserts that the analysis submission was made only once.

## Application observability tests

From `backend/`, run the observability tests and the PostgreSQL snapshot aggregation test:

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_observability.py tests/test_health_checks.py tests/test_monitoring_command.py ai/tests/test_openai_provider.py
.\.venv\Scripts\python.exe -m pytest -m postgres --ds=config.postgres_test_settings support/tests/test_monitoring_snapshot.py
```

These tests cover JSON event allowlisting, request ID generation and propagation, safe health responses, the operator snapshot, and provider retry/failure events. The PostgreSQL test verifies aggregate job/stage/quota values and that token usage reported as zero is distinct from missing usage. Tests make no provider calls. The `monitoring_snapshot` command itself requires an available database.

## Support dashboard tests

Run `python -m pytest -m postgres --ds=config.postgres_test_settings support/tests/test_dashboard.py` from `backend/` to verify the UTC window, PostgreSQL duration aggregates, record privacy, permissions, and sanitized failures. From `frontend/`, run `npm run test:run -- src/components/support-dashboard.test.tsx` to exercise the staff session gate, missing data, retries, and validation of dashboard responses.

## Knowledge document ingestion

From `backend/`, run `python -m pytest -m postgres --ds=config.postgres_test_settings support/tests/test_knowledge_documents.py` against isolated PostgreSQL. The tests cover real sessions and CSRF, Manager permissions and revocation, validation and size limits, metadata pagination, retries, competing inserts, and rollback. The database-free ingestion and browser-security suites check bounded reads, truncated uploads, and trusted-origin preflight. Use synthetic documents for local verification.

## Verified customer and order lookups

From `backend/`, run `python -m pytest -m postgres --ds=config.postgres_test_settings support/tests/test_customer_lookup.py` against isolated PostgreSQL. The tests use Django-authenticated sessions with synthetic accounts and orders. They cover ownership, overlapping references, unavailable and malformed adapter results, database constraints, expired and revoked sessions, and access that changes during an order lookup. The focused suite uses the PostgreSQL source and injected fake order sources.

## Company workspace isolation

From `backend/`, run `python -m pytest -m postgres --ds=config.postgres_test_settings support/tests/test_workspace_isolation.py` against isolated PostgreSQL. Django creates both test databases. The suite exercises overlapping accounts and customer facts, cross-host session replay, scoped writes and rollbacks, job and knowledge isolation, quotas, dashboard counts and readiness. From `frontend/`, run `npm run test:run -- src/lib/workspace-api.test.ts` to verify that the same-origin frontend configuration sends authenticated API requests to the current workspace.

## Analysis-to-review integration

Run `python -m pytest -m postgres --ds=config.postgres_test_settings support/tests/test_analysis_review_flow.py` from `backend/`. The integration test uses authenticated API requests and the real worker with a fake LLM client. It covers queued submission, stage failure, safety withholding, rollback on a stage-recording failure, and a passing draft that an agent edits and a reviewer finalizes after refreshing a stale revision. Related API tests exercise late workers with and without an expiry sweep and prove that an expired stage records no usage or additional calls.

Add Playwright for end-to-end flows once the frontend and API communicate.

The production-build Playwright suite (`npm run test:browser` in `frontend/` after `npm run build` and `npx playwright install chromium`) covers keyboard navigation, axe, contrast and reflow with synthetic API responses. See the [earlier browser verification](../tasks/progress.md#task-024-follow-up-accessibility-verification-2026-12-01).

### Remaining manual accessibility checks

The [TASK-024 verification tracker](../tasks/progress.md#task-024-follow-up-browser-verification) records keyboard-driven Chromium tests, axe scans, sampled contrast, and a visual focus check. Complete the [interactive verification procedure](../tasks/TASK-024.md#manual-procedure-for-the-remaining-verification) against the local frontend and backend with synthetic data and a fake worker. Verify asynchronous announcements with NVDA or Narrator and a supported browser, and record the actual environment and findings in the tracker.
