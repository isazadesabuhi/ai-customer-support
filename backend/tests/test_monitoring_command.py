import json
from io import StringIO
from unittest.mock import patch

from django.core.management import CommandError, call_command
from django.db import DatabaseError
from django.test import SimpleTestCase


class MonitoringCommandTests(SimpleTestCase):
    @patch(
        "support.management.commands.monitoring_snapshot.monitoring_snapshot",
        return_value={"schema_version": 1, "analysis_jobs": {"queue_depth": 0}},
    )
    def test_command_prints_aggregate_json(self, snapshot):
        output = StringIO()
        call_command("monitoring_snapshot", stdout=output)

        self.assertEqual(
            json.loads(output.getvalue()),
            {"schema_version": 1, "analysis_jobs": {"queue_depth": 0}},
        )
        snapshot.assert_called_once_with()

    @patch(
        "support.management.commands.monitoring_snapshot.monitoring_snapshot",
        side_effect=DatabaseError("private database details"),
    )
    def test_database_failure_is_sanitized(self, _snapshot):
        with self.assertRaisesRegex(
            CommandError, "Monitoring snapshot unavailable"
        ) as error:
            call_command("monitoring_snapshot", stdout=StringIO())

        self.assertNotIn("private database details", str(error.exception))
