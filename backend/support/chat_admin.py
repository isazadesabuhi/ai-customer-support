from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from rest_framework import serializers

from ai.languages import LANGUAGES

from .chat_settings import normalize_widget_origins, supported_chat_languages
from .models import ChatWidget


class WidgetSettingsSerializer(serializers.ModelSerializer):
    allowed_origins = serializers.ListField(
        child=serializers.CharField(max_length=254), max_length=20, required=False
    )
    supported_languages = serializers.ListField(
        child=serializers.ChoiceField(choices=LANGUAGES),
        allow_empty=False,
        max_length=len(LANGUAGES),
        required=False,
    )
    office_days = serializers.ListField(
        child=serializers.IntegerField(min_value=0, max_value=6),
        max_length=7,
        required=False,
    )
    office_start = serializers.TimeField(
        format="%H:%M", input_formats=["%H:%M"], required=False
    )
    office_end = serializers.TimeField(
        format="%H:%M", input_formats=["%H:%M"], required=False
    )
    accent_color = serializers.RegexField(r"\A#[0-9a-fA-F]{6}\Z", required=False)
    revision = serializers.IntegerField(
        min_value=0, max_value=2**31 - 1, required=False
    )

    class Meta:
        model = ChatWidget
        fields = (
            "id",
            "revision",
            "enabled",
            "allowed_origins",
            "title",
            "welcome_text",
            "accent_color",
            "default_language",
            "supported_languages",
            "office_timezone",
            "office_days",
            "office_start",
            "office_end",
            "handoff_enabled",
            "automated_replies",
        )
        read_only_fields = ("id",)

    def to_representation(self, instance):
        data = super().to_representation(instance)
        data["supported_languages"] = supported_chat_languages(instance)
        return data

    def validate_allowed_origins(self, values):
        try:
            return normalize_widget_origins(values)
        except ValueError as error:
            raise serializers.ValidationError(str(error)) from None

    def validate_office_timezone(self, value):
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError):
            raise serializers.ValidationError(
                "Use an IANA timezone such as Europe/Paris."
            ) from None
        return value

    def validate(self, attrs):
        if self.initial_data.keys() - (self.fields.keys() - {"id"}):
            raise serializers.ValidationError("Provide only supported widget settings.")
        instance = self.instance or ChatWidget()
        if self.instance is None and "revision" in attrs:
            raise serializers.ValidationError(
                {"revision": "A new widget starts at revision zero."}
            )
        if attrs.get("enabled", instance.enabled) and not attrs.get(
            "allowed_origins", instance.allowed_origins
        ):
            raise serializers.ValidationError(
                {"allowed_origins": "Add an origin before enabling a widget."}
            )
        languages = attrs.get("supported_languages", supported_chat_languages(instance))
        if attrs.get(
            "default_language", instance.default_language
        ) not in languages or len(set(languages)) != len(languages):
            raise serializers.ValidationError(
                {
                    "supported_languages": "Include the default and choose each language once."
                }
            )
        if attrs.get("office_start", instance.office_start) >= attrs.get(
            "office_end", instance.office_end
        ):
            raise serializers.ValidationError(
                {"office_end": "Choose a closing time later than the opening time."}
            )
        for field in ("title", "welcome_text"):
            if any(
                not char.isprintable() and (field == "title" or char != "\n")
                for char in attrs.get(field, "")
            ):
                raise serializers.ValidationError(
                    {field: "Use plain text without control characters."}
                )
        return attrs
