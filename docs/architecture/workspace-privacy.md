# Workspace privacy operations

Each workspace database has its own policy and operation history. Before enabling these operations on real data, obtain client approval for the field allowlist, retention durations, exceptions, accountable staff, external processors and backup horizon. No policy is installed by the migration. Configure only the intended standalone database.

## Staff workflow

Grant `support.export_customer_data` or `support.erase_privacy_data` explicitly to an authorized support user. Ordinary agent and manager provisioning grants neither. An active superuser retains Django's standard access. The staff member verifies the requester and records authorization and subject scope in the organization's restricted case system. Supply its opaque UUID to the API. An email address, customer name or possession of a visitor token is insufficient. Verify document ownership and removal authority separately for a document case.

All paths start at `/api/privacy/`. Requests use the existing workspace host, Django session and CSRF header. Responses are private and non-cacheable.

| Method and suffix | Input | Result |
| --- | --- | --- |
| POST `customers/{uuid}/export/` | JSON with `case_id` and `identity_verified: true` | Version 1 JSON export, UTC snapshot, category counts, omissions and operation ID. The server stores only the operation metadata. |
| POST `customers/{uuid}/erasure/` or `documents/{uuid}/erasure/` | Same approved-case input | 201 with an opaque preview ID, policy version, affected row counts and areas for separate review. |
| GET `operations/{uuid}/` | Session of the initiating actor with the applicable current permission | Operation metadata. To retrieve customer data again, submit a fresh authorized export. |
| POST `operations/{uuid}/` | `{"confirm": true}` | Executes a matching preview within one hour. Repeating a successful confirmation returns the recorded outcome. |

Exports include local profile and order facts, attributable received or sent channel messages, and customer feedback. A private reply addressed to the subject can live in a visitor conversation. Other content in that conversation does not acquire verified ownership retroactively. Staff-only notes, uncertain deliveries, drafts, shared documents, credentials and provider payloads are omitted. Escalate mixed-source content for manual review. Online export limits are 10,000 rows per category and 8 MB across encoded rows. Online erasure previews have a 32 MB scope limit. Oversized operations fail without returning a partial artifact.

The database transaction covers scope verification, erasure, audit and recovery evidence. Changed content, expired previews, policy changes, held targets, mixed identities and active workers or uncertain deliveries can yield 409. Reconcile outstanding work and obtain a fresh preview where necessary. A transient database failure can yield 503. Check the original operation before retrying after an uncertain response.

Customer erasure removes owned conversations, messages, drafts, orders, feedback, links, sessions and related jobs. It retains de-linked usage counts and prevents an old inbound email from recreating the message on webhook replay. The replay guard stores a fingerprint of mailbox and upstream event ID, scoped to this database. Keep it while upstream retries remain possible. Deleting a document removes its stored source, passages and embeddings. Review previously generated text and already delivered copies separately. A `local_completed` outcome covers the database scope. The original account, expired session metadata, other people's shared material, existing deliveries, logs and external processor records may require further disposition.

## External order connector inventory

| Item | Location and disposition |
| --- | --- |
| Binding and credentials | The workspace alias and adapter live in server settings. The credential lives in the backend process environment. These are workspace configuration and survive individual customer erasure. |
| Lookup requests | An authorized call sends the verified customer UUID and exact order reference to the configured provider. A transient failure permits one repeat. The framework has no persistent retry queue or request cache. |
| Results and operational events | The connector returns order facts in memory. It creates no local order row. Connector events contain the workspace alias, operation, outcome and attempt. They contain no order reference, customer UUID, token or response body. Apply the operator's log retention policy to these events. |
| Export and erasure | The export includes local order rows. The manifest lists `external_order_connector_records` among omissions. Customer erasure deletes the local customer link and prevents subsequent authorized reads through the old session. The same category appears in the customer erasure review list, including when a former binding has been removed. |

For each applicable case, use the workspace's provider history to identify external order records, access logs and retention obligations. Record the processor's action or applicable exception in the restricted case system. A completed local erasure does not establish a provider's disposition. Review any adapter-specific storage when enabling a new provider.

## Operator policy and retention

From `backend/`, run `python manage.py workspace_privacy configure --version 1 --owner CASE-OWNER` with the approved settings. Each subsequent change must use the next version. Supply the entire policy on every revision. Omitted durations disable the corresponding expiry rule. Use repeatable `--except-customer UUID` and `--except-document UUID` arguments for holds. Policy revisions record the owner, time, durations and exception counts. Keep the approved exception list in the restricted case system.

| Option | UTC age anchor and action |
| --- | --- |
| `--expired-proof-days` | Clear digest, link and expiry from expired chat verification proofs. The session itself remains available under its normal lease. |
| `--expired-invitation-days` | Remove expired, unanswered feedback invitations. Submitted feedback remains with the subject. |
| `--closed-customer-days` | Consider customer profiles whose last profile update, conversation update, message, order status and feedback submission are old enough. Preserve any profile with a nonclosed ticket or active account link. Cases with live workers, mixed identities or uncertain deliveries require review. |
| `--withdrawn-document-days` | Erase withdrawn documents whose last update is old enough, including derived passages and embeddings. |
| `--operation-days` | Expire restricted operation metadata by creation time. Keep it long enough for confirmation, follow-up, and requester accountability. |
| `--recovery-days` | Expire restricted recovery records by erasure time. Set this only after defining the longest restorable backup lifetime, copy lag and restore margin. |

Run `workspace_privacy preview-retention --version N --as-of UTC_TIMESTAMP` before scheduling `apply-retention` with the same arguments and `--actor OPERATOR_REFERENCE`. Use a timezone-aware timestamp at or before now. The comparison includes equality at the cutoff. The report lists policy exceptions, review-required cases and eligible batch sizes for content categories. Each transaction processes at most ten customers and ten documents plus 100 rows per housekeeping category. Use the returned `next_after` with `--customer-after` or `--document-after` to continue a content scan, including past a case requiring manual review. Retention stays disabled until an operator configures and schedules it. Each successful execution writes counts in the workspace audit.

## Recovery before reopening a restored database

1. Retain the application's signing key under the approved recovery controls. After configuring the workspace, take a synthetic backup and copy erasure receipts independently of that database's backup cycle. Use `workspace_privacy save-receipts FILE` with a new filename in an encrypted, access-controlled directory. The file is signed and contains sensitive target IDs. Configure owner-only ACLs on Windows. Apply the approved backup lifecycle to superseded files.
2. Before the final receipt export, pause writes, erasures and workers. Confirm all preceding operations have committed, save and protect the final file, and record its cutoff outside the database. A stale but validly signed file is insufficient for release. If the source was lost, reconcile the last independently retained receipts with the case system.
3. Restore the database into isolation with outbound transports, workers and user access disabled. Run `workspace_privacy replay-receipts FILE --isolated-restore` against the restored workspace. Check the signed workspace identity, reported cutoff and counts. Keep the environment isolated if a mixed identity, unresolved job or other error prevents reconciliation. A backup predating policy initialization requires operator-led identity verification and reconciliation.
4. Reapply the current approved retention policy and expired credentials. Verify the affected profile, chat transcript and keyword/semantic retrieval boundaries, an unaffected customer, and durable recovery records before restoring access. Infrastructure logs, provider copies and backup expiry need separate operator evidence.

The receipt writer stages the file in the destination directory and publishes the requested name after the file has been flushed and synced. Existing destinations are preserved. On POSIX, the destination filesystem must support hard links. An interrupted process can leave a restricted `.receipt-*` staging file. Retry the export to a fresh filename and include abandoned staging files in the directory's cleanup policy.
