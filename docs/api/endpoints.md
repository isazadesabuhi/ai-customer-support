# API endpoints

The [workspace privacy API](../architecture/workspace-privacy.md#staff-workflow) provides permissioned customer export, scoped erasure previews, confirmation and operation status.

The [billing API](../architecture/billing.md#api-and-verification) provides workspace-scoped test checkout, subscription status, cancellation and signed Stripe notifications.

The staff API uses Django session cookies. Authenticated writes require the CSRF cookie and `X-CSRFToken` header. Responses include private and no-store cache directives. See the [local API setup](../development/setup.md#inspect-the-api-locally) and [authentication architecture](../architecture/authentication.md).

## Obtain a CSRF token

`GET /api/auth/csrf/` is public and takes no request body or CSRF header. It returns `200`, sets or refreshes the HttpOnly `csrftoken` cookie, and leaves the authentication session alone. The JSON response is `{"csrfToken":"<Django-generated masked token>"}`. Retain the cookie and send this token as `X-CSRFToken` on POST requests.

## Log in

`POST /api/auth/login/` is public and requires a valid CSRF cookie and matching `X-CSRFToken` header. The JSON body must contain exactly `username` and `password` strings. Example values below are illustrative.

```json
{"username":"support_agent","password":"example-only"}
```

An eligible account receives `200`, a `sessionid` cookie, a rotated CSRF cookie, and the following user summary. Fetch `/api/auth/csrf/` again before the next write.

```json
{"id":12,"username":"support_agent","role":"support_agent","is_authenticated":true}
```

- `400` for invalid input or rejected credentials. Incorrect credentials, inactive accounts, and accounts lacking a support role all receive `{"detail":"Invalid credentials or insufficient account access."}` for well-formed credential submissions.
- `403` for missing or invalid CSRF proof.
- `429` with `Retry-After` in seconds after ten CSRF-valid login submissions within one 60-second window from the same direct peer.

## Read the current user

`GET /api/auth/me/` takes no body or CSRF header. Send the session cookie. An active Support Agent, Support Manager, or superuser receives `200` with the current role and effective support permission codes. No new authentication cookie is issued. Anonymous, expired, and unassigned sessions receive `403`.

The browser includes the session cookie with cross-origin requests using `credentials: 'include'`. The frontend obtains CSRF tokens from the bootstrap route and sends the masked value in `X-CSRFToken` for login and logout.

```json
{
  "id": 12,
  "username": "support_agent",
  "role": "support_agent",
  "permissions": [
    "support.view_conversation",
    "support.add_conversation",
    "support.view_message",
    "support.add_message",
    "support.add_aianalysis",
    "support.view_aianalysis",
    "support.add_draftresponse",
    "support.view_draftresponse",
    "support.change_draftresponse"
  ]
}
```

`role` is one of `support_agent`, `support_manager`, or `superuser`. Manager takes precedence when both support groups are present.

## Log out

`POST /api/auth/logout/` requires any active authenticated session and valid CSRF cookie and header. There is no request body. Success returns `204` with an empty body, deletes the server-side session, and clears `sessionid`. Anonymous sessions and failed CSRF checks receive `403`. An authenticated GET receives `405`.

## Support endpoint authorization

Each support operation requires an active user in a support group or an active superuser, plus the listed permissions. Missing authentication or authorization returns HTTP 403. Detail and message routes check access to the conversation. Authorization precedes UUID resolution. In shared mode, the API resolves the company database from the request hostname before authentication. See the [workspace configuration](../architecture/workspaces.md).

| Method and path | Permission |
| --- | --- |
| `GET /api/customers/` and `GET /api/customers/{id}/` | `support.view_customer` |
| `POST /api/customers/` | `support.view_customer` and `support.add_customer` |
| `PATCH /api/customers/{id}/` | `support.view_customer` and `support.change_customer` |
| `GET /api/customers/{id}/conversations/` | `support.view_customer` and `support.view_conversation` |
| `GET /api/conversations/` | `support.view_conversation` |
| `POST /api/conversations/` | `support.add_conversation` |
| `GET /api/conversations/{id}/` | `support.view_conversation` |
| `GET /api/conversations/{id}/workflow/` and `GET .../workflow/events/` | `support.view_conversation` |
| `PATCH /api/conversations/{id}/workflow/` | `support.view_conversation` and `support.change_conversation` |
| `GET /api/conversations/{id}/messages/` | `support.view_conversation` and `support.view_message` |
| `POST /api/conversations/{id}/messages/` | `support.view_conversation` and `support.add_message` |
| `GET /api/conversations/{id}/summary/` | `support.view_conversation`, `support.view_message`, and `support.view_conversationsummary` |
| `POST /api/conversations/{id}/summary/` | The summary read grants plus `support.change_conversationsummary` |
| `POST /api/conversations/{id}/messages/{message_id}/analysis/` | `support.view_conversation`, `support.view_message`, `support.add_aianalysis`, `support.view_aianalysis`, `support.add_draftresponse`, and `support.view_draftresponse` |
| `GET /api/conversations/{id}/messages/{message_id}/analysis/jobs/{job_id}/` | `support.view_conversation`, `support.view_message`, `support.view_aianalysis`, and `support.view_draftresponse` |
| `GET /api/conversations/{id}/messages/{message_id}/drafts/` and `GET .../drafts/{draft_id}/` | `support.view_conversation`, `support.view_message`, and `support.view_draftresponse` |
| `PATCH .../drafts/{draft_id}/` | The draft read grants plus `support.change_draftresponse` |
| `POST .../drafts/{draft_id}/review/` | The draft read grants plus `support.review_draftresponse` |
| `GET /api/knowledge-documents/` | Support Manager or superuser with `support.view_knowledgedocument` |
| `POST /api/knowledge-documents/` | Support Manager or superuser with `support.add_knowledgedocument` |
| `GET /api/knowledge-documents/{id}/` and `GET /api/knowledge-documents/{id}/passages/` | Support Manager or superuser with `support.view_knowledgedocument` |
| `PATCH /api/knowledge-documents/{id}/` | Support Manager or superuser with document read and `support.change_knowledgedocument` grants |

## Shared conventions

Conversation summaries include a `channel` code of `workspace`, `email`, or
`chat`. The inbox accepts one optional `channel` query parameter alongside
`status`. Staff-created conversations default to `workspace`. Existing
message and draft-review requests do not start an external delivery.

- Paths have trailing slashes. Identifiers are UUID strings and timestamps use ISO 8601 UTC.
- JSON POST requests use `Content-Type: application/json`. Missing required fields, extra fields, non-string values, invalid field values, and attempts to supply server-owned fields receive 400. [Document uploads](#upload-and-list-knowledge-documents) take raw file bytes. Rejected requests leave records unchanged.
- List responses contain `count` (total matching records), `next` and `previous` (URL or `null`), and `results` (an array). `page` defaults to 1 and must be a positive integer. `page_size` defaults to 20 and accepts 1–100 inclusive. Invalid, repeated, or out-of-range pagination parameters receive 400.
- Validation responses map public field names to arrays of messages, for example `{"page_size":["Provide one integer from 1 to 100."]}`. A body that is valid JSON but has the wrong shape uses `non_field_errors`. Malformed JSON and other HTTP errors use `detail`.
- Missing or malformed conversation UUIDs receive 404 with `{"detail":"Not found."}` for authorized users. Unsupported methods receive 405 and unsupported request media types receive 415. Unexpected API errors receive 500 with a generic `detail` message.

## Health checks

`GET /api/health/live/` is public and returns `200 {"status":"ok"}` without checking the database. `GET /api/health/ready/` is public and runs a read-only database query; it returns `200 {"status":"ready","checks":{"database":"ok"}}` or a generic `503 {"status":"not_ready","checks":{"database":"unavailable"}}`. These checks do not contact an LLM provider or establish worker process liveness. API responses include a server-generated `X-Request-ID` header; incoming request ID headers are ignored. See [application observability](../architecture/observability.md).

## Read the support dashboard

`GET /api/support-dashboard/` returns a private, uncached snapshot for an active Support Manager or superuser with conversation, analysis, and draft read permissions. The payload contains `period` (`start` and `end` timestamps in UTC), `conversations` (`created`, `open`, `pending`, `resolved`, `closed`), `analysis` (`succeeded`, `failed`, `draft_withheld`, `processing_time`), and `drafts` (`approved`, `rejected`, `review_time`). A duration has `samples` and `average_seconds`, which is `null` when no records qualify. Database errors during aggregation return HTTP 503 with a generic message. See the [metric definitions](../architecture/observability.md#support-dashboard).

## Upload and list knowledge documents

`POST /api/knowledge-documents/` accepts one UTF-8 `.txt` or `.md` file of up to 256 KiB, or one text-based `.pdf` or `.docx` file of up to 1 MiB. Send the original file bytes with `Content-Type: application/octet-stream` and an attachment header such as `Content-Disposition: attachment; filename="returns.pdf"`. Send the session cookie and `X-CSRFToken` using the regular [CSRF bootstrap](#obtain-a-csrf-token). The filename must be a basename of up to 200 characters. The API accepts a UTF-8 BOM and normalizes line endings to LF before storage.

Binary extraction rejects encrypted, unreadable, macro-enabled, and textless sources with `400`. Upload or expansion limits return `413`. Binary extraction runs for up to 10 seconds before the write transaction. No document or passage is created for a failed extraction. Identical binary bytes with the same filename replay the first record.

The first successful upload returns HTTP 201 and a metadata object with `id`, `filename`, and `created_at`. An upload with the same filename and normalized content returns HTTP 200 and the original metadata. A changed filename or normalized content creates a distinct record. Missing or invalid input returns 400, an oversized file returns 413, and a non-empty body with an unsupported media type returns 415. Upload content is treated as untrusted text.

`GET /api/knowledge-documents/` returns the standard paginated list of metadata, ordered by descending creation time and then descending UUID. Text, the content digest, and uploader identity stay internal. Support Managers and superusers use the existing single-workspace access boundary.

The staff knowledge workspace is at `/knowledge`. Use `GET /api/knowledge-documents/?management=1` or `GET /api/knowledge-documents/{id}/` for management metadata. It adds `publication`, `updated_at`, `passage_count`, `index_status` (`ready` or `unsearchable`), `source_format`, and `source_size` in bytes when recorded. The paginated `GET /api/knowledge-documents/{id}/passages/` returns zero-based `position`, plain `text`, and nullable `source_label` such as `Page 2` or `Section 1`.

Management metadata also returns `semantic_passage_count`, the number of passages with a stored vector for the current model version. The authenticated search endpoint retains its lexical ranking. Optional hybrid retrieval runs in the workspace worker when drafting replies.

PATCH the detail with `publication` and `expected_updated_at` under session CSRF. Set `internal`, `chatbot_approved`, or `withdrawn`. Newly uploaded and existing documents start internal. The server returns `409 stale_document` if a newer publication revision exists. Withdrawn documents are retained for private inspection and omitted from future search.

On an existing installation, run `python manage.py migrate` followed by `python manage.py provision_support_roles` to install the table and synchronize Manager permissions.

## Search knowledge documents

`POST /api/knowledge-documents/search/` accepts JSON such as `{"query":"refund policy"}`. Use a support manager session with `support.view_knowledgedocument` or a superuser session, and send the usual CSRF header. The query accepts 1–500 characters and must contain a word. Optional `scope` defaults to `active` and can be set to `chatbot_approved` for the authenticated preview. Invalid input returns 400.

`results` contains up to five matching passages with `document_id`, `filename`, zero-based `position`, original `text`, and cosine `score`. An empty result list means no terms matched. The PostgreSQL GIN index selects passages sharing a case-folded word with the query. Results rank by cosine similarity of word counts, then ascending document UUID and position. This is lexical search within the single staff workspace. A synonym with no shared words can produce no match.

Pause uploads during the upgrade, run migrations to index existing documents, then resume uploads on the updated API. Each subsequent upload saves its passages in the same transaction as the source document.

## List conversations

`GET /api/conversations/` returns 200 with a paginated list. `status` is optional and accepts one of `open`, `pending`, `resolved`, or `closed`. Invalid or repeated values receive 400. Ordering is newest first by `created_at`, then descending by `id`. There is no request body.

```http
GET /api/conversations/?status=open&page=1&page_size=20 HTTP/1.1
Accept: application/json
```

```json
{
  "count": 1,
  "next": null,
  "previous": null,
  "results": [
    {
      "id": "27a8754e-3156-46c9-b205-21e18fe8a42a",
      "subject": "Order delivery issue",
      "status": "open",
      "customer": {
        "id": "8725e411-b684-49a2-82bf-c6f8228d5cd2",
        "name": "Jane Doe",
        "email": "jane@example.test"
      },
      "created_at": "2026-01-01T10:00:00Z",
      "updated_at": "2026-01-01T10:00:00Z"
    }
  ]
}
```

The conversation schema is one entry from `results` above. Its read-only `customer` object is limited to `id`, `name`, and `email`. Message history is available through the message list. AI analyses and drafts are private to the data layer.

## Create a conversation

`POST /api/conversations/` creates a conversation for an existing customer. It has no query parameters and returns 201 with the conversation schema above. The model supplies the `open` status, UUID, and timestamps. `customer_id` must be a valid UUID for an existing customer. `subject` must be a string of up to 255 characters with at least one non-whitespace character. A nonexistent customer, invalid subject, or attempt to assign `status`, timestamps, UUID, or nested customer data receives 400.

```http
POST /api/conversations/ HTTP/1.1
Content-Type: application/json

{"customer_id":"8725e411-b684-49a2-82bf-c6f8228d5cd2","subject":"Order delivery issue"}
```

## Retrieve a conversation

`GET /api/conversations/{id}/` returns 200 with the conversation schema above. It takes the UUID from the path and has no body or query parameters. A malformed or unknown UUID receives 404. The response contains only conversation fields and the customer summary.

```http
GET /api/conversations/27a8754e-3156-46c9-b205-21e18fe8a42a/ HTTP/1.1
Accept: application/json
```

## List messages

`GET /api/conversations/{id}/messages/` returns 200 with paginated messages for the authorized parent conversation. It accepts `page` and `page_size`, with no request body. Messages are ordered by `created_at`, then `id`, both ascending. The stored sender values are `customer`, `agent`, and `system`. Each message includes `id`, `sender`, `content`, and `created_at`. For callers with analysis-result permissions, a customer message with job history also includes `analysis_job_id` for its latest attempt. The UI reads that job to resume status or display its saved result. A malformed or unknown parent UUID receives 404.

```http
GET /api/conversations/27a8754e-3156-46c9-b205-21e18fe8a42a/messages/?page_size=2 HTTP/1.1
Accept: application/json
```

```json
{
  "count": 1,
  "next": null,
  "previous": null,
  "results": [
    {
      "id": "fc06adbd-2998-4734-a739-1868fd55d0f6",
      "sender": "customer",
      "content": "My order has not arrived.",
      "created_at": "2026-01-01T10:00:00Z"
    }
  ]
}
```

## Create a message

`POST /api/conversations/{id}/messages/` adds an agent message to the conversation in the URL. It takes no query parameters and returns 201 with the message schema. The current conversation status stays the same. `sender` must be `agent`. `content` must be a string of up to 10,000 characters with at least one non-whitespace character. Valid message text keeps its whitespace. Customer and system senders, invalid content, and attempts to write parent, ID, or timestamp fields receive 400. A malformed or unknown parent UUID receives 404.

```http
POST /api/conversations/27a8754e-3156-46c9-b205-21e18fe8a42a/messages/ HTTP/1.1
Content-Type: application/json

{"sender":"agent","content":"Could you provide your order number?"}
```

```json
{
  "id": "131906cc-02bf-4cf6-88c0-e4d9dc4527f6",
  "sender": "agent",
  "content": "Could you provide your order number?",
  "created_at": "2026-01-01T10:05:00Z"
}
```

## Manage ticket workflow

The inbox accepts `queue=mine`, `unassigned`, or `escalated` alongside channel
and status filters. The ticket workflow returns the current status, assignee,
escalation and `updated_at`. An authenticated, CSRF-protected PATCH submits an
`action` and the observed `expected_updated_at`. Use `assignee` for `assign`,
or `reason` for `escalate`. `unassign`, `resolve`, and `reopen` need no
additional field. The system returns `409` for stale revisions or disallowed
transitions. The paginated events endpoint lists the actor and applied action.

## Manage customer profiles

`GET /api/customers/` lists contacts in name and UUID order. An optional `q` value of up to 254 characters matches names and email addresses case-insensitively. Responses use the standard pagination envelope. Detail responses add nullable `account_reference` with the internal link ID and its active flag. The reference does not change customer verification or order access.

POST accepts `name` and `email` and returns the created profile with `201`. PATCH accepts one or both contact fields and requires the profile's exact `updated_at` value as `expected_updated_at`. Each write trims both supplied contact fields and normalizes email to lowercase. Duplicate emails return `409 duplicate_email` and stale writes return `409 stale_profile`. A stale edit can be retried after re-reading the profile. Both operations require session authentication and CSRF.

`GET /api/customers/{id}/conversations/` returns the existing paginated conversation representation, newest first, for that customer in the selected workspace.

## Summarize a conversation

`GET /api/conversations/{id}/summary/` returns the summary state to authenticated staff. Every state includes the recorded `conversation_status`, nullable `summary`, and nullable `error_code`.

| State | Meaning |
| --- | --- |
| `empty` | There are no customer or agent messages to summarize. |
| `missing` | A summary has yet to be requested. |
| `queued`, `running` | The workspace worker will process the request or is processing it. |
| `current` | The saved result matches the selected source messages. |
| `stale` | The source messages changed after the last result. |
| `failed` | The request failed or its worker claim expired. |

Only `current` returns the summary object. It contains `customer_issue`, the lists `reported_facts`, `unresolved_questions`, and `recent_actions`, plus `generated_at`, `source_count`, and `source_incomplete`. Each list has up to four entries. The content is advisory and may include claims reported by customers or agents.

Use an authenticated, CSRF-protected POST to the same URL with `{}` or an omitted body to generate or refresh a summary. POST returns `202` for newly queued or active work. A current result returns `200` without another model call or quota reservation. An empty conversation returns `409` with `no_messages`. The client polls GET. Requests use the shared [AI quota](../architecture/ai-pipeline.md#endpoint-and-persistence). Failed results give a safe code such as `source_changed`, `access_changed`, `invalid_output`, `timeout`, or `worker_timeout`. [Summary source and refresh policy](../architecture/ai-pipeline.md#conversation-summaries).

## Analyze a customer message

`POST /api/conversations/{conversation_id}/messages/{message_id}/analysis/` queues the workflow for a stored customer-authored message in the named conversation. Use an authenticated session and a fresh CSRF token. Omit the body or send `{}` for automatic reply language selection. Send `{"language":"en"}` or `{"language":"fr"}` to choose a reply language. Other fields, null, and unrecognized values return `400`. The worker supplies the stored message text and bounded earlier turns. See the [language selection policy](../architecture/ai-pipeline.md#reply-language).

An accepted submission returns `202` with a job object and a relative `Location` header. An active job for the same message is reused with its original language choice. After analysis has been saved, the same POST returns `200` with the existing `analysis` and `"draft": null`. Poll the original job to retrieve its own result.

New jobs are subject to shared PostgreSQL-backed per-user and application-wide request and output-token budgets. A limit response is `429` with a sanitized `code` (`analysis_rate_limit_exceeded` or `analysis_budget_exhausted`) and a `Retry-After` header. The retry time refers to the next UTC minute for a per-minute limit or the next UTC day for daily budgets. Invalid LLM retry/output configuration fails closed with `503` and code `analysis_limits_unavailable`. Reusing an existing job, returning a saved analysis, and polling an accepted job do not consume new quota. See the [AI workflow limit policy](../architecture/ai-pipeline.md#endpoint-and-persistence).

`GET /api/conversations/{conversation_id}/messages/{message_id}/analysis/jobs/{job_id}/` returns `200` and the current job. It checks that the conversation, message, and job match. On success the worker saves the analysis and pending draft atomically and associates them with the job. For example:

```json
{
  "id": "581d75d0-140a-40b0-9f76-dc4fd24af463",
  "status": "succeeded",
  "created_at": "2026-01-01T10:00:00Z",
  "started_at": "2026-01-01T10:00:02Z",
  "finished_at": "2026-01-01T10:00:14Z",
  "error_code": null,
  "analysis": {
    "id": "a9778490-e7a6-45dd-8ace-bdff9510eb7a",
    "message_id": "fc06adbd-2998-4734-a739-1868fd55d0f6",
    "category": "shipping",
    "sentiment": "neutral",
    "urgency": "normal",
    "confidence": null,
    "detected_language": "en"
  },
  "draft": {
    "id": "83f6545f-13ab-4709-a133-8f5086c1b3cf",
    "text": "Could you share your order reference so we can check?",
    "status": "pending",
    "requires_human_review": true,
    "language": "en"
  }
}
```

The analysis's `detected_language` is `en`, `fr`, `und` (unknown), or null when detection was not recorded. The draft's `language` records the generation target and is `en`, `fr`, or null for historical drafts without a recorded target.

The statuses are `queued`, `running`, `succeeded`, and `failed`. Queued or running jobs have null results. A failed job has null results and a safe `error_code`. Examples include `draft_withheld`, `target_changed`, `invalid_target`, `invalid_output`, `configuration`, `provider_unavailable`, `timeout`, `worker_timeout`, and `internal`. Failed jobs stay available for polling. A new authorized POST can queue another attempt. Deleting the message removes the job.

An authorized POST can replace an expired running job before the next worker sweep. Polling returns the last persisted status. The [worker lease](../architecture/ai-pipeline.md#endpoint-and-persistence) governs expiry and publication.

| Other result | Status |
| --- | --- |
| Invalid body, ineligible sender, or invalid stored message text | `400` |
| Missing session, role, permission, or CSRF proof | `403` |
| Missing, malformed, or mismatched IDs | `404` |
| Unsupported method | `405` |
| Unsupported request content type | `415` |

Responses are private and uncached. The submission endpoint supports POST and the polling endpoint supports GET. Both support authorized `OPTIONS` requests. The worker produces drafts for human review.

## Edit and review a draft

Use `/api/conversations/{conversation_id}/messages/{message_id}/drafts/` as the draft collection. GET returns a paginated list ordered newest first. GET on `{draft_id}/` returns one draft from that message. The representation contains `id`, `message_id`, `text`, `status`, `requires_human_review`, `created_at`, `updated_at`, and nullable `language`, `reviewed_by_id`, and `reviewed_at` fields. The generation language is read-only and stays associated with the draft through human edits and review.

PATCH a pending draft with `text` and the last observed `updated_at` value as `expected_updated_at`. The server preserves text whitespace and requires nonblank content of at most 10,000 characters.

Round-trip `updated_at` exactly, including fractional seconds. Successful changes advance the timestamp revision.

```json
{
  "text": "Thanks for following up. Could you share your order reference?",
  "expected_updated_at": "2026-01-01T10:00:14Z"
}
```

POST to `{draft_id}/review/` with `decision` set to `approved` or `rejected` and `expected_updated_at` set to the exact revision reviewed. The server records the reviewer and current time. Review decisions do not create or send a customer message.

Both writes require an authenticated session and CSRF token. They return the updated draft with `200`, `400` for invalid input, `403` for missing grants, `404` for mismatched IDs, or `409` when the draft changed or was already reviewed. Read the current revision before retrying a stale write. Approved and rejected drafts are final. Draft access and review grants are described in the [role matrix](../architecture/authentication.md#roles-and-permissions).
## Chat visitor API

The pilot surface uses `/api/chat/v1/<widget-uuid>/` on a configured workspace host. Requests supply the installation's exact `Origin`. The API returns that origin for permitted requests and uses explicit preflight methods and headers. Browser calls use `credentials: 'omit'`. [CORS request headers and origin policy](https://developer.mozilla.org/en-US/docs/Web/HTTP/Guides/CORS)

| Route | Request |
| --- | --- |
| `GET config/` | Returns branding, supported and default language, current office-hours status, and handoff availability. |
| `POST sessions/` | JSON `{}`. Returns the visitor session ID, bearer token, expiry, verification state, and effective language. |
| `GET session/` | Returns the current session ID, expiry, verification state, and effective language. |
| `PATCH session/` | JSON `{ "language": "en" }`. Saves an enabled language and returns the current session. |
| `DELETE session/` | Revokes the bearer token. |
| `GET messages/?after=<cursor>` | Returns a bounded message page, cursor, `has_more`, verification state, and handoff status. |
| `POST messages/` | JSON `{ "client_id": "<uuid>", "text": "..." }`. Retry with the same ID and text after connection loss. |
| `POST verify/` | JSON `{ "proof": "<one-time proof>" }`. Returns the current verification state. |
| `POST handoff/` | JSON `{}`. Requests a human after a chat starts, when allowed by the widget and support schedule. |
| `POST feedback-token/` | JSON `{}`. Issues a feedback proof after the visitor's chat is resolved. |
| `POST feedback/` | JSON `{ "proof": "...", "rating": 5 }` with an optional `comment`. |

Use the session bearer token in the `Authorization` header for session and message operations. The origin-bound config and session creation routes accept requests without a token. Sessions expire after two hours. Messages are limited to 2,000 characters, request bodies to 16 KiB, and accepted messages to 100 per session. A widget can create up to 250 sessions per UTC day. A chat appears in the staff inbox when a visitor sends the first message. Visitor history includes channel messages and omits internal staff notes.

Approved-origin requests may receive `429` with a `Retry-After` delay in seconds. A change to the widget's enablement or allowed origins revokes previously issued sessions. Production access also depends on the release switch and HTTPS. [Deployment controls](../deployment/README.md#chat-pilot-provisioning)

Support managers use the staff-authenticated `GET/POST /api/chat-settings/` and `GET/PATCH /api/chat-settings/<widget-uuid>/` endpoints. Updates carry the last observed revision. A stale revision gets `409`. Enablement still requires the separate API pilot switch.

The staff-authenticated `GET /api/conversations/<uuid>/chat/` endpoint returns the current ownership state and up to 30 recent channel messages. With the normal staff CSRF token and conversation and message permissions, send `{"action":"takeover"}` or `{"action":"reply","client_id":"<uuid>","text":"..."}` via POST. The active assignee can send a reply after taking over. The visitor and staff panels poll while visible and retry transient read failures.

## Chatbot analytics

`GET /api/chat-analytics/?days=30` requires a Support Manager or superuser with conversation and message read permissions. The supported periods are 7, 30 and 90 days. The report uses a rolling UTC interval with an inclusive start and an exclusive end. The conversation cohort is chat tickets created during that period. The session count includes sessions that started during the period and never produced a ticket.

| Metric | Definition |
| --- | --- |
| Handoff | Chats with a recorded visitor handoff request or human takeover divided by chats in the cohort. |
| Containment | Currently resolved or closed chats with a substantive automatic reply and no handoff or staff reply, divided by currently resolved or closed chats in the cohort. Reopened chats are excluded from this denominator. |
| First substantive reply time | Mean elapsed time from the first visitor channel message to the first recorded staff reply or grounded automatic reply. Fallbacks and unanswered chats do not enter the timing sample. |
| Automatic fallback rate | Completed automatic jobs that published a fallback divided by completed automatic jobs. |

Rates return their numerator, denominator and percentage. A zero denominator returns a null percentage. Timing returns a sample count and a null average when no timing is known. The report is aggregated within the selected workspace and contains no transcripts, account identifiers or session credentials.

## Customer satisfaction feedback

The staff-authenticated `GET/POST /api/conversations/<uuid>/feedback/` routes check eligibility and issue a link for resolved email tickets. The POST requires the normal staff CSRF token and takes an empty JSON object. The public feedback page receives the proof in its URL fragment and submits it in the JSON body to `POST /api/customer-feedback/` with the rating and optional comment. The page omits session cookies.

Feedback proofs expire after three days. Reissuing a proof replaces the previous one, and reopening the ticket invalidates invitations from its previous resolution. A successfully submitted rating belongs to the conversation and is counted once. Identical retries return success, while attempts to change an accepted rating do not overwrite it. Comments are limited to 1,000 characters and omitted from aggregate reports.

Chatbot analytics also reports chat and email feedback separately. The invitation cohort contains conversations first issued a feedback credential during the reporting period. Response rate divides submitted ratings by issued invitations. CSAT divides ratings of 4 or 5 by submitted ratings. A missing denominator returns a null percentage. These metrics use customer submissions and do not use AI sentiment labels.

## Company enrollment endpoints

Under the existing workspace-scoped `/api/auth/` base, `GET invitations/` returns `{"company": "Example Company"}` to an active manager or superuser. The value is null before activation. `POST invitations/` accepts `email` and `role` (`support_agent` or `support_manager`) and returns 204 after delivery. A conflicting account or workspace state returns 409. A delivery failure returns 503 and the invitation may be reissued.

`POST invitations/redeem/` accepts a 43-character invitation `code`, `username` and `password` (12–128 characters). Success returns 201 and the user signs in normally. Invalid or expired invitations return 400. Both POST endpoints require the existing CSRF bootstrap token and cookie. Secrets and codes belong only in the POST body. See [company registration](../architecture/workspaces.md#register-a-company-and-invite-staff).

## Company AI usage

`GET /api/auth/ai-usage/?date=YYYY-MM-DD` returns the authenticated manager's workspace report for one UTC calendar day. Omit the query to request today. Agents and anonymous visitors receive 403. Unknown parameters, repeated dates and invalid calendar dates receive 400. A report query failure returns 503. Sessions, permissions and workspace selection follow the existing account endpoints.

- `operations` contains `analysis`, `summary` and `chat_reply`. Each has the same fields as the combined `total`.
- `admissions` counts newly admitted operations on the selected date. `admissions_without_attempts` counts those for which no provider attempt has been observed as of the query. Queued work, deterministic replies and work that stopped before inference can all contribute.
- `observations` counts provider attempts on the selected date, plus attributable legacy analysis stages for jobs without attempt records. `unfinished_attempts` counts attempts with an opening record and no recorded outcome. A completed transport error can still have unknown usage.
- `input_tokens`, `output_tokens` and `total_tokens` each contain `known` (nullable integer subtotal) and `reported` (number of observations contributing to it). Provider totals are independent of input and output subtotals. A known zero contributes to coverage.
- `estimated_usd` is a nullable decimal string. `priced_input_observations` and `priced_output_observations` indicate how many observations contributed each component. Compare these counts with `observations` to identify incomplete estimates.
- `reserved_output_tokens` counts capacity reserved on the admission date. `current_daily_output_limit` is the workspace limit **now**, including on historical reports. Neither field measures tokens actually consumed.
- `metering_started_at` records when this workspace applied the metering migration. `includes_pre_metering_period` flags dates that include time before that boundary. See [AI usage configuration and coverage](../architecture/billing.md#company-ai-usage).
