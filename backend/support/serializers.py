from collections.abc import Mapping

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from rest_framework import serializers
from rest_framework.serializers import as_serializer_error

from .models import (
    AIAnalysis,
    AnalysisJob,
    Conversation,
    ConversationStatus,
    Customer,
    DraftResponse,
    Message,
    MessageSender,
)


class CustomerSummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = Customer
        fields = ("id", "name", "email")
        read_only_fields = fields


class ConversationSerializer(serializers.ModelSerializer):
    customer = CustomerSummarySerializer(read_only=True)

    class Meta:
        model = Conversation
        fields = ("id", "subject", "status", "customer", "created_at", "updated_at")
        read_only_fields = fields


class ConversationQuerySerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=ConversationStatus.choices, required=False)


class MessageSerializer(serializers.ModelSerializer):
    class Meta:
        model = Message
        fields = ("id", "sender", "content", "created_at")
        read_only_fields = fields


class AIAnalysisSerializer(serializers.ModelSerializer):
    message_id = serializers.UUIDField(read_only=True)

    class Meta:
        model = AIAnalysis
        fields = ("id", "message_id", "category", "sentiment", "urgency", "confidence")
        read_only_fields = fields


class PendingDraftSerializer(serializers.ModelSerializer):
    text = serializers.CharField(source="content", read_only=True)
    requires_human_review = serializers.BooleanField(default=True, read_only=True)

    class Meta:
        model = DraftResponse
        fields = ("id", "text", "status", "requires_human_review")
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
            with transaction.atomic():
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
