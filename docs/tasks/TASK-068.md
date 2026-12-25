# TASK-068 — Customer profiles and conversation history

## Overview

| Item | Value |
| --- | --- |
| Phase | Phase 7 — Advanced Features |
| Status | Completed |
| Dependencies | Completed TASK-003 through TASK-005, TASK-020 through TASK-021, and TASK-040 |
| Related documents | [Commercial delivery plan](commercial-delivery-plan.md), [Support data model](../architecture/data-model.md), [API reference](../api/endpoints.md) |

## Objective

Support staff can find, create and update customer contact profiles and open their existing conversations. A profile identifies any existing workspace account reference without granting or changing verified customer access.

## Requirements

| ID | Behavior |
| --- | --- |
| FR-01 | List customer profiles with bounded, case-insensitive name or email search and stable pagination. Provide a searchable customer directory and separate profile view. |
| FR-02 | Accept a name and a valid email address on create. Trim both fields and lowercase email. Keep the existing case-insensitive uniqueness rule under concurrent requests. |
| FR-03 | Update name, email or both using the last observed `updated_at` as `expected_updated_at`. Reject stale writes and preserve both fields if an update fails. |
| FR-04 | Show a read-only workspace account reference and active flag when a link exists. Show a paginated, newest-first conversation history to staff with conversation access and link to the existing detail pages. |
| FR-05 | Require existing support session, workspace routing, private cache headers and CSRF on writes. Grant profile read, create and change permissions through role provisioning. The directory, profile and history policies are enforced by the API. |

## Contracts and failure behavior

| Operation | Contract |
| --- | --- |
| `GET /api/customers/` | Paginated profiles ordered by name and UUID. Optional `q` matches name or email, up to 254 characters. |
| `POST /api/customers/` | Accept exactly `name` and `email`. Return the new profile with `201`. |
| `GET /api/customers/{id}/` | Return `id`, `name`, `email`, `created_at`, `updated_at` and a nullable `account_reference` with `id` and `is_active`. The ID refers to the internal link record. |
| `PATCH /api/customers/{id}/` | Accept only `expected_updated_at` and at least one editable field. Return the updated profile. |
| `GET /api/customers/{id}/conversations/` | Require both customer and conversation read grants. Return the existing paginated conversation representation scoped to the customer. |

Reject invalid data with `400`, missing grants or CSRF with `403`, and unavailable workspace records with `404`. Return `409` with `duplicate_email` or `stale_profile` on write conflicts. The database uniqueness constraint and workspace transaction enforce the write rules. Profile contact edits do not create or alter identity links. Account logins, custom profile fields, deletion, and export are outside scope.

## Verification

- [x] API tests cover scope, permissions, CSRF, invalid input, case-insensitive deduplication, stale and concurrent writes, linked profiles and paginated history.
- [x] Frontend tests cover navigation, search, editing and recoverable conflicts. Chrome verified the local staff interface.
- [x] Backend and frontend regressions, checks, and production build passed. Role provisioning and [verification evidence](progress.md#task-068--customer-profiles-and-conversation-history) are documented.
