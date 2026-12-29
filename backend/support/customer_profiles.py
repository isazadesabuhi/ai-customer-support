from datetime import timedelta

from django.db import IntegrityError
from django.utils import timezone

from config.workspace import workspace_atomic

from .models import Customer


class DuplicateCustomerEmail(Exception):
    pass


class StaleCustomerProfile(Exception):
    pass


def _is_duplicate_email(error):
    return (
        getattr(getattr(error.__cause__, "diag", None), "constraint_name", None)
        == "support_customer_email_ci_uniq"
    )


def create_customer(**fields):
    try:
        with workspace_atomic():
            return Customer.objects.create(**fields)
    except IntegrityError as error:
        if _is_duplicate_email(error):
            raise DuplicateCustomerEmail from None
        raise


def update_customer(customer_id, *, expected_updated_at, **fields):
    try:
        with workspace_atomic():
            customer = Customer.objects.select_for_update().get(pk=customer_id)
            if customer.updated_at != expected_updated_at:
                raise StaleCustomerProfile
            updated_at = max(
                timezone.now(), customer.updated_at + timedelta(microseconds=1)
            )
            Customer.objects.filter(pk=customer.pk).update(
                updated_at=updated_at, **fields
            )
            customer.refresh_from_db()
            return customer
    except IntegrityError as error:
        if _is_duplicate_email(error):
            raise DuplicateCustomerEmail from None
        raise
