from django.db import transaction
from django.utils.decorators import method_decorator
from django.utils.functional import cached_property
from django.views.decorators.cache import never_cache
from rest_framework import generics, status
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.parsers import JSONParser
from rest_framework.renderers import JSONRenderer
from rest_framework.response import Response

from accounts.roles import (
    ADD_CONVERSATION,
    ADD_MESSAGE,
    ANALYZE_MESSAGE_PERMISSIONS,
    VIEW_CONVERSATION,
    VIEW_MESSAGE,
)
from ai.workflow import AIWorkflowError, WorkflowFailure
from config.api import api_exception_handler

from .analysis import (
    AnalysisDraftWithheld,
    AnalysisTargetChanged,
    InvalidAnalysisTarget,
    analyze_message,
)
from .models import Conversation, Message
from .pagination import SupportPagination
from .permissions import HasSupportPermissions
from .serializers import (
    ConversationCreateSerializer,
    ConversationQuerySerializer,
    ConversationSerializer,
    MessageAnalysisSerializer,
    MessageCreateSerializer,
    MessageSerializer,
)


@method_decorator(never_cache, name="dispatch")
class SupportAPIView(generics.GenericAPIView):
    permission_classes = (HasSupportPermissions,)
    parser_classes = (JSONParser,)
    renderer_classes = (JSONRenderer,)

    def get_exception_handler(self):
        return api_exception_handler


class SupportListCreateView(SupportAPIView, generics.ListCreateAPIView):
    pagination_class = SupportPagination

    def create(self, request, *args, **kwargs):
        context = self.get_serializer_context()
        serializer = self.create_serializer_class(data=request.data, context=context)
        serializer.is_valid(raise_exception=True)
        self.perform_create(serializer)
        return Response(
            self.get_serializer(serializer.instance).data,
            status=status.HTTP_201_CREATED,
        )


class ConversationListView(SupportListCreateView):
    support_permissions = {"GET": (VIEW_CONVERSATION,), "POST": (ADD_CONVERSATION,)}
    queryset = Conversation.objects.select_related("customer")
    serializer_class = ConversationSerializer
    create_serializer_class = ConversationCreateSerializer

    def get_queryset(self):
        params = self.request.query_params
        if len(params.getlist("status")) > 1:
            raise ValidationError({"status": ["Provide one status."]})
        query = ConversationQuerySerializer(data=params.dict())
        query.is_valid(raise_exception=True)
        return super().get_queryset().filter(**query.validated_data)


class ConversationDetailView(SupportAPIView, generics.RetrieveAPIView):
    support_permissions = {"GET": (VIEW_CONVERSATION,)}
    queryset = Conversation.objects.select_related("customer")
    serializer_class = ConversationSerializer


class ConversationMessagesView(SupportListCreateView):
    support_permissions = {
        "GET": (VIEW_CONVERSATION, VIEW_MESSAGE),
        "POST": (VIEW_CONVERSATION, ADD_MESSAGE),
    }
    serializer_class = MessageSerializer
    create_serializer_class = MessageCreateSerializer

    @cached_property
    def conversation(self):
        parent = generics.get_object_or_404(Conversation, pk=self.kwargs["pk"])
        self.check_object_permissions(self.request, parent)
        return parent

    def get_queryset(self):
        return self.conversation.messages.all()

    def get_serializer_context(self):
        return {**super().get_serializer_context(), "conversation": self.conversation}


_WORKFLOW_HTTP_ERRORS = {
    WorkflowFailure.INVALID_OUTPUT: (
        status.HTTP_502_BAD_GATEWAY,
        "The analysis provider returned an invalid response.",
    ),
    WorkflowFailure.CONFIGURATION: (
        status.HTTP_503_SERVICE_UNAVAILABLE,
        "Analysis is temporarily unavailable.",
    ),
    WorkflowFailure.PROVIDER_UNAVAILABLE: (
        status.HTTP_503_SERVICE_UNAVAILABLE,
        "Analysis is temporarily unavailable.",
    ),
    WorkflowFailure.TIMEOUT: (
        status.HTTP_504_GATEWAY_TIMEOUT,
        "The analysis provider timed out.",
    ),
}


@method_decorator(transaction.non_atomic_requests, name="dispatch")
class MessageAnalysisView(SupportAPIView):
    support_permissions = {
        "POST": ANALYZE_MESSAGE_PERMISSIONS,
        # The shared permission class looks up GET grants for HEAD and OPTIONS.
        "GET": ANALYZE_MESSAGE_PERMISSIONS,
    }
    serializer_class = MessageAnalysisSerializer

    def post(self, request, conversation_id, message_id):
        if request.data != {}:
            raise ValidationError(
                {"non_field_errors": ["Provide an empty JSON object or omit the body."]}
            )
        conversation = generics.get_object_or_404(Conversation, pk=conversation_id)
        self.check_object_permissions(request, conversation)
        message = generics.get_object_or_404(conversation.messages.all(), pk=message_id)
        self.check_object_permissions(request, message)

        try:
            result = analyze_message(message)
        except InvalidAnalysisTarget:
            raise ValidationError(
                {"non_field_errors": ["Provide a valid customer-authored message."]}
            ) from None
        except Message.DoesNotExist:
            raise NotFound from None
        except AnalysisTargetChanged:
            return Response(
                {"detail": "The message changed during analysis. Refresh and retry."},
                status=status.HTTP_409_CONFLICT,
            )
        except AnalysisDraftWithheld:
            return Response(
                {
                    "code": "draft_withheld",
                    "detail": "The draft did not pass the safety check.",
                },
                status=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )
        except AIWorkflowError as exc:
            mapped = _WORKFLOW_HTTP_ERRORS.get(exc.failure)
            if mapped is None:
                raise
            code, detail = mapped
            return Response({"detail": detail}, status=code)

        return Response(
            self.get_serializer(result).data,
            status=status.HTTP_201_CREATED if result.draft else status.HTTP_200_OK,
        )
