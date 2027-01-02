import os
from pathlib import Path
from stat import S_IMODE

import pytest
from django.core.management.base import CommandError

from support.management.commands import workspace_privacy


def test_failed_receipt_write_can_retry_without_overwriting(tmp_path, monkeypatch):
    destination = tmp_path / "recovery"

    def fail_sync(_fd):
        assert not destination.exists()
        raise OSError("synthetic write failure")

    with monkeypatch.context() as scoped:
        scoped.setattr(workspace_privacy.os, "fsync", fail_sync)
        with pytest.raises(CommandError, match="Could not save"):
            workspace_privacy.save_receipt_file(destination, "first")
    assert list(tmp_path.iterdir()) == []

    workspace_privacy.save_receipt_file(destination, "second")
    with pytest.raises(CommandError, match="already exists"):
        workspace_privacy.save_receipt_file(destination, "third")
    assert destination.read_text(encoding="ascii") == "second"
    assert list(tmp_path.iterdir()) == [destination]
    if os.name == "posix":
        assert S_IMODE(destination.stat().st_mode) & 0o077 == 0


@pytest.mark.skipif(os.name != "posix", reason="POSIX publishes a hard link")
def test_cleanup_failure_reports_that_receipt_was_published(tmp_path, monkeypatch):
    destination = tmp_path / "recovery"

    def fail_cleanup(path, **kwargs):
        assert path.name.startswith(".receipt-")
        raise PermissionError("synthetic cleanup failure")

    with monkeypatch.context() as scoped:
        scoped.setattr(Path, "unlink", fail_cleanup)
        with pytest.raises(CommandError, match="Recovery file saved"):
            workspace_privacy.save_receipt_file(destination, "complete")
    assert destination.read_text(encoding="ascii") == "complete"
