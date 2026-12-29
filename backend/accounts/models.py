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
