SUPPORT_AGENT_GROUP = "Support Agent"
SUPPORT_MANAGER_GROUP = "Support Manager"
SUPPORT_GROUPS = (SUPPORT_AGENT_GROUP, SUPPORT_MANAGER_GROUP)

VIEW_CONVERSATION = "support.view_conversation"
ADD_CONVERSATION = "support.add_conversation"
CHANGE_CONVERSATION = "support.change_conversation"
VIEW_MESSAGE = "support.view_message"
ADD_MESSAGE = "support.add_message"
VIEW_CUSTOMER = "support.view_customer"
ADD_CUSTOMER = "support.add_customer"
CHANGE_CUSTOMER = "support.change_customer"
VIEW_AI_ANALYSIS = "support.view_aianalysis"
VIEW_DRAFT_RESPONSE = "support.view_draftresponse"
CHANGE_DRAFT_RESPONSE = "support.change_draftresponse"
REVIEW_DRAFT_RESPONSE = "support.review_draftresponse"
VIEW_KNOWLEDGE_DOCUMENT = "support.view_knowledgedocument"
ADD_KNOWLEDGE_DOCUMENT = "support.add_knowledgedocument"
CHANGE_KNOWLEDGE_DOCUMENT = "support.change_knowledgedocument"
VIEW_CONVERSATION_SUMMARY = "support.view_conversationsummary"
CHANGE_CONVERSATION_SUMMARY = "support.change_conversationsummary"
VIEW_CONVERSATION_SUMMARY_PERMISSIONS = (
    VIEW_CONVERSATION,
    VIEW_MESSAGE,
    VIEW_CONVERSATION_SUMMARY,
)
GENERATE_CONVERSATION_SUMMARY_PERMISSIONS = (
    *VIEW_CONVERSATION_SUMMARY_PERMISSIONS,
    CHANGE_CONVERSATION_SUMMARY,
)
_AI_ARTIFACT_PERMISSIONS = (
    "support.add_aianalysis",
    VIEW_AI_ANALYSIS,
    "support.add_draftresponse",
    VIEW_DRAFT_RESPONSE,
)
ANALYZE_MESSAGE_PERMISSIONS = (
    VIEW_CONVERSATION,
    VIEW_MESSAGE,
    *_AI_ARTIFACT_PERMISSIONS,
)
VIEW_ANALYSIS_RESULT_PERMISSIONS = (
    VIEW_CONVERSATION,
    VIEW_MESSAGE,
    VIEW_AI_ANALYSIS,
    VIEW_DRAFT_RESPONSE,
)
VIEW_MESSAGE_DRAFT_PERMISSIONS = (VIEW_CONVERSATION, VIEW_MESSAGE, VIEW_DRAFT_RESPONSE)
SUPPORT_PERMISSIONS = (
    VIEW_CONVERSATION,
    ADD_CONVERSATION,
    CHANGE_CONVERSATION,
    VIEW_MESSAGE,
    ADD_MESSAGE,
    VIEW_CUSTOMER,
    ADD_CUSTOMER,
    CHANGE_CUSTOMER,
    *_AI_ARTIFACT_PERMISSIONS,
    CHANGE_DRAFT_RESPONSE,
    VIEW_CONVERSATION_SUMMARY,
    CHANGE_CONVERSATION_SUMMARY,
)
SUPPORT_MANAGER_PERMISSIONS = (
    *SUPPORT_PERMISSIONS,
    REVIEW_DRAFT_RESPONSE,
    VIEW_KNOWLEDGE_DOCUMENT,
    ADD_KNOWLEDGE_DOCUMENT,
    CHANGE_KNOWLEDGE_DOCUMENT,
)
SUPPORT_GROUP_PERMISSIONS = {
    SUPPORT_AGENT_GROUP: SUPPORT_PERMISSIONS,
    SUPPORT_MANAGER_GROUP: SUPPORT_MANAGER_PERMISSIONS,
}


def support_role(user):
    if not user.is_authenticated or not user.is_active:
        return None
    if user.is_superuser:
        return "superuser"

    groups = set(
        user.groups.filter(name__in=SUPPORT_GROUPS).values_list("name", flat=True)
    )
    if SUPPORT_MANAGER_GROUP in groups:
        return "support_manager"
    if SUPPORT_AGENT_GROUP in groups:
        return "support_agent"
    return None
