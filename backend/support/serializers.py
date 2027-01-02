from collections.abc import Mapping

from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers
from rest_framework.serializers import as_serializer_error

from accounts.roles import VIEW_ANALYSIS_RESULT_PERMISSIONS
from config.workspace import workspace_atomic

from .chat_handoff import handoff_state
from .models import (
    BODY_MAX_LENGTH,
    AIAnalysis,
    AnalysisCategory,
    AnalysisJob,
    CommunicationChannel,
    Conversation,
    ConversationStatus,
    Customer,
    DraftResponse,
    DraftStatus,
    KnowledgeDocument,
    KnowledgePassage,
    KnowledgePublication,
    Message,
    MessageSender,
    TicketAction,
    TicketEvent,
)


class KnowledgeSearchSerializer(serializers.Serializer):
    query = serializers.CharField(max_length=500, trim_whitespace=False)
    scope = serializers.ChoiceField(
        choices=("active", "chatbot_approved"), default="active"
    )


class KnowledgeDocumentSerializer(serializers.ModelSerializer):
    class Meta:
        model = KnowledgeDocument
        fields = ("id", "filename", "created_at")
        read_only_fields = fields


class ManagedKnowledgeDocumentSerializer(KnowledgeDocumentSerializer):
    passage_count = serializers.IntegerField(read_only=True)
    semantic_passage_count = serializers.IntegerField(read_only=True)
    index_status = serializers.SerializerMethodField()
    source_format = serializers.SerializerMethodField()

    def get_index_status(self, document):
        return "ready" if document.has_index else "unsearchable"

    def get_source_format(self, document):
        return document.filename.rpartition(".")[2].lower()

    class Meta(KnowledgeDocumentSerializer.Meta):
        fields = (
            *KnowledgeDocumentSerializer.Meta.fields,
            "publication",
            "updated_at",
            "passage_count",
            "semantic_passage_count",
            "index_status",
            "source_format",
            "source_size",
        )
        read_only_fields = fields


class KnowledgePublicationSerializer(serializers.Serializer):
    publication = serializers.ChoiceField(choices=KnowledgePublication.choices)
    expected_updated_at = serializers.DateTimeField()


class KnowledgePassageSerializer(serializers.ModelSerializer):
    class Meta:
        model = KnowledgePassage
        fields = ("position", "text", "source_label")
        read_only_fields = fields


class CustomerSummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = Customer
        fields = ("id", "name", "email")
        read_only_fields = fields


class CustomerDirectorySerializer(CustomerSummarySerializer):
    class Meta(CustomerSummarySerializer.Meta):
        fields = (*CustomerSummarySerializer.Meta.fields, "created_at", "updated_at")
        read_only_fields = fields


class CustomerProfileSerializer(CustomerDirectorySerializer):
    account_reference = serializers.SerializerMethodField()

    def get_account_reference(self, customer):
        link = getattr(customer, "account_link", None)
        if link is None:
            return None
        return {"id": str(link.pk), "is_active": link.is_active}

    class Meta(CustomerDirectorySerializer.Meta):
        fields = (*CustomerDirectorySerializer.Meta.fields, "account_reference")
        read_only_fields = fields


class CustomerInputSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=200)
    email = serializers.EmailField(max_length=254)

    def to_internal_value(self, data):
        if isinstance(data, Mapping):
            errors = {}
            for name, value in data.items():
                if name not in self.fields:
                    errors[name] = ["This field is not accepted."]
                elif not isinstance(value, str):
                    errors[name] = ["Provide a string."]
            if errors:
                raise serializers.ValidationError(errors)
        return super().to_internal_value(data)

    def validate_email(self, value):
        return self.fields["email"].run_validation(value.lower())


class CustomerUpdateSerializer(CustomerInputSerializer):
    name = serializers.CharField(max_length=200, required=False)
    email = serializers.EmailField(max_length=254, required=False)
    expected_updated_at = serializers.DateTimeField()

    def validate(self, attrs):
        if not (attrs.keys() & {"name", "email"}):
            raise serializers.ValidationError("Provide a name or email to update.")
        return attrs


class ConversationSerializer(serializers.ModelSerializer):
    customer = CustomerSummarySerializer(read_only=True)

    def to_representation(self, instance):
        data = super().to_representation(instance)
        if (
            instance.channel == CommunicationChannel.CHAT
            and (session := getattr(instance, "chatsession", None)) is not None
        ):
            data["chat_state"] = handoff_state(session, instance)
        return data

    class Meta:
        model = Conversation
        fields = (
            "id",
            "subject",
            "status",
            "channel",
            "customer",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields


class ConversationQuerySerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=ConversationStatus.choices, required=False)
    channel = serializers.ChoiceField(
        choices=CommunicationChannel.choices, required=False
    )
    queue = serializers.ChoiceField(
        choices=("mine", "unassigned", "escalated"), required=False
    )


class TicketWorkflowSerializer(serializers.ModelSerializer):
    assignee = serializers.SlugRelatedField(
        source="assigned_to", slug_field="username", read_only=True
    )

    class Meta:
        model = Conversation
        fields = (
            "status",
            "assignee",
            "escalated_at",
            "escalation_reason",
            "updated_at",
        )
        read_only_fields = fields


class TicketActionSerializer(serializers.Serializer):
    action = serializers.ChoiceField(choices=TicketAction.choices)
    expected_updated_at = serializers.DateTimeField()
    assignee = serializers.CharField(max_length=150, required=False)
    reason = serializers.CharField(max_length=500, required=False)

    def to_internal_value(self, data):
        if (
            not isinstance(data, Mapping)
            or data.keys() - self.fields.keys()
            or not all(isinstance(value, str) for value in data.values())
        ):
            raise serializers.ValidationError("Provide a valid ticket action.")
        return super().to_internal_value(data)

    def validate(self, attrs):
        action = attrs["action"]
        if ("assignee" in attrs) != (action == TicketAction.ASSIGN) or (
            "reason" in attrs
        ) != (action == TicketAction.ESCALATE):
            raise serializers.ValidationError(
                "Provide an assignee only for assignment or a reason only for escalation."
            )
        return attrs


class TicketEventSerializer(serializers.ModelSerializer):
    class Meta:
        model = TicketEvent
        fields = (
            "id",
            "action",
            "actor",
            "assignee",
            "reason",
            "previous_status",
            "status",
            "created_at",
        )
        read_only_fields = fields


class MessageSerializer(serializers.ModelSerializer):
    def to_representation(self, instance):
        data = super().to_representation(instance)
        if instance.sender == MessageSender.CUSTOMER and getattr(
            instance, "analysis_job_id", None
        ):
            data["analysis_job_id"] = str(instance.analysis_job_id)
        request = self.context.get("request")
        if (
            instance.sender == MessageSender.CUSTOMER
            and request is not None
            and request.method == "GET"
            and request.user.has_perms(VIEW_ANALYSIS_RESULT_PERMISSIONS)
            and (event := getattr(instance, "channel_event", None)) is not None
        ):
            if event.automatic_analysis_job_id:
                data["automatic_analysis"] = {
                    "job_id": str(event.automatic_analysis_job_id)
                }
            elif event.automatic_analysis_skip:
                data["automatic_analysis"] = {"reason": event.automatic_analysis_skip}
        return data

    class Meta:
        model = Message
        fields = ("id", "sender", "content", "created_at")
        read_only_fields = fields


class AutomationSettingsSerializer(serializers.Serializer):
    revision = serializers.IntegerField(min_value=0, max_value=2**31 - 1)
    analyze_inbound = serializers.BooleanField()
    draft_automatically = serializers.BooleanField()
    escalate_high_urgency = serializers.BooleanField()
    require_distinct_sender = serializers.BooleanField()
    route_category = serializers.ChoiceField(
        choices=AnalysisCategory.choices, allow_blank=True
    )
    route_assignee = serializers.CharField(max_length=150, allow_blank=True)

    def validate(self, attrs):
        if self.initial_data.keys() - self.fields.keys():
            raise serializers.ValidationError(
                "Provide only supported automation settings."
            )
        if bool(attrs["route_category"]) != bool(attrs["route_assignee"]):
            raise serializers.ValidationError(
                "Provide both a routing category and an assignee, or clear both."
            )
        return attrs


class AIAnalysisSerializer(serializers.ModelSerializer):
    message_id = serializers.UUIDField(read_only=True)

    class Meta:
        model = AIAnalysis
        fields = (
            "id",
            "message_id",
            "category",
            "sentiment",
            "urgency",
            "confidence",
            "detected_language",
        )
        read_only_fields = fields


class PendingDraftSerializer(serializers.ModelSerializer):
    text = serializers.CharField(source="content", read_only=True)
    requires_human_review = serializers.SerializerMethodField()

    def get_requires_human_review(self, draft):
        return draft.status == DraftStatus.PENDING

    class Meta:
        model = DraftResponse
        fields = ("id", "text", "status", "requires_human_review", "language")
        read_only_fields = fields


class MessageAnalysisSerializer(serializers.Serializer):
    analysis = AIAnalysisSerializer(read_only=True)
    draft = PendingDraftSerializer(read_only=True, allow_null=True)


class AnalysisJobSerializer(serializers.ModelSerializer):
    analysis = AIAnalysisSerializer(read_only=True, allow_null=True)
    draft = PendingDraftSerializer(read_only=True, allow_null=True)

    class Meta:
        model = AnalysisJob
        fields = (
            "id",
            "status",
            "created_at",
            "started_at",
            "finished_at",
            "error_code",
            "analysis",
            "draft",
        )
        read_only_fields = fields


class DraftSerializer(PendingDraftSerializer):
    message_id = serializers.UUIDField(read_only=True)
    reviewed_by_id = serializers.ReadOnlyField()

    class Meta(PendingDraftSerializer.Meta):
        fields = (
            *PendingDraftSerializer.Meta.fields,
            "message_id",
            "reviewed_by_id",
            "reviewed_at",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields


class DraftMutationSerializer(serializers.Serializer):
    expected_updated_at = serializers.DateTimeField()

    def to_internal_value(self, data):
        if isinstance(data, Mapping):
            if data.keys() - self.fields.keys():
                raise serializers.ValidationError(
                    {"non_field_errors": ["Unexpected draft fields."]}
                )
            errors = {
                name: ["Provide a string."]
                for name, value in data.items()
                if not isinstance(value, str)
            }
            if errors:
                raise serializers.ValidationError(errors)
        return super().to_internal_value(data)


class DraftEditSerializer(DraftMutationSerializer):
    text = serializers.CharField(max_length=BODY_MAX_LENGTH, trim_whitespace=False)

    def validate_text(self, value):
        if not value.strip():
            raise serializers.ValidationError("Provide nonblank draft text.")
        return value


class DraftReviewSerializer(DraftMutationSerializer):
    decision = serializers.ChoiceField(
        choices=(DraftStatus.APPROVED, DraftStatus.REJECTED)
    )


class SupportCreateSerializer(serializers.ModelSerializer):
    def to_internal_value(self, data):
        if isinstance(data, Mapping):
            errors = {}
            for name, value in data.items():
                if name not in self.fields:
                    errors[name] = ["This field is not accepted."]
                elif not isinstance(value, str):
                    errors[name] = ["Provide a string."]
            if errors:
                raise serializers.ValidationError(errors)
        return super().to_internal_value(data)

    def create(self, validated_data):
        instance = self.Meta.model(**validated_data)
        try:
            with workspace_atomic():
                instance.full_clean()
                instance.save(force_insert=True)
        except DjangoValidationError as exc:
            field_names = {
                field.source: field.field_name for field in self.fields.values()
            }
            errors = {
                field_names.get(name, name): errors
                for name, errors in as_serializer_error(exc).items()
            }
            raise serializers.ValidationError(errors) from None
        return instance


class ConversationCreateSerializer(SupportCreateSerializer):
    customer_id = serializers.PrimaryKeyRelatedField(
        source="customer",
        queryset=Customer.objects.all(),
        pk_field=serializers.UUIDField(),
        error_messages={"does_not_exist": "Customer does not exist."},
    )

    class Meta:
        model = Conversation
        fields = ("customer_id", "subject")
        extra_kwargs = {"subject": {"trim_whitespace": False}}


class MessageCreateSerializer(SupportCreateSerializer):
    sender = serializers.ChoiceField(choices=[MessageSender.AGENT])

    class Meta:
        model = Message
        fields = ("sender", "content")
        extra_kwargs = {"content": {"trim_whitespace": False}}

    def create(self, validated_data):
        return super().create(
            {**validated_data, "conversation": self.context["conversation"]}
        )
