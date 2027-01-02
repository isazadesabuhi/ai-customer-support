import logging
from datetime import timedelta

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import DatabaseError
from django.db.models import OuterRef, Q, Subquery
from django.urls import reverse
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.utils.functional import cached_property
from django.views.decorators.cache import never_cache
from rest_framework import generics, serializers, status
from rest_framework.exceptions import APIException, NotFound, Throttled, ValidationError
from rest_framework.parsers import JSONParser
from rest_framework.renderers import JSONRenderer
from rest_framework.response import Response

from accounts.roles import (
    ADD_CONVERSATION,
    ADD_CUSTOMER,
    ADD_KNOWLEDGE_DOCUMENT,
    ADD_MESSAGE,
    ANALYZE_MESSAGE_PERMISSIONS,
    CHANGE_CONVERSATION,
    CHANGE_CUSTOMER,
    CHANGE_DRAFT_RESPONSE,
    CHANGE_KNOWLEDGE_DOCUMENT,
    GENERATE_CONVERSATION_SUMMARY_PERMISSIONS,
    REVIEW_DRAFT_RESPONSE,
    VIEW_AI_ANALYSIS,
    VIEW_ANALYSIS_RESULT_PERMISSIONS,
    VIEW_CONVERSATION,
    VIEW_CONVERSATION_SUMMARY_PERMISSIONS,
    VIEW_CUSTOMER,
    VIEW_DRAFT_RESPONSE,
    VIEW_KNOWLEDGE_DOCUMENT,
    VIEW_MESSAGE,
    VIEW_MESSAGE_DRAFT_PERMISSIONS,
)
from ai.languages import LANGUAGES
from config.api import api_exception_handler
from config.observability import emit_event
from config.workspace import workspace_atomic

from .analysis import InvalidAnalysisTarget, MessageAnalysisResult
from .analysis_jobs import enqueue_analysis
from .analysis_limits import (
    AnalysisLimitConfigurationError,
    AnalysisLimitExceeded,
)
from .automation_rules import (
    PolicyConflict,
    current_policy,
    policy_settings,
    update_policy,
)
from .channels import ChannelConflict
from .chat_admin import WidgetSettingsSerializer
from .chat_analytics import REPORT_DAYS, chat_analytics
from .chat_handoff import (
    handoff_state,
    publish_staff_reply,
    staff_chat_access,
    staff_chat_events,
    take_over_chat,
)
from .chat_sessions import ChatError, parse_public_uuid
from .chat_settings import widget_access_revision
from .chat_views import chat_message_data
from .conversation_summaries import (
    enqueue_conversation_summary,
    get_conversation_summary,
)
from .customer_profiles import (
    DuplicateCustomerEmail,
    StaleCustomerProfile,
    create_customer,
    update_customer,
)
from .dashboard import support_dashboard
from .document_ingestion import KnowledgeDocumentUploadParser, ingest_document
from .document_search import search_documents
from .feedback import feedback_state, issue_feedback
from .knowledge_management import (
    StaleKnowledgeDocument,
    managed_documents,
    update_document_publication,
)
from .models import (
    AnalysisJob,
    ChatSession,
    ChatWidget,
    CommunicationChannel,
    Conversation,
    Customer,
    DraftResponse,
    DraftStatus,
    KnowledgeDocument,
    KnowledgePassage,
    Message,
)
from .outbound_email import ApprovalRequired, describe_delivery, queue_email_reply
from .pagination import SupportPagination
from .permissions import HasSupportManagerPermissions, HasSupportPermissions
from .serializers import (
    AnalysisJobSerializer,
    AutomationSettingsSerializer,
    ConversationCreateSerializer,
    ConversationQuerySerializer,
    ConversationSerializer,
    CustomerDirectorySerializer,
    CustomerInputSerializer,
    CustomerProfileSerializer,
    CustomerUpdateSerializer,
    DraftEditSerializer,
    DraftReviewSerializer,
    DraftSerializer,
    KnowledgeDocumentSerializer,
    KnowledgePassageSerializer,
    KnowledgePublicationSerializer,
    KnowledgeSearchSerializer,
    ManagedKnowledgeDocumentSerializer,
    MessageAnalysisSerializer,
    MessageCreateSerializer,
    MessageSerializer,
    TicketActionSerializer,
    TicketEventSerializer,
    TicketWorkflowSerializer,
)
from .ticket_workflow import InvalidAssignee, TicketConflict, change_ticket

logger = logging.getLogger(__name__)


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


class SupportDashboardView(SupportAPIView):
    permission_classes = (HasSupportManagerPermissions,)
    support_permissions = {
        "GET": (VIEW_CONVERSATION, VIEW_AI_ANALYSIS, VIEW_DRAFT_RESPONSE),
    }

    def get(self, request):
        try:
            dashboard = support_dashboard()
        except DatabaseError:
            return Response(
                {"detail": "Dashboard data is temporarily unavailable."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        return Response(dashboard)


class ChatAnalyticsView(SupportAPIView):
    permission_classes = (HasSupportManagerPermissions,)
    support_permissions = {"GET": (VIEW_CONVERSATION, VIEW_MESSAGE)}

    def get(self, request):
        periods = request.query_params.getlist("days")
        if periods and (
            len(periods) != 1 or periods[0] not in {str(days) for days in REPORT_DAYS}
        ):
            raise ValidationError(
                {"days": "Choose a reporting window of 7, 30 or 90 days."}
            )
        try:
            return Response(chat_analytics(days=int(periods[0]) if periods else 30))
        except DatabaseError:
            return Response(
                {"detail": "Chat analytics are temporarily unavailable."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )


class KnowledgeDocumentListView(SupportAPIView, generics.ListAPIView):
    support_permissions = {
        "GET": (VIEW_KNOWLEDGE_DOCUMENT,),
        "POST": (ADD_KNOWLEDGE_DOCUMENT,),
    }
    permission_classes = (HasSupportManagerPermissions,)
    parser_classes = (KnowledgeDocumentUploadParser,)
    pagination_class = SupportPagination
    serializer_class = KnowledgeDocumentSerializer
    queryset = KnowledgeDocument.objects.only("id", "filename", "created_at")

    def get_queryset(self):
        if self.request.query_params.get("management") == "1":
            return managed_documents()
        return super().get_queryset()

    def get_serializer_class(self):
        if (
            self.request is not None
            and self.request.method == "GET"
            and self.request.query_params.get("management") == "1"
        ):
            return ManagedKnowledgeDocumentSerializer
        return super().get_serializer_class()

    def post(self, request):
        if not request.data:
            raise ValidationError({"detail": "Provide a document to upload."})
        document, created = ingest_document(**request.data, uploaded_by=request.user)
        return Response(
            self.get_serializer(document).data,
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )


class KnowledgeSearchView(SupportAPIView):
    permission_classes = (HasSupportManagerPermissions,)
    support_permissions = {
        "GET": (VIEW_KNOWLEDGE_DOCUMENT,),
        "POST": (VIEW_KNOWLEDGE_DOCUMENT,),
    }
    serializer_class = KnowledgeSearchSerializer

    def post(self, request):
        if (
            not isinstance(request.data, dict)
            or request.data.keys() - {"query", "scope"}
            or not isinstance(request.data.get("query"), str)
        ):
            raise ValidationError({"detail": "Provide a JSON object with a query."})
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return Response({"results": search_documents(**serializer.validated_data)})


class ManagedKnowledgeDocumentView(SupportAPIView, generics.RetrieveAPIView):
    permission_classes = (HasSupportManagerPermissions,)
    support_permissions = {
        "GET": (VIEW_KNOWLEDGE_DOCUMENT,),
        "PATCH": (VIEW_KNOWLEDGE_DOCUMENT, CHANGE_KNOWLEDGE_DOCUMENT),
    }
    serializer_class = ManagedKnowledgeDocumentSerializer

    def get_queryset(self):
        return managed_documents()

    def patch(self, request, pk):
        document = self.get_object()
        if (
            not isinstance(request.data, dict)
            or set(request.data) != {"publication", "expected_updated_at"}
            or not all(isinstance(value, str) for value in request.data.values())
        ):
            raise ValidationError(
                {"detail": "Provide publication and expected_updated_at."}
            )
        serializer = KnowledgePublicationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            updated = update_document_publication(
                document.pk, **serializer.validated_data
            )
        except KnowledgeDocument.DoesNotExist:
            raise NotFound from None
        except StaleKnowledgeDocument:
            return Response(
                {
                    "code": "stale_document",
                    "detail": "The document changed. Reload it before editing.",
                },
                status=status.HTTP_409_CONFLICT,
            )
        return Response(self.get_serializer(updated).data)


class KnowledgeDocumentPassagesView(SupportAPIView, generics.ListAPIView):
    permission_classes = (HasSupportManagerPermissions,)
    support_permissions = {"GET": (VIEW_KNOWLEDGE_DOCUMENT,)}
    serializer_class = KnowledgePassageSerializer
    pagination_class = SupportPagination

    def get_queryset(self):
        document = generics.get_object_or_404(
            KnowledgeDocument.objects.only("id"), pk=self.kwargs["pk"]
        )
        self.check_object_permissions(self.request, document)
        return (
            KnowledgePassage.objects.filter(document=document)
            .only("position", "text", "source_label")
            .order_by("position")
        )


class ConversationListView(SupportListCreateView):
    support_permissions = {"GET": (VIEW_CONVERSATION,), "POST": (ADD_CONVERSATION,)}
    queryset = Conversation.objects.select_related("customer", "chatsession")
    serializer_class = ConversationSerializer
    create_serializer_class = ConversationCreateSerializer

    def get_queryset(self):
        params = self.request.query_params
        if len(params.getlist("status")) > 1:
            raise ValidationError({"status": ["Provide one status."]})
        if len(params.getlist("channel")) > 1:
            raise ValidationError({"channel": ["Provide one channel."]})
        if len(params.getlist("queue")) > 1:
            raise ValidationError({"queue": ["Provide one ticket queue."]})
        query = ConversationQuerySerializer(data=params.dict())
        query.is_valid(raise_exception=True)
        filters = dict(query.validated_data)
        queue = filters.pop("queue", None)
        if queue == "mine":
            filters["assigned_to_id"] = self.request.user.pk
        elif queue == "unassigned":
            filters["assigned_to__isnull"] = True
        elif queue == "escalated":
            filters["escalated_at__isnull"] = False
        return super().get_queryset().filter(**filters)


def _duplicate_customer_response():
    return Response(
        {
            "code": "duplicate_email",
            "detail": "A customer with this email already exists.",
        },
        status=status.HTTP_409_CONFLICT,
    )


class CustomerListView(SupportAPIView, generics.ListAPIView):
    support_permissions = {
        "GET": (VIEW_CUSTOMER,),
        "POST": (VIEW_CUSTOMER, ADD_CUSTOMER),
    }
    serializer_class = CustomerDirectorySerializer
    pagination_class = SupportPagination
    queryset = Customer.objects.all()

    def get_queryset(self):
        query = self.request.query_params.getlist("q")
        if len(query) > 1 or (query and len(query[0]) > 254):
            raise ValidationError(
                {"q": ["Provide one search of up to 254 characters."]}
            )
        queryset = super().get_queryset()
        if query and (term := query[0].strip()):
            queryset = queryset.filter(
                Q(name__icontains=term) | Q(email__icontains=term)
            )
        return queryset

    def post(self, request):
        serializer = CustomerInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            customer = create_customer(**serializer.validated_data)
        except DuplicateCustomerEmail:
            return _duplicate_customer_response()
        return Response(
            CustomerProfileSerializer(customer).data, status=status.HTTP_201_CREATED
        )


class CustomerDetailView(SupportAPIView, generics.RetrieveAPIView):
    support_permissions = {
        "GET": (VIEW_CUSTOMER,),
        "PATCH": (VIEW_CUSTOMER, CHANGE_CUSTOMER),
    }
    serializer_class = CustomerProfileSerializer
    queryset = Customer.objects.select_related("account_link")

    def patch(self, request, pk):
        customer = self.get_object()
        serializer = CustomerUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            customer = update_customer(customer.pk, **serializer.validated_data)
        except Customer.DoesNotExist:
            raise NotFound from None
        except DuplicateCustomerEmail:
            return _duplicate_customer_response()
        except StaleCustomerProfile:
            return Response(
                {
                    "code": "stale_profile",
                    "detail": "The profile changed. Reload it before editing.",
                },
                status=status.HTTP_409_CONFLICT,
            )
        return Response(self.get_serializer(customer).data)


class CustomerConversationsView(SupportAPIView, generics.ListAPIView):
    support_permissions = {"GET": (VIEW_CUSTOMER, VIEW_CONVERSATION)}
    serializer_class = ConversationSerializer
    pagination_class = SupportPagination

    def get_queryset(self):
        customer = generics.get_object_or_404(Customer, pk=self.kwargs["pk"])
        self.check_object_permissions(self.request, customer)
        return customer.conversations.select_related("customer", "chatsession")


class ChatSettingsListView(SupportListCreateView):
    permission_classes = (HasSupportManagerPermissions,)
    grants = (VIEW_CONVERSATION, CHANGE_CONVERSATION)
    support_permissions = {"GET": grants, "POST": grants}
    serializer_class = WidgetSettingsSerializer
    create_serializer_class = WidgetSettingsSerializer
    queryset = ChatWidget.objects.order_by("id")
    pagination_class = SupportPagination


class ChatSettingsDetailView(SupportAPIView, generics.RetrieveAPIView):
    permission_classes = (HasSupportManagerPermissions,)
    support_permissions = {
        "GET": ChatSettingsListView.grants,
        "PATCH": ChatSettingsListView.grants,
    }
    serializer_class = WidgetSettingsSerializer
    queryset = ChatWidget.objects.all()

    @workspace_atomic
    def patch(self, request, pk):
        widget = generics.get_object_or_404(
            self.get_queryset().select_for_update(), pk=pk
        )
        self.check_object_permissions(request, widget)
        inputs = self.get_serializer(widget, data=request.data, partial=True)
        inputs.is_valid(raise_exception=True)
        if inputs.validated_data.get("revision") != widget.revision:
            return Response(
                {"detail": "Widget settings changed. Reload before saving."}, status=409
            )
        inputs.save(
            revision=widget.revision + 1,
            access_revision=widget_access_revision(
                widget,
                enabled=inputs.validated_data.get("enabled", widget.enabled),
                origins=inputs.validated_data.get(
                    "allowed_origins", widget.allowed_origins
                ),
            ),
        )
        return Response(inputs.data)


class AutomationSettingsView(SupportAPIView):
    permission_classes = (HasSupportManagerPermissions,)
    grants = (VIEW_CONVERSATION, CHANGE_CONVERSATION, REVIEW_DRAFT_RESPONSE)
    support_permissions = {"GET": grants, "PATCH": grants}
    serializer_class = AutomationSettingsSerializer

    def get(self, request):
        return Response(policy_settings(current_policy()))

    def patch(self, request):
        inputs = self.get_serializer(data=request.data)
        inputs.is_valid(raise_exception=True)
        try:
            return Response(update_policy(request.user, **inputs.validated_data))
        except PolicyConflict:
            return Response(
                {"detail": "Automation settings changed. Reload them before saving."},
                status=status.HTTP_409_CONFLICT,
            )
        except InvalidAssignee as error:
            raise ValidationError({"route_assignee": [str(error)]}) from None


class ConversationDetailView(SupportAPIView, generics.RetrieveAPIView):
    support_permissions = {"GET": (VIEW_CONVERSATION,)}
    queryset = Conversation.objects.select_related("customer", "chatsession")
    serializer_class = ConversationSerializer


class StaffFeedbackView(SupportAPIView):
    support_permissions = {
        "GET": (VIEW_CONVERSATION, VIEW_MESSAGE, ADD_MESSAGE),
        "POST": (VIEW_CONVERSATION, VIEW_MESSAGE, ADD_MESSAGE),
    }

    def _email_ticket(self, pk):
        ticket = generics.get_object_or_404(
            Conversation, pk=pk, channel=CommunicationChannel.EMAIL
        )
        self.check_object_permissions(self.request, ticket)
        return ticket

    def get(self, request, pk):
        return Response(feedback_state(self._email_ticket(pk)))

    def post(self, request, pk):
        ticket = self._email_ticket(pk)
        if request.data:
            raise ValidationError({"detail": "This request takes no fields."})
        try:
            return Response(
                issue_feedback(ticket.pk, CommunicationChannel.EMAIL), status=201
            )
        except ChatError as error:
            return Response({"code": error.code}, status=error.status)


class StaffChatView(SupportAPIView):
    grants = (VIEW_CONVERSATION, VIEW_MESSAGE)
    support_permissions = {
        "GET": grants,
        "POST": (*grants, CHANGE_CONVERSATION, ADD_MESSAGE),
    }

    def _session(self, pk, *, lock=False):
        queryset = ChatSession.objects.select_related("widget", "conversation")
        if lock:
            queryset = queryset.select_for_update(of=("self",))
        session = generics.get_object_or_404(queryset, conversation_id=pk)
        self.check_object_permissions(self.request, session.conversation)
        return session

    def _state(self, session, ticket, user):
        state = handoff_state(session, ticket)
        allowed = staff_chat_access(session, ticket, user)
        return {
            "state": state,
            "can_take_over": allowed
            and (state != "human" or ticket.assigned_to_id is None),
            "can_reply": allowed
            and state == "human"
            and ticket.assigned_to_id == user.pk,
        }

    def get(self, request, pk):
        session = self._session(pk)
        events = list(staff_chat_events(session).order_by("-pk")[:30])
        return Response(
            {
                **self._state(session, session.conversation, request.user),
                "results": [chat_message_data(event) for event in reversed(events)],
            }
        )

    @workspace_atomic
    def post(self, request, pk):
        session = self._session(pk, lock=True)
        ticket = Conversation.objects.select_for_update().get(pk=pk)
        session.widget = ChatWidget.objects.select_for_update().get(
            pk=session.widget_id
        )
        body = request.data
        if not isinstance(body, dict):
            raise ValidationError({"detail": "Provide a valid chat action."})
        try:
            if body == {"action": "takeover"}:
                ticket = take_over_chat(session, ticket, request.user)
                return Response(self._state(session, ticket, request.user))
            if body.get("action") != "reply" or set(body) != {
                "action",
                "client_id",
                "text",
            }:
                raise ValidationError({"detail": "Provide a valid chat action."})
            event, created = publish_staff_reply(
                session,
                ticket,
                request.user,
                parse_public_uuid(body["client_id"]),
                body["text"],
            )
        except ChatError as error:
            return Response({"code": error.code}, status=error.status)
        return Response(chat_message_data(event), status=201 if created else 200)


class TicketWorkflowView(SupportAPIView, generics.RetrieveAPIView):
    support_permissions = {
        "GET": (VIEW_CONVERSATION,),
        "PATCH": (VIEW_CONVERSATION, CHANGE_CONVERSATION),
    }
    queryset = Conversation.objects.select_related("assigned_to")
    serializer_class = TicketWorkflowSerializer

    def patch(self, request, pk):
        ticket = self.get_object()
        inputs = TicketActionSerializer(data=request.data)
        inputs.is_valid(raise_exception=True)
        try:
            changed = change_ticket(
                ticket.pk, actor=request.user, **inputs.validated_data
            )
        except Conversation.DoesNotExist:
            raise NotFound from None
        except InvalidAssignee as error:
            raise ValidationError({"assignee": [str(error)]}) from None
        except TicketConflict as error:
            return Response({"detail": str(error)}, status=status.HTTP_409_CONFLICT)
        return Response(self.get_serializer(changed).data)


class TicketEventsView(SupportAPIView, generics.ListAPIView):
    support_permissions = {"GET": (VIEW_CONVERSATION,)}
    serializer_class = TicketEventSerializer
    pagination_class = SupportPagination

    def get_queryset(self):
        ticket = generics.get_object_or_404(
            Conversation.objects.only("id"), pk=self.kwargs["pk"]
        )
        self.check_object_permissions(self.request, ticket)
        return ticket.ticket_events.all()


class ConversationSummaryView(SupportAPIView):
    serializer_class = serializers.Serializer
    support_permissions = {
        "GET": VIEW_CONVERSATION_SUMMARY_PERMISSIONS,
        "POST": GENERATE_CONVERSATION_SUMMARY_PERMISSIONS,
    }

    def get_object(self):
        conversation = generics.get_object_or_404(Conversation, pk=self.kwargs["pk"])
        self.check_object_permissions(self.request, conversation)
        return conversation

    def get(self, request, pk):
        return Response(get_conversation_summary(self.get_object()))

    def post(self, request, pk):
        if request.data != {}:
            raise ValidationError(
                {"detail": "Provide an empty JSON object or omit the body."}
            )
        try:
            result = enqueue_conversation_summary(
                self.get_object(), requested_by=request.user
            )
        except Conversation.DoesNotExist:
            raise NotFound from None
        except AnalysisLimitExceeded as error:
            raise AnalysisLimitThrottled(error) from None
        except AnalysisLimitConfigurationError:
            raise AnalysisLimitConfigurationUnavailable from None
        if result["status"] == "empty":
            return Response({"code": "no_messages"}, status=status.HTTP_409_CONFLICT)
        if result["status"] == "current":
            return Response(result)
        return Response(result, status=status.HTTP_202_ACCEPTED)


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
        messages = self.conversation.messages.select_related("channel_event")
        if self.request.user.has_perms(VIEW_ANALYSIS_RESULT_PERMISSIONS):
            latest = AnalysisJob.objects.filter(
                message_id=OuterRef("pk"), conversation_id=self.conversation.pk
            ).order_by("-created_at", "-id")
            messages = messages.annotate(
                analysis_job_id=Subquery(latest.values("pk")[:1])
            )
        return messages

    def get_serializer_context(self):
        return {**super().get_serializer_context(), "conversation": self.conversation}


class MessageTargetAPIView(SupportAPIView):
    def get_target(self, conversation_id, message_id):
        conversation = generics.get_object_or_404(Conversation, pk=conversation_id)
        self.check_object_permissions(self.request, conversation)
        message = generics.get_object_or_404(conversation.messages.all(), pk=message_id)
        self.check_object_permissions(self.request, message)
        return message


class MessageAnalysisView(MessageTargetAPIView):
    support_permissions = {
        "POST": ANALYZE_MESSAGE_PERMISSIONS,
        # The shared permission class looks up GET grants for HEAD and OPTIONS.
        "GET": ANALYZE_MESSAGE_PERMISSIONS,
    }
    serializer_class = AnalysisJobSerializer

    def post(self, request, conversation_id, message_id):
        data = request.data
        if not isinstance(data, dict) or data.keys() - {"language"}:
            raise ValidationError(
                {"non_field_errors": ["Provide only the optional language field."]}
            )
        language = data.get("language")
        if "language" in data and language not in LANGUAGES:
            raise ValidationError({"language": ["Choose en or fr."]})
        message = self.get_target(conversation_id, message_id)
        try:
            result = enqueue_analysis(
                message, requested_by=request.user, requested_language=language
            )
        except AnalysisLimitExceeded as error:
            emit_event(
                logger,
                "analysis.admission.rejected",
                level=logging.WARNING,
                quota_type=error.code,
                retry_after_seconds=error.retry_after,
            )
            raise AnalysisLimitThrottled(error) from None
        except AnalysisLimitConfigurationError:
            emit_event(
                logger,
                "analysis.admission.configuration_unavailable",
                level=logging.ERROR,
            )
            raise AnalysisLimitConfigurationUnavailable from None
        except InvalidAnalysisTarget:
            raise ValidationError(
                {"non_field_errors": ["Provide a valid customer-authored message."]}
            ) from None
        except Message.DoesNotExist:
            raise NotFound from None
        if isinstance(result, MessageAnalysisResult):
            emit_event(
                logger,
                "analysis.submission.replayed",
                outcome="completed",
            )
            return Response(MessageAnalysisSerializer(result).data)

        emit_event(
            logger,
            "analysis.submission.accepted",
            job_id=str(result.pk),
            outcome=result.status,
        )

        location = reverse(
            "support:analysis-job",
            args=[message.conversation_id, message.pk, result.pk],
        )
        return Response(
            self.get_serializer(result).data,
            status=status.HTTP_202_ACCEPTED,
            headers={"Location": location},
        )


class AnalysisLimitThrottled(Throttled):
    def __init__(self, error: AnalysisLimitExceeded):
        super().__init__(
            wait=error.retry_after,
            detail="Analysis capacity has been reached. Retry later.",
            code=error.code,
        )
        self.detail = {
            "code": error.code,
            "detail": "Analysis capacity has been reached. Retry later.",
        }


class AnalysisLimitConfigurationUnavailable(APIException):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    default_detail = {
        "code": "analysis_limits_unavailable",
        "detail": "Analysis capacity is temporarily unavailable.",
    }
    default_code = "analysis_limits_unavailable"


class AnalysisJobView(MessageTargetAPIView):
    support_permissions = {"GET": VIEW_ANALYSIS_RESULT_PERMISSIONS}
    serializer_class = AnalysisJobSerializer

    def get(self, request, conversation_id, message_id, job_id):
        message = self.get_target(conversation_id, message_id)
        job = generics.get_object_or_404(
            AnalysisJob.objects.select_related("analysis", "draft"),
            pk=job_id,
            message=message,
            conversation_id=message.conversation_id,
        )
        self.check_object_permissions(request, job)
        return Response(self.get_serializer(job).data)


class DraftConflict(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_code = "draft_conflict"


class MessageDraftListView(MessageTargetAPIView):
    support_permissions = {"GET": VIEW_MESSAGE_DRAFT_PERMISSIONS}
    serializer_class = DraftSerializer
    pagination_class = SupportPagination

    def get(self, request, conversation_id, message_id):
        message = self.get_target(conversation_id, message_id)
        page = self.paginate_queryset(message.draft_responses.all())
        return self.get_paginated_response(self.get_serializer(page, many=True).data)


class DraftTargetAPIView(MessageTargetAPIView):
    serializer_class = DraftSerializer

    def get_draft(self, conversation_id, message_id, draft_id, *, for_update=False):
        message = self.get_target(conversation_id, message_id)
        drafts = message.draft_responses.all()
        if for_update:
            drafts = drafts.select_for_update()
        draft = generics.get_object_or_404(drafts, pk=draft_id)
        self.check_object_permissions(self.request, draft)
        return draft

    def get_pending_draft(
        self, conversation_id, message_id, draft_id, *, expected_updated_at
    ):
        draft = self.get_draft(conversation_id, message_id, draft_id, for_update=True)
        if draft.status != DraftStatus.PENDING:
            raise DraftConflict("This draft has already been reviewed.")
        if draft.updated_at != expected_updated_at:
            raise DraftConflict("The draft changed. Refresh before trying again.")
        return draft

    def save_draft(self, draft, *, update_fields):
        try:
            draft.full_clean()
        except DjangoValidationError:
            raise ValidationError(
                {"non_field_errors": ["The draft contains invalid values."]}
            ) from None
        # PostgreSQL and the API preserve microseconds. Always advance the
        # revision while the row is locked, even if the wall clock repeats.
        draft.updated_at = max(
            timezone.now(), draft.updated_at + timedelta(microseconds=1)
        )
        DraftResponse.objects.filter(pk=draft.pk).update(
            updated_at=draft.updated_at,
            **{field: getattr(draft, field) for field in update_fields},
        )
        return Response(self.get_serializer(draft).data)


class MessageDraftDetailView(DraftTargetAPIView):
    support_permissions = {
        "GET": VIEW_MESSAGE_DRAFT_PERMISSIONS,
        "PATCH": (*VIEW_MESSAGE_DRAFT_PERMISSIONS, CHANGE_DRAFT_RESPONSE),
    }

    def get(self, request, conversation_id, message_id, draft_id):
        return Response(
            self.get_serializer(
                self.get_draft(conversation_id, message_id, draft_id)
            ).data
        )

    @workspace_atomic
    def patch(self, request, conversation_id, message_id, draft_id):
        inputs = DraftEditSerializer(data=request.data)
        inputs.is_valid(raise_exception=True)
        draft = self.get_pending_draft(
            conversation_id,
            message_id,
            draft_id,
            expected_updated_at=inputs.validated_data["expected_updated_at"],
        )
        draft.content = inputs.validated_data["text"]
        return self.save_draft(draft, update_fields=["content"])


class MessageDraftReviewView(DraftTargetAPIView):
    review_permissions = (*VIEW_MESSAGE_DRAFT_PERMISSIONS, REVIEW_DRAFT_RESPONSE)
    support_permissions = {"POST": review_permissions, "GET": review_permissions}

    @workspace_atomic
    def post(self, request, conversation_id, message_id, draft_id):
        inputs = DraftReviewSerializer(data=request.data)
        inputs.is_valid(raise_exception=True)
        draft = self.get_pending_draft(
            conversation_id,
            message_id,
            draft_id,
            expected_updated_at=inputs.validated_data["expected_updated_at"],
        )
        draft.status = inputs.validated_data["decision"]
        draft.reviewed_by = request.user
        draft.reviewed_at = timezone.now()
        return self.save_draft(
            draft, update_fields=["status", "reviewed_by", "reviewed_at"]
        )


class MessageDraftSendView(DraftTargetAPIView):
    support_permissions = {
        "GET": VIEW_MESSAGE_DRAFT_PERMISSIONS,
        "POST": (*VIEW_MESSAGE_DRAFT_PERMISSIONS, ADD_MESSAGE),
    }

    def get(self, request, conversation_id, message_id, draft_id):
        return Response(
            describe_delivery(
                self.get_draft(conversation_id, message_id, draft_id), request.user
            )
        )

    @workspace_atomic
    def post(self, request, conversation_id, message_id, draft_id):
        if request.data:
            raise ValidationError({"detail": "This request takes no fields."})
        draft = self.get_draft(conversation_id, message_id, draft_id, for_update=True)
        try:
            delivery, created = queue_email_reply(draft, request.user)
        except ApprovalRequired as error:
            raise DraftConflict(str(error)) from None
        except (ChannelConflict, ValueError):
            raise DraftConflict(
                "An approved draft and an enabled email mailbox are required."
            ) from None
        return Response(
            {"status": delivery.event.delivery_status, "available": False},
            status=status.HTTP_202_ACCEPTED if created else status.HTTP_200_OK,
        )
