# Commercial delivery plan

This planning document extends the [canonical roadmap](roadmap.md) without renumbering or changing TASK-001 through TASK-040. TASK-041 through TASK-065 are proposed implementation work and remain Not Started. The roadmap is authoritative for status. This document does not approve any runtime change, provider selection, real customer-data processing, paid API call, deployment or commercial claim. Use the [task specification workflow](README.md) to inspect code and dependencies and create a full task specification before implementing each item.

## Product direction

Build a modular customer support platform on the existing Next.js, Django and PostgreSQL foundation rather than a separate chatbot product. Keep the existing asynchronous analysis worker, structured outputs, verified context, draft checking and human review boundary. Distinguish the existing internal review workflow from future customer-facing delivery. The website widget is another communication channel feeding the same inbox; it is not a separate AI engine.

- AI support copilot: employees review and explicitly send grounded draft replies.
- Email automation: ingest, triage, assign and prepare drafts for real messages; external delivery has a separate authorization and delivery record.
- Embeddable chatbot: respond only within explicitly permitted topics and source boundaries; escalate uncertainty and sensitive requests; preserve human takeover and conversation history.
- Integrations: authorized read-only access to business facts by default; do not allow unrestricted external writes.

The existing [support data model](../architecture/data-model.md), [AI workflow](../architecture/ai-pipeline.md), and [API contract](../api/endpoints.md) remain the sources of truth for implemented behavior. Proposed interfaces and dependencies below must be specified against the actual code when selected.

## MVP and rollout gates

1. Finish or resolve required verification gaps in TASK-024, TASK-025 and TASK-032–TASK-034. Continue eligible non-blocked work according to the roadmap and repository instructions; do not mark unresolved verification complete.
2. Implement TASK-035–TASK-040 (knowledge ingestion, retrieval, grounded responses, authorized tools, quality measurements, and tenant boundaries). Verify isolation across database records, jobs, files, vectors, credentials, quotas, APIs and logs before any shared customer-facing system.
3. Deliver the internal email copilot (TASK-041–TASK-046). Use fake providers and isolated test data until external access is authorized and all relevant safeguards verified. The human review decision remains separate from sending; automation drafts by default.
4. Add and test the universal chatbot (TASK-047–TASK-053). Widget APIs and abuse/security controls must be designed and tested from the first public API task. Keep external exposure disabled until the security, privacy and production gates have passed. Only verified public-approved knowledge may be used for autonomous routine answers, with human handoff available and private customer data restricted to verified identity.
5. Choose integrations based on pilot needs. A controlled, unpaid technical demonstration with fictional data can run without billing or broad plugin distribution. The TASK-065 pilot follows the dependencies below and may use only completed, verified modules within its approved scope. Document and approve any change to roadmap execution order or pilot scope before implementation.
6. Before real-data processing, public customer-facing deployment, or a paid launch, complete relevant privacy, security, operations and verification gates (including TASK-063 and TASK-064), authorize the provider, hosting and cost boundaries, and verify recovery and rollback. Use a controlled pilot in TASK-065. No automatic financial, account-changing or destructive business operations are in this extension.

## Planning details

The dependency column lists planning prerequisites for each task (in addition to relevant existing platform and engineering requirements). The outcome column highlights the minimum behavior to refine into observable acceptance criteria; it is not a complete specification or verification result.

### Phase 8 — Customer Communication and Ticket Management

| Task | Planning dependencies | Scope | Expected verification outcome |
| --- | --- | --- | --- |
| TASK-041 — Introduce a unified communication channel architecture. | TASK-040 | Define tenant-scoped inbound and outbound message contracts, channel identity, external IDs, threading, delivery state and deduplication. Preserve existing message and draft-review APIs. | Existing workspace flows still work; replayed or unauthorized events cannot create duplicates or cross tenant boundaries. |
| TASK-042 — Implement conversation assignment, escalation, and resolution. | TASK-041 | Add authorized assignment and unassignment, escalation reasons, status transitions, team queues and an auditable history. | Concurrent or unauthorized changes are rejected or resolved predictably; agents can resolve and reopen eligible conversations. |
| TASK-043 — Implement incoming email integration. | TASK-041, TASK-042 | Start with one email provider, verified inbound events or authenticated connector, recipient mapping, safe parsing and threading. Bound or explicitly defer attachment processing. | Incoming mail creates a customer message once; retries, spoofed events, loops, malformed content and cross-tenant routing are tested. |
| TASK-044 — Implement outgoing email delivery and delivery tracking. | TASK-041, TASK-043 | Add explicit authorized send, durable delivery attempts, provider message IDs, retries and reconciliation. Draft approval must not itself send. | Only approved or authorized final human replies can be sent; ambiguous delivery is reconciled, and duplicate or unintended sends are prevented. |
| TASK-045 — Automatically analyze incoming customer messages. | TASK-043 | Reuse the persisted analysis queue, tenant quotas, safe worker identity and existing draft checker. Avoid analyzing outgoing, system or duplicate events. | A new eligible inbound message queues at most one active analysis; failure or quota exhaustion leaves an actionable inbox state. |
| TASK-046 — Implement configurable automation and human approval rules. | TASK-042, TASK-044, TASK-045 | Configure per-tenant rules for classification, routing, escalation and drafting. Default to human approval and explicit send; no autonomous external actions in this phase. | Rules are deterministic where possible, tested for precedence and safe fallback, and permission changes and decisions are audited. |

### Phase 9 — Embeddable Chatbot

| Task | Planning dependencies | Scope | Expected verification outcome |
| --- | --- | --- | --- |
| TASK-047 — Implement a public chatbot API and visitor sessions. | TASK-040, TASK-041, TASK-046 | Create tenant-bound, expiring visitor sessions with opaque credentials, safe message APIs and restricted reads. Separate unauthenticated visitors from staff sessions. | A visitor cannot read another session or tenant; invalid, expired or abusive requests are bounded and rejected. |
| TASK-048 — Build the embeddable JavaScript chatbot widget. | TASK-047 | Provide a universal script with an opaque public widget ID; isolate styling, avoid browser-visible secrets, and support mobile and keyboard interaction. | A sample external website loads the widget without exposing admin APIs; network errors and disabled widgets degrade gracefully. |
| TASK-049 — Implement chatbot appearance and behavior configuration. | TASK-047, TASK-048 | Allow authorized company administrators to set allowed origins, branding, language, welcome text, office hours, enablement and handoff settings. | A valid configuration appears only for its tenant; invalid configuration, unsafe markup and unauthorized updates fail safely. |
| TASK-050 — Implement RAG-powered chatbot responses. | TASK-035–TASK-038, TASK-046, TASK-047, TASK-049 | Reuse tenant-scoped retrieval and verified facts; distinguish public-approved knowledge from internal documents; answer only permitted routine topics; abstain or escalate otherwise. | Citations are grounded in allowed sources; unsupported, adversarial or sensitive requests cannot trigger direct actions or disclose restricted data. |
| TASK-051 — Implement real-time messaging and human takeover. | TASK-042, TASK-047–TASK-050 | Synchronize visitor and staff conversation history, handoff state and authorized human replies; disable conflicting bot replies during agent ownership. | A handoff is visible in the inbox and to the visitor; reconnects, simultaneous messages and agent takeover do not duplicate or race replies. |
| TASK-052 — Harden chatbot security, domain restrictions, and abuse prevention. | TASK-047–TASK-051 | Verify origin policy, token scoping, request budgets, injection defenses, output escaping, abuse controls and tenant and visitor isolation. Integrate threat tests from the start, not only here. | Adversarial and cross-tenant tests pass and public exposure is blocked until security, privacy and operational release gates pass. |
| TASK-053 — Build chatbot analytics. | TASK-039, TASK-050–TASK-052 | Record tenant-scoped conversation, containment, escalation, response time, quality and usage metrics without retaining unnecessary message data. | Metrics have documented definitions and denominators, distinguish missing data, and cannot reveal another tenant's events. |

### Phase 10 — Business Integrations

| Task | Planning dependencies | Scope | Expected verification outcome |
| --- | --- | --- | --- |
| TASK-054 — Build a reusable external integration framework. | TASK-038, TASK-041, TASK-043–TASK-044 | Refactor only proven connector similarities into a small adapter contract covering credential storage, scoped operations, health, retries and audit events. | A fake connector demonstrates secure configuration, failure handling and isolation; existing email and lookup behavior remains compatible. |
| TASK-055 — Implement a WooCommerce integration. | TASK-038, TASK-054 | Support authorized, read-only order and product lookup with explicit identity matching and tenant credentials; verify only necessary fields. | Wrong tenant/customer IDs are rejected; provider failures yield safe fallback; sandbox or mocked integration scenarios pass. |
| TASK-056 — Implement a Shopify integration. | TASK-038, TASK-054 | Add the same constrained order and product lookup capability with provider-specific auth, lifecycle and retry behavior. | Adapter contracts and identity, privacy, rate-limit and revocation tests pass; no write actions by default. |
| TASK-057 — Build a WordPress chatbot plugin. | TASK-048–TASK-049, TASK-052 | Provide a minimal plugin to configure and install the already existing universal widget; avoid duplicating its AI functionality. | Authorized site admins can enable and remove it; configuration is sanitized, no private keys are exposed, and the widget works on a test site. |
| TASK-058 — Implement CRM and helpdesk integrations. | TASK-054 | Choose one provider based on pilot requirements; support limited, documented contact or ticket synchronization and conflict handling. | OAuth or other authorization, object ownership, deduplication, revocation and sync failure are verified; no unsupported integrations are claimed. |
| TASK-059 — Implement integration webhooks and monitoring. | TASK-054, TASK-058 | Consolidate event verification, replay detection, retries, safe status and alerts for supported connector operations. | Signed events, invalid signatures, replays, outages and bounded recovery are covered; secrets and customer text are excluded from logs. |

### Phase 11 — Commercial Launch

| Task | Planning dependencies | Scope | Expected verification outcome |
| --- | --- | --- | --- |
| TASK-060 — Implement company registration and onboarding. | TASK-040, TASK-046, TASK-049 | Provide verified organization setup, member invites, minimal workspace configuration, and a test/demo mode; onboarding must not expose other tenants. | Invitation expiry, role assignment, tenant setup and onboarding failures are tested; a new company cannot access another company. |
| TASK-061 — Implement subscription plans and billing. | TASK-060 | Separate plan entitlements from payments. Use a provider-hosted test checkout, verified webhook state and explicit cancellation behavior. | Test-mode upgrade, cancellation, duplicate webhook, failed payment and entitlement changes pass; no live billing is activated without authorization. |
| TASK-062 — Track company-level AI usage and cost. | TASK-039, TASK-040, TASK-061 | Attribute reported token usage and configured estimates to tenants, preserve unknowns, enforce budgets and distinguish usage from accounting totals. | Aggregation and quota tests include concurrency, missing events and tenant isolation; estimates are labeled and reconcile where evidence exists. |
| TASK-063 — Implement data retention and privacy controls. | TASK-040, TASK-047, TASK-054, TASK-060 | Define approved data categories, retention/deletion/export policy and permissioned operations across messages, documents, embeddings, jobs and backups. Obtain client-specific privacy review before real data. | Deletion, export, retention, access, and audit behavior is verified and documented; privacy gates apply before any real-data pilot. |
| TASK-064 — Perform production security and performance audit. | TASK-024–TASK-029, TASK-032, TASK-040–TASK-053, TASK-059–TASK-063 | Review actual deployed architecture, security and AI evaluation, load, queue recovery, logs, backups and restoration; document remaining risks and required remediations. | Required tests and manual security, availability, recovery and release checks pass with recorded evidence; unresolved mandatory gates block release. |
| TASK-065 — Deploy a pilot for one customer and gather feedback. | TASK-063, TASK-064 | Use a separately authorized pilot environment and customer-approved scope. Start in assistant mode, set success metrics and rollback criteria, and collect feedback. | A controlled pilot has documented consent/authorization, baseline and measured outcomes, incident response and exit criteria. No unsupported commercial claims. |

## Shared non-negotiable safeguards

- Keep implementation status and verification evidence synchronized across the roadmap, each selected formal specification and the progress tracker.
- Reuse existing APIs and worker abstractions where appropriate; document intentionally changed contracts and migrations. Maintain tenant-scoped authorization and fail closed at external and public boundaries.
- Treat inbound content and retrieved documents as untrusted. Validate model outputs and tool arguments server-side; never trust a public widget ID as an authentication secret. Keep live provider credentials server-side.
- Prevent repeated processing and unintended outbound delivery using stable external identifiers, durable states, idempotency/reconciliation where supported, bounded retries and an auditable trail. Unknown provider delivery state must not be blindly retried.
- Use fake LLM and integration clients in automated tests; paid/live calls require explicit authorization. Validate accessibility, tenant isolation, malicious content, concurrency, failures and recovery as applicable.
- No production claim until actual evidence exists; document missing tests, manual checks and blockers in the [progress tracker](progress.md).
