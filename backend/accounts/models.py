from django.conf import settings
from django.db import models


class Organization(models.Model):
    """One verified company per workspace database."""

    id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)
    name = models.CharField(max_length=120)
    owner_email = models.EmailField()
    active = models.BooleanField(default=False)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=models.Q(id=1), name="one_organization")
        ]


class MemberInvitation(models.Model):
    email = models.EmailField(unique=True)
    role = models.CharField(max_length=20)
    digest = models.CharField(max_length=64, unique=True)
    expires_at = models.DateTimeField()
    issuer = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.CASCADE
    )


class BillingAccount(models.Model):
    organization = models.OneToOneField(
        Organization, primary_key=True, on_delete=models.CASCADE
    )
    return_origin = models.URLField()
    attempt = models.UUIDField(null=True, unique=True)
    started_at = models.DateTimeField(null=True)
    session_id = models.CharField(max_length=255, blank=True)
    customer_id = models.CharField(max_length=255, blank=True)
    subscription_id = models.CharField(max_length=255, blank=True)
    status = models.CharField(max_length=32, default="starter")
    paid_until = models.DateTimeField(null=True)
    cancel_at_end = models.BooleanField(default=False)
    cancel_at = models.DateTimeField(null=True)


class BillingReceipt(models.Model):
    event_id = models.CharField(max_length=255, primary_key=True)
    received_at = models.DateTimeField(auto_now_add=True)
