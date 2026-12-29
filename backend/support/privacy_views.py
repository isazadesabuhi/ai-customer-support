from django.db import DatabaseError
from rest_framework import serializers
from rest_framework.exceptions import NotFound
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from accounts.views import AccountAPIView

from . import privacy
from .models import PrivacyOperation


class PrivacyView(AccountAPIView):
    permission_classes = (IsAuthenticated,)

    def handle_exception(self, exc):
        if isinstance(exc, DatabaseError):
            code = getattr(exc.__cause__, "sqlstate", None)
            if code in ("40001", "40P01", "55P03"):
                return Response(
                    {"detail": "Concurrent update. Retry the request."}, status=409
                )
            return Response({"detail": "Privacy operation unavailable."}, status=503)
        return super().handle_exception(exc)


class SubjectPrivacyView(PrivacyView):
    action = "export"
    kind = "customer"

    def post(self, request, pk):
        with privacy.privacy_transaction():
            perm = (
                "export_customer_data"
                if self.action == "export"
                else "erase_privacy_data"
            )
            actor = privacy.authorize(request.user, perm)
            if (
                not isinstance(request.data, dict)
                or set(request.data) != {"case_id", "identity_verified"}
                or request.data["identity_verified"] is not True
            ):
                raise serializers.ValidationError(
                    "Supply the approved case UUID and confirm verification."
                )
            case_id = serializers.UUIDField().run_validation(request.data["case_id"])
            if self.action == "export":
                result = privacy.export_customer(actor, pk, case_id)
            else:
                result = privacy.operation_result(
                    privacy.preview(actor, self.kind, pk, case_id)
                )
        return Response(result, status=200 if self.action == "export" else 201)


class PrivacyOperationView(PrivacyView):
    def get(self, request, pk):
        with privacy.privacy_transaction():
            op = PrivacyOperation.objects.filter(
                pk=pk, actor_id=request.user.pk
            ).first()
            if op is None:
                raise NotFound()
            privacy.authorize(
                request.user,
                "export_customer_data"
                if op.action == "customer_export"
                else "erase_privacy_data",
            )
            return Response(privacy.operation_result(op))

    def post(self, request, pk):
        with privacy.privacy_transaction():
            actor = privacy.authorize(request.user, "erase_privacy_data")
            if (
                not isinstance(request.data, dict)
                or request.data != {"confirm": True}
                or request.data["confirm"] is not True
            ):
                raise serializers.ValidationError(
                    "Confirm the reviewed erasure operation."
                )
            return Response(privacy.operation_result(privacy.execute(actor, pk)))
