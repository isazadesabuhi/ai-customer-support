from django.core.exceptions import RequestDataTooBig
from rest_framework import serializers
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from . import billing, stripe_test
from .onboarding_views import ManagerOnly
from .views import AccountAPIView


class BillingView(AccountAPIView):
    permission_classes = (ManagerOnly,)

    def get(self, request):
        return Response(billing.summary(billing.account()))

    def post(self, request):
        action = serializers.ChoiceField(
            choices=("checkout", "refresh", "cancel")
        ).run_validation(
            request.data.get("action") if isinstance(request.data, dict) else None
        )
        try:
            result = {
                "checkout": billing.checkout,
                "cancel": billing.cancel,
                "refresh": billing.refresh,
            }[action]()
        except stripe_test.ProviderUnavailable:
            return Response(
                {
                    "detail": "Stripe test billing is unavailable. Refresh before retrying."
                },
                status=503,
            )
        return Response(result)


class StripeWebhookView(AccountAPIView):
    authentication_classes = ()
    permission_classes = (AllowAny,)

    def post(self, request):
        if not stripe_test.configured():
            return Response(status=503)
        try:
            body = request.body
            if len(body) > 262144:
                return Response(status=413)
            event = stripe_test.event_from_request(
                body, request.headers.get("Stripe-Signature", "")
            )
        except (ValueError, RequestDataTooBig, RecursionError):
            return Response(status=400)
        try:
            billing.handle_event(event)
        except stripe_test.ProviderUnavailable:
            return Response(status=503)
        return Response(status=204)
