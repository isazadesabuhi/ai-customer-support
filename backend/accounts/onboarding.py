"""Verified organization enrollment inside the current workspace database."""

import hashlib
import secrets
from datetime import timedelta
from smtplib import SMTPException

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.contrib.auth.password_validation import (
    CommonPasswordValidator,
    NumericPasswordValidator,
    UserAttributeSimilarityValidator,
    validate_password,
)
from django.core.exceptions import ValidationError
from django.core.mail import EmailMessage, get_connection
from django.db import IntegrityError
from django.utils import timezone

from config.workspace import workspace_atomic

from .entitlements import seats_full
from .models import MemberInvitation, Organization
from .roles import SUPPORT_AGENT_GROUP, SUPPORT_MANAGER_GROUP, support_role

GROUPS = {
    "support_agent": SUPPORT_AGENT_GROUP,
    "support_manager": SUPPORT_MANAGER_GROUP,
}
MANAGERS = {"support_manager", "superuser"}
INVALID = "This invitation is invalid or has expired."


class EnrollmentError(Exception):
    pass


class MailUnavailable(Exception):
    pass


def _digest(code):
    return hashlib.sha256(code.encode("ascii")).hexdigest()


def deliver_code(email, code):
    if (
        not settings.SUPPORT_ONBOARDING_MAIL_HOST
        or not settings.SUPPORT_ONBOARDING_FROM_EMAIL
    ):
        raise MailUnavailable
    connection = get_connection(
        backend="django.core.mail.backends.smtp.EmailBackend",
        host=settings.SUPPORT_ONBOARDING_MAIL_HOST,
        port=587,
        username=settings.SUPPORT_ONBOARDING_MAIL_USER,
        password=settings.SUPPORT_ONBOARDING_MAIL_PASSWORD,
        use_tls=True,
        timeout=10,
    )
    message = EmailMessage(
        "Your support workspace invitation",
        f"Open /onboarding on your company's known support workspace and enter this "
        f"single-use code within 24 hours:\n\n{code}",
        settings.SUPPORT_ONBOARDING_FROM_EMAIL,
        [email],
        connection=connection,
    )
    if message.send() != 1:
        raise MailUnavailable


def _issue(email, role, issuer):
    if get_user_model().objects.filter(email__iexact=email).exists():
        raise EnrollmentError("An account already uses this email.")
    if not Group.objects.filter(name=GROUPS[role]).exists():
        raise EnrollmentError("Workspace roles must be provisioned first.")
    code = secrets.token_urlsafe(32)
    MemberInvitation.objects.update_or_create(
        email=email,
        defaults={
            "digest": _digest(code),
            "role": role,
            "issuer": issuer,
            "expires_at": timezone.now() + timedelta(hours=24),
        },
    )
    return code


def _deliver(email, code):
    try:
        deliver_code(email, code)
    except (OSError, SMTPException, MailUnavailable):
        MemberInvitation.objects.filter(digest=_digest(code)).delete()
        raise MailUnavailable(
            "Invitation delivery failed. Issue a new invitation."
        ) from None


def start_registration(name, email):
    email = email.lower()
    with workspace_atomic():
        org, _ = Organization.objects.select_for_update().get_or_create(
            pk=1, defaults={"name": name, "owner_email": email}
        )
        if (
            org.active
            or org.name != name
            or org.owner_email != email
            or get_user_model().objects.exists()
        ):
            raise EnrollmentError(
                "This workspace cannot be registered with these details."
            )
        code = _issue(email, "support_manager", None)
    _deliver(email, code)


def invite_member(issuer, email, role):
    email = email.lower()
    with workspace_atomic():
        org = Organization.objects.select_for_update().filter(pk=1, active=True).first()
        if org is None or support_role(issuer) not in MANAGERS:
            raise EnrollmentError(
                "An active company and a workspace manager are required."
            )
        if seats_full(org):
            raise EnrollmentError("Your workspace has reached its plan's seat limit.")
        code = _issue(email, role, issuer)
    _deliver(email, code)


@workspace_atomic
def redeem(code, username, password):
    digest = _digest(code)
    if not MemberInvitation.objects.filter(digest=digest).exists():
        raise EnrollmentError(INVALID)
    org = Organization.objects.select_for_update().filter(pk=1).first()
    invite = (
        MemberInvitation.objects.select_related("issuer").filter(digest=digest).first()
    )
    if not org or not invite or invite.expires_at <= timezone.now():
        raise EnrollmentError(INVALID)
    if invite.issuer_id is None:
        if (
            org.active
            or invite.email != org.owner_email
            or get_user_model().objects.exists()
        ):
            raise EnrollmentError(INVALID)
    elif not org.active or support_role(invite.issuer) not in MANAGERS:
        raise EnrollmentError(INVALID)
    elif seats_full(org):
        raise EnrollmentError("Your workspace has reached its plan's seat limit.")
    users = get_user_model().objects
    if users.filter(email__iexact=invite.email).exists():
        raise EnrollmentError(INVALID)
    group = Group.objects.filter(name=GROUPS[invite.role]).first()
    if group is None:
        raise EnrollmentError("Workspace roles must be provisioned first.")
    model = get_user_model()
    user = model(username=model.normalize_username(username), email=invite.email)
    try:
        user.full_clean(exclude=["password"], validate_unique=False)
        validate_password(
            password,
            user,
            [
                CommonPasswordValidator(),
                NumericPasswordValidator(),
                UserAttributeSimilarityValidator(),
            ],
        )
        validate_password(password, user)
    except ValidationError:
        raise EnrollmentError(
            "Choose a valid username and a stronger password."
        ) from None
    user.set_password(password)
    try:
        user.save(force_insert=True)
    except IntegrityError:
        raise EnrollmentError("Choose another username.") from None
    user.groups.add(group)
    invite.delete()
    if not org.active:
        org.active = True
        org.save(update_fields=["active"])
