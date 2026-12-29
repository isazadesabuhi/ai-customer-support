from accounts.roles import ANALYZE_MESSAGE_PERMISSIONS, support_role

from .models import ChannelDirection, ChannelMessage, CommunicationChannel, EmailMailbox


def can_analyze_automatically(user):
    return (
        user is not None
        and support_role(user) in {"support_agent", "support_manager"}
        and user.has_perms(ANALYZE_MESSAGE_PERMISSIONS)
    )


def automatic_actor_is_current(job):
    event = ChannelMessage.objects.filter(
        automatic_analysis_job=job,
        message_id=job.message_id,
        channel=CommunicationChannel.EMAIL,
        direction=ChannelDirection.INBOUND,
    ).first()
    if event is None or job.requested_by_id is None:
        return False
    mailbox = (
        EmailMailbox.objects.select_related("analysis_actor")
        .filter(
            recipient=event.channel_account,
            active=True,
            analysis_actor_id=job.requested_by_id,
        )
        .first()
    )
    return mailbox is not None and can_analyze_automatically(mailbox.analysis_actor)
