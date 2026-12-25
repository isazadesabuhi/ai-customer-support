# Support data model

The `support` Django app owns the records that make up a support conversation, from the customer's messages through analysis and draft review. It lives in [`backend/support/models.py`](../../backend/support/models.py). Each [company workspace](workspaces.md) uses an independent copy of the schema in its own PostgreSQL database. Uniqueness rules apply within that database.

## Relationships

```mermaid
erDiagram
    CUSTOMER ||--o{ CONVERSATION : opens
    CUSTOMER ||--o| CUSTOMER_ACCOUNT_LINK : has
    DJANGO_USER ||--o| CUSTOMER_ACCOUNT_LINK : authenticates
    CUSTOMER ||--o{ SUPPORT_ORDER : owns
    CONVERSATION ||--o{ MESSAGE : contains
    MESSAGE ||--o| AI_ANALYSIS : has
    MESSAGE ||--o{ DRAFT_RESPONSE : generates
    MESSAGE ||--o{ ANALYSIS_JOB : queues
    ANALYSIS_JOB ||--o{ AI_STAGE_EXECUTION : records
    DJANGO_USER o|--o{ DRAFT_RESPONSE : reviews
```

Customer, Conversation, Message, AIAnalysis, DraftResponse, and AnalysisJob use UUID primary keys. Django sets the timezone-aware `created_at` on insert. Customer, Conversation, and DraftResponse also have `updated_at`, which Django sets on normal model saves. Queryset updates and bulk updates require the caller to set that timestamp explicitly.

## Customer

An external person contacting support. One customer can open multiple conversations through `customer.conversations`.

| Field | Type and rules |
| --- | --- |
| `name` | Required CharField, up to 200 characters. Requires a non-whitespace character. |
| `email` | Required EmailField, up to 254 characters. Django checks the format during validation. |

Validation strips surrounding whitespace and lowercases the whole address. This single-company policy treats local-part case variants as the same customer. PostgreSQL enforces uniqueness with a functional unique index on `Lower(email)`. Database checks reject blank names and empty or whitespace-padded email values. The email format check runs at the model boundary. Customers sort by name and UUID.

Conversations protect their customer from deletion. This preserves the customer reference for an existing support history. The customer string representation includes the name and UUID. Keep those values out of logs that do not need them.

```python
customer = Customer(name="Example Customer", email=" Example@Example.Test ")
customer.full_clean()
customer.save()
```

## Verified customer lookup

The staff profile API exposes only a reference to the existing link record
and its active flag. Staff contact edits affect the customer record and use
its update timestamp for concurrent-write checks. Links and customer-session
grants follow the separate verified lookup policy.

`CustomerAccountLink` is one-to-one with both the Django account and the Customer. It defaults to inactive. An authorized operator activates it only after confirming the account belongs to the customer through an authoritative source. Deleting either side removes the link. Setting `is_active=False` revokes lookup access.

`SupportOrder` stores a customer reference, an order reference, the source status, and a timezone-aware `status_as_of`. PostgreSQL enforces a unique order reference per customer and checks the reference format and status. An order protects its customer from deletion. The query service returns the reference, status and source timestamp for the authenticated owner. It does not derive tracking, refund or delivery estimates from those fields. See the [verified lookup contract](authentication.md#verified-customer-lookup).

## Conversation

A ticket that belongs to one customer and groups its messages.

| Field | Type and rules |
| --- | --- |
| `customer` | Required foreign key to Customer. |
| `subject` | Required CharField, up to 255 characters. Requires a non-whitespace character. |
| `status` | Required TextChoices value. `open` requires attention and is the default. `pending` waits for action, `resolved` indicates resolution, and `closed` marks formal closure. |

PostgreSQL checks nonblank subjects, valid statuses, and the customer reference. Conversations sort newest first by creation time and UUID. Deleting a conversation through Django cascades to its messages and their analysis and draft records. The string representation includes the subject and ticket UUID.

```python
ticket = Conversation(customer=customer, subject="Delivery question")
ticket.full_clean()
ticket.save()
open_tickets = customer.conversations.filter(status=ConversationStatus.OPEN)
```

## Message

The conversation channel defaults to `workspace`. External threads additionally
have an account and thread identifier unique within the workspace and channel.
The internal channel-message ledger records inbound event identifiers and the
status of explicitly queued outbound messages. It shares the workspace
database with conversations and prevents duplicate event registration.

An individual entry in a conversation. Messages sort by `created_at`, then by UUID for a stable order when timestamps match.

| Field | Type and rules |
| --- | --- |
| `conversation` | Required foreign key to Conversation. The reverse accessor is `conversation.messages`. |
| `sender` | Required TextChoices value of `customer`, `agent`, or `system`. |
| `content` | Required TextField. Requires a non-whitespace character and supports up to 10,000 characters at the model validation boundary. |

PostgreSQL checks sender values, nonblank bodies, and the conversation reference. The text body is unindexed. The string representation uses the sender type and UUID. Deleting a message through Django cascades to its analysis and drafts.

```python
message = Message(conversation=ticket, sender=MessageSender.CUSTOMER, content="When will it arrive?")
message.full_clean()
message.save()
timeline = ticket.messages.all()
```

## AIAnalysis

A structured analysis associated with one customer-authored message. A message may have one current analysis through `message.ai_analysis`. The unique message reference makes the current record easy to retrieve. Tracking history or comparing multiple analyses would require a different relationship.

| Field | Type and rules |
| --- | --- |
| `message` | Required one-to-one reference to Message. Model validation checks for a customer sender. |
| `category` | Required TextChoices value of `shipping`, `refund`, `billing`, `product`, `account`, `general`, or `other`. |
| `sentiment` | Required TextChoices value of `positive`, `neutral`, or `negative`. |
| `urgency` | Required TextChoices value of `low`, `normal`, or `high`. |
| `detected_language` | `en`, `fr`, or `und` when detected. NULL identifies analyses with no recorded detection. |
| `confidence` | Optional FloatField. Accepts NULL or a finite value from 0 to 1 inclusive. This is an uncalibrated score. |
| `reason` | Optional TextField, represented by an empty string when omitted. |
| `model_name` | Required CharField, up to 200 characters, with a non-whitespace character. Stores a provider/model identifier. |

PostgreSQL enforces the one-to-one relationship, choices, nonblank model identifier, and confidence bounds. Those bounds also reject NaN and infinity in PostgreSQL. The sender rule spans two tables and runs in `full_clean()`. Bulk writes, direct SQL, and later edits to the related sender can bypass it. Deleting the parent message through Django deletes its analysis. The string representation includes category and message UUID.

```python
analysis = AIAnalysis(
    message=message,
    category=AnalysisCategory.SHIPPING,
    sentiment=Sentiment.NEUTRAL,
    urgency=Urgency.NORMAL,
    model_name="example/model",
)
analysis.full_clean()
analysis.save()
```

## DraftResponse

A proposed reply associated with a message. One message can have several proposals through `message.draft_responses`. Drafts sort newest first by creation time and UUID.

| Field | Type and rules |
| --- | --- |
| `message` | Required foreign key to Message. |
| `content` | Required TextField with at least one non-whitespace character. Model validation limits it to 10,000 characters. |
| `status` | Required TextChoices value of `pending`, `approved`, or `rejected`. Defaults to `pending`. |
| `language` | The original draft generation target, `en` or `fr`. NULL identifies historical drafts without a recorded target. |
| `source_references` | Internal JSON array of ranked document UUID and zero-based passage position pairs supplied for the original draft. Existing drafts and evidence-free drafts have an empty array. |
| `reviewed_by` | Optional foreign key to the configured Django user model. Its database type follows that model's primary key. It is the built-in integer key in the current project. |
| `reviewed_at` | Optional timezone-aware DateTimeField. |

A pending draft requires both review fields to be NULL. Approved and rejected drafts require both fields. Model validation gives an explanatory error, and a PostgreSQL check enforces the same rules using explicit NULL checks. PostgreSQL also enforces nonblank content and both foreign keys. Reviewer deletion is protected while a reviewed draft references the account. Message deletion through Django cascades to its drafts. The string representation uses status and UUID.

Source references record inference inputs and survive staff edits, review decisions, and source deletion. They contain no passage content and remain internal to the database. They describe the original draft's sources without certifying individual claims.

```python
draft = DraftResponse(message=message, content="I can check the delivery status for you.")
draft.full_clean()
draft.save()
```

## Analysis jobs and stage executions

`AnalysisJob` records the target, requesting user, status, and timestamps for the background workflow. It can reference its saved analysis and draft. A partial unique index permits only one queued or running job per message. The database checks that terminal statuses have completion timestamps, and that failures carry an error code.

`requested_language` stores the winning submission's optional `en` or `fr` override. NULL selects automatic detection. The migration marks earlier jobs internally as `legacy` to preserve their original English reply target and quota reservation.

`AIStageExecution` uses an internal integer ID and a unique job-and-stage key. It stores elapsed milliseconds, a recording timestamp, optionally available provider identifiers and token counts, and safe failure information. Job deletion cascades to the execution rows. Prompts, message contents, candidate drafts, and exception text are kept outside these rows. See the [execution tracking contract](ai-pipeline.md#execution-and-usage-records).

`AIAnalysisQuota` keeps one counter row per authenticated requester and UTC day, plus one shared global row per UTC day. The requester row also stores the current UTC minute window and its request count. A nullable user identifies the unique global row; partial unique constraints enforce one global row and one user row per period. `request_count` counts newly accepted workflows, while `output_tokens_reserved` records the conservative maximum output tokens reserved for those workflows. Reservations share the transaction that creates a new `AnalysisJob` and are intentionally retained after provider or worker failure. Counters are operational controls, not a usage ledger or billing estimate. See the [AI workflow quota policy](ai-pipeline.md#endpoint-and-persistence).

## Conversation summaries

`ConversationSummary` is a private one-to-one record for a conversation. It holds the latest successful advisory result, its source revision, ordered source message IDs, coverage and generation time. The same row holds the current request's revision, requester, queue and claim timestamps, and an identifier that prevents an expired worker from publishing over a replacement. A partial message index supports bounded source reads without scanning system messages. Deleting a conversation deletes its summary.

## Knowledge documents

The publication state is `internal`, `chatbot_approved`, or `withdrawn`.
Publication edits compare the last observed document revision under a row lock.
Withdrawn documents retain their bytes-derived text and passages for authorized
staff inspection. Active retrieval excludes them.

PDF and DOCX uploads store extracted text, original byte size, and a digest of
the original bytes for repeat detection. Text and Markdown keep their existing
normalized-text digest. Passages preserve one-based source pages or sections
when available and retain zero-based index positions for retrieval. The original
binary is discarded after extraction. [PDF parser security configuration](https://pypdf.readthedocs.io/en/latest/user/security.html).

Semantic embeddings use a one-to-one passage record with a version, a digest
of the embedded passage text and a 256-element PostgreSQL float array. Retrieval
checks the version and text digest before scoring a vector. An explicit,
bounded scan avoids a database extension for the current workspace sizes.
Deleting a passage removes its embedding. Withdrawal leaves the index available
for an eligible future publication and excludes the source from retrieval.

`KnowledgeDocument` stores internal reference text uploaded through the [manager knowledge API](../api/endpoints.md#upload-and-list-knowledge-documents). Each row has a UUID, original basename, normalized UTF-8 text, its SHA-256 digest, an uploader reference that is cleared on account deletion, and a creation timestamp. A unique constraint on filename and digest makes matching uploads replayable and protects concurrent inserts. The listing selects metadata columns only. Each document owns ordered knowledge passages with a sparse word-count vector stored in PostgreSQL JSONB. A GIN index supports term matching. Document deletion cascades to its passages. See the [search contract](../api/endpoints.md#search-knowledge-documents). Multi-company isolation remains planned in TASK-040.

## Indexes and integrity

| Query | PostgreSQL index |
| --- | --- |
| Conversations by status, newest first | `(status, created_at DESC, id DESC)` |
| Conversations for a customer | `(customer_id, created_at DESC, id DESC)` |
| Conversation timeline | `(conversation_id, created_at, id)` |
| Current analysis for a message | Unique index from the one-to-one message field |
| Draft history for a message | `(message_id, created_at DESC, id DESC)` |
| Review queue | Partial index on `(created_at DESC, id DESC)` for pending drafts |
| Drafts that protect a reviewer | Default foreign-key index on `reviewed_by_id` |

A multi-column index covers a lookup by its leading field. The three relationships covered this way omit their separate foreign-key indexes. Each additional index adds write and storage overhead. The customer email expression index exists to enforce uniqueness.

PostgreSQL checks constraints even when an ORM write skips model validation. Call `full_clean()` in application code before saving user input because `save()` does not do it automatically. Validation covers email format, message and draft text length, and the analysis sender rule. Database checks protect shared invariants and foreign-key integrity across concurrent writers. Django applies `on_delete` policies when it collects related objects during ORM deletion. PostgreSQL foreign keys still guard direct SQL writes.

## Development sample records

The fictional dataset uses the normal `Customer` → `Conversation` → `Message` relationships and API visibility rules. The sample command supplies stable UUIDs and historical timestamps for these rows. Scenario metadata stays in the definitions. Analysis and draft tables retain their normal role in the domain. See the [sample data reference](../development/sample-data.md) for the inventory and supported cleanup procedure.

## Lifecycle and privacy

A customer opens a conversation and sends messages. A customer message can have an analysis and several draft suggestions. The background worker records stage metrics separately from analysis and draft content. A draft can record who reviewed it and when. Application logs should avoid message and draft text, addresses, and provider credentials. Generated text still needs review before it is used with a customer. Retention and deletion workflows are future work.

Django migrations translate schema changes into PostgreSQL operations and record the applied state. Review generated migrations, then use the [setup guide](../development/setup.md#support-migrations) and [PostgreSQL test guide](../development/testing.md) to verify the schema and constraints against the configured engine.
