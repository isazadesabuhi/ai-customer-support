import logging
from unittest.mock import Mock
from uuid import uuid4

import pytest

from config.observability import JSONEventFormatter
from config.workspace import workspace_scope
from support.connectors import (
    ConnectorUnavailable,
    OrderBinding,
    TransientReadError,
    WorkspaceOrderSource,
)


@pytest.fixture
def binding(settings, monkeypatch):
    transport = Mock()
    settings.SUPPORT_ORDER_CONNECTORS = {"default": OrderBinding("default", transport)}
    monkeypatch.setenv("SUPPORT_ORDER_TOKEN_DEFAULT", "private-credential")
    return transport


def test_workspace_isolation(settings, binding, monkeypatch):
    other = Mock()
    settings.SUPPORT_ORDER_CONNECTORS["workspace_beta"] = OrderBinding(
        "workspace_beta", other
    )
    monkeypatch.setenv("SUPPORT_ORDER_TOKEN_WORKSPACE_BETA", "other-credential")
    customer = uuid4()
    source = WorkspaceOrderSource(lambda: True)
    assert (
        source.lookup(customer_id=customer, reference="same")
        is binding.lookup.return_value
    )
    with workspace_scope("workspace_beta"):
        with pytest.raises(ConnectorUnavailable):
            source.lookup(customer_id=customer, reference="same")
        actual = WorkspaceOrderSource(lambda: True).lookup(
            customer_id=customer, reference="same"
        )
        assert actual is other.lookup.return_value
    for transport, token in [
        (binding, "private-credential"),
        (other, "other-credential"),
    ]:
        transport.lookup.assert_called_once_with(
            customer_id=customer, reference="same", token=token, timeout=3.0
        )


@pytest.mark.parametrize(
    "reason", ["missing", "disabled", "mismatch", "revoked", "no_secret"]
)
def test_unconfigured_never_calls_transport(settings, monkeypatch, binding, reason):
    if reason == "disabled":
        settings.SUPPORT_ORDER_CONNECTORS["default"] = OrderBinding(
            "default", binding, False
        )
    if reason == "mismatch":
        settings.SUPPORT_ORDER_CONNECTORS["default"] = OrderBinding(
            "workspace_beta", binding
        )
    if reason == "missing":
        settings.SUPPORT_ORDER_CONNECTORS.clear()
    source = WorkspaceOrderSource(lambda: True)
    if reason == "no_secret":
        monkeypatch.delenv("SUPPORT_ORDER_TOKEN_DEFAULT")
    if reason == "revoked":
        settings.SUPPORT_ORDER_CONNECTORS.clear()
    assert source.healthy() == "unconfigured"
    with pytest.raises(ConnectorUnavailable):
        source.lookup(customer_id=uuid4(), reference="private-reference")
    assert binding.mock_calls == []


def test_retry_limit_and_sanitized_events(binding, caplog):
    caplog.set_level(logging.INFO, logger="support.connectors")
    source = WorkspaceOrderSource(lambda: True)
    customer = uuid4()
    args = {"customer_id": customer, "reference": "private-reference"}
    binding.lookup.side_effect = [TransientReadError("private-error"), None]
    assert source.lookup(**args) is None
    binding.lookup.side_effect = TransientReadError("private-error")
    with pytest.raises(ConnectorUnavailable):
        source.lookup(**args)
    assert binding.lookup.call_count == 4
    binding.lookup.side_effect = ValueError("private-error")
    with pytest.raises(ConnectorUnavailable):
        source.lookup(**args)
    assert binding.lookup.call_count == 5
    binding.healthy.return_value = True
    assert source.healthy() == "reachable"
    binding.healthy.side_effect = OSError("private-error")
    assert source.healthy() == "unavailable"
    assert binding.healthy.call_count == 2
    logs = [record for record in caplog.records if record.name == "support.connectors"]
    assert [r.event_fields["outcome"] for r in logs] == [
        "transient",
        "returned",
        "transient",
        "transient",
        "unavailable",
        "reachable",
        "unavailable",
    ]
    assert logs[1].event_fields == {
        "workspace": "default",
        "stage": "order_read",
        "outcome": "returned",
        "attempt": 2,
    }
    rendered = "".join(JSONEventFormatter().format(record) for record in logs)
    assert "private-" not in rendered and str(customer) not in rendered


def test_denied_read_never_reaches_adapter(binding):
    with pytest.raises(ConnectorUnavailable):
        WorkspaceOrderSource(lambda: False).lookup(
            customer_id=uuid4(), reference="same"
        )
    binding.lookup.assert_not_called()
