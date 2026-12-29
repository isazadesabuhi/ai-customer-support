# Workspace billing in Stripe test mode

Billing is optional for each activated organization. A workspace without a billing account continues using existing access rules. The policy in `backend/accounts/entitlements.py` sets Starter to 3 active staff accounts and Team to 10. An account with multiple support roles consumes one seat. Invitations do not reserve seats. Issuance and redemption both check current capacity. At or over the limit, existing members retain access and managers retain billing controls.

## Enable a synthetic workspace

1. Apply the Django migrations and activate a test organization through [onboarding](workspaces.md#register-a-company-and-invite-staff).
2. In a Stripe sandbox create a recurring Team price and configure a test webhook destination on the company's API host at `/api/auth/billing/webhook/`. Subscribe to `checkout.session.completed`, `checkout.session.expired`, `customer.subscription.updated`, `customer.subscription.deleted`, `invoice.paid` and `invoice.payment_failed`.
3. Inject `STRIPE_TEST_SECRET_KEY` (an `sk_test_` key), `STRIPE_TEST_TEAM_PRICE` and `STRIPE_TEST_WEBHOOK_SECRET` into the standalone backend environment. In the shared API process supply a separate signing secret for each database alias, for example `STRIPE_TEST_WEBHOOK_SECRET_WORKSPACE_ALPHA`. Shared routing uses the verified request host to select that alias. Inject these alias-specific variables into the shared process explicitly. A local Stripe CLI listener has its own signing secret.
4. In the company's standalone environment run `python manage.py enable_test_billing --origin https://alpha.support.example`. Use the actual trusted frontend origin or a loopback development origin. The command opts that database into seat enforcement and fixes the checkout return origin. Repeating it preserves the subscription state.
5. Sign in as a manager and open **Workspace billing**. Run checkout using Stripe test payment details. The return page reads the local state. If payment is still pending, use **Refresh billing status**. Only verified provider state can grant Team. No real payment method or production key is required. [Stripe hosted checkout](https://docs.stripe.com/api/checkout/sessions/create)

## Entitlement and recovery

The backend pins the Stripe API version. A completed Checkout Session must match the workspace's persisted attempt, customer and subscription. The subscription must have the configured Team price with quantity one, active status, and a paid latest invoice for the same test customer. Team access expires at the verified period end. If a renewal fails, the workspace returns to Starter. A verified successful recovery restores Team. End-of-period cancellation retains paid access through the earlier of the paid-through and cancellation dates. The UI shows the verified cancellation date. [Stripe subscription cancellation](https://docs.stripe.com/billing/subscriptions/cancel)

Stripe notifications are checked against the raw request body, endpoint secret and timestamp. Handling takes a workspace billing row lock, reads the current Stripe objects and records the event ID in the same transaction. Outdated or repeated events cannot roll back newer provider state. A failed provider read leaves the last verified snapshot in place, bounded by its expiry. Retry delivery or refresh from the billing page after connectivity returns. [Stripe webhook guidance](https://docs.stripe.com/webhooks/signature)

A checkout attempt is committed before the provider call. Within 23 hours, retrying reuses the same idempotency key. A known open session can be resumed. After a confirmed expired session, start checkout again. For an older ambiguous attempt with no stored session ID, inspect the Stripe sandbox request logs and sessions for its UUID (the `BillingAccount.attempt` value, sent as the idempotency key and client reference). Reconcile a verified match with the original enable command plus `--recover-session cs_test_...`. If the attempt is at least 48 hours old and a sandbox operator has confirmed there is no matching session or subscription, use `--confirm-no-session-for-attempt UUID` to allow a fresh checkout. Never clear a pending attempt merely because the response or webhook is late. [Stripe idempotent requests](https://docs.stripe.com/api/idempotent_requests)

## API and verification

- `GET /api/auth/billing/` returns the effective plan, seat limit and usage, subscription state, paid-through date, cancellation date, and available actions. An activated, opted-in workspace and a manager or superuser session are required.
- `POST /api/auth/billing/` uses the ordinary Django CSRF cookie/header and an `action` of `checkout`, `refresh` or `cancel`. Checkout returns a Stripe test checkout URL for an open session. Other successful operations return the verified summary. Unavailable provider state returns 503; an incompatible workspace state returns 409. Agents cannot change plans or choose prices, customer IDs or return URLs.
- The verification gate requires completing a hosted test checkout, observing a signed webhook, checking Team access, confirming end-of-period cancellation and exercising a test payment failure. Record sanitized status and dates. Keep credentials, complete session URLs, payment details and webhook payloads out of evidence.

## Company AI usage

The [daily manager report](../api/endpoints.md#company-ai-usage) works with the workspace session even when Stripe billing is disabled. Costs are internal USD estimates. Stripe invoices and provider charges have separate sources of record.

Run the following commands from `backend/` with the target company's standalone settings. The limit accepts a nonnegative integer, including zero, or `default` to restore the deployment ceiling. Configure prices using the provider and model identifiers returned by the adapter. When the provider omits its model, the attempt uses the requested model. Replace the sample date with a future UTC date and the illustrative rates with the agreed rates.

```text
python manage.py configure_ai_usage limit 100000
python manage.py configure_ai_usage limit default
python manage.py configure_ai_usage price openai example-model 2027-01-01 2.000000 8.000000
```

Prices are USD per million input and output tokens, respectively. Each entry takes effect at midnight UTC and ends when the next entry for that provider/model takes effect. The command accepts future dates only and rejects duplicate starts, invalid rates and shared-process settings. Missing rates or counts leave the corresponding cost unknown. A priced subtotal may cover only some calls or only one direction. For example, 1,000 input tokens at USD 2 per million plus 500 output tokens at USD 8 per million yields USD 0.006.

The admission transaction reserves worst-case output including configured retries. The effective limit is the smaller of the deployment ceiling and the workspace override. Existing analysis request and user limits and chatbot abuse limits still apply. Reservations reset by UTC date and persist after timeouts, worker interruptions and short responses. A queued chatbot message can still receive an order lookup or a fixed fallback when AI capacity is exhausted. An idempotent replay reuses the admission. Changing the limit affects subsequent admissions and preserves earlier reservations.

Apply migrations to each workspace and restart its workers. Drain old workers before the migration for continuous attempt-level coverage. Older analysis jobs retain their recorded stage totals where available. Prior summary and chatbot calls lack attempt-level evidence, and earlier analysis stages cannot reveal every transport retry. An upgraded worker processing an older queued chat reply checks capacity before calling a model. An attempt opened before a crash remains visible with unknown counts. A later observed completion belongs to its UTC completion date. Do not recover missing counts by issuing another provider request.
