import re
from datetime import date

from django.db import DatabaseError
from django.utils import timezone
from rest_framework.response import Response

from support.company_usage import usage_report

from .onboarding_views import ManagerOnly
from .views import AccountAPIView


class AIUsageView(AccountAPIView):
    permission_classes = (ManagerOnly,)

    def get(self, request):
        dates = request.query_params.getlist("date")
        try:
            if set(request.query_params) - {"date"} or len(dates) > 1:
                raise ValueError
            if dates and not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", dates[0]):
                raise ValueError
            day = date.fromisoformat(dates[0]) if dates else timezone.now().date()
        except ValueError:
            return Response(
                {"detail": "Expected one calendar date in YYYY-MM-DD format."},
                status=400,
            )
        try:
            return Response(usage_report(day))
        except DatabaseError:
            return Response({"detail": "Usage report unavailable."}, status=503)
