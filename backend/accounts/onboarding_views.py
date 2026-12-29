from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.debug import sensitive_post_parameters
from rest_framework import serializers, status
from rest_framework.permissions import AllowAny, BasePermission
from rest_framework.response import Response

from .models import Organization
from .onboarding import (
    GROUPS,
    MANAGERS,
    EnrollmentError,
    MailUnavailable,
    invite_member,
    redeem,
)
from .roles import support_role
from .throttling import InvitationAttemptThrottle
from .views import AccountAPIView


class ManagerOnly(BasePermission):
    def has_permission(self, request, view):
        return support_role(request.user) in MANAGERS


class InvitationSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=254)
    role = serializers.ChoiceField(choices=list(GROUPS))


class RedemptionSerializer(serializers.Serializer):
    code = serializers.RegexField(r"\A[A-Za-z0-9_-]{43}\Z", max_length=43)
    username = serializers.CharField(max_length=150)
    password = serializers.CharField(
        min_length=12, max_length=128, trim_whitespace=False, write_only=True
    )


class InvitationsView(AccountAPIView):
    permission_classes = (ManagerOnly,)

    def get(self, request):
        name = (
            Organization.objects.filter(pk=1, active=True)
            .values_list("name", flat=True)
            .first()
        )
        return Response({"company": name})

    def post(self, request):
        form = InvitationSerializer(data=request.data)
        form.is_valid(raise_exception=True)
        try:
            invite_member(request.user, **form.validated_data)
        except EnrollmentError as error:
            return Response({"detail": str(error)}, status=status.HTTP_409_CONFLICT)
        except MailUnavailable as error:
            return Response(
                {"detail": str(error)}, status=status.HTTP_503_SERVICE_UNAVAILABLE
            )
        return Response(status=status.HTTP_204_NO_CONTENT)


@method_decorator(sensitive_post_parameters(), name="dispatch")
@method_decorator(csrf_protect, name="dispatch")
class RedeemView(AccountAPIView):
    throttle_classes = (InvitationAttemptThrottle,)
    permission_classes = (AllowAny,)
    authentication_classes = ()

    def post(self, request):
        form = RedemptionSerializer(data=request.data)
        form.is_valid(raise_exception=True)
        try:
            redeem(**form.validated_data)
        except EnrollmentError as error:
            return Response({"detail": str(error)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(status=status.HTTP_201_CREATED)
