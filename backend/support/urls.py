from django.urls import path

from .chat_views import CHAT_METHODS, chat_api
from .email_webhooks import postmark_delivery, postmark_inbound
from .feedback_views import customer_feedback
from .privacy_views import PrivacyOperationView, SubjectPrivacyView
from .views import (
    AnalysisJobView,
    AutomationSettingsView,
    ChatAnalyticsView,
    ChatSettingsDetailView,
    ChatSettingsListView,
    ConversationDetailView,
    ConversationListView,
    ConversationMessagesView,
    ConversationSummaryView,
    CustomerConversationsView,
    CustomerDetailView,
    CustomerListView,
    KnowledgeDocumentListView,
    KnowledgeDocumentPassagesView,
    KnowledgeSearchView,
    ManagedKnowledgeDocumentView,
    MessageAnalysisView,
    MessageDraftDetailView,
    MessageDraftListView,
    MessageDraftReviewView,
    MessageDraftSendView,
    StaffChatView,
    StaffFeedbackView,
    SupportDashboardView,
    TicketEventsView,
    TicketWorkflowView,
)

app_name = "support"

# DRF validates UUID lookups after permission checks and returns JSON 404s.
urlpatterns = [
    path(
        "privacy/customers/<uuid:pk>/export/",
        SubjectPrivacyView.as_view(),
        name="privacy-export",
    ),
    path(
        "privacy/customers/<uuid:pk>/erasure/",
        SubjectPrivacyView.as_view(action="preview"),
        name="privacy-customer-erasure",
    ),
    path(
        "privacy/documents/<uuid:pk>/erasure/",
        SubjectPrivacyView.as_view(action="preview", kind="document"),
        name="privacy-document-erasure",
    ),
    path(
        "privacy/operations/<uuid:pk>/",
        PrivacyOperationView.as_view(),
        name="privacy-operation",
    ),
    path("customer-feedback/", customer_feedback, name="customer-feedback"),
    path(
        "conversations/<uuid:pk>/feedback/",
        StaffFeedbackView.as_view(),
        name="staff-feedback",
    ),
    path("chat-analytics/", ChatAnalyticsView.as_view(), name="chat-analytics"),
    path("conversations/<uuid:pk>/chat/", StaffChatView.as_view(), name="staff-chat"),
    path("chat-settings/", ChatSettingsListView.as_view(), name="chat-settings-list"),
    path(
        "chat-settings/<uuid:pk>/",
        ChatSettingsDetailView.as_view(),
        name="chat-settings-detail",
    ),
    *[
        path(
            f"chat/v1/<uuid:widget_id>/{action}/",
            chat_api,
            {"action": action},
            name=f"chat-{action}",
        )
        for action in CHAT_METHODS
    ],
    path(
        "automation/settings/",
        AutomationSettingsView.as_view(),
        name="automation-settings",
    ),
    path("email/postmark/inbound/", postmark_inbound, name="postmark-inbound"),
    path("email/postmark/delivery/", postmark_delivery, name="postmark-delivery"),
    path("customers/", CustomerListView.as_view(), name="customer-list"),
    path("customers/<str:pk>/", CustomerDetailView.as_view(), name="customer-detail"),
    path(
        "customers/<str:pk>/conversations/",
        CustomerConversationsView.as_view(),
        name="customer-conversations",
    ),
    path("support-dashboard/", SupportDashboardView.as_view(), name="dashboard"),
    path(
        "knowledge-documents/search/",
        KnowledgeSearchView.as_view(),
        name="knowledge-search",
    ),
    path(
        "knowledge-documents/",
        KnowledgeDocumentListView.as_view(),
        name="knowledge-document-list",
    ),
    path(
        "knowledge-documents/<str:pk>/",
        ManagedKnowledgeDocumentView.as_view(),
        name="knowledge-document-detail",
    ),
    path(
        "knowledge-documents/<str:pk>/passages/",
        KnowledgeDocumentPassagesView.as_view(),
        name="knowledge-document-passages",
    ),
    path("conversations/", ConversationListView.as_view(), name="conversation-list"),
    path(
        "conversations/<str:pk>/",
        ConversationDetailView.as_view(),
        name="conversation-detail",
    ),
    path(
        "conversations/<str:pk>/messages/",
        ConversationMessagesView.as_view(),
        name="conversation-messages",
    ),
    path(
        "conversations/<str:pk>/summary/",
        ConversationSummaryView.as_view(),
        name="conversation-summary",
    ),
    path(
        "conversations/<str:pk>/workflow/",
        TicketWorkflowView.as_view(),
        name="ticket-workflow",
    ),
    path(
        "conversations/<str:pk>/workflow/events/",
        TicketEventsView.as_view(),
        name="ticket-events",
    ),
    path(
        "conversations/<str:conversation_id>/messages/<str:message_id>/analysis/",
        MessageAnalysisView.as_view(),
        name="message-analysis",
    ),
    path(
        "conversations/<str:conversation_id>/messages/<str:message_id>/analysis/jobs/<str:job_id>/",
        AnalysisJobView.as_view(),
        name="analysis-job",
    ),
    path(
        "conversations/<str:conversation_id>/messages/<str:message_id>/drafts/",
        MessageDraftListView.as_view(),
        name="draft-list",
    ),
    path(
        "conversations/<str:conversation_id>/messages/<str:message_id>/drafts/<str:draft_id>/",
        MessageDraftDetailView.as_view(),
        name="draft-detail",
    ),
    path(
        "conversations/<str:conversation_id>/messages/<str:message_id>/drafts/<str:draft_id>/review/",
        MessageDraftReviewView.as_view(),
        name="draft-review",
    ),
    path(
        "conversations/<str:conversation_id>/messages/<str:message_id>/drafts/<str:draft_id>/send/",
        MessageDraftSendView.as_view(),
        name="draft-send",
    ),
]
