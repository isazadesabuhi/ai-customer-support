# TASK-061 — Subscription plans and billing

| Item | Value |
| --- | --- |
| Phase | Phase 11 — Commercial Launch |
| Status | Partially Completed |
| Dependency | [TASK-060 — Company registration and onboarding](TASK-060.md), completed on the onboarding branch |
| Related contracts | [Workspace isolation](../architecture/workspaces.md), [staff authentication](../architecture/authentication.md), [commercial delivery plan](commercial-delivery-plan.md) |

## Objective

A manager of an activated company can upgrade through a provider-hosted test checkout, see the plan that currently applies, and cancel the subscription. The application enforces the company's effective entitlements on the server. A browser redirect or checkout success screen alone cannot grant access.

## Product decisions

Use Stripe test mode. Starter includes 3 active staff seats and Team includes 10. Count managers, agents and superusers once each. Check capacity when issuing and redeeming invitations; pending invitations do not reserve seats. Over-limit workspaces retain existing accounts and sign-in. A verified active subscription with a paid current invoice grants Team through its period end. A failed renewal returns the company to Starter until payment recovers. Cancellation is at period end. Keep the recurring price in the Stripe test catalog and enable billing explicitly for each activated company.

## Mandatory behavior

| Operation | Contract |
| --- | --- |
| View billing | An authorized manager or superuser sees the effective plan, subscription status, entitlement and any scheduled cancellation date for the active organization on the current workspace host. |
| Start checkout | A CSRF-protected staff request may select an allowed plan. The server chooses its configured test price, customer binding and return destination. Repeated clicks and ambiguous provider responses must not create parallel subscriptions. A hosted checkout handles payment details. |
| Confirm changes | Verify provider notifications using the provider's supported mechanism. Bind each notification to the configured test environment, local customer and subscription. Validate current provider state before applying changes. A replay, stale event, invalid signature, unknown price or cross-workspace delivery must not grant access or apply the same change twice. |
| Apply entitlements | Maintain a plan-to-entitlement policy separate from payment transport. Check it at the real protected operation. An unsuccessful initial payment grants no upgrade. Document how failed renewals and recovery affect access. Preserve company records, staff sign-in and the ability to manage billing after downgrade. |
| Cancel | Confirm the intended cancellation timing to the manager before submission. For end-of-period cancellation, retain paid access through the verified paid-through date, then enforce the base entitlement. Repeated cancellation requests must be safe. A provider outage must not be reported as a confirmed cancellation. |
| Operate in test mode | Reject live credentials or live-mode provider objects. Keep credentials, webhook signing material, payment details and hosted-session URLs out of logs. Ordinary automated tests use fake transports and synthetic organizations. |

## Verification gates

1. Exercise upgrade, pending checkout, failed payment, recovery, cancellation and entitlement enforcement. Cover duplicate notifications, reordered events, concurrent submissions and recovery from an uncertain provider response.
2. Verify manager permissions, CSRF, workspace isolation and unchanged legacy access using the repository's isolated PostgreSQL databases. A caller-supplied company identifier must never select the workspace database.
3. Exercise the billing UI with mocked APIs. Verify loading, actionable failure, pending and confirmed states. Run the applicable Django checks, migration drift check, Ruff, frontend tests, lint, formatting, TypeScript and production build.
4. Verify the selected provider's hosted test checkout and signed test notification with synthetic data. Record sandbox evidence separately from mocked results. Keep the task open if sandbox access prevents this gate.
5. Document configuration, provider identifiers, entitlement mapping, cancellation and recovery procedures. Record independent review and actual verification evidence before marking implementation complete.

## Exclusions

Live charges, production credentials, tax and invoicing policy, production deployment and the AI usage/cost ledger are outside this task. Usage and cost tracking belongs to TASK-062.

## Verification result

Implementation, local checks and independent review are complete. Gate 4 remains open pending configured Stripe sandbox access and a signed delivery from that sandbox. See the [verification record](progress.md#task-061--subscription-plans-and-billing) and [operator procedure](../architecture/billing.md).
