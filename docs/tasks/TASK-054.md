# TASK-054 — Build a reusable external integration framework

| Item | Value |
| --- | --- |
| Phase | Phase 10 — Business Integrations |
| Status | Completed |
| Dependencies | [TASK-038](TASK-038.md), [TASK-041](TASK-041.md), [TASK-043](TASK-043.md), [TASK-044](TASK-044.md) |
| Related documents | [Commercial delivery plan](commercial-delivery-plan.md), [workspace isolation](../architecture/workspaces.md), [API contracts](../api/endpoints.md) |

## Objective and current behavior

Give backend developers a small, testable contract for running an external operation in the correct workspace. The first consumer can be verified with a fake transport before a commerce provider is selected.

- In `backend/support/customer_lookup.py`, `lookup_order` resolves a verified customer, calls the injected `OrderSource`, validates ownership, reference, status and timestamp, then rechecks the grant before returning facts. The default source reads PostgreSQL.
- In `backend/support/outbound_email.py`, the worker reads the deployment's Postmark token, claims a delivery, checks current approval and mailbox state, and calls the transport. A rate limit may requeue the delivery. An ambiguous send becomes uncertain. Only the worker owns delivery retries.
- Inbound webhook authentication and event deduplication belong to the existing email channel. These are separate from initiating an outbound connector operation.

## Internal contract and acceptance criteria

| ID | Required behavior | Observable acceptance criterion |
| --- | --- | --- |
| FR-01 | Resolve an enabled connector binding and its server-controlled credential reference within the active workspace. Resolve the secret only when needed. | Two workspaces using the same connector and external reference receive their own configured results. Missing, disabled, revoked or mismatched bindings fail closed before transport. Arbitrary secret names from request data cannot select credentials. |
| FR-02 | Expose narrowly typed adapter operations. Keep authorization and result validation in the owning service. | An injected fake exercises a read through the real lookup entry point. Wrong customer, wrong reference, malformed data or revocation during the call returns no private facts. Existing callers can still use the current order source and PostgreSQL default. |
| FR-03 | Report connector health with bounded, read-only work and a small set of documented outcomes. Distinguish missing configuration from a failed provider check. | Tests cover configured and reachable, unconfigured, and unavailable states. A failed health check sends no email, changes no order, and reveals no secret or provider response body. |
| FR-04 | Bound provider calls and retries. Classify transient, permanent and uncertain outcomes. Document which layer owns retries for each operation. | A retryable fake read succeeds on a later attempt or stops at its limit. Invalid credentials and invalid results do not trigger retries. A send with unknown delivery outcome is never automatically repeated by the framework. |
| FR-05 | Emit allowlisted audit events for connector operation outcomes. Use the existing logging conventions. | Tests capture success and failure events and verify workspace attribution, operation, outcome and attempt information. Credentials, customer identifiers, message contents, provider bodies and raw exception text are absent. |
| FR-06 | Reuse the contract in existing backend code where behavior is genuinely shared. Preserve public API responses, webhook authentication, delivery state transitions and workspace routing. | Existing lookup, inbound email, outbound email and isolation regressions pass. Document the production call sites that use the shared code and the behavior retained in each adapter. |

## Implementation boundaries

The adapter contract is internal Python code. Scope comes from the established workspace context. A connector credential authorizes a provider call only after the application has established access to the requested operation and object. Preserve the existing Postmark deployment setting and the current behavior when its token is absent. New provider bindings must never inherit another workspace's credentials as a fallback.

Keep typed lookup results and delivery outcomes in their existing domains. A universal payload format, connector management UI, public health endpoint, real provider credentials, schema migration and new dependencies are not prerequisites. Document any necessary persistence change and cover compatibility with existing data.

WooCommerce, Shopify, CRM synchronization and webhook monitoring remain separate roadmap tasks. No live provider request or deployment is needed for acceptance.

## Verification gates

Run from `backend/` with the project environment and synthetic data.

1. Add focused fake-adapter tests for FR-01 through FR-05, including two workspace bindings, revoked access, exhausted retries, a malformed response and secret redaction. Assert transport call counts and outcomes. Exercise failure paths without network access or real sleeps.
2. Run `python -m pytest -m "not postgres"` and the new PostgreSQL integration cases against the isolated project test databases.
3. Run `python -m pytest -m postgres --ds=config.postgres_test_settings support/tests/test_customer_lookup.py support/tests/test_inbound_email.py support/tests/test_outbound_email.py support/tests/test_workspace_isolation.py`. Verify duplicate inbound events, ambiguous outbound results, concurrent claims and late authorization changes against existing expectations.
4. Run `python -m ruff check .` and `python -m ruff format --check .`. Document how to implement a scoped adapter, supply a credential reference, interpret health and assign retry ownership.
5. Record actual verification results and independent review findings in the [progress tracker](progress.md) before marking implementation complete.

The [verification record](progress.md#task-054--workspace-order-connectors) covers the fake adapter, authorization and CI gates. The [adapter guide](../architecture/authentication.md#configure-a-workspace-order-adapter) describes workspace configuration, health and retry ownership.
