# TASK-041 — Unified communication channels

## Overview

| Item | Value |
| --- | --- |
| Phase | Phase 8 — Customer Communication and Ticket Management |
| Status | Completed |
| Dependencies | [TASK-040](TASK-040.md) |
| Related documents | [Commercial delivery plan](commercial-delivery-plan.md), [Workspace architecture](../architecture/workspaces.md), [API reference](../api/endpoints.md) |

## Requirements

- Give conversations a channel with values `workspace`, `email` and `chat`. Existing records and staff-created conversations use `workspace`. Display the channel in the inbox and detail view and support a channel filter alongside the existing status filter.
- Store external thread identity in the selected workspace and namespace it by channel and receiving account. Keep account and external identifiers out of existing staff read payloads.
- Provide an internal inbound operation for a verified connector to record a customer message against an already scoped customer. Replays of the same event return the original message. Conflicting reuse of an identifier or thread fails with no partial writes. A concurrent repeat produces one message.
- Provide an internal outbound queue operation for an existing human agent message on an external channel. Replays reuse the same record. Persist a delivery state with space for the transport's final identifier. Existing draft approvals and staff message creation remain local.

## Contracts and boundaries

Inbox and conversation detail responses add `channel`. `GET /api/conversations/` accepts one optional channel code. Staff conversation and message creation bodies keep their existing contracts. The new internal operations use current workspace routing and PostgreSQL transactions. Tests use synthetic channel operations. Receiver authentication, signed events, remote delivery and public chat access belong to TASK-043, TASK-044 and TASK-047.

## Verification

- [x] Confirmed migration compatibility, inbox filtering, and existing message and draft behavior.
- [x] Tested thread scope, concurrent replay, rollback, and tenant isolation with synthetic events.
- [x] Local checks passed. See the [verification record](progress.md#task-041--unified-communication-channels).
