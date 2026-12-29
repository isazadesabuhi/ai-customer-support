import math
import uuid
from datetime import time

from django.conf import settings
from django.contrib.postgres.fields import ArrayField
from django.contrib.postgres.indexes import GinIndex
from django.core.exceptions import ValidationError
from django.core.validators import MaxLengthValidator, RegexValidator
from django.db import models
from django.db.models.functions import Lower
from django.utils import timezone

from ai.embeddings import EMBEDDING_DIMENSIONS

BODY_MAX_LENGTH = 10_000
DOCUMENT_FILENAME_MAX_LENGTH = 200
ORDER_REFERENCE_MAX_LENGTH = 64
ORDER_REFERENCE_PATTERN = r"\A[A-Za-z0-9][A-Za-z0-9_-]{0,63}\Z"
nonblank = RegexValidator(r"\S", "Enter at least one non-whitespace character.")


class ConversationStatus(models.TextChoices):
    OPEN = "open", "Open"
    PENDING = "pending", "Pending"
    RESOLVED = "resolved", "Resolved"
    CLOSED = "closed", "Closed"


class CommunicationChannel(models.TextChoices):
    WORKSPACE = "workspace", "Workspace"
    EMAIL = "email", "Email"
    CHAT = "chat", "Chat"


class ChannelDirection(models.TextChoices):
    INBOUND = "inbound", "Inbound"
    OUTBOUND = "outbound", "Outbound"


class DeliveryStatus(models.TextChoices):
    RECEIVED = "received", "Received"
    QUEUED = "queued", "Queued"
    SENDING = "sending", "Sending"
    SENT = "sent", "Sent"
    DELIVERED = "delivered", "Delivered"
    BOUNCED = "bounced", "Bounced"
    FAILED = "failed", "Failed"
    UNCERTAIN = "uncertain", "Uncertain"


class OrderStatus(models.TextChoices):
    PROCESSING = "processing", "Processing"
    SHIPPED = "shipped", "Shipped"
    DELIVERED = "delivered", "Delivered"
    CANCELLED = "cancelled", "Cancelled"


class MessageSender(models.TextChoices):
    CUSTOMER = "customer", "Customer"
    AGENT = "agent", "Agent"
    SYSTEM = "system", "System"


class AnalysisCategory(models.TextChoices):
    SHIPPING = "shipping", "Shipping"
    REFUND = "refund", "Refund"
    BILLING = "billing", "Billing"
    PRODUCT = "product", "Product"
    ACCOUNT = "account", "Account"
    GENERAL = "general", "General"
    OTHER = "other", "Other"


class Sentiment(models.TextChoices):
    POSITIVE = "positive", "Positive"
    NEUTRAL = "neutral", "Neutral"
    NEGATIVE = "negative", "Negative"


class Urgency(models.TextChoices):
    LOW = "low", "Low"
    NORMAL = "normal", "Normal"
    HIGH = "high", "High"


class DraftStatus(models.TextChoices):
    PENDING = "pending", "Pending"
    APPROVED = "approved", "Approved"
    REJECTED = "rejected", "Rejected"


class AnalysisJobStatus(models.TextChoices):
    QUEUED = "queued", "Queued"
    RUNNING = "running", "Running"
    SUCCEEDED = "succeeded", "Succeeded"
    FAILED = "failed", "Failed"


def validate_confidence(value):
    if not math.isfinite(value) or not 0 <= value <= 1:
        raise ValidationError(
            "Enter a finite score from 0 to 1.", code="invalid_confidence"
        )


class KnowledgePublication(models.TextChoices):
    INTERNAL = "internal", "Internal"
    CHATBOT_APPROVED = "chatbot_approved", "Chatbot approved"
    WITHDRAWN = "withdrawn", "Withdrawn"


class KnowledgeDocument(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    filename = models.CharField(max_length=DOCUMENT_FILENAME_MAX_LENGTH)
    content = models.TextField()
    content_sha256 = models.CharField(max_length=64, editable=False)
    source_size = models.PositiveIntegerField(null=True, editable=False)
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="uploaded_knowledge_documents",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(default=timezone.now)
    publication = models.CharField(
        max_length=16,
        choices=KnowledgePublication.choices,
        default=KnowledgePublication.INTERNAL,
    )

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(publication__in=KnowledgePublication.values),
                name="support_document_publication_valid",
            ),
            models.UniqueConstraint(
                fields=["filename", "content_sha256"],
                name="support_document_filename_content_uniq",
            ),
        ]


class KnowledgePassage(models.Model):
    document = models.ForeignKey(KnowledgeDocument, on_delete=models.CASCADE)
    position = models.PositiveIntegerField()
    text = models.TextField()
    vector = models.JSONField()
    source_label = models.CharField(max_length=24, null=True, editable=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["document", "position"], name="unique_document_passage"
            )
        ]
        indexes = [GinIndex(fields=["vector"], name="knowledge_passage_terms")]


class KnowledgePassageEmbedding(models.Model):
    passage = models.OneToOneField(
        KnowledgePassage,
        on_delete=models.CASCADE,
        primary_key=True,
        related_name="embedding",
    )
    version = models.CharField(max_length=64)
    text_sha256 = models.CharField(max_length=64)
    vector = ArrayField(models.FloatField(), size=EMBEDDING_DIMENSIONS)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(vector__len=EMBEDDING_DIMENSIONS),
                name="support_embedding_dimensions",
            )
        ]


class Customer(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=200, validators=[nonblank])
    email = models.EmailField(max_length=254)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name", "id"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(name__regex=r"\S"),
                name="support_customer_name_nonblank",
            ),
            models.CheckConstraint(
                condition=models.Q(email__regex=r"\S")
                & ~models.Q(email__regex=r"^\s|\s$"),
                name="support_customer_email_trimmed",
            ),
            models.UniqueConstraint(
                Lower("email"),
                name="support_customer_email_ci_uniq",
                violation_error_message="A customer with this email already exists.",
            ),
        ]

    def clean_fields(self, exclude=None):
        if "email" not in (exclude or ()) and isinstance(self.email, str):
            self.email = self.email.strip().lower()
        super().clean_fields(exclude=exclude)

    def __str__(self):
        return f"{self.name} ({self.pk})"


class CustomerAccountLink(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="support_customer_link",
    )
    customer = models.OneToOneField(
        Customer, on_delete=models.CASCADE, related_name="account_link"
    )
    is_active = models.BooleanField(default=False)


class SupportOrder(models.Model):
    customer = models.ForeignKey(
        Customer, on_delete=models.PROTECT, related_name="orders", db_index=False
    )
    reference = models.CharField(
        max_length=ORDER_REFERENCE_MAX_LENGTH,
        validators=[
            RegexValidator(ORDER_REFERENCE_PATTERN, "Invalid order reference.")
        ],
    )
    status = models.CharField(max_length=10, choices=OrderStatus.choices)
    status_as_of = models.DateTimeField()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["customer", "reference"], name="support_order_customer_ref_uniq"
            ),
            models.CheckConstraint(
                condition=models.Q(reference__regex=ORDER_REFERENCE_PATTERN),
                name="support_order_reference_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=OrderStatus.values),
                name="support_order_status_valid",
            ),
        ]


class Conversation(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    customer = models.ForeignKey(
        Customer, on_delete=models.PROTECT, related_name="conversations", db_index=False
    )
    subject = models.CharField(max_length=255, validators=[nonblank])
    channel = models.CharField(
        max_length=9,
        choices=CommunicationChannel.choices,
        default=CommunicationChannel.WORKSPACE,
    )
    channel_account = models.CharField(max_length=254, blank=True)
    external_thread_id = models.CharField(max_length=255, blank=True)
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="assigned_support_conversations",
    )
    escalated_at = models.DateTimeField(null=True, blank=True)
    escalation_reason = models.CharField(max_length=500, blank=True)
    status = models.CharField(
        max_length=8,
        choices=ConversationStatus.choices,
        default=ConversationStatus.OPEN,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(
                fields=["channel", "-created_at", "-id"],
                name="support_conv_channel_created",
            ),
            models.Index(
                fields=["status", "-created_at", "-id"],
                name="support_conv_status_created",
            ),
            models.Index(
                fields=["customer", "-created_at", "-id"],
                name="support_conv_cust_created",
            ),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(
                    channel="workspace", channel_account="", external_thread_id=""
                )
                | (
                    models.Q(channel__in=["email", "chat"])
                    & ~models.Q(channel_account="")
                    & ~models.Q(external_thread_id="")
                ),
                name="support_conv_channel_identity",
            ),
            models.CheckConstraint(
                condition=models.Q(escalated_at__isnull=True, escalation_reason="")
                | (
                    models.Q(escalated_at__isnull=False)
                    & ~models.Q(escalation_reason="")
                ),
                name="support_conv_escalation_pair",
            ),
            models.UniqueConstraint(
                fields=["channel", "channel_account", "external_thread_id"],
                condition=~models.Q(external_thread_id=""),
                name="support_external_thread_uniq",
            ),
            models.CheckConstraint(
                condition=models.Q(subject__regex=r"\S"),
                name="support_conv_subject_nonblank",
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=ConversationStatus.values),
                name="support_conv_status_valid",
            ),
        ]

    def __str__(self):
        return f"{self.subject} ({self.pk})"


class TicketAction(models.TextChoices):
    ASSIGN = "assign", "Assigned"
    UNASSIGN = "unassign", "Unassigned"
    ESCALATE = "escalate", "Escalated"
    RESOLVE = "resolve", "Resolved"
    REOPEN = "reopen", "Reopened"


class TicketEvent(models.Model):
    conversation = models.ForeignKey(
        Conversation, on_delete=models.CASCADE, related_name="ticket_events"
    )
    action = models.CharField(max_length=10, choices=TicketAction.choices)
    actor = models.CharField(max_length=150)
    assignee = models.CharField(max_length=150, blank=True)
    reason = models.CharField(max_length=500, blank=True)
    previous_status = models.CharField(max_length=8, choices=ConversationStatus.choices)
    status = models.CharField(max_length=8, choices=ConversationStatus.choices)
    created_at = models.DateTimeField()

    class Meta:
        ordering = ["-created_at", "-id"]


class Message(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    conversation = models.ForeignKey(
        Conversation, on_delete=models.CASCADE, related_name="messages", db_index=False
    )
    sender = models.CharField(max_length=8, choices=MessageSender.choices)
    content = models.TextField(
        validators=[nonblank, MaxLengthValidator(BODY_MAX_LENGTH)]
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]
        indexes = [
            models.Index(
                fields=["conversation", "created_at", "id"],
                name="support_msg_conv_created",
            ),
            models.Index(
                fields=["conversation", "created_at", "id"],
                condition=models.Q(
                    sender__in=(MessageSender.CUSTOMER, MessageSender.AGENT)
                ),
                name="support_msg_summary_source",
            ),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(sender__in=MessageSender.values),
                name="support_msg_sender_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(content__regex=r"\S"),
                name="support_msg_content_nonblank",
            ),
        ]

    def __str__(self):
        return f"{self.sender} message {self.pk}"


class ChannelMessage(models.Model):
    message = models.OneToOneField(
        Message, on_delete=models.CASCADE, related_name="channel_event"
    )
    channel = models.CharField(max_length=9, choices=CommunicationChannel.choices)
    channel_account = models.CharField(max_length=254)
    external_id = models.CharField(max_length=255, blank=True)
    internet_message_id = models.CharField(max_length=255, blank=True, db_index=True)
    sender_address = models.EmailField(blank=True)
    direction = models.CharField(max_length=8, choices=ChannelDirection.choices)
    delivery_status = models.CharField(max_length=9, choices=DeliveryStatus.choices)
    audience_customer_id = models.UUIDField(null=True)
    public_sources = models.JSONField(default=list)
    automatic_analysis_job = models.OneToOneField(
        "AnalysisJob",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    automatic_analysis_skip = models.CharField(
        max_length=11,
        blank=True,
        choices=[
            ("quota", "Quota"),
            ("unavailable", "Unavailable"),
            ("policy", "Disabled by policy"),
        ],
    )

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(channel__in=["email", "chat"])
                & ~models.Q(channel_account=""),
                name="support_channel_msg_identity",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(direction="inbound", delivery_status="received")
                    & ~models.Q(external_id="")
                )
                | models.Q(
                    direction="outbound",
                    delivery_status__in=[
                        "queued",
                        "sending",
                        "sent",
                        "delivered",
                        "bounced",
                        "failed",
                        "uncertain",
                    ],
                ),
                name="support_channel_msg_state",
            ),
            models.UniqueConstraint(
                fields=["channel", "channel_account", "external_id"],
                condition=~models.Q(external_id=""),
                name="support_external_message_uniq",
            ),
        ]


class EmailMailbox(models.Model):
    recipient = models.EmailField(unique=True)
    credential_hash = models.CharField(max_length=256, editable=False)
    active = models.BooleanField(default=True)
    outbound_sender = models.EmailField(blank=True)
    analysis_actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True
    )


class ChatWidget(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    enabled = models.BooleanField(default=False)
    allowed_origins = models.JSONField(default=list)
    creation_day = models.DateField(null=True)
    sessions_created = models.PositiveIntegerField(default=0)
    revision = models.PositiveIntegerField(default=0)
    access_revision = models.PositiveIntegerField(default=0)
    title = models.CharField(max_length=60, blank=True)
    welcome_text = models.CharField(max_length=300, blank=True)
    accent_color = models.CharField(max_length=7, default="#174e55")
    default_language = models.CharField(
        max_length=2, choices=[("en", "English"), ("fr", "French")], default="en"
    )
    supported_languages = models.JSONField(default=list)
    office_timezone = models.CharField(max_length=64, default="UTC")
    office_days = models.JSONField(default=list)
    office_start = models.TimeField(default=time(9))
    office_end = models.TimeField(default=time(17))
    handoff_enabled = models.BooleanField(default=True)
    automated_replies = models.BooleanField(default=False)
    reply_day = models.DateField(null=True)
    replies_enqueued = models.PositiveIntegerField(default=0)


class ChatSession(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    widget = models.ForeignKey(ChatWidget, on_delete=models.CASCADE)
    origin = models.CharField(max_length=254)
    token_digest = models.CharField(max_length=64, unique=True, editable=False)
    access_revision = models.PositiveIntegerField(default=0)
    conversation = models.OneToOneField(
        Conversation, on_delete=models.CASCADE, null=True
    )
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField(db_index=True)
    revoked_at = models.DateTimeField(null=True)
    messages_accepted = models.PositiveSmallIntegerField(default=0)
    language = models.CharField(max_length=2, blank=True)
    replies_enqueued = models.PositiveSmallIntegerField(default=0)
    handoff_requested_at = models.DateTimeField(null=True)
    human_started_at = models.DateTimeField(null=True)
    verified_link = models.ForeignKey(
        CustomerAccountLink, on_delete=models.SET_NULL, null=True, related_name="+"
    )
    proof_link = models.ForeignKey(
        CustomerAccountLink, on_delete=models.SET_NULL, null=True, related_name="+"
    )
    proof_digest = models.CharField(max_length=64, blank=True, editable=False)
    proof_expires_at = models.DateTimeField(null=True)


class ChatRateBucket(models.Model):
    key = models.CharField(max_length=64)
    window = models.DateTimeField(db_index=True)
    count = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["key", "window"], name="support_chat_rate_window"
            )
        ]


class ChatReplyJob(models.Model):
    ai_budget_reserved = models.BooleanField(null=True)
    session = models.ForeignKey(ChatSession, on_delete=models.CASCADE)
    source = models.OneToOneField(ChannelMessage, on_delete=models.CASCADE)
    response = models.OneToOneField(
        ChannelMessage, on_delete=models.SET_NULL, null=True, related_name="+"
    )
    status = models.CharField(max_length=9, default="queued")
    outcome = models.CharField(max_length=12, blank=True)
    claim = models.UUIDField(null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    started_at = models.DateTimeField(null=True)

    class Meta:
        indexes = [
            models.Index(
                fields=["status", "created_at"], name="support_chat_reply_queue"
            )
        ]


class FeedbackInvitation(models.Model):
    conversation = models.OneToOneField(Conversation, on_delete=models.CASCADE)
    resolution = models.ForeignKey(TicketEvent, on_delete=models.CASCADE)
    proof_digest = models.CharField(max_length=64, unique=True, editable=False)
    invited_at = models.DateTimeField(auto_now_add=True, db_index=True)
    expires_at = models.DateTimeField()


class CustomerFeedback(models.Model):
    invitation = models.OneToOneField(
        FeedbackInvitation, on_delete=models.CASCADE, related_name="response"
    )
    rating = models.PositiveSmallIntegerField()
    comment = models.CharField(max_length=1000, blank=True)
    submitted_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(rating__gte=1, rating__lte=5),
                name="support_feedback_rating_range",
            ),
        ]


class AutomationPolicy(models.Model):
    id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)
    revision = models.PositiveIntegerField(default=0)
    analyze_inbound = models.BooleanField(default=True)
    draft_automatically = models.BooleanField(default=True)
    escalate_high_urgency = models.BooleanField(default=False)
    require_distinct_sender = models.BooleanField(default=False)
    route_category = models.CharField(
        max_length=16, choices=AnalysisCategory.choices, blank=True
    )
    route_assignee = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True
    )

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(id=1), name="support_single_automation_policy"
            ),
        ]


class AutomationAudit(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)
    actor = models.CharField(max_length=150)
    action = models.CharField(max_length=32)
    policy_revision = models.PositiveIntegerField()
    details = models.JSONField()


REPLY_LANGUAGE_CHOICES = (("en", "English"), ("fr", "French"))
DETECTED_LANGUAGE_CHOICES = (*REPLY_LANGUAGE_CHOICES, ("und", "Unknown"))
LEGACY_REPLY_LANGUAGE = "legacy"
JOB_REPLY_LANGUAGE_CHOICES = (
    *REPLY_LANGUAGE_CHOICES,
    (LEGACY_REPLY_LANGUAGE, "Legacy English"),
)


class AIAnalysis(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    message = models.OneToOneField(
        Message, on_delete=models.CASCADE, related_name="ai_analysis"
    )
    category = models.CharField(max_length=8, choices=AnalysisCategory.choices)
    sentiment = models.CharField(max_length=8, choices=Sentiment.choices)
    urgency = models.CharField(max_length=6, choices=Urgency.choices)
    detected_language = models.CharField(
        max_length=3, choices=DETECTED_LANGUAGE_CHOICES, null=True, blank=True
    )
    confidence = models.FloatField(
        null=True, blank=True, validators=[validate_confidence]
    )
    reason = models.TextField(blank=True)
    model_name = models.CharField(max_length=200, validators=[nonblank])
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(detected_language__in=["en", "fr", "und"]),
                name="support_analysis_language_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(category__in=AnalysisCategory.values),
                name="support_analysis_category_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(sentiment__in=Sentiment.values),
                name="support_analysis_sentiment_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(urgency__in=Urgency.values),
                name="support_analysis_urgency_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(confidence__isnull=True)
                | models.Q(confidence__gte=0.0, confidence__lte=1.0),
                name="support_analysis_confidence_range",
            ),
            models.CheckConstraint(
                condition=models.Q(model_name__regex=r"\S"),
                name="support_analysis_model_nonblank",
            ),
        ]

    def clean(self):
        super().clean()
        if self.message_id is None:
            return
        try:
            sender = self.message.sender
        except Message.DoesNotExist:
            return  # Field validation reports the missing reference.
        if sender != MessageSender.CUSTOMER:
            raise ValidationError(
                {"message": "Analysis requires a customer-authored message."}
            )

    def __str__(self):
        return f"{self.category} analysis for message {self.message_id}"


class DraftResponse(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    message = models.ForeignKey(
        Message,
        on_delete=models.CASCADE,
        related_name="draft_responses",
        db_index=False,
    )
    content = models.TextField(
        validators=[nonblank, MaxLengthValidator(BODY_MAX_LENGTH)]
    )
    status = models.CharField(
        max_length=8, choices=DraftStatus.choices, default=DraftStatus.PENDING
    )
    language = models.CharField(
        max_length=2, choices=REPLY_LANGUAGE_CHOICES, null=True, blank=True
    )
    source_references = models.JSONField(default=list, blank=True, editable=False)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="reviewed_support_drafts",
        null=True,
        blank=True,
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        permissions = [("review_draftresponse", "Can approve or reject draft response")]
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(
                fields=["message", "-created_at", "-id"],
                name="support_draft_msg_created",
            ),
            models.Index(
                fields=["-created_at", "-id"],
                condition=models.Q(status=DraftStatus.PENDING),
                name="support_draft_pending_created",
            ),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(language__in=["en", "fr"]),
                name="support_draft_language_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(content__regex=r"\S"),
                name="support_draft_content_nonblank",
            ),
            models.CheckConstraint(
                condition=models.Q(
                    status=DraftStatus.PENDING,
                    reviewed_by__isnull=True,
                    reviewed_at__isnull=True,
                )
                | models.Q(
                    status__in=[DraftStatus.APPROVED, DraftStatus.REJECTED],
                    reviewed_by__isnull=False,
                    reviewed_at__isnull=False,
                ),
                name="support_draft_review_consistent",
            ),
        ]

    def clean(self):
        super().clean()
        if self.status == DraftStatus.PENDING:
            if self.reviewed_by_id is not None or self.reviewed_at is not None:
                raise ValidationError("A pending draft must have no review metadata.")
        elif self.status in (DraftStatus.APPROVED, DraftStatus.REJECTED):
            if self.reviewed_by_id is None or self.reviewed_at is None:
                raise ValidationError(
                    "A reviewed draft requires a reviewer and a timestamp."
                )

    def __str__(self):
        return f"{self.status} draft {self.pk}"


class EmailDelivery(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    event = models.OneToOneField(ChannelMessage, on_delete=models.CASCADE)
    draft = models.OneToOneField(DraftResponse, on_delete=models.CASCADE)
    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True
    )
    recipient = models.EmailField()
    sender = models.EmailField()
    subject = models.CharField(max_length=255)
    in_reply_to = models.CharField(max_length=255, blank=True)
    provider_id = models.UUIDField(null=True, unique=True)
    attempts = models.PositiveSmallIntegerField(default=0)
    next_attempt_at = models.DateTimeField(default=timezone.now)
    started_at = models.DateTimeField(null=True)
    approval_blocked = models.BooleanField(default=False)

    class Meta:
        indexes = [
            models.Index(fields=["next_attempt_at", "id"], name="support_email_queue")
        ]


class AnalysisJob(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE)
    message = models.ForeignKey(
        Message, on_delete=models.CASCADE, related_name="analysis_jobs"
    )
    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, editable=False
    )
    requested_language = models.CharField(
        max_length=6, choices=JOB_REPLY_LANGUAGE_CHOICES, null=True, blank=True
    )
    automatic = models.BooleanField(default=False)
    status = models.CharField(
        max_length=9,
        choices=AnalysisJobStatus.choices,
        default=AnalysisJobStatus.QUEUED,
    )
    analysis = models.ForeignKey(AIAnalysis, on_delete=models.SET_NULL, null=True)
    draft = models.ForeignKey(DraftResponse, on_delete=models.SET_NULL, null=True)
    error_code = models.CharField(max_length=32, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    started_at = models.DateTimeField(null=True)
    finished_at = models.DateTimeField(null=True)

    class Meta:
        indexes = [
            models.Index(
                fields=["status", "created_at", "id"], name="support_job_queue"
            ),
            models.Index(
                fields=["started_at"],
                condition=models.Q(status=AnalysisJobStatus.RUNNING),
                name="support_job_running",
            ),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(requested_language__in=["en", "fr", "legacy"]),
                name="support_job_language_valid",
            ),
            models.UniqueConstraint(
                fields=["message"],
                condition=models.Q(
                    status__in=(AnalysisJobStatus.QUEUED, AnalysisJobStatus.RUNNING)
                ),
                name="support_one_active_analysis_job",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(
                        status=AnalysisJobStatus.QUEUED,
                        started_at__isnull=True,
                        finished_at__isnull=True,
                        error_code__isnull=True,
                    )
                    | models.Q(
                        status=AnalysisJobStatus.RUNNING,
                        started_at__isnull=False,
                        finished_at__isnull=True,
                        error_code__isnull=True,
                    )
                    | models.Q(
                        status=AnalysisJobStatus.SUCCEEDED,
                        started_at__isnull=False,
                        finished_at__isnull=False,
                        error_code__isnull=True,
                    )
                    | models.Q(
                        status=AnalysisJobStatus.FAILED,
                        started_at__isnull=False,
                        finished_at__isnull=False,
                        error_code__isnull=False,
                    )
                ),
                name="support_analysis_job_lifecycle",
            ),
        ]


class ConversationSummary(models.Model):
    conversation = models.OneToOneField(
        Conversation, on_delete=models.CASCADE, related_name="ai_summary"
    )
    result = models.JSONField(null=True, editable=False)
    generated_at = models.DateTimeField(null=True)
    source_revision = models.CharField(max_length=64, blank=True)
    source_message_ids = models.JSONField(default=list, blank=True, editable=False)
    source_incomplete = models.BooleanField(default=False)
    prompt_version = models.CharField(max_length=100, blank=True)
    request_id = models.UUIDField(default=uuid.uuid4, editable=False)
    requested_revision = models.CharField(max_length=64)
    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, editable=False
    )
    job_status = models.CharField(max_length=9, choices=AnalysisJobStatus.choices)
    queued_at = models.DateTimeField()
    started_at = models.DateTimeField(null=True)
    error_code = models.CharField(max_length=32, blank=True)

    class Meta:
        indexes = [
            models.Index(
                fields=["queued_at", "id"],
                condition=models.Q(job_status=AnalysisJobStatus.QUEUED),
                name="support_summary_queue",
            )
        ]


class AIAnalysisQuota(models.Model):
    """Per-UTC-day request counters, with a single global row and one per user."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="ai_analysis_quotas",
    )
    period_start = models.DateField()
    request_count = models.PositiveIntegerField(default=0)
    output_tokens_reserved = models.PositiveBigIntegerField(default=0)
    minute_window = models.DateTimeField(null=True, blank=True)
    minute_request_count = models.PositiveSmallIntegerField(default=0)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["period_start"],
                condition=models.Q(user__isnull=True),
                name="support_global_analysis_quota_day",
            ),
            models.UniqueConstraint(
                fields=["user", "period_start"],
                condition=models.Q(user__isnull=False),
                name="support_user_analysis_quota_day",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(minute_window__isnull=True, minute_request_count=0)
                    | models.Q(minute_window__isnull=False, minute_request_count__gt=0)
                ),
                name="support_analysis_quota_minute_state",
            ),
        ]


class AIStageExecution(models.Model):
    job = models.ForeignKey(
        AnalysisJob, on_delete=models.CASCADE, related_name="executions"
    )
    stage = models.CharField(max_length=24)
    duration_ms = models.PositiveIntegerField()
    prompt_version = models.CharField(max_length=100, null=True)
    provider = models.CharField(max_length=40, null=True)
    model_name = models.CharField(max_length=200, null=True)
    provider_request_id = models.CharField(max_length=200, null=True)
    input_tokens = models.PositiveBigIntegerField(null=True)
    output_tokens = models.PositiveBigIntegerField(null=True)
    total_tokens = models.PositiveBigIntegerField(null=True)
    error_code = models.CharField(max_length=32, null=True)
    retryable = models.BooleanField(default=False)
    recorded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["job_id", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["job", "stage"], name="support_one_execution_per_job_stage"
            ),
        ]


class AIUsagePolicy(models.Model):
    """One configuration per workspace database."""

    daily_output_limit = models.PositiveBigIntegerField(null=True)
    metering_started_at = models.DateTimeField(default=timezone.now)


class AIUsagePrice(models.Model):
    provider = models.CharField(max_length=40)
    model_name = models.CharField(max_length=200)
    effective_date = models.DateField()
    input_rate = models.DecimalField(max_digits=16, decimal_places=6)
    output_rate = models.DecimalField(max_digits=16, decimal_places=6)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["provider", "model_name", "effective_date"],
                name="usage_unique_rate_start",
            ),
            models.CheckConstraint(
                condition=models.Q(input_rate__gte=0, output_rate__gte=0),
                name="usage_nonnegative_rates",
            ),
        ]


class AIUsageAdmission(models.Model):
    counts_as_admission = models.BooleanField(default=True)
    id = models.UUIDField(primary_key=True)
    operation = models.CharField(max_length=12)
    admitted_at = models.DateTimeField(db_index=True)


class AIUsageAttempt(models.Model):
    admission = models.ForeignKey(
        AIUsageAdmission, related_name="attempts", on_delete=models.CASCADE
    )
    provider = models.CharField(max_length=40)
    model_name = models.CharField(max_length=200, null=True)
    observed_at = models.DateTimeField(default=timezone.now, db_index=True)
    completed = models.BooleanField(default=False)
    input_tokens = models.PositiveBigIntegerField(null=True)
    output_tokens = models.PositiveBigIntegerField(null=True)
    total_tokens = models.PositiveBigIntegerField(null=True)


class PrivacyOperation(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    actor_id = models.PositiveBigIntegerField(null=True)
    operator_ref = models.CharField(max_length=80, blank=True)
    case_id = models.UUIDField(null=True)
    action = models.CharField(max_length=24)
    status = models.CharField(max_length=16)
    target_id = models.UUIDField(null=True)
    scope_digest = models.CharField(max_length=64, blank=True)
    policy_version = models.PositiveIntegerField()
    counts = models.JSONField(default=dict)
    created_at = models.DateTimeField(default=timezone.now)
    finished_at = models.DateTimeField(null=True)

    class Meta:
        default_permissions = ()
        permissions = [
            ("export_customer_data", "Export customer privacy data"),
            ("erase_privacy_data", "Preview and execute privacy erasure"),
        ]


class PrivacyPolicy(models.Model):
    exceptions = models.JSONField(default=dict)
    workspace_id = models.UUIDField(default=uuid.uuid4, editable=False)
    version = models.PositiveIntegerField()
    owner = models.CharField(max_length=80)
    expired_proof_days = models.PositiveIntegerField(null=True)
    expired_invitation_days = models.PositiveIntegerField(null=True)
    operation_days = models.PositiveIntegerField(null=True)
    recovery_days = models.PositiveIntegerField(null=True)
    closed_customer_days = models.PositiveIntegerField(null=True)
    withdrawn_document_days = models.PositiveIntegerField(null=True)


class PrivacyPolicyRevision(models.Model):
    version = models.PositiveIntegerField(primary_key=True)
    approved_at = models.DateTimeField(default=timezone.now)
    owner = models.CharField(max_length=80)
    durations = models.JSONField()

    class Meta:
        default_permissions = ()


class PrivacyRecoveryRecord(models.Model):
    """Restricted to standalone recovery tooling; excluded from staff API responses."""

    operation_id = models.UUIDField(primary_key=True)
    target_id = models.UUIDField()
    kind = models.CharField(max_length=8)
    erased_at = models.DateTimeField(default=timezone.now)

    class Meta:
        default_permissions = ()


class ErasedEmailEvent(models.Model):
    fingerprint = models.CharField(max_length=64, primary_key=True)

    @staticmethod
    def key(mailbox, event_id):
        from hashlib import sha256

        return sha256(f"{mailbox}\0{event_id}".encode()).hexdigest()

    class Meta:
        default_permissions = ()
