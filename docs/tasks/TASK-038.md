# TASK-038 — Authorized customer and order lookups

## Overview

| Item | Value |
| --- | --- |
| Phase | Phase 7 — Advanced Features |
| Priority | Next in roadmap order |
| Status | Partially Completed |
| Dependencies | PostgreSQL, Django authentication and sessions, and the existing Customer model |
| Related documents | [Authentication](../architecture/authentication.md), [support data model](../architecture/data-model.md), and [commercial delivery plan](commercial-delivery-plan.md) |

## Context and objective

Support conversations currently reference customer records for the staff workspace. A conversation association or supplied email does not verify who is asking for private data. Provide a server-side, read-only lookup service whose account and order scope comes from a verified customer account. This is the contract later customer-facing entry points and storefront adapters can use.

## Mandatory scope

- Resolve a customer's identity from a live Django session carrying a grant from trusted customer sign-in and an explicit account-to-customer link provisioned by an operator after verifying ownership through an authoritative source.
- Provide typed lookups for the linked customer and one exact order reference. Back order lookups with a provider-neutral interface and a PostgreSQL implementation. Enforce ownership before retrieving order facts and validate ownership again on the returned record.
- Return minimal facts or a uniform unavailable result so callers can offer a generic answer or human handoff. Preserve the existing staff and AI workflows.

## Optional improvements and follow-up

The public visitor and account-linking flows belong to TASK-047, chatbot answer composition to TASK-050, tenant isolation to TASK-040, storefront connectors to TASK-054 through TASK-056, and carrier tracking to TASK-073. This task adds no public routes, self-service linking, order mutations, model tool registration, or model requests.

## Functional requirements

| ID | Requirement |
| --- | --- |
| FR-01 | Resolve an authenticated, active customer account from a live database-backed Django session carrying a server-issued grant bound to the active customer link. Staff sign-in never issues this grant. Staff users, support role members, and superusers cannot use the customer lookup path. Guests, inactive users, expired sessions, and revoked or missing links receive no private facts. |
| FR-02 | Customer lookup takes no customer selector and returns only the linked customer's display name. Order lookup accepts one bounded exact reference and queries only within that linked customer. No submitted email, conversation ID, or order reference qualifies as identity proof. |
| FR-03 | Order sources receive the linked customer UUID and validated reference. Accept results only if both match, the status is supported, and its source time is timezone-aware. Return the reference, status, and source timestamp, with no addresses, payment details, identifiers for other accounts, or provider payloads. |
| FR-04 | Recheck the live account and link before returning an order result. Return `None` for invalid, unavailable, foreign, or unknown records, unavailable sources, malformed results, and access lost in flight. Direct logs and errors must exclude input, customer and order identifiers, and adapter payloads. |
| FR-05 | Leave all existing HTTP endpoints, CSRF rules, support roles, and worker prompt inputs compatible. Lookups perform no business writes or LLM calls. The default order source uses PostgreSQL. |

## Technical and data contracts

- `CustomerAccountLink` links one Django account to one Customer, with uniqueness on each side and an explicit active flag that defaults to false. Link provisioning is a trusted administrative data operation. A matching email or ordinary support access is insufficient to provision a link.
- Only a trusted customer sign-in flow calls `grant_customer_lookup_session(request)` after authenticating the account with Django. The grant belongs to the current session and exact link. A session from another sign-in flow or a session granted before relinking receives no facts.
- `SupportOrder` is a local reference record with a Customer foreign key, a case-sensitive reference unique per customer, a constrained status, and a timezone-aware source timestamp. References are 1–64 ASCII characters, starting with a letter or digit and followed by letters, digits, underscores, or hyphens. Statuses are `processing`, `shipped`, `delivered`, and `cancelled`. The time describes the supplied status and does not imply a current carrier reading or an ETA.
- `lookup_customer(request)` and `lookup_order(request, reference)` accept a Django request processed by server-side session middleware. A trusted application caller may inject an order source. An order source must scope its operation to the supplied owner, return a typed record, or raise the service's sanitized unavailable exception for expected provider failures. No application write permission is granted by this contract.
- Unauthorized and invalid lookups do not call the order source. An authorized result still requires a matching owner and reference even when an adapter violates its contract. Private values stay out of structured operational logging.

## Acceptance criteria

- [x] An explicitly linked, authenticated customer can read minimal own customer and order facts using the PostgreSQL implementation (FR-01–FR-03).
- [x] Invalid inputs, anonymous or staff sessions, inactive accounts, expired sessions, revoked links, and other customers' orders yield the same fallback. Cross-owner or malformed adapter records, outages, and revocation during lookup cannot publish private facts (FR-01–FR-04).
- [x] Database constraints reject duplicate links and duplicate order references for one customer. Existing customer and support data remain usable, and staff API, AI, and seed regressions pass (FR-05).
- [x] Required local verification and review are recorded, and developer documentation describes provisioning, the service contract, and its boundaries.

## Verification

Run the database-free backend suite, full isolated PostgreSQL suite, Ruff lint and format, Django system checks, migration drift and Markdown checks. Use synthetic customer accounts, Django sessions, and an injected fake adapter for failure cases. Test the default data source, same-reference orders owned by different customers, the identity and revocation paths, database constraints, and output minimization. Review the actual diff and tests after implementation. Run hosted CI before any merge.

Local implementation and review checks passed. Hosted CI remains pending before merge. See the [verification record](progress.md#task-038--authorized-customer-and-order-lookups).

## Documentation

Document the entry point, provisioning prerequisites, status and failure semantics, and data model. Record actual verification and review evidence in the progress tracker.
