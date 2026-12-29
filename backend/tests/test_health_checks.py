from unittest.mock import MagicMock, patch

from django.db import DatabaseError
from django.test import SimpleTestCase
from rest_framework.test import APIClient


class HealthCheckTests(SimpleTestCase):
    def test_liveness_succeeds_without_database_access(self):
        database = MagicMock(cursor=MagicMock(side_effect=AssertionError))
        with patch("config.health.connections", {"default": database}):
            response = APIClient().get("/api/health/live/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})
        self.assertRegex(response["X-Request-ID"], r"^[0-9a-f]{32}$")
        database.cursor.assert_not_called()

    def test_readiness_executes_one_query_and_returns_generic_result(self):
        cursor_context = MagicMock()
        cursor_context.__enter__.return_value.fetchone.return_value = (1,)
        database = MagicMock(cursor=MagicMock(return_value=cursor_context))
        with patch("config.health.connections", {"default": database}):
            response = APIClient().get("/api/health/ready/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(), {"status": "ready", "checks": {"database": "ok"}}
        )
        database.cursor.assert_called_once_with()
        cursor_context.__enter__.return_value.execute.assert_called_once_with(
            "SELECT 1"
        )

    def test_database_failure_is_sanitized(self):
        database = MagicMock(
            cursor=MagicMock(
                side_effect=DatabaseError("password=secret internal database detail")
            ),
        )
        with patch("config.health.connections", {"default": database}):
            response = APIClient().get("/api/health/ready/")

        self.assertEqual(response.status_code, 503)
        self.assertEqual(
            response.json(),
            {"status": "not_ready", "checks": {"database": "unavailable"}},
        )
        self.assertNotIn("secret", response.content.decode())
        self.assertNotIn("internal database detail", response.content.decode())
