"""Read-only customer lookup for trusted callers with a Django session."""

import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Protocol
from uuid import UUID

from django.contrib.auth import get_user
from django.contrib.sessions.models import Session
from django.db import DatabaseError
from django.db.models import QuerySet
from django.http import HttpRequest
from django.utils import timezone

from accounts.roles import support_role

from .connectors import ConnectorUnavailable, WorkspaceOrderSource
from .models import (
    ORDER_REFERENCE_MAX_LENGTH,
    ORDER_REFERENCE_PATTERN,
    CustomerAccountLink,
    OrderStatus,
    SupportOrder,
)

_SESSION_GRANT = "support_customer_lookup"


@dataclass(frozen=True, slots=True)
class CustomerFacts:
    display_name: str = field(repr=False)


@dataclass(frozen=True, slots=True)
class OrderFacts:
    reference: str = field(repr=False)
    status: OrderStatus
    status_as_of: datetime


@dataclass(frozen=True, slots=True)
class OrderRecord:
    customer_id: UUID = field(repr=False)
    reference: str = field(repr=False)
    status: str
    status_as_of: datetime


class OrderSourceUnavailable(Exception):
    """The source could not supply order facts."""


class OrderSource(Protocol):
    def lookup(self, *, customer_id: UUID, reference: str) -> OrderRecord | None:
        """Find one record within the given customer's scope."""
        ...


class PostgresOrderSource:
    def lookup(self, *, customer_id: UUID, reference: str) -> OrderRecord | None:
        row = (
            SupportOrder.objects.filter(customer_id=customer_id, reference=reference)
            .values_list("customer_id", "reference", "status", "status_as_of")
            .first()
        )
        return OrderRecord(*row) if row is not None else None


def _verified_links(request: HttpRequest) -> QuerySet[CustomerAccountLink]:
    session = getattr(request, "session", None)
    if session is None or session.session_key is None:
        return CustomerAccountLink.objects.none()
    user = get_user(request)
    if not user.is_authenticated or not user.is_active or user.is_staff:
        return CustomerAccountLink.objects.none()
    if support_role(user) is not None:
        return CustomerAccountLink.objects.none()
    # A caller may already have loaded the session in this request. Confirm that
    # its backing row still exists and has not expired, even on the final check.
    if not Session.objects.filter(
        session_key=request.session.session_key, expire_date__gt=timezone.now()
    ).exists():
        return CustomerAccountLink.objects.none()
    return CustomerAccountLink.objects.filter(user_id=user.pk, is_active=True)


def grant_customer_lookup_session(request: HttpRequest) -> bool:
    """Call only from a trusted customer sign-in flow after authenticating the account."""
    try:
        link = _verified_links(request).values_list("pk", "customer_id").first()
    except DatabaseError:
        return False
    if link is None:
        return False
    link_id, customer_id = link
    request.session[_SESSION_GRANT] = [link_id, str(customer_id)]
    return True


def _granted_links(request: HttpRequest) -> QuerySet[CustomerAccountLink]:
    session = getattr(request, "session", None)
    grant = session.get(_SESSION_GRANT) if session is not None else None
    if (
        not isinstance(grant, list)
        or len(grant) != 2
        or type(grant[0]) is not int
        or not isinstance(grant[1], str)
    ):
        return CustomerAccountLink.objects.none()
    try:
        customer_id = UUID(grant[1])
    except ValueError:
        return CustomerAccountLink.objects.none()
    return _verified_links(request).filter(pk=grant[0], customer_id=customer_id)


def lookup_customer(request: HttpRequest) -> CustomerFacts | None:
    try:
        name = _granted_links(request).values_list("customer__name", flat=True).first()
    except DatabaseError:
        return None
    return CustomerFacts(name) if name is not None else None


def lookup_order(
    request: HttpRequest, reference: str, *, source: OrderSource | None = None
) -> OrderFacts | None:
    if (
        not isinstance(reference, str)
        or len(reference) > ORDER_REFERENCE_MAX_LENGTH
        or not re.fullmatch(ORDER_REFERENCE_PATTERN, reference)
    ):
        return None

    try:
        link = (
            _granted_links(request).values_list("pk", "user_id", "customer_id").first()
        )
        if link is None:
            return None
        customer_id = link[2]
        if source is None:

            def still_authorized():
                return (
                    _granted_links(request)
                    .filter(pk=link[0], user_id=link[1], customer_id=customer_id)
                    .exists()
                )

            source = (
                WorkspaceOrderSource.configured(still_authorized)
                or PostgresOrderSource()
            )
        record = source.lookup(customer_id=customer_id, reference=reference)
        if (
            not isinstance(record, OrderRecord)
            or record.customer_id != customer_id
            or record.reference != reference
            or record.status not in OrderStatus.values
            or not isinstance(record.status_as_of, datetime)
            or not timezone.is_aware(record.status_as_of)
        ):
            return None
        current_link = (
            _granted_links(request).values_list("pk", "user_id", "customer_id").first()
        )
        if current_link != link:
            return None
    except (DatabaseError, OrderSourceUnavailable, ConnectorUnavailable):
        return None
    return OrderFacts(reference, OrderStatus(record.status), record.status_as_of)
