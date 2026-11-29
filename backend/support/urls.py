from django.urls import path

from .views import (
    AnalysisJobView,
    ConversationDetailView,
    ConversationListView,
    ConversationMessagesView,
    MessageAnalysisView,
)

app_name = "support"

# DRF validates UUID lookups after permission checks and returns JSON 404s.
urlpatterns = [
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
        "conversations/<str:conversation_id>/messages/<str:message_id>/analysis/",
        MessageAnalysisView.as_view(),
        name="message-analysis",
    ),
    path(
        "conversations/<str:conversation_id>/messages/<str:message_id>/analysis/jobs/<str:job_id>/",
        AnalysisJobView.as_view(),
        name="analysis-job",
    ),
]
