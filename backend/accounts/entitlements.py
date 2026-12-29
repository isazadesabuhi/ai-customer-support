from django.contrib.auth import get_user_model
from django.db.models import Q
from django.utils import timezone

from .models import BillingAccount
from .roles import SUPPORT_GROUPS

SEAT_LIMITS = {"starter": 3, "team": 10}


def effective_plan(account):
    if (
        account.status == "active"
        and account.paid_until
        and account.paid_until > timezone.now()
    ):
        return "team"
    return "starter"


def used_seats():
    return (
        get_user_model()
        .objects.filter(is_active=True)
        .filter(Q(is_superuser=True) | Q(groups__name__in=SUPPORT_GROUPS))
        .distinct()
        .count()
    )


def seats_full(org):
    # The caller already holds the workspace organization lock. Serialize seat
    # admissions with changes to the billing snapshot as well.
    account = (
        BillingAccount.objects.select_for_update().filter(organization=org).first()
    )
    return account is not None and used_seats() >= SEAT_LIMITS[effective_plan(account)]
