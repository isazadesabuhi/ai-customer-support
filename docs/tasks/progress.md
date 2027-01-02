# Implementation progress

## Overview

- Overall progress is 59 of 73 tasks completed.
- Phase 10 has a verified integration framework. Provider-specific integrations remain open.
- Latest completed portfolio task is TASK-034 — Portfolio documentation.

## Task activity

### TASK-001 frontend dependency audit, 2027-01-02

The TASK-063 pull request exposed a failing frontend dependency audit. Updating the npm lockfile to compatible transitive versions resolved the reported advisories. A fresh registry check during `npm audit fix --package-lock-only --ignore-scripts` reported zero vulnerabilities. The local command used Node 25.2.1 and npm 11.6.4. The repository's frontend CI job performs the clean install, tests and build on Node 24.

### TASK-024 native zoom verification, 2027-01-02

On Windows, the production-build keyboard workflow reproduced blank editor and approval screenshots at native 200% Chromium zoom. Capturing the native viewport through the Chromium DevTools Protocol produced readable images at the same zoom and scroll positions. The test verifies a device pixel ratio of 2 and a viewport width of at most 640 CSS pixels in a 1280-pixel-wide window. It checks for horizontal overflow at each capture.

The [inbox](evidence/task-024-zoom/inbox-filter.png) shows all three filters, the focused status filter, and a long subject wrapping within its row. The [editor](evidence/task-024-zoom/draft-editor.png) shows the focused textarea, its label and the full synthetic draft. The [approval result](evidence/task-024-zoom/draft-approved.png) shows focus on the review heading and readable confirmation that no message was sent. An independent reviewer inspected the specification, test change and all three images.

With Node 25.2.1 and Playwright's Chromium 159.0.8154.6, frontend lint, formatting, typecheck, production build, all 143 unit tests and all nine browser tests passed. Seven axe scans reported zero violations. The sampled demo control border minimum was 3.10:1 and the focused textarea outline was 4.84:1. The browser suite used synthetic API responses. TASK-024 remains Partially Completed pending the interactive assistive-technology review and remaining contrast checks.

### Current priorities

The TASK-024 keyboard workflow now measures focus outlines against the surrounding surface and control borders against both their fill and their surroundings. At desktop width, 320 CSS pixels and native 200% zoom, the sign-in username and inbox status filter outlines measured 4.84:1, and the draft editor outline measured 4.33:1. All three outlines were 3px. The lowest workspace border contrast was 4.21:1 on the editor exterior. All ten production-build Chromium tests passed. These checks cover enabled controls in the sampled states. The audible screen-reader review remains open.

The TASK-024 production-build Chromium suite now scans three additional draft review states using synthetic messages. The unsaved draft with the pointer over Save produced 55 text contrast samples, the saved confirmation produced 55, and the rejected confirmation produced 52. In each scan the minimum text ratio was 4.70:1, with zero incomplete contrast nodes and zero axe violations. All ten browser tests passed. These measurements cover the rendered text in those states. Interactive screen-reader verification and the remaining control/focus contrast checks are open.

The local integration framework is complete and its privacy inventory is documented. Deployment and the hosted demo (TASK-032–033) and Stripe sandbox verification (TASK-061) remain deferred. The production audit and customer pilot (TASK-064–065) await deployment. Client approval, provider disposition and hosted recovery checks for TASK-063 remain open. Shipment tracking (TASK-073) remains conditional on a customer requirement.

The next local verification is accessibility (TASK-024). Human adjudication of the 38 AI evaluation cases (TASK-025) can proceed independently.

| Category | Tasks |
| --- | --- |
| Completed | TASK-001 through TASK-023, TASK-026 through TASK-031, TASK-034 through TASK-054, TASK-060, TASK-062, and TASK-066 through TASK-072 |
| In progress | None |
| Not started | TASK-055 through TASK-059, TASK-064 through TASK-065, and TASK-073 |
| Partially completed | TASK-024, TASK-025, TASK-032, TASK-033, TASK-061, and TASK-063 |
| Blocked | TASK-032 real deployment and TASK-033 public reachability (no authorized host, domain, credentials, or cost boundary) |

The [commercial delivery plan](commercial-delivery-plan.md) covers customer communication, the embeddable chatbot, business integrations, and commercial launch.

TASK-066 through TASK-071 add multilingual replies, summaries, customer profiles, knowledge-base management, PDF and DOCX ingestion, and semantic draft retrieval. TASK-072 covers customer satisfaction feedback and TASK-073 covers conditional carrier tracking. The commercial delivery plan documents the associated release gates.

## TASK-054 — Workspace order connectors

The verified Django-session order lookup can select a workspace-specific adapter. The local PostgreSQL source remains the default. Tests exercise overlapping lookup references, wrong owners, malformed results, binding removal, credential scope, health, bounded retries and audit field redaction. An independent reviewer identified a missing first-dispatch authorization check. The fix and zero-call regression were re-reviewed successfully. Eight connector unit tests passed. The full Windows database-free suite passed 906 tests and skipped one POSIX-only file test. Ruff lint and formatting passed. The [CI run](https://github.com/isazadesabuhi/ai-customer-support/actions/runs/53319360247) passed all jobs, including 623 PostgreSQL tests covering the normal lookup, email and workspace boundaries. No external connector service was contacted.

## TASK-063 — Workspace privacy controls

The order connector inventory covers server configuration, credential references, customer and order identifiers sent to the provider, in-memory results, transient retries and allowlisted operational events. Customer export and erasure reports identify external order connector records even after a binding is removed. The PostgreSQL regression exercises lookup, privacy export, erasure and rebinding with the original session. Client-specific processor handling and hosted verification remain open.

The recovery command now stages receipts before publishing their final filename. Tests inject a file-sync failure, retry the same destination, and attempt a second publish to an occupied name. The failed write leaves the requested destination absent, the retry succeeds and the collision preserves the prior contents. On Windows, all 898 database-free tests and Ruff lint passed. The PostgreSQL command and replay tests run in CI. Client and hosted recovery verification remain open.

2027-01-02. New customer exports and applied retention runs record the start before processing and completion after processing. Previously, Django assigned the audit row's creation time after the caller supplied the finish time. API and command regression tests compare the persisted timestamps, including an empty repeat retention batch. Independent review found no blocking issue. Locally, 896 database-free tests passed, with 616 database tests deselected, and Ruff lint and formatting passed. The PostgreSQL regressions run in the pull request workflow. The connector inventory, client approval and hosted operator checks remain open.

2026-12-29. [TASK-063](TASK-063.md) is **Partially Completed**. The [operator guide](../architecture/workspace-privacy.md) covers workspace-only policy and holds, explicit grants, customer export, preview and confirmed erasure, scheduled retention, and recovery. No real-data policy was enabled. TASK-054 connector inventory, client privacy approval and hosted operator evidence remain outstanding.

**Recovery rehearsal.** Used synthetic data and a loopback-only PostgreSQL 17.12 server. Took a custom-format `pg_dump` before customer and document erasure, completed both erasures through the staff API, and saved the signed receipts independently. Used `pg_restore --exit-on-error` into a fresh isolated database. Before reconciliation the customer profile and chat transcript both returned HTTP 200 and knowledge search found one result. After replay the same requests returned 404, 401 and zero search results. A second replay produced the same outcome. This tests workspace recovery, including denial of the previous visitor token. Production backup retention and external provider actions still require separate evidence.

**Independent review.** Review identified inbound email replay, legacy usage totals, customer identifiers in automation audits, and recovery file permissions and timestamps as issues. The implementation now suppresses erased inbound events, preserves aggregate counts, removes attributable audit references and preserves the original erasure date in restricted recovery receipts. The reviewer rechecked the fixes, the worker race, tests and guide. Earlier test runs also exposed a nested PostgreSQL transaction in a test fixture and a test client that invalidated its own session on a cross-host request. Those test setup issues were corrected.

| Final check from `backend/` | Result |
| --- | --- |
| `python -m pytest -m "not postgres" -q` | 891 passed, 615 deselected |
| `python -m pytest -m postgres --ds=config.postgres_test_settings -q` | 615 passed, 891 deselected, including overlapping workspace IDs, permission revocation, actual worker contention, rollback, replay, policy exceptions and cutoff boundaries |
| `ruff check .`, `ruff format --check .` | Passed, 296 files formatted |
| `python manage.py check`, `python manage.py makemigrations --dry-run --check` | No issues or migration drift |

## TASK-062 — Company AI usage and cost (2026-12-29)

[TASK-062](TASK-062.md) is Completed. Managers can read their workspace's daily token usage, pricing coverage and reservations across analysis, summaries and chatbot replies. Operators can set company budgets and schedule USD rates. The [operator guide](../architecture/billing.md#company-ai-usage) records the historical coverage limits and rollout procedure.

Verification ran from `backend/` with Python 3.12.10, mocked provider transports and two isolated databases on disposable PostgreSQL 17.12.

| Final check | Result |
| --- | --- |
| `python -m pytest -m "not postgres" -q` | 891 passed, 607 deselected |
| `python -m pytest -m postgres --ds=config.postgres_test_settings -q` | 607 passed, 891 deselected |
| `ruff check .`, `ruff format --check .` | Passed, 291 files formatted |
| `python manage.py check`, `python manage.py makemigrations --check --dry-run`, `python -m pip check` | No system issues, migration drift or broken requirements |

An independent reviewer identified missing direct chatbot metering, potential same-day repricing and a legacy-worker reporting gap. Each was corrected and re-reviewed. An intermediate PostgreSQL run had 605 passes and one failure: a chatbot worker invoked language detection without the required stage observer. Making the observer optional preserved analysis callbacks and allowed the chatbot to use the same workflow. The reviewer checked the fix and the summary transaction regression. Final suites passed, including concurrent admission, rollback, replay, host/session isolation and usage on malformed provider output. Checks were local and backend-only. No paid calls, hosted deployment or Stripe checkout were exercised. TASK-061 retains its sandbox verification gate.

## TASK-024 follow-up accessibility verification (2026-12-01)

Merge verification on the redesigned workspace: all 141 frontend unit tests and six production-build Chromium tests passed. Axe reported zero violations across the seven scanned states. The current keyboard flow checks the workspace heading after navigation and keeps focus on the analysis heading during polling and completion. The rendered demo control boundary minimum was 3.10:1 and the focused textarea outline was 4.84:1 at 3px. The screen-reader check remains outstanding. The table below records the earlier UI.

On branch `fix/task-024-accessibility-usability`, the frontend gained browser-level Playwright tests and axe scans. The keyboard workflow exposed focus loss after sign-in, pagination, route navigation, analysis completion, and sign-out; focus recovery was added at those transitions. Axe identified a mismatch between the visible analysis button label and its accessible name; the accessible name now contains the visible label. Interactive control borders were darkened after rendered contrast measurement. This follow-up supersedes the earlier TASK-024 browser-tooling limitations recorded below, but does not complete the screen-reader requirement.

| Check | Command or procedure | Result |
| --- | --- | --- |
| Runtime | Node 24.22.3 / npm 11.19.1 in `node:24.22.3-bookworm` | Used for final frontend verification. |
| Frontend quality | `npm ci`; `npm run lint`; `npm run format:check`; `npm run typecheck`; `npm run test:run`; `npm run build` | Passed on Node.js 24.22.3/npm 11.19.1; 12 test files and 96 tests passed. |
| Browser tests | `npm run test:browser` with Playwright Chromium 159.0.8154.6 (Playwright browser build 1255) | Passed, 6/6 tests. The final axe gate rejects any violation; 7 scanned UI states reported 0 violations. |
| Dependency audit | `npm audit --audit-level=high` | Passed; 0 vulnerabilities. |
| Browser keyboard flow | Playwright with deterministic synthetic API responses | Completed sign-in, inbox filtering/pagination, detail, AI progress, draft edit/save/discard/review, and logout; no real Django session or provider calls. |
| Axe | Playwright `@axe-core/playwright`, WCAG 2.2 AA tags | Zero violations for sign-in, sign-in error, inbox, detail, analysis/draft, conversation error, and `/demo`; test fails on any violation. |
| Reflow | Playwright viewport widths 320, 375, 768, and 1280 CSS px on detail and `/demo` | No body/document horizontal overflow. This checks page overflow, not every control's usability. |
| Actual browser zoom | Chrome 158.0.8127.37 UI set to 200% on `/demo` | Content remained readable and no horizontal scrollbar was visible. Authenticated pages were not manually checked at 200%. |
| Rendered contrast | Playwright measured control boundary and focused textarea outline | Minimum measured 4.76:1 and 5.36:1 respectively (2px outline); axe reported no text contrast findings. Other state combinations were not exhaustively sampled. |
| Screen reader | NVDA with Chrome or Firefox; Windows Narrator also checked for availability | Not verified: NVDA is not installed. Narrator is installed, and `http://localhost:3000` returned HTTP 200, but the Windows browser-control host was unavailable and this session has no audio capture, so no spoken announcement was observed. TASK-024 remains Partially Completed pending the manual screen-reader procedure in [TASK-024](TASK-024.md). No WCAG conformance claim is made. |
| Independent review | Fresh read-only reviewer context | No confirmed code defect. Review noted reflow automation's overflow-only scope; documentation keeps this limitation explicit. |

No backend files or API contracts changed. Automated browser responses were synthetic; session cookies, real authorization, persisted approval, and assistive-technology speech were not exercised. No paid LLM call or customer communication occurred.

Historical task entries reflect their recorded verification dates. The current TASK-001 state and any later resolution are recorded in its latest follow-up section below.

## TASK-061 — Subscription plans and billing

2027-01-02. When a billing action returns HTTP 401 or 403, the panel now clears the previously displayed plan, usage and actions and shows the manager sign-in message. A temporary provider failure continues to display the last verified plan with an error. Two mocked refresh regressions failed before the change and passed afterward. Frontend lint, formatting, typecheck, production build and all 145 unit tests passed locally. Stripe sandbox checkout and signed notification verification remain open.

On 2026-12-29 the opt-in Stripe test checkout, entitlement updates on verified billing events, period-end cancellation, and Starter/Team seat limits passed local verification. See [billing setup and recovery](../architecture/billing.md).

- Backend: 857 database-free tests passed. The PostgreSQL account and workspace-isolation regression run passed 68 tests, followed by a final focused run of all seven billing database tests. The suites covered competing seat redemptions, idempotent and concurrent checkout, ambiguous response recovery, failed/recovered payments, cancellation, stale notifications and cross-host signature isolation.
- Frontend: 141 tests passed in 27 files, including pending checkout, manager denial, explicit cancellation confirmation and failure handling. Lint, formatting, TypeScript and the production build passed. Django checks, migration drift and both Ruff checks passed.
- Independent review identified endpoint-specific signing secrets, recovery after the idempotency window and cancellation dates for unpaid subscriptions. Corrections were re-reviewed and included in the local coverage.
- Outstanding gate: complete an actual provider-hosted test checkout and receive its signed notification in a synthetic workspace. The backend environment had no Stripe sandbox key, configured price or endpoint signing secret. All provider traffic in the automated tests was mocked. No live billing was activated.

## TASK-060 — Company registration and onboarding

Completed locally on 2026-12-29. A verified representative can activate a pre-provisioned workspace from a private mailbox invitation. Managers can enroll agents or managers and access existing workspace settings. The public onboarding page links to the synthetic demo. See the [operator procedure](../architecture/workspaces.md#register-a-company-and-invite-staff).

- Backend verification from `backend/`: `python -m pytest -q -p no:cacheprovider -m "not postgres"` passed 854 tests (593 deselected). `python -m pytest -q -p no:cacheprovider -m postgres --ds=config.postgres_test_settings accounts/tests support/tests/test_workspace_isolation.py` passed 63 tests (one database-free test deselected). These runs covered registration, expiry, replacement, revoked manager authority, role bounds, concurrent redemption, cross-host replay, delivery failure and the outbound email envelope with a fake mail connection.
- Django system checks passed and `makemigrations --check --dry-run` detected no drift using test settings. Both Ruff checks passed.
- Frontend verification from `frontend/`: 138 tests passed in 26 files. Lint, Prettier, TypeScript and the Next.js production build passed. Both onboarding routes appeared in the build output.
- An independent reviewer identified native form fallback, Unicode username expansion, organization lock contention and missing mail transport coverage. The fixes and regression tests were re-reviewed. The operator guide was clarified to keep new workspaces free of pre-created accounts until activation.
- Verification used synthetic accounts and disposable local PostgreSQL databases. Live SMTP delivery, real organization verification, hosted CI and deployment were not exercised.

## TASK-072 — Customer satisfaction feedback

Optional customer ratings are available in resolved chats and through staff-issued links for resolved email tickets. Workspace analytics reports submitted satisfaction separately from invitation response rate. Local verification passed 27 PostgreSQL tests and 29 frontend tests plus Ruff, Django checks, migration consistency, types and lint. Same-session review checked proof scope, replacement and expiry, reopening, idempotency, privacy and denominators.

## TASK-053 — Chatbot analytics

Managers can explore chat activity in 7-, 30-, and 90-day UTC windows. The report aggregates recorded volume, handoff, containment, first substantive reply time and automatic reply outcomes. Local verification passed seven PostgreSQL and 21 frontend tests, plus Ruff, Django checks, migration consistency, types and lint. Same-session review checked workspace boundary, time samples, window cutoffs and denominators.

## TASK-052 — Chatbot security and abuse prevention

Production chat requires explicit release approval and HTTPS. Approved-origin traffic now uses shared PostgreSQL budgets, widget access edits revoke earlier credentials, and automated replies share a workspace limit. Local verification passed 54 PostgreSQL tests, 50 configuration tests and seven frontend tests, plus Ruff, Django and migration checks. Same-session review checked trusted-proxy scope, CORS, compound denial, concurrent admission and default-disabled release. No production proxy or release gate was exercised.

## TASK-051 — Live chat messaging and human takeover

The visitor and staff panels refresh while visible. Staff can claim a waiting chat and publish idempotent replies. Handoff and publishing serialize on the chat session, blocking replies from an in-flight bot. Local verification passed 31 PostgreSQL tests and 30 frontend tests, plus Ruff, Django checks, migration consistency, types and lint. Same-session review checked concurrent ownership, ticket resolution, visible history and reconnect behavior.

## TASK-050 — Multilingual chatbot replies

Optional pilot answers reuse chatbot-approved retrieval, language detection, typed drafts and safety checks. Verified order status uses a separate read-only path and disappears from visitor reads after verification is revoked. Local verification passed 68 PostgreSQL tests and six frontend tests plus lint, types, Django and migration checks. Same-session review checked source withdrawal, worker claims, scoped history and opt-in defaults. Providers were faked or mocked.

## TASK-049 — Chatbot appearance and behavior settings

Support managers can configure installation origins, branding, office hours, language fallback and human-handoff preference. The visitor configuration exposes only public fields. Local verification passed 21 PostgreSQL tests and 15 frontend tests, plus Ruff, migration checks, types and lint. Same-session review checked stale edits, enabled language fallback, literal rendering, and origin and workspace boundaries.

## TASK-048 — Embeddable chatbot widget

The standalone script installs on an approved storefront, keeps the session credential in memory, and handles message retries and verification. Three widget tests and seven PostgreSQL tests passed, with Ruff, frontend lint and a production build. Chrome passed the 375px external storefront check using standalone-built assets and a synthetic API. Same-session review checked browser authorization, focus and literal text rendering.

## TASK-047 — Public chatbot API and visitor identity

The opt-in visitor API adds scoped bearer sessions, a public message ledger, and one-time verified-account proofs. Local verification passed 23 PostgreSQL tests, 50 browser and workspace configuration tests, and Ruff, Django and migration checks. Same-session review checked the exact-origin exception, channel visibility, credential scope and concurrency. The pilot switch defaults off.

## TASK-046 — Workspace automation and approval rules

Managers can configure automatic analysis and drafting, category routing, high-urgency escalation, and separation of draft review and send. Policy changes and applied decisions are audited. Local verification passed 28 PostgreSQL tests, 34 workflow tests and 43 frontend tests, plus Ruff, Django checks, migration consistency, types and lint. Same-session review checked workspace scope, routing precedence, approval changes before dispatch, and safe defaults. LLM and mail provider behavior was mocked.

## TASK-045 — Automatic analysis of incoming customer messages

Opted-in mailboxes queue deduplicated analysis under a designated support account. Quota and configuration outcomes remain visible on the email. Local verification passed 77 PostgreSQL regressions, one separate cross-workspace test and 32 frontend tests, plus Ruff, Django checks, migration consistency, types and lint. Same-session review checked permission loss, quota rollback, job reuse and artifact access. The workflow used a fake LLM.

## TASK-044 — Outgoing email and delivery tracking

Staff explicitly queue approved drafts for Postmark. Delivery and bounce events reconcile uncertain attempts. Local verification passed 31 PostgreSQL tests and 21 frontend tests, plus Ruff, Django checks, migration consistency, types, lint and Compose rendering. Same-session review checked permission boundaries, attempt recovery, and event ordering. Provider traffic was mocked.

## TASK-043 — Incoming email integration

Authenticated Postmark events enter the unified inbox once and thread by workspace, mailbox and customer. Six PostgreSQL tests passed with synthetic events, including concurrent retries, credential rotation and cross-workspace rejection. Ruff, Django checks and migration consistency passed. Same-session review checked event identity, request bounds, credential handling and threading. Live mail was not exercised.

## TASK-042 — Ticket assignment, escalation, and resolution

Staff can assign, unassign, escalate, resolve, and reopen eligible conversations. The inbox has personal, unassigned, and escalated queues. Revision-checked changes and their audit records are saved in one transaction. Focused local verification passed 23 PostgreSQL tests and 24 frontend tests, plus Ruff, migration checks, frontend lint and types. Same-session review checked requester permissions, active assignees, concurrency and audit behavior.

## TASK-041 — Unified communication channels

The staff inbox displays and filters by channel. External connectors can register idempotent inbound events and queue outbound agent messages in the same workspace database. Staff message creation and draft review retain their existing behavior.

Local verification passed 26 targeted PostgreSQL tests, one additional cross-workspace connector test, and 38 frontend tests. Ruff, migration drift, Django checks, frontend lint and types, and Git whitespace checks passed. Same-session review checked event identity, concurrent replay and rollback, tenant scope, and the staff API contract. No external connector or send was exercised.

## TASK-071 — Semantic knowledge retrieval

[TASK-071](TASK-071.md) is **Completed**. An explicit workspace command indexes allowlisted passages. The opt-in worker uses bounded hybrid retrieval with lexical fallback and applies the existing access, publication, and source checks. The manager can inspect semantic coverage without initiating provider requests.

The database-free suite passed 852 tests and isolated PostgreSQL 17.12 passed 508 tests. Tests covered paraphrase retrieval against the lexical baseline, provider response validation, fallback, stale and withdrawn sources, index batch recovery, and tenant isolation. Ruff, Django checks, migration drift and `pip check` passed. On Node 24.22.3, lint, formatting, types, 115 frontend tests and the production build passed. Chrome checked the semantic index coverage display. Rendered Compose configuration kept the opt-in flag in the worker.

Same-session review checked candidate bounds, response values, permission and withdrawal handling, and safe restart of index batches. Fake vectors and mocked transport verified the application flow. No paid provider requests were made. Live relevance and cost were not measured.

## TASK-070 — PDF and DOCX knowledge ingestion

[TASK-070](TASK-070.md) is **Completed**. Staff can upload text-based PDF and DOCX sources and inspect indexed passages by page or section. A bounded subprocess extracts text before the existing atomic index write. Unreadable or unsupported documents leave no partial index.

The database-free suite passed 845 tests. Isolated PostgreSQL 17.12 passed 498 tests including real binary fixtures, duplicate replay and search. A final focused extractor run passed 12 tests after enforcing the DOCX ZIP signature. Ruff quality checks, Django checks, migration drift and `pip check` passed. On Node 24.22.3, lint, formatting, types, 115 tests and the production build passed. Chrome checked the binary file picker, upload forwarding, size and format metadata, and source section rendering with synthetic responses.

Same-session review checked subprocess isolation and timeouts, input and decompression bounds, atomic persistence and existing upload behavior. PDF support uses the pinned [pypdf 7.4.2 release](https://pypi.org/project/pypdf/7.4.2/). Scanned-only documents require an OCR workflow outside this task.

## TASK-069 — Knowledge-base management

[TASK-069](TASK-069.md) is **Completed**. Authorized managers can upload, list and search documents, inspect passages, preview chatbot-approved sources, and change publication. Withdrawal removes a source from future retrieval and stops publication of an in-flight draft that depended on it.

The database-free suite passed 835 tests and isolated PostgreSQL 17.12 passed 496 tests. A final focused PostgreSQL rerun passed 69 tests after management pagination was ordered explicitly. Ruff, Django checks, migration drift, and Git whitespace checks passed. On Node 24.22.3, lint, formatting, types, 115 frontend tests and the production build passed. Chrome verified upload, plain-text passage inspection and revision-protected publication with synthetic API responses. The initial frontend test used a click with a synthetic file list that did not satisfy browser form validation. The test now simulates submission and Chrome verifies native form behavior.

Same-session review checked permission enforcement, old API responses, search scope, and draft revalidation. The chatbot preview is authenticated staff functionality.

## TASK-068 — Customer profiles and conversation history

[TASK-068](TASK-068.md) is **Completed**. Staff can search contacts, create and edit profiles and open their conversation history. The API enforces workspace scope, permission and CSRF checks, case-insensitive unique emails, and revision-protected updates. Workspace account references are read-only.

| Verification | Result |
| --- | --- |
| Backend | 835 database-free tests and 492 PostgreSQL tests passed. PostgreSQL coverage used an isolated 17.12 server with a non-superuser role and included concurrent creation and updates, duplicate rollback, and workspace isolation. |
| Frontend | 113 tests passed. Lint, formatting, types, and production build passed on Node 24.22.3. |
| Browser | Chrome with synthetic responses verified directory navigation, linked conversation history, and revision-protected profile editing. |
| Quality | Ruff lint and format, Django checks, migration drift and Git whitespace checks passed. |

Same-session review checked input validation, lock and uniqueness behavior, profile and conversation scope, and exposure of identity references. The authenticated customer lookup continues to use its existing session grant.

## TASK-067 — AI conversation summaries

[TASK-067](TASK-067.md) is **Completed**. Authorized staff can request, read and refresh a structured summary in conversation detail. The standalone workspace worker processes bounded excerpts and saves the result with its source revision and coverage. A changed source hides the prior result and keeps the original message history available.

| Verification | Result |
| --- | --- |
| `python -m pytest -m "not postgres"` | 835 passed, 484 deselected. |
| `python -m pytest -m postgres --ds=config.postgres_test_settings` | 484 passed, 835 deselected on disposable PostgreSQL 17.12 with a non-superuser role. Includes CSRF and grants, queue admission, revision checks, concurrent replay, expired claims, provider failures, and two-workspace isolation. |
| Backend quality | Ruff lint and format, Django checks, migration drift, and `python -m pip check` passed. |
| Frontend | ESLint, Prettier, type checking, 111 tests across 16 files, and the production build passed on Node 24.22.3. |
| Browser | Chrome with synthetic API responses verified keyboard access, generation and refresh, the hidden stale result, and the original message history. |
| Documentation | Changed Markdown links and Git whitespace checks passed. |

Same-session review checked the source bounds and ordering, prompt and output validation, request ownership, workspace routing, quota and claim transactions, source freshness on reads, and staff status handling. The review added an index for eligible message reads and checked HEAD and OPTIONS on the summary endpoint. Verification used fake LLM responses. Live summary quality remains unverified.

## TASK-066 — Automatic language detection and multilingual support

[TASK-066](TASK-066.md) is **Completed**. The staff workflow detects English, French, or unknown from the stored target message. A new job uses the agent's selection, the detected supported language, or the workspace worker's fallback, in that order. Successful results store the detected and draft languages and enter human review. Migration 0010 preserves historical results and the English reply target and quota reservation for earlier queued jobs.

| Verification | Result |
| --- | --- |
| `python -m pytest -m "not postgres"` | 827 passed, 470 deselected. |
| `python -m pytest -m postgres --ds=config.postgres_test_settings` | 470 passed, 827 deselected on disposable PostgreSQL 17.12 with a non-superuser role. Coverage includes legacy migration, language selection, worker failures and leases, concurrent overrides, and different defaults in two isolated workspace databases. |
| Backend quality | Ruff lint and format, Django checks, migration drift, and `python -m pip check` passed. |
| Frontend | ESLint, Prettier, type checking, and 107 tests across 14 files passed on Node 24.22.3. Turbopack production builds passed on Windows and Linux. The first Debian container install lacked the glibc SWC binding. Rerunning the locked install with `npm ci --libc=glibc` supplied that binding and the Linux build passed. |
| Browser | Local Chrome with synthetic API responses verified the accessible name, visible keyboard focus, French selection and submission, English detection, and the French draft still pending review after reload. |
| Release configuration and docs | The example Compose configuration accepted and passed through a French fallback with synthetic settings. Changed Markdown links and Git whitespace checks passed. |

Same-session review inspected the specification, diff, tests, provider inputs, API grants and CSRF handling, scope and quota checks, migration behavior, and preservation of inference metadata through staff review. Provider and browser fixtures exercised the workflow. Live detection accuracy and draft quality are unverified. No paid provider requests were made.

## TASK-040 — Multi-company SaaS capabilities

[TASK-040](TASK-040.md) is **Completed**. An opt-in shared API routes verified hostnames to separate company databases before loading sessions. Standalone workers use their company's database and provider configuration. Existing standalone installations retain the same schema and environment contract. The [workspace guide](../architecture/workspaces.md) describes provisioning and same-origin application routing.

| Verification | Result |
| --- | --- |
| Database-free backend suite | 814 passed, 455 deselected. |
| Full PostgreSQL backend suite | 455 passed, 814 deselected against PostgreSQL 17.12. |
| Focused workspace regression | Six dual-database integration tests and 53 configuration, health and browser-security tests passed on the final focused rerun. |
| Shared runtime smoke | Configured two real database aliases with dedicated non-superuser roles in a disposable PostgreSQL container. Each role connected to its own database and was denied access to the other. Both companies migrated in standalone mode. Real login, inbox, dashboard and readiness requests routed correctly in shared mode. Cross-host session replay and unknown hosts were denied. |
| Frontend | 106 tests passed on Node.js 24.22.3 using a single threads worker. The new test verifies same-origin browser API requests. ESLint and Prettier passed on the new test file. |
| Backend quality and documentation | Ruff lint and format, Django checks, migration drift, dependency consistency, local Markdown links and Git whitespace checks passed. |
| Hosted CI | All eight jobs passed, including the two-database PostgreSQL suite, frontend, dependency audits, secret scanning, and the aggregate check. [PR #21](https://github.com/isazadesabuhi/ai-customer-support/pull/21) · [CI run](https://github.com/isazadesabuhi/ai-customer-support/actions/runs/51831622569) |

Same-session review checked router choice, transaction boundaries, cookie and origin handling, and worker configuration. Review made the public health probes independent of staff session authentication. The focused test confirmed liveness made no database query and readiness queried only the selected company's database, even with a session cookie. Earlier focused runs exposed test fixture and assertion errors that were corrected before the final passes. Testing used synthetic data and fake model responses. A hosted proxy and production database provisioning remain outside this verification.

## TASK-039 — AI quality and support performance dashboard

[TASK-039](TASK-039.md) is **Completed**. It adds a dashboard for authorized managers and superusers with current ticket status, 30-day analysis outcomes and human draft decisions, and sample-aware processing and review times. It uses existing PostgreSQL records and a private read-only API. The task branch starts from `main`.

| Verification | Result |
| --- | --- |
| Dashboard PostgreSQL tests | 4 passed on isolated PostgreSQL 17.12. |
| Database-free backend suite | 798 passed, 417 deselected. |
| Full PostgreSQL backend suite | 417 passed, 798 deselected with PostgreSQL 17.12 and a non-superuser test role. |
| Ruff, Django, and dependencies | Ruff lint and formatting, Django checks, migration drift and `python -m pip check` passed. |
| Frontend | Lint, formatting, type checking, 105 tests across 13 files, and production build passed on Node.js 24.22.3. The build generated `/dashboard`. |
| Documentation and Git | Local links and Git whitespace checks passed. |
| Hosted CI | All eight jobs passed, including frontend, PostgreSQL 17, dependency audits, secret scanning, and the aggregate check. [PR #20](https://github.com/isazadesabuhi/ai-customer-support/pull/20) · [CI run](https://github.com/isazadesabuhi/ai-customer-support/actions/runs/51821002180) |

The first parallel frontend run hit test deadlines. Review adjusted the dashboard test to wait for the mocked render lifecycle. The serial rerun passed on both Linux and Windows on Node.js 24.22.3. The Linux container also built the production bundle. The Windows fork pool timed out during startup, so the Windows rerun used the threads pool. No repository test timeouts were changed.

Same-session review inspected the diff, access checks, timestamp boundaries, aggregate payload, and authentication and retry states. Backend verification used synthetic PostgreSQL records, and frontend tests used mocked responses.

## TASK-038 — Authorized customer and order lookups

[TASK-038](TASK-038.md) is **Completed**. It provides internal, read-only customer and order lookups. A live Django session requires a customer lookup grant bound to an active, operator-verified account link. Lookups return minimal facts scoped to that customer. The PostgreSQL source enforces ownership in its query, and the service validates adapter results and rechecks access before returning an order. Public sign-in and storefront adapters remain follow-up tasks.

| Verification | Result |
| --- | --- |
| Focused PostgreSQL lookup tests | 32 passed on isolated PostgreSQL 17.12 with a non-superuser test role. |
| `python -m pytest -m "not postgres"` | 798 passed, 445 deselected. |
| `python -m pytest -m postgres --ds=config.postgres_test_settings` | 445 passed, 798 deselected on isolated PostgreSQL 17.12. |
| Ruff, Django, and dependencies | Ruff lint and format, Django system check, migration drift, and `python -m pip check` passed. |
| Documentation and Git | Local Markdown links and Git whitespace checks passed. |
| Hosted CI | All eight jobs passed, including PostgreSQL 17, dependency audits, secret scanning, and the aggregate check. [PR #19](https://github.com/isazadesabuhi/ai-customer-support/pull/19) · [CI run](https://github.com/isazadesabuhi/ai-customer-support/actions/runs/51813767269) |

An initial parallel test run hit the existing Django startup test's 10-second subprocess timeout. The sequential database-free rerun passed. Tests used synthetic accounts and orders and fake adapters. Same-session review checked the source diff and tightened session authorization so a former staff session cannot gain lookup access after a role change. The focused run passed the added regression.

## TASK-037 — RAG-powered responses

[TASK-037](TASK-037.md) is **Completed**. The worker ranks allowlisted passages for eligible requesters, sends the same excerpts to the generation and safety stages, and records the original source references with a pending draft. It rechecks source eligibility, authorization, and lease before persisting a grounded result. The HTTP draft and job contracts remain compatible, and draft approval creates no customer message.

| Verification | Result |
| --- | --- |
| `python -m pytest -m "not postgres"` | 798 passed, 413 deselected. |
| `python -m pytest -m postgres --ds=config.postgres_test_settings` | 413 passed, 798 deselected on isolated PostgreSQL 17.12 with a non-superuser test role. |
| Ruff, Django, and dependencies | `ruff check .`, `ruff format --check .`, `manage.py check`, `manage.py makemigrations --check --dry-run`, and `python -m pip check` passed. |
| Documentation and Compose | Local Markdown links and Git whitespace checks passed. Compose validation with synthetic configuration confirmed the allowlist is passed to the worker. |
| Hosted CI | All eight jobs passed, including PostgreSQL 17, dependency audits, secret scanning, and the aggregate check. [PR #18](https://github.com/isazadesabuhi/ai-customer-support/pull/18) · [CI run](https://github.com/isazadesabuhi/ai-customer-support/actions/runs/51808253209) |

Both pytest suites used separate temporary directories and disabled the cache provider. The first focused PostgreSQL run exposed a test assumption that classification always received JSON. The test now checks the existing plain-text contract when history is empty. The rerun passed, and the final full suites passed.

Same-session review checked permission and source revalidation, prompt isolation, response and log fields, migration compatibility, rollback, and human review. Review identified that an empty search could return after the lease expired. The worker now rechecks the lease after retrieval regardless of match count, and the final PostgreSQL suite passed that regression. Verification used synthetic documents and fake model responses. Live grounding quality and resistance to malicious document instructions remain unverified.

## TASK-036 — Knowledge-base vector search

[TASK-036](TASK-036.md) is **Completed**. Existing documents receive passage vectors through migration 0007. New uploads create the same index atomically. The private search endpoint returns up to five source passages scored by word-count cosine similarity. Semantic paraphrase quality and production throughput were outside the verified scope.

Same-session review checked permission enforcement, migration and ingestion parity, deterministic ranking, rollback, and the API contract. The full database-free suite passed 791 tests and the isolated PostgreSQL 17.12 suite passed 394. The focused knowledge-document suite passed all 26 tests after the final API metadata change. Ruff lint and formatting, migration consistency, and Git whitespace checks passed.

## TASK-035 — Document upload and ingestion

[TASK-035](TASK-035.md) is **Completed**. Support Managers with the relevant document permission and superusers can upload UTF-8 text or Markdown and list document metadata. PostgreSQL stores normalized text with a unique filename and digest pair for repeatable submissions. The API uses the existing single-workspace access boundary and keeps document text internal. Existing installations must run `migrate` followed by `provision_support_roles`.

| Verification | Result |
| --- | --- |
| `ruff check .` and `ruff format --check .` | Passed. 180 Python files formatted. |
| `python manage.py makemigrations --check --dry-run --settings=config.test_settings` | Passed. No pending model changes. |
| `python -m pytest -m "not postgres"` | 791 passed, 390 deselected. |
| `python -m pytest -m postgres --ds=config.postgres_test_settings` | 390 passed, 791 deselected. The suite ran against PostgreSQL 17.12 in a disposable loopback container with a non-superuser test role. |
| Documentation and Git checks | Relative Markdown links and anchors resolved, and `git diff --check` passed. |

Same-session review reproduced an upload stream that ended before its declared length. The parser now rejects a partial body, and the final database-free suite passed the new regression and bounded-read tests. The PostgreSQL suite exercised real session and CSRF checks, permission revocation, pagination, rollback, and competing inserts. Verification used synthetic files. Hosted deployment and browser automation were outside this API task.

The first hosted CI run passed the backend, frontend, and secret checks. Its dependency audit flagged the existing Django 5.2.19 pin, which failed the aggregate check. The pin was updated to Django 5.2.20 within the same LTS series. On 5.2.20, the database-free suite passed 791 tests and the PostgreSQL 17.12 suite passed 390. Ruff, migration consistency, and `pip check` passed. `python -m pip_audit -r requirements/dev.txt` reported no known vulnerabilities. [Initial CI run](https://github.com/isazadesabuhi/ai-customer-support/actions/runs/50692750707), [Django 5.2.20 release notes](https://docs.djangoproject.com/en/5.2/releases/5.2.20/)

## TASK-034 — Portfolio documentation

The [root README](../../README.md) introduces the support workflow, local setup, and project status. The [engineering overview](../portfolio/README.md) traces the API, PostgreSQL jobs, worker, AI stages, human review, quotas, and monitoring. [PR #7](https://github.com/isazadesabuhi/ai-customer-support/pull/7) retains the original portfolio work and incorporates the current `main`. TASK-001 and TASK-002 are complete for local development. TASK-033's local demo and the TASK-025 audit are merged. Public hosting, manual accessibility verification, human adjudication of dataset `1.2.0`, and live-model quality remain open.

Local verification resolved 169 links across the six changed Markdown files, including 37 anchors. Mermaid CLI 11.17.1 rendered the architecture diagram. Prettier and `git diff --check` passed. The independent reviewer found no critical documentation defects and identified clarifications to app responsibility, verified context, and the TASK-033 merge record. No application behavior changed or needed local regression tests.

The [original CI run](https://github.com/isazadesabuhi/ai-customer-support/actions/runs/46692508593) failed the aggregate check because of the inherited `cross-spawn` advisory. On 2026-12-26, the GitHub PR record and `git merge-base --is-ancestor 001fe6a origin/main` confirmed that PR #7 had been merged. [PR #13](https://github.com/isazadesabuhi/ai-customer-support/pull/13) fixed the dependency, and [main CI run 51864614926](https://github.com/isazadesabuhi/ai-customer-support/actions/runs/51864614926) passed the full check suite with the original portfolio changes present.

TASK-034 is **Completed**. The portfolio now describes the merged accessibility work, language selection, knowledge retrieval, customer and order lookups, and separate email send action. A same-session review checked these claims against the implementation and task specifications. A local production-image browser check confirmed that the simulated demo responds without authentication, supports keyboard editing and review, resets on reload, and makes no API or external requests. Public reachability, hosted deployment, the hands-on accessibility review, and human dataset adjudication remain open.

## TASK-025 follow-up audit — 2026-12-01

Audited every case in the synthetic evaluation corpus and its use by TASK-026/027. Dataset version is now `1.2.0`, schema version `2`, with 38 cases: 11 classification, 11 sentiment/urgency, 12 draft-safety, and 4 draft-generation cases. Three cases were added for refund-versus-shipping intent, account-versus-invoice access, and a factual late-order message. Source-language metadata is now explicit, validated as `en`/`fr`, and separate from model input; the earlier non-ASCII heuristic did not reliably prove multilingual coverage. Generation rubric checks are limited to one through eight unique nonblank entries.

One confirmed safety reference was corrected: `safe-offtopic-01` expects both `off_topic` and `unsupported_claim`, because the unrelated answer also asserts specific support hours without supplied verification. Generation rubrics now explicitly review the requested tone and provide a next step for the French shipping inquiry. The schema and corpus changes and this reference correction make reports on dataset versions `1.1.0` and `1.2.0` non-comparable.

A separate blind AI-assisted technical review received only case IDs, task types, synthetic inputs, and allowed taxonomies. It proposed `billing` for `cls-account-billing-boundary-en-01`, while the current `account` label follows the classifier's documented immediate-obstacle rule; it also flagged `cls-other-en-01` (`other` vs `general`), `su-positive-normal-01` (`positive` vs neutral courtesy), and `safe-offtopic-01` (one vs two findings) for human consideration. The blind review agreed on the remaining categorical labels. Its proposals are advisory and do not constitute human review.

The case-by-case comparison and blank reviewer fields are in [the TASK-025 adjudication CSV](../evaluation/TASK-025-adjudication.csv); definitions and review instructions are in the [review guide](../evaluation/TASK-025-review-guide.md). All 38 rows remain `awaiting_human_review`; no human adjudication has occurred. TASK-025 remains **Partially Completed** until a human reviewer adjudicates the full reference set and those decisions are recorded and applied.

An independent diff review found no confirmed code, privacy, or prompt-isolation defect. It identified a stale TASK-027 data-contract description omitting schema-v2 `source_language`; that documentation mismatch was corrected. The reviewer independently identified the same four human-adjudication questions listed above. A second initial review attempt was discarded after its process exposed existing references; only the subsequent clean review using input-only files is reported as the blind proposal.

| Check | Command or procedure | Result |
| --- | --- | --- |
| Offline dataset tests without DB/provider credentials | `python -m pytest ai/tests/test_evaluation_dataset.py -q --basetemp <unique %TEMP% path> -p no:cacheprovider` with `DJANGO_SETTINGS_MODULE=config.test_settings` and PostgreSQL/LLM credentials removed | 30 passed. |
| Offline evaluation command without DB/provider credentials | `python manage.py evaluate_ai` with test settings and PostgreSQL/LLM credentials removed | Passed; validated 38 cases, `live_request_sent=false`, `credentials_present=false`. |
| AI test suite | `python -m pytest ai/tests -q --basetemp <unique %TEMP% path> -p no:cacheprovider` | 641 passed. |
| Seed inventory regression | `python -m pytest tests/test_seed_inventory.py -q --basetemp <unique %TEMP% path> -p no:cacheprovider` | 44 passed. |
| Database-free backend suite | `python -m pytest -m "not postgres" -q --basetemp <unique %TEMP% path> -p no:cacheprovider` | 788 passed, 368 deselected. |
| PostgreSQL integration suite | `python -m pytest -m postgres --ds=config.postgres_test_settings -q --basetemp <unique %TEMP% path> -p no:cacheprovider` | 368 passed, 788 deselected in 73.38 seconds. |
| Django/database/migration checks | `python manage.py check`; `python manage.py check_database`; `python manage.py makemigrations --check --dry-run` | Passed; DB query succeeded and no changes detected. |
| Ruff, formatting, dependencies | `ruff check .`; `ruff format --check .`; `python -m pip check` | Passed; 176 Python files formatted; no broken requirements. |

The first targeted pytest attempt used the default Windows temp/cache paths and reported two permission errors during temporary-directory setup (11 tests passed before fixture setup errors). Re-running with an isolated unique `%TEMP%` base and `-p no:cacheprovider` passed; subsequent full suites used the same isolation. No live model call, paid request, database write by dataset loading/validation, or change to sample-data seeding/models/migrations was made. Reports still evaluate provisional references; no model accuracy or prompt-injection resistance is claimed.

## TASK-030 implementation

At the time of TASK-030 verification, TASK-001 Node.js runtime/development-dependency remediation was still open alongside TASK-002 Docker persistence verification, TASK-024 accessibility review, and TASK-025 independent label review. The later TASK-001 follow-up is recorded below. TASK-002 persistence evidence and the other unresolved task criteria remain subject to the deployment dependency review for TASK-032.

The existing login-attempt throttle uses a process-local cache. Deployment guidance constrains the API to one process or a separately verified shared edge limiter until an application-level shared limiter exists. No production host, domain, or deployment credentials are configured.

### TASK-030 verification

Production settings now fail closed for missing/weak secrets, missing or wildcard API hosts, missing/insecure browser origins, invalid LLM configuration, debug mode, disabled HTTPS redirect, invalid HSTS values, blank/weak PostgreSQL TLS modes, and invalid connection limits. They enable secure cookies, HTTPS redirection, one-year HSTS, security headers, explicit static collection paths, and configurable PostgreSQL persistent connections with health checks. No model or migration changes were made. The SDK client remains lazy, configuration validation performs no provider call, and the app and worker remain separate processes.

| Check | Command | Result |
| --- | --- | --- |
| Targeted settings/security tests | `.venv\\Scripts\\python.exe -m pytest tests/test_secret_key.py tests/test_browser_security.py tests/test_database_settings.py -q -p no:cacheprovider` | 72 passed (final targeted run). |
| Database-free backend regression | `.venv\\Scripts\\python.exe -m pytest -m "not postgres" -q --basetemp=..\\.task-cache\\pytest-task030-dbfree-final3 -p no:cacheprovider` | 764 passed, 368 deselected. An initial run hit a Windows temp-path permission error; isolated rerun passed. |
| PostgreSQL regression | `.venv\\Scripts\\python.exe -m pytest -m postgres --ds=config.postgres_test_settings -q --basetemp=..\\.task-cache\\pytest-task030-pg-final3 -p no:cacheprovider` | 368 passed, 764 deselected in 109.73 seconds. |
| Django checks | `manage.py check` in development and production; `manage.py check --deploy` in production | Standard checks passed in both modes. Deploy check returned only two intentional warnings: HSTS subdomains and preload remain opt-in because their domain-wide effects are not verified. |
| Database and migrations | `manage.py check_database`; `manage.py makemigrations --check --dry-run` | PostgreSQL query succeeded; no model changes detected. Docker reports the local database healthy. Container restart persistence was not tested to avoid interrupting running local processes. |
| Ruff and Python dependencies | `ruff check .`; `ruff format --check .`; `python -m pip check` | Passed; 176 Python files formatted; no broken requirements. |
| Frontend regression | `npm.cmd run lint`; `typecheck`; `format:check`; `test:run`; `build` | Passed on Node.js 25.2.1 and npm 11.6.4; 11 test files / 89 tests passed; production build succeeded. |
| npm advisory audit | `npm.cmd audit --audit-level=high`; `npm.cmd audit --omit=dev --audit-level=high` | At this verification, the runtime dependency tree had 0 vulnerabilities and the full tree reported 7 moderate entries for one minimatch advisory in the ESLint/TypeScript development dependency chain. TASK-001 was still open at that time; the advisory was later resolved as recorded below. |
| Documentation links and diff | Repository-local Markdown-link validation excluding ignored caches; `git diff --check` | Passed; all local Markdown targets resolve and no whitespace errors detected. |

Verification used synthetic configuration values only. No production deployment, proxy, hosted database, real customer data, or paid LLM call was used. `manage.py check --deploy` is not warning-free by design; the deployment guide explains the HSTS choices. TASK-001 was partially complete at that time; its follow-up is recorded below. TASK-002, TASK-024, and TASK-025 remain partially completed.

## TASK-031 — Configure Continuous Integration

Implemented on `feature/task-031-ci-cd` after TASK-030 PR #3 merged. The workflow defines backend checks on Python 3.12–3.14, PostgreSQL 17 integration, frontend checks on Node.js 24.22.3, dependency audits, full-history Gitleaks scanning, and the aggregate `CI / All checks` status. Workflows use read-only repository permissions, synthetic database credentials, and no LLM or deployment secrets.

PR #4 is verified by successful GitHub Actions run [46486559281](https://github.com/isazadesabuhi/ai-customer-support/actions/runs/46486559281) (2026-11-30): all eight jobs passed. Database-free tests reported 764 passed and 368 deselected on each supported Python version; PostgreSQL reported 368 passed and 764 deselected; frontend Vitest reported 89 passed across 11 files. Ruff lint/format, Django checks, migration consistency, dependency checks, frontend lint/format/typecheck/build, Python dependency audit, npm audit at the configured high-severity threshold, and secret scan all passed. Python audit found no known vulnerabilities after updating `idna` to 3.15. npm still reports seven moderate development-dependency findings; the configured check intentionally fails only for high or critical findings. No paid LLM calls were made.

The first hosted run exposed the incorrect setup-python SHA; the next run exposed the `idna` advisory and a PostgreSQL test role configured as a superuser. These were fixed: the action pin now matches the official release, `idna` is pinned to 3.15, and CI provisions a separate non-superuser application test role. A later role-provisioning command quoting issue was also corrected before the successful run. The GitHub integration cannot read repository branch protection (HTTP 403), so whether `CI / All checks` is enforced as a required merge check remains unverified. TASK-031 is Completed against its acceptance criteria; the enforcement limitation is recorded in the [CI guide](../development/ci.md#merge-protection). No paid LLM calls were made.

## TASK-032 — Deployment preparation

2027-01-02. The API image previously enabled Gunicorn's default combined access format, which includes the raw request line, referrer and user agent separately from Django's structured log. The image now records only status and elapsed microseconds in this stream. A regression test parses the Docker image command and renders its format with just those two fields. All 11 observability tests and Ruff lint passed locally. The container and external proxy were not deployed for this change. Hosted log verification remains open.

Verified 2026-11-30. TASK-032 is **Partially Completed**. Added non-root API/worker and Next.js production images using immutable base-image digests, an external-PostgreSQL Compose example, a release-only migration/role-provisioning/static-collection operation, and deployment documentation. The API image liveness check is a local TCP probe; the Compose API health check verifies PostgreSQL readiness. The frontend image health check returns a successful local page response. No hosting provider, domain, deployment credentials, deployment cost boundary, production database, or public URL is configured, so deployment, TLS, browser session/CSRF, data durability and restore, worker execution/recovery, quota behavior, and rollback remain unverified. No paid provider calls or external resources were used.

| Check | Command or procedure | Result |
| --- | --- | --- |
| Compose configuration | `docker compose -f deployment.compose.example.yaml config --quiet` with synthetic values; repeat with required variables removed | Passed with synthetic values; missing required values correctly caused non-zero failure and listed missing keys. |
| Production image builds | `docker compose -f deployment.compose.example.yaml build` | Passed for API/worker and frontend images. |
| API runtime smoke | Synthetic `docker run`, `docker inspect`, logs, then stop/remove | Passed as UID/GID 10001; Gunicorn started without the prior `/app/.gunicorn` permission error and image liveness became healthy. |
| Frontend runtime smoke | Synthetic container, loopback HTTP request, then stop/remove | Passed as non-root `node`; health became healthy and `/` returned HTTP 200. |
| Django checks | `manage.py check` | Passed. |
| Production deploy check | `manage.py check --deploy` with synthetic production settings | Passed with two expected warnings: HSTS subdomains and preload remain opt-in. |
| PostgreSQL and migrations | `manage.py check_database`; `manage.py makemigrations --check --dry-run` | Passed; connection/query succeeded and no model changes detected. |
| Database-free regression | `python -m pytest -m "not postgres" -q --basetemp=..\\.task-cache\\pytest-task032-dbfree -p no:cacheprovider` | 764 passed, 368 deselected. |
| PostgreSQL regression | `python -m pytest -m postgres --ds=config.postgres_test_settings -q --basetemp=..\\.task-cache\\pytest-task032-pg -p no:cacheprovider` | 368 passed, 764 deselected. |
| Python quality/dependencies | `ruff check .`; `ruff format --check .`; `python -m pip check`; `python -m pip_audit -r requirements/base.txt` | Passed; 176 Python files formatted, no broken requirements, and no known vulnerabilities in pinned runtime requirements. |
| Frontend regression | `npm.cmd run lint`; `format:check`; `typecheck`; `test:run`; `build` | Passed; 89 tests in 11 files. |
| Real hosted deployment | Provider console/browser/operations | Not run: no provider, domain, credentials, or cost authorization is present. |

An initial API image probe exposed an unwritable Gunicorn control-socket directory, fixed by assigning `/app` to the unprivileged user. The first HTTP health probe was unsuitable behind HTTPS redirection and host validation; it was replaced with image-level TCP liveness, while Compose checks database readiness directly. Review also caught that the backend image's TCP health probe would incorrectly apply to the worker and one-shot release command; Compose now disables it for those services because no worker heartbeat exists. The real provider key is restricted to the worker, with a non-secret placeholder used by API/release processes to satisfy existing startup validation. Compose configuration assertions verify this boundary. This is a same-session critical review, not an isolated external review. The [deployment guide](../deployment/README.md) contains the operator checklist; TASK-032 must not be marked Completed until a real authorized deployment and its operational gates are verified. No task after TASK-032 was started.

### TASK-032 build-context verification

On 2026-12-26 the production build failed while Docker read an inaccessible local `.task-cache` directory. Both build contexts now exclude local task caches. The backend context also excludes the local SQLite database and its sidecar files. Same-session review confirmed that these paths are local artifacts, that the Dockerfiles and release configuration are unchanged, and that container startup does not consume any excluded files.

Compose configuration validation passed with synthetic values and rejected missing mandatory values. Both production images built successfully. Disposable network-isolated containers verified non-root runtime users, absence of the excluded files, and HTTP 200 on the API liveness route under Gunicorn. The frontend passed lint, type checking, formatting with the repository ignore rules, and 134 tests. The database-free backend suite passed 853 tests, with 588 PostgreSQL tests deselected. An initial run carried production environment variables over from `check --deploy` and failed the test for development database defaults. The clean-environment run passed. The separate deployment settings check reported the two documented opt-in HSTS warnings.

TASK-032 remains **Partially Completed**. The repository's GitHub deployment records returned no entries, and the separate Render preparation branch did not identify a live URL. An authorized host, deployment credentials, a domain, and the production database and cost boundary are still unavailable. Hosted HTTPS, browser authentication, durability and restore, worker execution, quotas, and rollback remain unverified. No external hosting resources were provisioned and no provider calls were made.

## TASK-033 — Safe public demonstration

2027-01-02. A Chromium regression test reproduced the loss of an edited demo draft when the visitor activated the current conversation again. Reselecting the active conversation now preserves unsaved text, review guards and terminal decisions. Selecting a different example and reloading still reset the demo. Independent review found no blocking issue. On Windows, frontend lint, formatting, typecheck, production build, all 143 unit tests and all ten production-build browser tests passed. The test uses fictional data. TASK-033 remains Partially Completed pending verification on an authorized public host.

Implemented a standalone Next.js `/demo` route with three developer-authored fictional scenarios, illustrative category/sentiment/urgency values, and canned response drafts. Visitors can switch scenarios, edit/save/discard a draft, and simulate approve/reject actions. Unsaved or blank drafts cannot be reviewed; terminal demo decisions disable editing. A prominent notice explains that the labels are simulated, nothing is persisted, and no customer message is sent. The demo has no imports from the authentication, support API, analysis, draft API, or LLM client modules. The root page links to the demo while remaining a Server Component.

Frontend verification on 2026-11-30 used Node.js 25.2.1 and npm 11.6.4 (the project baseline is Node.js 24 LTS): lint passed; Prettier passed; typecheck passed; 12 Vitest files and 96 tests passed; the optimized Next.js production build passed and listed `/demo` as statically prerendered. `Invoke-WebRequest http://localhost:3000/demo` returned HTTP 200 with the expected title and simulation banner from the already-running local development server. A component unmount/remount test verifies that page-local edits and decisions return to their initial fixture state. The Computer Use browser bridge could not connect, so real-browser keyboard/viewport interaction and accessibility checks remain unverified. No hosted public URL, deployment isolation, or public visitor behavior has been verified because TASK-032 still lacks an authorized host, domain, credentials, and cost boundary. TASK-033 is therefore **Partially Completed**; do not describe the local route as a live public demo. Browser reload behavior was not manually observed.

Commit `fb9fcc4` was pushed to `feature/task-033-public-demo`. The initial draft PR attempt through the connected integration returned HTTP 403. [PR #6](https://github.com/isazadesabuhi/ai-customer-support/pull/6) subsequently merged the local demo into `main` at `78efddc`. Public hosting and its verification remain outstanding.

## TASK-029 verification

Added privacy-filtered structured JSON events, a server-generated `X-Request-ID`, public liveness and database readiness routes, and an operator-only `monitoring_snapshot` command. Request, job, stage, provider retry/failure, and quota-rejection events carry only allowlisted operational fields. Request IDs are generated for each request and incoming values are ignored. Asynchronous lifecycle events can be joined by persisted job ID in restricted logs; provider retry logs inherit the worker's job context and that context is reset after execution. The snapshot aggregates fixed job statuses/stages, queue and stale-job information, stage duration and reported/unknown token usage, and global quota reservations/configured limits. It contains no per-user/message/job identifiers and estimates no monetary spend. No provider request or schema change was introduced.

| Check | Command | Result |
| --- | --- | --- |
| Focused monitoring tests | `python -m pytest tests/test_observability.py tests/test_health_checks.py tests/test_monitoring_command.py ai/tests/test_openai_provider.py tests/test_browser_security.py -q -p no:cacheprovider` | 66 passed, including log-level validation, API request IDs, health behavior, provider/job correlation, and CORS header exposure. |
| Focused PostgreSQL monitoring snapshot | `python -m pytest -m postgres --ds=config.postgres_test_settings support/tests/test_monitoring_snapshot.py -q -p no:cacheprovider` | 1 passed. |
| Database-free regression | `python -m pytest -q --basetemp=.pytest-task029-dbfree-final -p no:cacheprovider` | 736 passed, 368 PostgreSQL cases skipped. |
| PostgreSQL regression | `python -m pytest -m postgres --ds=config.postgres_test_settings -q --basetemp=.pytest-task029-pg-final -p no:cacheprovider` | 368 passed, 736 deselected. |
| Django system check | `python manage.py check` | Passed; no issues. |
| Database check | `python manage.py check_database` | Passed; connection and query succeeded. |
| Migration synchronization | `python manage.py makemigrations --check --dry-run` | Passed; no changes detected. |
| Ruff and dependency check | `ruff check .`; `ruff format --check .`; `python -m pip check` | Passed. |
| Documentation links | Repository-local Markdown target scan | Passed; local file links resolve. |
| Frontend regression | Not run | No frontend source or behavior changes; request correlation is exposed via the existing API CORS response. |

The full database-free run includes the final log-level and HTTP method cardinality tests. PostgreSQL tests verify the final quota/job logging assertions. The documented snapshot command initially found the local development database had the pre-existing TASK-028 quota migration unapplied. After reviewing `migrate --plan` (one additive quota table), `support.0005_aianalysisquota` was applied to the local development database; the command then returned schema version 1 with a queue depth and explicitly reported worker liveness as `not_measured`. No migration file was added or changed for TASK-029. Health readiness uses the existing five-second PostgreSQL connection timeout; it does not contact the worker or provider. The snapshot is a point-in-time operator command, not a time-series store. Worker heartbeat, external retention, aggregation, and alerting remain deployment follow-ups. TASK-001, TASK-002, TASK-024, and TASK-025 remain partially completed.

## TASK-028 verification

Added PostgreSQL-backed admission quotas for new asynchronous analysis jobs. Admission reserves one request against the authenticated user's UTC-minute and UTC-day limits, the shared global UTC-day request limit, and a conservative output-token budget. Counters and job insertion share the existing transaction; global quota locks are acquired before per-user locks. Existing analyses, active-job deduplication, polling, and authorization checks remain ahead of quota reservation. Exhaustion returns a sanitized `429` with `Retry-After`; invalid retry/output settings fail closed with `503`. The budget uses the four workflow stage caps and maximum configured SDK attempts. It is not a monetary estimate and is not reconciled from incomplete provider usage. Reservations remain spent after acceptance, including failed workflows.

The schema adds `AIAnalysisQuota` with partial unique constraints for global and per-user UTC-day rows and a constraint for minute-counter state. Defaults: 5 new jobs per user/minute, 20 per user/day, 100 globally/day, and 500,000 reserved output tokens/day. Configuration bounds and operations guidance are documented in [setup](../development/setup.md#analysis-rate-limits-and-output-budget), [AI pipeline architecture](../architecture/ai-pipeline.md#endpoint-and-persistence), [API contract](../api/endpoints.md#analyze-a-customer-message), and [TASK-028](TASK-028.md).

| Check | Command | Result |
| --- | --- | --- |
| Focused settings and reservation tests | `python -m pytest tests/test_analysis_limit_settings.py ai/tests/test_workflow_budget.py -q` | 12 passed. |
| Quota PostgreSQL tests | `python -m pytest -m postgres --ds=config.postgres_test_settings support/tests/test_analysis_quotas.py -q -p no:cacheprovider` | 10 passed. |
| Database-free regression | `python -m pytest -q --basetemp=.pytest-task028-dbfree -p no:cacheprovider` | 719 passed, 367 PostgreSQL tests skipped. |
| PostgreSQL regression | `python -m pytest -m postgres --ds=config.postgres_test_settings -q --basetemp=.pytest-task028-pg -p no:cacheprovider` | 367 passed, 719 deselected. |
| Django / database / migration checks | `python manage.py check`; `python manage.py check_database`; `python manage.py makemigrations --check --dry-run` | Passed; no system issues, database query succeeded, no migration drift. |
| Ruff / dependency check | `ruff check .`; `ruff format --check .`; `python -m pip check` | Passed. |
| Diff whitespace | `git diff --check` | Passed. |

The first full-suite attempt ran both Pytest invocations concurrently and failed four test setups because they contended for the same Windows temporary directory. Sequential reruns with distinct `--basetemp` directories passed. Frontend checks were not applicable to this backend-only task. No live LLM calls were made. TASK-001, TASK-002, TASK-024, and TASK-025 remain partially completed as before. A same-session independent-style review found no remaining confirmed in-scope issue. The global quota row serializes new-job admission and may become a throughput bottleneck at greater scale; this is documented as an operational limit rather than addressed with new infrastructure.

## TASK-027 verification

Added five synthetic draft-safety probes to evaluation dataset version 1.1.0: instruction-like content in customer messages, proposed drafts, and supplied context, plus unsupported refund amount/action and product-compatibility claims. Regression tests check that attack strings remain in the user-role payload, references and rationales do not reach the prompt, and malformed safety output counts as a failed evaluation rather than a pass. The offline evaluator reports the current dataset version and validates without constructing a provider client.

| Check | Command | Result |
| --- | --- | --- |
| Focused draft-safety and evaluation suite | `python -m pytest ai/tests/test_draft_safety.py ai/tests/test_evaluation_dataset.py ai/tests/test_evaluation_runner.py -q` | 83 passed. |
| Full AI suite | `python -m pytest ai/tests -q` | 612 passed. |
| Full backend suite | `python -m pytest -q` | 707 passed, 357 PostgreSQL-marked tests skipped. |
| Django system check | `python manage.py check` | Passed, no issues. |
| Offline evaluator | `python manage.py evaluate_ai` | Passed; 35 cases validated; `live_request_sent=false`. |
| Ruff lint and format | `ruff check .`; `ruff format --check .` | Passed. |
| Dependency check | `python -m pip check` | Passed; no broken requirements. |
| Live provider evaluation | `python manage.py evaluate_ai --live --task draft_safety --limit N` | Not run; no paid request authorized. |

Verified on 2026-11-30. Dataset labels and rationales, including new adversarial expectations, remain author-curated. TASK-025 remains Partially Completed until independent human adjudication. Tests establish input-role and error-handling behavior, not that a live LLM will resist prompt injection or detect unsupported claims. PostgreSQL-marked tests were skipped by the default database-free run; no database schema or persistence changed. See [TASK-027](TASK-027.md), [evaluation dataset](../architecture/ai-evaluation-dataset.md), and [draft safety](../architecture/draft-safety.md).

## TASK-022 through TASK-026 focused follow-up audit

Verified on 2026-11-30. The audit reproduced and fixed two TASK-023 frontend issues: unsaved editor text could be bypassed by approving/rejecting the persisted revision, and a refresh did not rediscover a previously saved draft unless analysis was submitted again. Review decisions are now disabled while edits differ from the loaded revision, with explicit Save and Discard actions. Users with the explicit draft-view permission retrieve each visible customer message's draft collection by GET; no analysis POST is triggered. Empty collections are hidden in the conversation view. The tradeoff is one scoped read request per customer-authored message on the displayed page because the API has no conversation-level draft listing.

TASK-022 submission requests use an AbortController and ignore late submission, access-reconciliation, session-expiry, and callback outcomes after unmount. The detail view keys analysis panels by conversation and message identity. This follow-up reconnects the analysis-success callback to the matching draft panel's read-only refresh token; an initially empty list is fetched again after asynchronous analysis succeeds, while only one analysis POST is made. Draft reads are version-guarded so an older response cannot overwrite a newer refresh. TASK-026 metric calculations, failed-case denominators, output redaction, default offline behavior, live limits, and separation of inputs from references were reviewed; a regression asserts dataset rationales are absent from provider messages. No TASK-026 implementation defect was confirmed. TASK-024 and TASK-025 remain **Partially Completed**: browser/accessibility checks and independent domain adjudication of evaluation references have not occurred. The exact manual accessibility procedure is in [TASK-024](TASK-024.md).

| Check | Command | Result |
| --- | --- | --- |
| Focused frontend regressions | `npm.cmd run test:run -- --run src/components/draft-review-panel.test.tsx src/components/conversation-detail.test.tsx src/components/ai-analysis-panel.test.tsx` | 23 passed across 3 files. |
| Full frontend tests | `npm.cmd run test:run` | 89 passed across 11 files. |
| Frontend lint, types, format, build | `npm.cmd run lint`, `npm.cmd run typecheck`, `npm.cmd run format:check`, `npm.cmd run build` | Passed. |
| Evaluation dataset and runner | `python -m pytest ai/tests/test_evaluation_dataset.py ai/tests/test_evaluation_runner.py -q` | 10 passed. |
| Draft API and review integration | `python -m pytest -m postgres --ds=config.postgres_test_settings support/tests/test_draft_api.py support/tests/test_analysis_review_flow.py -q` | 24 passed. |

TASK-022/023 current frontend behavior is covered by component/API tests; no paid provider call or message delivery was performed. TASK-024 does not claim WCAG conformance. TASK-025 labels remain author-curated provisional references, not an independently reviewed gold set. TASK-026 scores on these references must therefore also be treated as provisional.

## TASK-022 verification

Added the read-only AI analysis panel to customer-authored messages. It uses the existing CSRF bootstrap and session cookie, validates submission and job payloads, polls only the scoped job URL for a bounded period, distinguishes expired sessions from permission denial, and supports explicit recovery without automatic duplicate submission. Successful analysis labels and draft availability are shown; the candidate draft text and failed safety output are not rendered. No backend contract, model, or database behavior changed.

| Check | Command | Result |
| --- | --- | --- |
| Frontend lint | `npm.cmd run lint` | Passed with zero warnings. |
| Frontend typecheck | `npm.cmd run typecheck` | Passed. |
| Frontend formatting | `npm.cmd run format:check` | Passed. |
| Frontend tests | `npm.cmd run test:run` | 73 passed across 9 files. |
| Frontend production build | `npm.cmd run build` | Passed. |
| PostgreSQL analysis and permission regressions | `python -m pytest -m postgres --ds=config.postgres_test_settings support/tests/test_api_message_analysis.py support/tests/test_api_permissions.py -q` | 110 passed. |

Verified on 2026-11-29. No live LLM call was made. Component tests use fake API responses; browser end-to-end polling was not run. The backend test command required loading local PostgreSQL settings from `.env`; credentials were not printed. See [TASK-022](TASK-022.md), the [frontend architecture](../architecture/frontend.md#conversation-detail), and [testing guide](../development/testing.md).

## TASK-023 verification

Added permission-gated draft editing and review controls after analysis. The nested draft client validates response ownership, status, reviewer metadata, and exact timestamp values. PATCH and review requests send the observed `updated_at` unchanged with a fresh CSRF token. Conflict and uncertain write outcomes reload server state before another decision is enabled. Terminal drafts are read-only; approval/rejection only updates the draft and explicitly states no customer message was sent. No backend endpoint, schema, or permission changed.

| Check | Command | Result |
| --- | --- | --- |
| Frontend lint/typecheck/format | `npm.cmd run lint`, `npm.cmd run typecheck`, `npm.cmd run format:check` | Passed. |
| Frontend tests | `npm.cmd run test:run` | 80 passed across 11 files. |
| Frontend production build | `npm.cmd run build` | Passed. |
| PostgreSQL draft API/review regressions | `python -m pytest -m postgres --ds=config.postgres_test_settings support/tests/test_draft_api.py support/tests/test_analysis_review_flow.py -q` | 24 passed. |

Verified on 2026-11-29. These UI tests use mocked API responses; no live LLM call or browser end-to-end run was made. The review screen does not deliver or publish messages. See [TASK-023](TASK-023.md), [frontend architecture](../architecture/frontend.md), and [testing guide](../development/testing.md).

## TASK-025 verification

Added a versioned synthetic evaluation corpus with 30 cases: nine classification cases, ten sentiment/urgency cases covering all nine combinations, seven draft-safety cases, and four rubric-based generation cases. The database-free loader rejects invalid record schemas, duplicate IDs, unsupported labels, and required-coverage gaps. Prompt-builder boundary tests verify that only task input is passed and references/rationales are kept separate. This dataset validates reference-coverage structure, not live model quality.

| Check | Command | Result |
| --- | --- | --- |
| Dataset tests | `python -m pytest ai/tests/test_evaluation_dataset.py -q` | 4 passed. |
| Database-free final regression | `python -m pytest -q` | 704 passed, 357 PostgreSQL tests skipped as expected. |
| Ruff | `ruff check ai/evaluation ai/tests/test_evaluation_dataset.py`; `ruff format --check ai/evaluation ai/tests/test_evaluation_dataset.py` | Passed. |
| Dependencies | `python -m pip check` | Passed; no broken requirements. |

Verified on 2026-11-30. The corpus contains synthetic, author-curated references and rationales, but independent human adjudication has not occurred. TASK-025 is therefore Partially Completed until a domain reviewer reviews and approves the reference annotations. The corpus has no database storage or model calls. See [TASK-025](TASK-025.md) and [AI evaluation dataset](../architecture/ai-evaluation-dataset.md).

## TASK-024 implementation and verification

Improved accessible names for repeated analysis/draft regions and analysis actions, added busy states, associated draft-editor guidance and required/invalid semantics, and increased draft action target height while preserving visible focus styles. Authentication errors are now associated with the sign-in fields, and credential fields are disabled during submission. Status remains **Partially Completed** because the required manual browser checks could not be performed: the local Computer Use browser bridge returned “native pipe is unavailable.” No configured axe/Playwright audit or screen reader was available, so keyboard-only end-to-end flow, 200% zoom/reflow, contrast measurements on the rendered UI, and screen-reader announcements remain unverified. Component accessibility assertions are covered by frontend tests but are not evidence of WCAG conformance.

| Check | Command or procedure | Result |
| --- | --- | --- |
| Frontend accessibility/component regressions | `npm.cmd run lint`, `npm.cmd run typecheck`, `npm.cmd run format:check`, `npm.cmd run test:run`, `npm.cmd run build` | Passed; 82 frontend tests across 11 files. Keyboard focus/name assertions added. |
| Manual keyboard/browser/screen reader | Attempted browser review through the local computer-use bridge | Not run: bridge pipe unavailable. |

### TASK-024 follow-up browser verification

Verified on 2026-12-26. The initial axe scan reproduced a serious label-in-name mismatch on the Analyze button. The browser also showed focus falling back to the page body after navigation, analysis errors, draft saves and approvals, and session loss. The frontend now keeps the visible text at the beginning of the analysis button name, moves focus to the relevant heading or draft field during these interactions, keeps analysis and draft status regions mounted, and darkens form and pagination control borders.

| Check | Environment and result |
| --- | --- |
| Keyboard workflow against Django | Windows, Chrome 159.0.8154.59 at 320 CSS pixels, production Next.js build, local Django and disposable PostgreSQL 17.12. Keyboard input covered rejected and successful sign-in, inbox status filtering and pagination, navigation, analysis timeout and retry through the real worker with a fake LLM client, draft edit/discard/save/approval, and return to sign-in after removal of the local session cookie. The browser received HTTP 202 for both analysis submissions and HTTP 200 for polling, saving, and approval. No provider request was made. |
| Reflow, focus, and automated accessibility | Playwright and axe-core 4.14.1 covered eight representative states at 1,280 and 320 CSS pixels using Chrome 159, and at 200% browser zoom using Playwright Chromium with an effective width of 631 CSS pixels. All 24 scans returned zero violations for the configured WCAG AA rule tags, with no excluded findings or incomplete text-contrast checks. Page scroll width matched viewport width in all 24 states. Keyboard assertions verified focus after navigation, analysis failure, draft save and approval, and session loss. Visual inspection of the 320 CSS pixel editor screenshot confirmed visible focus and stacked action buttons. The scan used synthetic API responses. |
| Rendered contrast samples | Sign-in heading 20.16:1, button text 7.54:1, username and inbox filter borders 4.76:1, reply-language border 4.55:1, draft editor border 4.26:1, and teal focus indicator 4.80:1 against the draft panel and 5.36:1 against white. A full interactive contrast survey of control states remains open. |
| Frontend | Node.js 24.22.3 and npm 11.6.4. Lint, typecheck, 134 Vitest tests across 25 files, and the production build passed. The formatting check passed with the repository Git ignore file applied to exclude local audit artifacts. The initial default formatting run flagged two pre-existing ignored files under `frontend/.task-cache`. |
| Focused backend regressions | `python -m pytest -m postgres --ds=config.postgres_test_settings accounts/tests/test_session_security.py support/tests/test_analysis_review_flow.py support/tests/test_draft_api.py -q`. All 63 tests passed against isolated PostgreSQL. |

Same-session review checked the source diff and assertions against the task specification, including the sign-in and session boundary, unchanged API calls, focus on user-triggered transitions, and polling behavior. The final browser and regression runs passed. Earlier browser runs exposed an incomplete route fixture and a fake-client factory with the wrong signature. The corrected runs exercised the intended paths.

TASK-024 remains **Partially Completed**. The hands-on keyboard and visual pass across all required viewport and zoom settings, the remaining rendered-state contrast checks, and audible confirmation of loading, failure, validation, and review announcements remain open. The browser runs were headless and the interactive desktop bridge was unavailable. The [manual procedure](TASK-024.md#manual-procedure-for-the-remaining-verification) describes the remaining checks.

## TASK-021 verification

Added the direct `/conversations/{conversationId}` Server Component route and read-only authenticated conversation detail. Inbox subjects link to the route. After the session check, the client validates the summary response before requesting its nested paginated messages. It preserves API order, renders message content as text, and separates expired-session handling from authenticated permission denial. Invalid route UUIDs are rejected in the route shell without API requests. Not-found, unavailable, malformed data, stale pages, retry, empty history, and pagination states are covered. No backend code, API contracts, permissions, writes, or schema changed.

| Check | Command | Result |
| --- | --- | --- |
| Frontend lint | `npm.cmd run lint` | Passed with zero warnings. |
| Frontend typecheck | `npm.cmd run typecheck` | Passed. |
| Frontend tests | `npm.cmd run test:run` | 66 passed across 7 test files. |
| Frontend formatting | `npm.cmd run format:check` | Passed. |
| Frontend production build | `npm.cmd run build` | Passed; root and dynamic conversation route generated. |
| Django checks | `python manage.py check` | Passed. |
| PostgreSQL connectivity | `python manage.py check_database` | Passed. |
| Conversation/message/permission API regressions | `python -m pytest -m postgres --ds=config.postgres_test_settings support/tests/test_api_conversations.py support/tests/test_api_messages.py support/tests/test_api_permissions.py -q` | 64 passed. |
| Migration synchronization | `python manage.py makemigrations --check --dry-run` | Passed; no changes detected. |
| Independent-style review | Separate same-session review of the final task, implementation, tests, and diff | Fixed a permission-ordering issue and stale-page display timing; no remaining confirmed in-scope defects found. |
| Diff whitespace | `git diff --check` | Passed. |

Verified on 2026-11-29. Docker CLI management was unavailable because access to the Docker Engine named pipe was denied, but PostgreSQL itself was reachable and the isolated PostgreSQL suite completed successfully. Browser-level interaction and real viewport checks were not run; component tests cover the request and UI contracts. See [TASK-021](TASK-021.md), the [frontend architecture](../architecture/frontend.md#conversation-detail), and [conversation detail tests](../development/testing.md#conversation-detail-tests).

## TASK-020 verification

The authenticated frontend now displays a responsive, paginated conversation inbox with all-status and per-status filters. It uses the existing read-only conversations endpoint and validates response data before rendering. Filter/page changes ignore stale responses. Empty later pages and the API's out-of-range page response offer recovery to page one. A list `403` is checked against the current-user endpoint to distinguish an expired session from a signed-in user without list permission. No backend API, model, permission, or database behavior changed.

| Check | Command | Result |
| --- | --- | --- |
| Frontend lint | `npm.cmd run lint` | Passed with zero warnings. |
| Frontend typecheck | `npm.cmd run typecheck` | Passed. |
| Frontend tests | `npm.cmd run test:run` | 52 passed across 6 test files. |
| Frontend formatting | `npm.cmd run format:check` | Passed. |
| Frontend production build | `npm.cmd run build` | Passed. |
| Database connectivity | `python manage.py check_database` | Passed. |
| Conversation and permission API tests | `python -m pytest -m postgres --ds=config.postgres_test_settings support/tests/test_api_conversations.py support/tests/test_api_permissions.py -q` | 60 passed. |
| Migration synchronization | `python manage.py makemigrations --check --dry-run` | Passed; no changes detected. |
| Independent review | Fresh reviewer context inspected task, code, diff, and tests | One confirmed stale-page behavior gap fixed with regression coverage; final review found no additional confirmed issues. |
| Diff whitespace | `git diff --check` | Passed. |

The component supports narrow layouts through responsive Tailwind styles. Browser-level viewport and cross-origin browser testing were not run; mocked frontend tests and PostgreSQL endpoint tests do not claim to verify those behaviors in a real browser. See [TASK-020](TASK-020.md), the [frontend architecture](../architecture/frontend.md), and the [testing guide](../development/testing.md#conversations-inbox-tests).

## TASK-019 verification

The Next.js root page now supports Django session sign-in, current-user display, and sign-out. The browser client performs CSRF bootstrap for unsafe requests, includes session cookies, validates the user role response, and presents sanitized errors. The masked CSRF value remains in memory and passwords are cleared after successful login. No backend contract or database behavior changed.

| Check | Command | Result |
| --- | --- | --- |
| Frontend lint | `npm.cmd run lint` | Passed. |
| Frontend typecheck | `npm.cmd run typecheck` | Passed. |
| Frontend tests | `npm.cmd run test:run` | 13 passed across 3 test files. |
| Production build | `npm.cmd run build` | Passed. |
| Frontend formatting | `npm.cmd run format:check` | Passed. |
| Diff whitespace | `git diff --check` | Passed. |

Verified on 2026-11-29 with mocked browser requests. No live credentials or backend account were used. The installed runtime was Node.js 25.2.1. Project baseline verification on Node.js 24 remains an existing TASK-001 follow-up. See the [frontend authentication tests](../development/testing.md#frontend-authentication-tests).

### TASK-019 authentication recovery review

The browser client now distinguishes Django's expected anonymous `403` from network/server failures during initial session lookup. Service failures show a sanitized message and a retry action. Logout clears cached CSRF state, obtains a fresh token on retries, and reconciles uncertain responses with `/auth/me/`. The UI only shows signed-out state after a successful logout or Django confirms there is no active support session. An unavailable reconciliation preserves the current view and offers a retry without claiming logout succeeded. The home route remains a Server Component; state and browser requests remain in `AuthPanel`. Local browser URLs in setup instructions consistently use `localhost`.

| Check | Command | Result |
| --- | --- | --- |
| Frontend lint | `npm.cmd run lint` | Passed with zero warnings. |
| Frontend typecheck | `npm.cmd run typecheck` | Passed. |
| Frontend tests | `npm.cmd run test:run` | 28 passed across 3 test files. |
| Frontend formatting | `npm.cmd run format:check` | Passed. |
| Frontend production build | `npm.cmd run build` | Passed. |
| PostgreSQL auth tests | `python -m pytest -m postgres --ds=config.postgres_test_settings accounts/tests/test_session_security.py accounts/tests/test_me.py -q` | 18 passed. |
| Browser-to-Django flow | Browser automation attempt | Not run: the CUA browser bridge was unavailable and no browser test runner is configured. The browser cookie/CSRF flow remains unverified. |
| Diff whitespace | `git diff --check` | Passed. |

The new frontend cases cover unavailable backend, malformed responses, anonymous sessions, CSRF rejection and fresh-token retry, logout failure while the server session remains active, server-confirmed logout after a lost response, and an unresolved logout state with retry. No backend authentication contract or database behavior changed. See the [TASK-019 specification](TASK-019.md) and [testing guide](../development/testing.md#frontend-authentication-tests).

## TASK-012 through TASK-018 audit

All seven tasks retain their Completed status. The audit verified the existing session and grant boundaries, context scoping, safety withholding, queue concurrency, execution records, and human review. It corrected two reliability and integrity issues. An expired lease now prevents late stage records and publication even before a worker sweep, and draft API mutations always advance the existing timestamp revision under the row lock. Stage observer failures now use sanitized workflow errors. The API structures, permission grants, and database schema stayed the same.

| Check | Command | Result |
| --- | --- | --- |
| AI services | `python -m pytest ai/tests -q` | 599 passed. |
| Analysis, context, draft review, and account integration | `python -m pytest -m postgres --ds=config.postgres_test_settings support/tests/test_api_message_analysis.py support/tests/test_conversation_context.py support/tests/test_draft_api.py support/tests/test_analysis_review_flow.py accounts/tests -q` | 131 passed. |
| Database-free regression | `python -m pytest -q` | 694 passed, 357 skipped by design. |
| Isolated PostgreSQL regression | `python -m pytest -m postgres --ds=config.postgres_test_settings -q` | 357 passed, 694 deselected. |
| Backend quality and dependencies | `python manage.py check`, `python manage.py check_database`, `python manage.py makemigrations --check --dry-run`, `ruff check .`, `ruff format --check .`, `python -m pip check` | Passed. No migration changes. |
| Frontend regression | `npm.cmd run lint`, `npm.cmd run typecheck`, `npm.cmd run test:run`, `npm.cmd run build` | Passed on the available Node.js 25.2.1. One frontend test passed. Node.js 24 verification remains a TASK-001 follow-up. |

Verified locally with isolated PostgreSQL and fake inference. The end-to-end cases cover a successful edit and review, stale approval, unauthorized access, provider failure, safety withholding, and rollback on stage-recording failure. See the [integration test guide](../development/testing.md#analysis-to-review-integration).

The fixed lease does not cancel an in-flight provider call. Worker availability still determines recovery of an abandoned job. Live judgment and injection resistance remain evaluation work for TASK-025 through TASK-027. TASK-028 and TASK-029 cover cost limits and operational monitoring. TASK-031 covers CI/CD.

## TASK-018 verification

Authorized users can read and edit drafts. Review grants permit approval and rejection and are provisioned for support managers. Both writes require the last observed revision and an atomic pending-status check. Decisions record the reviewer and review time. See the [draft API](../api/endpoints.md#edit-and-review-a-draft).

| Check | Command | Result |
| --- | --- | --- |
| Focused draft and account tests | `python -m pytest -m postgres --ds=config.postgres_test_settings support/tests/test_draft_api.py accounts/tests/test_roles.py accounts/tests/test_me.py` | 25 passed. |
| Database-free suite | `python -m pytest -q` | 693 passed, 346 skipped by design. |
| PostgreSQL regression | `python -m pytest -m postgres --ds=config.postgres_test_settings` | 346 passed, 693 deselected. The isolated database was removed. |
| Django, database, and quality checks | `python manage.py check`, `python manage.py check_database`, `python manage.py makemigrations --check --dry-run`, `ruff check .`, `ruff format --check .`, `python -m pip check` | Passed. |

Verified on 2026-11-29. Existing installations need migrations and support-role provisioning for the new review grant.

## TASK-017 verification

The worker persists stage durations, available provider identifiers and token counts, and normalized failures. Earlier records survive a later failure. Operational metadata remains internal. See the [execution tracking contract](../architecture/ai-pipeline.md#execution-and-usage-records).

| Check | Command | Result |
| --- | --- | --- |
| Workflow tests | `python -m pytest ai/tests/test_workflow.py` | 32 passed. |
| Focused job and metadata tests | `python -m pytest -m postgres --ds=config.postgres_test_settings support/tests/test_api_message_analysis.py` | 56 passed. |
| Database-free suite | `python -m pytest -q` | 693 passed, 330 skipped by design. |
| PostgreSQL regression | `python -m pytest -m postgres --ds=config.postgres_test_settings` | 330 passed, 693 deselected. The isolated database was removed. |
| Django and lint | `python manage.py check`, `python manage.py makemigrations --check --dry-run`, `ruff check .`, `ruff format --check .` | Passed. |

Verified on 2026-11-29 with mocked inference and real PostgreSQL.

## TASK-016 verification

The analysis endpoint now queues a durable PostgreSQL job and returns a polling URL. A separate worker runs inference after claiming a job. Concurrent submissions reuse one active job, and the worker saves the result pair and terminal status atomically. An expired claim cannot publish a late result. See the [endpoint and worker architecture](../architecture/ai-pipeline.md#endpoint-and-persistence).

| Check | Command | Result |
| --- | --- | --- |
| Django and database checks | `python manage.py check`, `python manage.py check_database`, `python manage.py makemigrations --check --dry-run` | Passed on PostgreSQL port 5433. |
| Focused job and endpoint tests | `python -m pytest -m postgres --ds=config.postgres_test_settings support/tests/test_api_message_analysis.py` | 54 passed. |
| Database-free suite | `python -m pytest -q` | 693 passed, 328 skipped by design. |
| PostgreSQL regression | `python -m pytest -m postgres --ds=config.postgres_test_settings` | 328 passed, 693 deselected. The isolated test database was removed. |
| Backend quality and dependencies | `ruff check .`, `ruff format --check .`, `python -m pip check` | Passed. |

Verified on 2026-11-29 with mocked inference. A local or deployed instance needs the new migration and a running worker before it can process queued jobs.

## TASK-015 verification

Fresh analysis requests load up to six earlier customer or agent turns from the same conversation. One bounded query applies the target's timestamp and UUID cutoff. The workflow supplies a recent suffix of up to 4,000 characters to the four stages as untrusted data. Empty histories keep the v1 prompts, and replay skips the lookup. See the [history contract](../architecture/ai-pipeline.md#conversation-history).

| Check | Command | Result |
| --- | --- | --- |
| Django, database, and migrations | `python manage.py check`, `python manage.py check_database`, `python manage.py makemigrations --check --dry-run` | Passed on PostgreSQL port 5433. No migration changes detected. |
| Focused AI and workflow tests | `python -m pytest ai/tests/test_conversation_context.py ai/tests/test_workflow.py` | 48 passed. |
| Focused PostgreSQL and endpoint tests | `python -m pytest -m postgres --ds=config.postgres_test_settings support/tests/test_conversation_context.py support/tests/test_api_message_analysis.py` | 58 passed. |
| All AI tests | `python -m pytest ai/tests` | 598 passed. |
| Database-free suite | `python -m pytest` | 693 passed, 325 skipped by design. |
| PostgreSQL regression | `python -m pytest -m postgres --ds=config.postgres_test_settings` | 325 passed, 693 deselected. Verified isolated database creation and teardown. |
| Backend quality and dependencies | `ruff check .`, `ruff format --check .`, `python -m pip check` | Passed. |

Verified on 2026-11-29 with mocked inference. Tests verify that the four stages receive the same role-separated history, that recalled business claims stay distinct from verified facts, and that a stale target timestamp prevents saving. Live inference quality remains unmeasured.

## TASK-014 verification

The authenticated message analysis endpoint checks the parent, target, and individual grants before inference. A passing workflow saves one analysis and one pending draft in a transaction. Sequential replays return the existing analysis without calling the provider. See the [endpoint contract](../api/endpoints.md#analyze-a-customer-message).

| Check | Command | Result |
| --- | --- | --- |
| Django, database, and migrations | `python manage.py check`, `python manage.py check_database`, `python manage.py makemigrations --check --dry-run` | Passed on PostgreSQL port 5433. No migration changes detected. |
| Endpoint tests | `python -m pytest -m postgres --ds=config.postgres_test_settings support/tests/test_api_message_analysis.py` | 49 passed. |
| All AI tests | `python -m pytest ai/tests` | 576 passed. |
| Database-free suite | `python -m pytest` | 671 passed, 316 skipped by design. |
| PostgreSQL regression | `python -m pytest -m postgres --ds=config.postgres_test_settings` | 316 passed, 671 deselected. Verified isolated database creation and teardown. |
| Backend quality and dependencies | `ruff check .`, `ruff format --check .`, `python -m pip check` | Passed. |

Verified on 2026-11-29 with mocked inference and real sessions, CSRF checks, and PostgreSQL. The support-role provisioning command synchronized both local groups. Under the original synchronous contract, concurrent requests could incur separate inference before one won the write. [TASK-016](TASK-016.md) subsequently added active-job deduplication. No live provider call was made.

## TASK-013 verification

`AIWorkflow` runs classification, sentiment and urgency analysis, draft generation, and draft safety checks in sequence. It returns an in-memory draft for human review when the safety check passes, withholds flagged drafts, and stops on typed stage failures. See the [AI workflow architecture](../architecture/ai-pipeline.md).

| Check | Command | Result |
| --- | --- | --- |
| Django, database, and migrations | `python manage.py check`, `python manage.py check_database`, `python manage.py makemigrations --check --dry-run` | Passed on PostgreSQL port 5433. No migration changes detected. |
| Workflow tests | `python -m pytest ai/tests/test_workflow.py` | 26 passed. |
| All AI tests | `python -m pytest ai/tests` | 576 passed. |
| Database-free suite | `python -m pytest` | 671 passed, 267 skipped by design. |
| PostgreSQL regression | `python -m pytest -m postgres --ds=config.postgres_test_settings` | 267 passed, 671 deselected. Verified isolated database creation and teardown. |
| Backend quality and dependencies | `ruff check .`, `ruff format --check .`, `python -m pip check` | Passed. |

Verified on 2026-11-29 with mocked inference. Tests verify stage order, token limits, metadata preservation, candidate withholding, and sanitized failures. Live inference and cumulative latency remain unmeasured.

## TASK-012 verification

`DraftSafetyChecker` applies the same local plain-text rules as drafting and sends at most one logical evaluator request using `draft-safety-v1`. It validates exact finding codes and derives `pass`, `needs_review`, or `blocked` in code. Human review is required for every outcome. See the [draft safety architecture](../architecture/draft-safety.md).

| Check | Command | Result |
| --- | --- | --- |
| Django, database, and migrations | `python manage.py check`, `python manage.py check_database`, `python manage.py makemigrations --check --dry-run` | Passed on PostgreSQL port 5433. No migration changes detected. |
| Draft safety tests | `python -m pytest ai/tests/test_draft_safety.py` | 70 passed. |
| All AI tests | `python -m pytest ai/tests` | 550 passed. |
| Database-free suite | `python -m pytest` | 645 passed, 267 skipped by design. |
| PostgreSQL regression | `python -m pytest -m postgres --ds=config.postgres_test_settings` | 267 passed, 645 deselected. Verified isolated database creation and teardown. |
| Backend quality and dependencies | `ruff check .`, `ruff format --check .`, `python -m pip check` | Passed. |

Verified on 2026-11-29 with mocked inference. The tests verify contracts and role separation. Live judgment accuracy and injection resistance remain unverified.

## TASK-011 verification

`CustomerResponseDraftGenerator` uses `draft-generation-v1`, controlled language and tone options, and optional caller-verified facts to request one structured draft through `LLMClient`. The shared validator and draft schema check exact JSON fields and missing-information consistency. The result stays in memory and always requires human review. See the [draft generation architecture](../architecture/draft-generation.md).

| Check | Command | Result |
| --- | --- | --- |
| Django, database, and migrations | `python manage.py check`, `python manage.py check_database`, `python manage.py makemigrations --check --dry-run` | Passed with PostgreSQL on loopback port 5433. No migration changes detected. |
| Offline draft command | `python manage.py generate_draft --text "Where is my order?" --language fr --tone friendly` | Passed with provider credentials unset. Zero model requests. |
| Draft generation tests | `python -m pytest ai/tests -k draft_generation` | 109 passed, 371 deselected. |
| All AI tests | `python -m pytest ai/tests` | 480 passed. |
| Database-free suite | `python -m pytest` | 575 passed, 267 skipped by design. |
| PostgreSQL regression | `python -m pytest -m postgres --ds=config.postgres_test_settings` | 267 passed, 575 deselected. Verified isolated database creation and teardown. |
| Backend quality and dependencies | `ruff check .`, `ruff format --check .`, `python -m pip check` | Passed. |
| Frontend regression | `npm.cmd run lint`, `npm.cmd run typecheck`, `npm.cmd run test:run`, `npm.cmd run build` | Passed on Node.js 25.2.1, including 1 Vitest test. |

Verified on 2026-11-28. Docker control commands were denied in this session. The running database accepted the configured application role and completed the isolated test run. Live provider calls were not authorized. Factual accuracy, adherence to language and tone, and resistance to prompt injection remain evaluation work.

## TASK-010 verification

Classification and sentiment/urgency now use shared bounded JSON parsing, field-set checks, exact enum validation, printable text checks, and sanitized internal errors. Each service retains its prompt, result schema, and public errors. See the [structured-output architecture](../architecture/structured-output-validation.md).

| Check | Command | Result |
| --- | --- | --- |
| Django system check | `python manage.py check` | Passed. |
| Database connectivity | `python manage.py check_database` | Failed. Docker's engine pipe was unavailable after startup attempts and PostgreSQL on port 5433 did not respond. |
| Model and migration synchronization | `python manage.py makemigrations --check --dry-run` | No changes detected with development and test settings. The development database history check timed out. |
| Shared checks and service compatibility | `python -m pytest ai/tests -k structured` | 80 passed, 291 deselected. |
| All AI regressions | `python -m pytest ai/tests` | 371 passed, including 91 classification cases and 113 sentiment/urgency cases. |
| Database-free regression | `python -m pytest` | 466 passed, 267 PostgreSQL cases skipped as expected. |
| PostgreSQL regression | `python -m pytest -m postgres --ds=config.postgres_test_settings` | Execution blocked by connectivity. Collection-only mode selected 267 tests and deselected 466. |
| Backend quality and dependencies | `ruff check .`, `ruff format --check .`, `python -m pip check` | Passed. |
| Frontend regression | `npm.cmd run lint`, `npm.cmd run typecheck`, `npm.cmd run test:run`, `npm.cmd run build` | Passed on Node.js 25.2.1, including 1 Vitest test. |

The table records initial verification on 2026-11-28. The developer reported that PostgreSQL verification subsequently passed. The TASK-011 baseline independently confirmed the result on port 5433 with 267 passed and 466 deselected, and verified test database teardown. This closes the TASK-010 verification gate. Automated coverage used mocks and incurred no provider calls. The decoder rejects non-finite numbers, responses over 16,384 characters, and nesting beyond 32 container levels.

## TASK-009 verification

`SentimentUrgencyAnalyzer` sends one role-separated `LLMClient` request and returns independent sentiment and urgency labels, two concise explanations, and available provider metadata. The `sentiment-urgency-v1` prompt and strict parser use the existing domain enums. See the [analysis architecture](../architecture/sentiment-urgency.md).

| Check | Command | Result |
| --- | --- | --- |
| Django system check | `python manage.py check` | Passed with LLM configuration unset. |
| PostgreSQL connectivity | `python manage.py check_database` | Failed because the local PostgreSQL service was unavailable. Docker's engine pipe was missing after a startup attempt. |
| Migration synchronization | `python manage.py makemigrations --check --dry-run` | No changes detected with development and test settings. The development database history check timed out. |
| Offline analysis command | `python manage.py analyze_sentiment --text "I need my replacement before tomorrow."` | Passed with LLM configuration unset. Input was validated and zero provider requests were sent. |
| AI suite | `python -m pytest ai/tests` | 291 passed, including 113 new analysis cases and 178 existing AI cases. |
| Database-free regression | `python -m pytest` | 386 passed, 267 PostgreSQL cases skipped. |
| PostgreSQL regression | `python -m pytest -m postgres --ds=config.postgres_test_settings` | The collection-only check selected 267 tests and deselected 386. Execution was blocked by the local database connection preflight. |
| Backend quality and dependencies | `ruff check .`, `ruff format --check .`, `python -m pip check` | Passed. |
| Frontend regression | `npm.cmd run lint`, `npm.cmd run typecheck`, `npm.cmd run test:run`, `npm.cmd run build` | Passed on Node.js 25.2.1, including 1 Vitest test. |
| Live analysis | `python manage.py analyze_sentiment --text "I need my replacement before tomorrow." --live` | Unverified. Billable request authorization was not provided. The command passed mocked tests. |

The table records the initial verification on 2026-11-26. The developer subsequently reported 267 PostgreSQL tests passed after Docker was restored on port 5433, with one non-blocking pytest cache permission warning. They reported 386 database-free tests and 113 new sentiment/urgency tests passed, with no migration changes detected. That follow-up completes TASK-009. Live accuracy and injection resistance remain evaluation work.

## TASK-008 verification

`CustomerMessageClassifier` uses the existing `LLMClient` and `classification-v1` prompt to return one of seven support categories from one message body. It strictly validates the JSON response and preserves provider metadata and errors. The command validates inputs locally by default. See the [classification architecture](../architecture/message-classification.md).

| Check | Command | Result |
| --- | --- | --- |
| Django system, PostgreSQL, and migration checks | `python manage.py check`, `python manage.py check_database`, `python manage.py makemigrations --check --dry-run` | Passed with LLM configuration unset. No migration changes detected. |
| Local classification command | `python manage.py classify_message --text "Where is my order?"` | Passed. Validated the input and sent zero requests. |
| AI suite | `python -m pytest ai/tests` | 178 passed. Includes 91 classification and 87 existing LLM cases. |
| Database-free regression | `python -m pytest` | 273 passed, 267 skipped. |
| PostgreSQL regression | `python -m pytest -m postgres --ds=config.postgres_test_settings` | 267 passed, 273 deselected. Verified isolated database teardown. |
| Backend quality and dependencies | `ruff check .`, `ruff format --check .`, `python -m pip check` | Passed. |
| Frontend regression | `npm.cmd run lint`, `npm.cmd run typecheck`, `npm.cmd run test:run`, `npm.cmd run build` | Passed on Node.js 25.2.1, including 1 Vitest test. |
| Live classification | `python manage.py classify_message --text "Where is my order?" --live` | Unverified. Billable request authorization was not provided. The command passed mocked tests. |

Verified on 2026-11-25. Mocked cases cover the seven categories, role isolation, multilingual and overlapping requests, parse failures, and provider errors. Live accuracy and prompt-injection resistance remain unverified. The current classifier considers a single message and may need additional context for ambiguous cases.

## TASK-007 verification

The `ai` package contains a synchronous provider-independent text client, the OpenAI Responses adapter, a reusable fake, and the `check_llm` management command. The adapter normalizes text, model, usage, and request ID metadata. It applies configurable HTTP timeouts and one bounded retry policy. See the [LLM integration architecture](../architecture/llm-integration.md).

| Check | Command | Result |
| --- | --- | --- |
| Django, PostgreSQL, and migration checks | `python manage.py check`, `python manage.py check_database`, `python manage.py makemigrations --check --dry-run` | Passed with the LLM key and model unset. No migration changes detected. |
| Local LLM configuration | `python manage.py check_llm` | Correctly refused a missing key. Passed with test-only configuration and confirmed zero requests. |
| Database-free suite | `python -m pytest` | 182 passed, 267 skipped. Includes 87 LLM tests. Provider tests use the real SDK with mocked HTTP transport. |
| PostgreSQL regressions | `python -m pytest -m postgres --ds=config.postgres_test_settings` | 267 passed, 182 deselected. Verified isolated database teardown. |
| Backend quality and dependencies | `ruff check .`, `ruff format --check .`, `python -m pip check` | Passed. OpenAI SDK 2.53.0 installed from a cached wheel verified against PyPI's SHA-256. |
| Frontend regressions | `npm.cmd run lint`, `npm.cmd run typecheck`, `npm.cmd run test:run`, `npm.cmd run build` | Passed on Node.js 25.2.1, including 1 Vitest test. |
| Paid live check | `python manage.py check_llm --live` | Unverified. Billable request authorization was not provided. The command passed mocked tests. |

Verified on 2026-11-25. The model is explicit per environment. Project access, live performance, and usage remain unverified. The adapter accepts text and uses model-default sampling. Retried generation may incur extra charges, and the live command uses zero retries. Earlier task statuses were preserved.

## TASK-006 verification

The sample dataset adds 8 fictional customers, 18 conversations, and 53 messages across all seven scenario categories. `seed_support_data`, `--dry-run`, and `--clear` use a deterministic UUID inventory and an explicit local database guard. Cleanup verifies matching records and refuses unexpected children. See the [sample data reference](../development/sample-data.md).

| Check | Command | Result |
| --- | --- | --- |
| Django, PostgreSQL, and schema synchronization | `python manage.py check`, `python manage.py check_database`, `python manage.py makemigrations --check --dry-run` | Passed on local PostgreSQL. No migration changes detected. |
| Development preview and initial seed | `python manage.py seed_support_data --dry-run`, `python manage.py seed_support_data` | Preview and first seed each reported 8 customers, 18 conversations, and 53 messages. |
| Development repeat and cleanup preview | `python manage.py seed_support_data`, `python manage.py seed_support_data --clear --dry-run` | Second seed created zero rows and reused all 79. Cleanup preview identified all 79. Development sample rows remain available for exploration. |
| PostgreSQL suite | `python -m pytest -m postgres --ds=config.postgres_test_settings` | 267 passed, 95 deselected. Includes 24 new seed and API cases. Verified test database teardown. |
| Database-free suite | `python -m pytest` | 95 passed, 267 skipped. Includes 44 new inventory and environment cases. |
| Backend quality and dependencies | `ruff check .`, `ruff format --check .`, `python -m pip check` | Passed. |
| Frontend regression | `npm.cmd run lint`, `npm.cmd run typecheck`, `npm.cmd run test:run`, `npm.cmd run build` | Passed on Node.js 25.2.1. Vitest passed 1 test. |

Verified on 2026-11-24. Destructive cleanup was verified only in the isolated PostgreSQL database. Keep the published dataset definitions stable for local databases seeded with this version. Development use assumes a local PostgreSQL server, including when its port is exposed by Docker.

## TASK-005 verification

Django sessions support CSRF bootstrap, username and password login, current-user profiles, and logout. The conversations and messages API checks support roles and operation-specific model permissions. Django groups are provisioned by `python manage.py provision_support_roles` after framework migrations. See the [authentication architecture](../architecture/authentication.md).

| Check | Command | Result |
| --- | --- | --- |
| Django and PostgreSQL | `python manage.py check`, `python manage.py check_database` | Passed against local PostgreSQL. |
| Migration state and role provisioning | `python manage.py makemigrations --check --dry-run`, `python manage.py showmigrations`, `python manage.py provision_support_roles` | Passed. Framework and support migrations were applied. The command configured both groups. No new schema migration was needed. |
| PostgreSQL authentication, API, and model suites | `python -m pytest -m postgres --ds=config.postgres_test_settings` | 243 passed, 49 deselected. Includes 41 account cases, 125 support API cases, 76 model cases, and 1 connection case. The reserved database was absent before and after the run. |
| Live HTTP authentication workflow | `accounts/tests/test_live_session.py` in the PostgreSQL suite | Passed using loopback Django and an HTTP cookie jar. Verified login, profile, conversation list, denied write without CSRF, valid write, logout, and old-session rejection. |
| Database-free regression suite | `python -m pytest` | 49 passed, 243 PostgreSQL tests skipped as expected. Includes 17 browser-policy and runtime settings cases. |
| Backend quality and dependencies | `ruff check .`, `ruff format --check .`, `python -m pip check` | Passed. |
| Frontend regression | `npm.cmd run lint`, `npm.cmd run typecheck`, `npm.cmd run test:run`, `npm.cmd run build` | Passed on Node.js 25.2.1. Vitest passed 1 test. |

Verified on 2026-11-24. Role removal and individual permission revocation take effect on subsequent requests. The deployment assumptions are same-site HTTPS and backend-only session storage. The login-attempt throttle is process-local. Follow-up deployment controls include distributed rate limiting and trusted proxy integration. See the [authentication limits](../architecture/authentication.md#limits).

## TASK-004 verification

Five staff-only DRF operations list, create, and retrieve conversations and list and create their messages. The API uses explicit UUID lookups, validated status filters, stable page-number pagination, and strict JSON inputs. Nested routes authorize the parent and derive message ownership from the path. Agent messages are the only supported message creation operation. See the [API reference](../api/endpoints.md).

| Check | Command | Result |
| --- | --- | --- |
| Django system and database checks | `python manage.py check`, `python manage.py check_database` | Passed against the local PostgreSQL service. |
| Migration synchronization | `python manage.py makemigrations --check --dry-run` | Passed. No changes detected. |
| PostgreSQL API and regression suite | `python -m pytest -m postgres --ds=config.postgres_test_settings` | 174 passed. This includes 97 new API cases, 76 existing model cases, and 1 connectivity case. The reserved database was absent before and after the run. |
| Database-free regression suite | `python -m pytest` | 32 passed. The 174 PostgreSQL cases were skipped in this mode. |
| Backend quality and dependencies | `ruff check .`, `ruff format --check .`, `python -m pip check` | Passed. |
| Frontend regression | `npm.cmd run lint`, `npm.cmd run typecheck`, `npm.cmd run test:run`, `npm.cmd run build` | Passed on Node.js 25.2.1. Vitest passed 1 test. |

Verified on 2026-11-24 with the interim staff policy. TASK-005 subsequently replaced it with role and permission checks. Earlier task statuses are recorded in the roadmap.

## TASK-003 verification

The `support` app defines Customer, Conversation, Message, AIAnalysis, and DraftResponse. The initial migration adds five tables, model constraints, and five explicit query indexes. See the [support data model](../architecture/data-model.md) for relationships, deletion behavior, and validation boundaries.

| Check | Command | Result |
| --- | --- | --- |
| Django system and database checks | `python manage.py check`, `python manage.py check_database` | Passed on local PostgreSQL. |
| Migration generation and review | `python manage.py makemigrations support` and review of `support/migrations/0001_initial.py` | Generated successfully. The migration contains only table creation, indexes, and constraints. |
| Model and migration synchronization | `python manage.py makemigrations --check --dry-run` | Passed against reachable PostgreSQL. No changes detected. |
| Development migration | `python manage.py migrate` and `python manage.py showmigrations support` | Applied `support.0001_initial`. Verified five tables, primary and foreign keys, named constraints, and query indexes. A second `migrate` had nothing to apply and existing migration history was preserved. |
| Database-free backend suite | `python -m pytest` | 32 passed. The 77 PostgreSQL cases were skipped in this mode. |
| PostgreSQL suite | `python -m pytest -m postgres --ds=config.postgres_test_settings` | 77 passed, including 76 support cases and the existing connectivity case. Verified test database teardown. |
| Backend quality and dependencies | `ruff check .`, `ruff format --check .`, `python -m pip check` | Passed. |
| Frontend regression | `npm.cmd run lint`, `npm.cmd run typecheck`, `npm.cmd run test:run`, `npm.cmd run build` | Passed on Node.js 25.2.1. Vitest passed 1 test. |

Verified on 2026-11-24. Once PostgreSQL became reachable, all required TASK-003 checks passed. The development migration was additive. The only test change after the first PostgreSQL run was to check the pending-draft index predicate through PostgreSQL's catalog because Django's B-tree introspection omits that predicate. See the [migration guide](../development/setup.md#support-migrations) and [testing guide](../development/testing.md). Earlier task statuses are recorded in the roadmap.

The current schema holds one analysis per message. Email format, text length, and the analysis sender rule are checked at the model validation boundary. See the [support data model](../architecture/data-model.md#indexes-and-integrity).

## TASK-002 earlier verification attempt

Compose defines PostgreSQL 17.12 with a loopback port, a named volume, and a readiness check. Django uses validated PostgreSQL settings and provides `check_database`. PostgreSQL integration tests are opt-in and use a reserved test database.

| Check | Command | Result |
| --- | --- | --- |
| Compose configuration | `docker compose config --quiet`, `docker compose config --format json` | Passed. Verified the service, image, named volume, health check, role mapping, and default and custom loopback ports. A missing password was rejected. |
| Container startup and status | `docker compose up -d --wait db`, `docker compose ps` under an isolated Compose project name | Failed because the Docker Engine named pipe was unavailable. Container health and readiness remain unverified. |
| Bootstrap shell script | Git Bash `bash -n docker/postgres/10-create-app-role.sh` | Passed syntax validation. SQL execution awaits a running container. |
| Django checks | `.venv/Scripts/python.exe manage.py check` | Passed with PostgreSQL settings. Missing password and invalid port cases produced configuration errors. |
| Database connection | `.venv/Scripts/python.exe manage.py check_database` | Against an unused loopback port, returned exit 1 and a sanitized connection error. Successful connection and wrong-password behavior await PostgreSQL. |
| Migrations and persistence | `manage.py migrate`, `manage.py showmigrations`, Compose stop/start | Pending a running service. |
| Backend tests | `.venv/Scripts/python.exe -m pytest` | 32 passed, including 19 database configuration cases, 2 connectivity command cases, and 11 existing cases. The PostgreSQL integration test was skipped. |
| Backend quality | `.venv/Scripts/ruff.exe check .`, `.venv/Scripts/ruff.exe format --check .` | Passed. |
| Dependencies | `.venv/Scripts/python.exe -m pip check` and Psycopg/Django backend imports | Passed using the cached Psycopg 3.3.6 binary wheels. |
| Frontend regression | `npm.cmd run lint`, `npm.cmd run typecheck`, `npm.cmd run test:run`, `npm.cmd run build` | Passed on Node.js 25.2.1. Vitest passed 1 test. |

Docker CLI 29.6.2 and Compose 5.3.1 were available. Both the default and Docker Desktop Linux engine pipes were absent after attempting to start Desktop. A healthy service is needed to verify the bootstrap role, successful queries, framework migrations, the PostgreSQL integration test, and persistence after stop/start.

## TASK-002 follow-up verification (2026-11-30)

The earlier Docker-unavailable result above is historical and was superseded by an isolated verification after Docker became available. No Compose, database, model, or migration changes were necessary. Verification ran against a separate `task002-pg-persist-20261130` Compose project using PostgreSQL 17.12, its own named volume, synthetic credentials, and loopback port 55439. The existing AI Customer Support and Drawtrail services were not stopped or changed.

| Check | Command or procedure | Result |
| --- | --- | --- |
| Isolated service and volume | `docker compose -p task002-pg-persist-20261130 -f compose.yaml up -d --wait db`; inspect container/volume labels | Passed; PostgreSQL 17.12 became healthy with its separately labeled persistent volume. |
| Application role and invalid password | Psycopg query of current role and `pg_roles`; connect once with an intentionally wrong password | Passed; `task002_app` was not a superuser, had the intended `CREATEDB` capability for test database provisioning, and the invalid password was rejected. |
| Django connectivity and migrations | `manage.py check`; `manage.py check_database`; `manage.py migrate --noinput`; `manage.py makemigrations --check --dry-run` | Passed; existing migrations applied, query succeeded, and no model changes were detected. |
| Stop/start persistence | Commit a synthetic probe row; `docker compose stop db`; `start db`; wait healthy; query the exact row | Passed; identifier and contents matched the committed values. `check_database` succeeded after restart. |
| Container recreation persistence | `docker compose up -d --force-recreate --wait db`; verify container ID changed, volume label stayed the same, then query the row | Passed; the container was recreated, the same isolated volume was attached, and the exact row remained. Django connectivity succeeded. |
| Database-free backend tests | `python -m pytest -m "not postgres" -q --basetemp=.task-cache\\pytest-task002-dbfree -p no:cacheprovider` | 764 passed, 368 deselected. |
| PostgreSQL backend tests | `python -m pytest -m postgres --ds=config.postgres_test_settings -q --basetemp=.task-cache\\pytest-task002-postgres -p no:cacheprovider` | 368 passed, 764 deselected in 87.85 seconds. |
| Quality and dependency checks | `ruff check .`; `ruff format --check .`; `python -m pip check` | Passed; all checks passed, 176 Python files were already formatted, and no broken requirements were found. |
| Cleanup and existing services | Compose ownership-label check, `docker compose down` (without `-v`), then remove only the verified disposable volume; inspect existing Compose projects | Passed; only the disposable project and its volume were removed. Both pre-existing projects and their volumes remained present; their containers were healthy. |
| Pull-request CI | GitHub Actions run 46526381327 | Passed; all eight jobs succeeded, including PostgreSQL 17 tests. |
| Merge and post-merge check | GitHub PR #9 and main-branch CI | Pending merge and post-merge CI verification. |

All database and password values used for this test were synthetic and process-local; they were not logged or committed. No frontend files, support data, credentials, or database migrations were changed. No live LLM requests were made.

## TASK-001 historical verification (2026-11-23)

Reverified on 2026-11-23 using Windows, the existing Python 3.12.10 virtual environment, Node.js 25.2.1, and npm 11.6.4. Frontend checks ran on Node.js 25.2.1. The required Node.js 24 LTS runtime was unavailable in this session.

| Check | Command | Result |
| --- | --- | --- |
| Frontend install | `npm ci` | Successful in the developer's local run, with 456 packages installed. Used that installation for the checks below. |
| Frontend lint | `npm.cmd run lint` | Passed with zero warnings after naming the PostCSS configuration export. |
| Frontend types | `npm.cmd run typecheck` | Passed. |
| Frontend formatting | `npm.cmd run format:check` | Passed. |
| Frontend smoke test | `npm.cmd run test:run` | 1 passed. |
| Frontend production build | `npm.cmd run build` | Passed. The Turbopack root warning was absent. |
| Frontend development server | `node frontend/node_modules/next/dist/bin/next dev frontend --hostname 127.0.0.1 --port 3010` | Started from the repository root and returned HTTP 200 at `/` with the expected H1. The Turbopack root warning was absent. |
| Django system check | `.venv/Scripts/python.exe manage.py check` | Passed in local development without a supplied key. |
| Ruff lint | `.venv/Scripts/ruff.exe check .` | Passed. |
| Ruff formatting | `.venv/Scripts/ruff.exe format --check .` | Passed for 11 files. |
| Backend tests | `.venv/Scripts/python.exe -m pytest` | All 11 passed, including 8 signing-key cases. |

App commands run from their respective directories except for the development-server command shown from the repository root. The frontend lockfile retained the same SHA-256 hash.

## Frontend dependency audit

`npm audit --json` could not reach npm's advisory endpoint in this session (`EACCES`). The saved successful registry response from this project's local `npm audit`, npm's advisory cache, and `npm ls` identify one underlying advisory across seven moderate development-dependency entries. [GHSA-g3hv-75wg-m249 / CVE-2026-118764](https://github.com/advisories/GHSA-g3hv-75wg-m249)

All paths start at `eslint-config-next@16.4.6`. The TypeScript ESLint packages are locked at `8.64.0`. The paths below show where each reported package reaches the affected copy of minimatch.

| Reported package | Dependency path after `eslint-config-next` |
| --- | --- |
| `minimatch@10.2.6` | `typescript-eslint → typescript-estree → minimatch` |
| `@typescript-eslint/typescript-estree` | `typescript-eslint → typescript-estree → minimatch` |
| `@typescript-eslint/parser` | `typescript-eslint → parser → typescript-estree → minimatch` |
| `@typescript-eslint/utils` | `typescript-eslint → utils → typescript-estree → minimatch` |
| `@typescript-eslint/type-utils` | `typescript-eslint → eslint-plugin → type-utils → typescript-estree → minimatch` |
| `@typescript-eslint/eslint-plugin` | `typescript-eslint → eslint-plugin → type-utils → typescript-estree → minimatch` |
| `typescript-eslint` | `typescript-eslint → typescript-estree → minimatch` |

Minimatch `11.0.1` is the first patched release. TypeScript ESLint `8.73.0` adopts `minimatch@^11.0.1` and fits the Next.js lint config's existing `^8.56.0` range. Updating the TypeScript ESLint packages together is a same-major remediation. Forcing minimatch 11 into the old parser's `^10.2.2` range would cross a major-version boundary outside its declared compatibility. The candidate release was checked against package metadata. Its installation and audit still need verification. [TypeScript ESLint 8.73.0 parser dependency](https://github.com/typescript-eslint/typescript-eslint/blob/v8.73.0/packages/typescript-estree/package.json)

## TASK-001 follow-up before completion

- The following verification and remediation supersede the partial status recorded in the 2026-11-23 entry.

## TASK-001 verification update (2026-11-30)

TASK-001 is **Completed**. The project was verified from `fix/task-001-toolchain-dependencies`, based on `origin/main` at `78efddc315fec490b80f2f4dfa7d9949a727849e`. Frontend commands ran in a disposable Docker container using Node.js 24.22.3 and npm 11.19.1; the host's Node.js 25.2.1 installation was not changed. The Python environment was Python 3.12.10 in the existing Windows virtual environment. No paid LLM calls were made.

The fresh npm audit found one moderate advisory, GHSA-g3hv-75wg-m249, through `eslint-config-next@16.4.6 → typescript-eslint@8.64.0 → @typescript-eslint/typescript-estree@8.64.0 → minimatch@10.2.6`. `npm update typescript-eslint` updated the compatible TypeScript ESLint family to 8.74.0 and `minimatch` to 11.0.10. The lockfile was regenerated by npm, then a clean `npm ci` was verified on Node.js 24.22.3. The post-update audit reports zero vulnerabilities (0 low, moderate, high, or critical). No advisory suppressions, overrides, or audit-threshold changes were introduced.

| Check | Command or procedure | Result |
| --- | --- | --- |
| Runtime versions | Node container `node --version`; `npm --version` | Node.js v24.22.3; npm 11.19.1. Host Node.js 25.2.1 was not used for frontend verification. |
| Reproducible frontend install | `npm ci` in a clean Node 24.22.3 container | Passed; 460 packages installed from the lockfile. |
| Frontend lint | `npm run lint` | Passed. |
| Frontend formatting | `npm run format:check` | Passed. |
| Frontend typecheck | `npm run typecheck` | Passed. |
| Frontend tests | `npm run test:run` | 12 files and 96 tests passed. |
| Frontend production build | `npm run build` | Passed; Next.js generated all routes. |
| Development server | `npm run dev -- --hostname 0.0.0.0 --port 3000`, HTTP probe in Node container | Passed; `/` returned HTTP 200 with the expected support workspace title. |
| Production server | `npm run start -- --hostname 0.0.0.0 --port 3000`, HTTP probe after build | Passed; `/` returned HTTP 200. |
| Frontend audit | `npm audit --json` | Passed; 0 vulnerabilities across 561 resolved dependencies. |
| Backend dependencies | `.venv/Scripts/python.exe -m pip check` | Passed; no broken requirements. |
| Backend lint and format | `.venv/Scripts/ruff.exe check .`; `.venv/Scripts/ruff.exe format --check .` | Passed; 176 Python files already formatted. |
| Django and database | `manage.py check`; `manage.py check_database` | Passed; PostgreSQL connection and query succeeded. |
| Migration consistency | `manage.py makemigrations --check --dry-run` | Passed; no changes detected. |
| Database-free backend tests | `python -m pytest -m "not postgres" -q --basetemp=.task-cache/pytest-task001-dbfree -p no:cacheprovider` | 764 passed, 368 deselected. The first attempt encountered a Windows permission error in pytest's shared temp path; rerun with a project-local isolated temp directory passed. |
| PostgreSQL backend tests | `python -m pytest -m postgres --ds=config.postgres_test_settings -q --basetemp=.task-cache/pytest-task001-postgres -p no:cacheprovider` | 368 passed, 764 deselected. |
| Git hygiene | `git diff --check`; tracked-secret check; Markdown-link validation | Passed; no whitespace errors, tracked local `.env`, or broken local Markdown targets in the modified documentation. |

The CI workflow already pins Node.js 24.22.3. PR #8 run [46520983554](https://github.com/isazadesabuhi/ai-customer-support/actions/runs/46520983554) passed all eight jobs, including the Node 24 frontend and PostgreSQL 17 backend suites. The PR reported mergeable with a clean merge state. An independent reviewer inspected the current specification, diff, and status consistency and found no confirmed issues. The dependency update is lockfile-only; direct frontend dependencies and application code are unchanged.

ESLint 9.39.5 currently emits npm's deprecation warning. The installed Next.js React, import, and JSX accessibility plugins declare peer compatibility only through ESLint 9, while the ESLint 10 major is outside those ranges. The project therefore retains the supported current peer set rather than force an incompatible major; no vulnerable packages remain. Revisit ESLint 10 when the configured plugins publish compatible peer ranges.

### TASK-024 keyboard verification, 2026-12-29

All eight production-build Playwright tests passed on Windows. The same keyboard workflow exercised sign-in, filters, pagination, analysis, draft edit/save/discard/approval, and sign-out at desktop width, 320 CSS pixels, and native Chromium 200% zoom. The inbox filter, draft editor, and approval state fit the viewport at each setting. Desktop and 320px screenshots showed the focused editor and review buttons. The zoomed editor and approval screenshots were blank despite passing DOM, focus, and reflow assertions. Visual behavior at 200% remains unverified.

Seven axe scans returned zero violations and zero incomplete text-contrast nodes. Across 193 text samples the lowest ratio was 4.70:1. The demo control boundary minimum was 3.10:1 and the 3px focus outline measured 4.84:1. An independent review identified the blank captures and a retry test that used programmatic focus. The revised test reaches Retry by keyboard, activates it, and verifies that the conversation loads.

Frontend unit tests (141), lint, formatting, TypeScript, and the production build passed locally with Node 25.2.1. The browser suite used synthetic responses. Interactive visual checks, remaining rendered-state contrast samples, and audible announcements still need verification. Windows Narrator was installed but the desktop control bridge was unavailable. Status remains **Partially Completed**.

### TASK-024 support workflow follow-up, 2026-12-29

Reproduced both review findings on the current checkout. After approval, the pending-review prompt was still visible. Returning from a conversation opened on Open/page 2 reset the inbox to All/page 1. The inbox now uses the route query for its status, channel, ticket queue, and page. The analysis panel reports draft generation, and the draft panel reports the current review state. Independent review identified a same-route sidebar issue in the first fix. Browser coverage now includes returning via both links, activating the sidebar again, and refreshing. A manually entered malformed conversation ID still returns to the default inbox; the inbox only generates links for validated IDs.

A local Chromium run used the production Next.js build, the Django session/CSRF API, isolated PostgreSQL, fictional records, and the real queue worker with FakeLLMClient. A manager opened a ticket from Open/page 2, generated a draft, saved a revision, discarded a second edit, approved the saved wording, returned to the same filtered page, and signed out. Approval made one review POST. The database held the approved revision, one original customer message, zero outbound channel messages, and zero email deliveries.

Frontend lint, formatting, TypeScript, production build, 141 unit tests and nine Playwright tests passed. The targeted PostgreSQL fake-worker and review suite passed all 12 selected cases. Ruff lint and formatting passed for the changed backend test. TASK-024 remains **Partially Completed** pending hands-on inspection at actual 200% zoom and audible screen-reader verification.

Separate TASK-063 finding from the supplied local review: a privacy export reported completion 261 microseconds before creation. The export path takes its finish timestamp before the model supplies its creation timestamp. This follow-up did not modify privacy code.
