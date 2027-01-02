"""Workspace-bound, read-only order connector operations."""

import logging
import os
from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol
from uuid import UUID

from django.conf import settings

from config.observability import emit_event
from config.workspace import workspace_database

if TYPE_CHECKING:
    from .customer_lookup import OrderRecord


class TransientReadError(Exception):
    """The adapter permits one repeat of this read-only operation."""


class ConnectorUnavailable(Exception):
    """No trusted result is available."""


class OrderTransport(Protocol):
    def lookup(
        self, *, token: str, customer_id: UUID, reference: str, timeout: float
    ) -> "OrderRecord | None": ...

    def healthy(self, *, token: str, timeout: float) -> bool: ...


@dataclass(frozen=True)
class OrderBinding:
    workspace: str
    transport: OrderTransport
    enabled: bool = True


def credential(name: str) -> str:
    """Read a reference chosen by trusted server code."""
    return os.getenv(name, "").strip()


def _bindings():
    return getattr(settings, "SUPPORT_ORDER_CONNECTORS", {})


def _audit(workspace, operation, outcome, attempt):
    emit_event(
        logging.getLogger(__name__),
        "connector.operation",
        workspace=workspace,
        stage=operation,
        outcome=outcome,
        attempt=attempt,
    )


class WorkspaceOrderSource:
    def __init__(self, authorized: Callable[[], bool]):
        self.workspace = workspace_database()
        self.binding = _bindings().get(self.workspace)
        self.authorized = authorized

    @classmethod
    def configured(cls, authorized):
        if workspace_database() in _bindings():
            return cls(authorized)
        return None

    def _token(self):
        binding = self.binding
        if (
            workspace_database() != self.workspace
            or not isinstance(binding, OrderBinding)
            or binding.workspace != self.workspace
            or binding.enabled is not True
            or _bindings().get(self.workspace) is not binding
        ):
            return ""
        return credential(f"SUPPORT_ORDER_TOKEN_{self.workspace.upper()}")

    def healthy(self):
        token = self._token()
        outcome = "unconfigured"
        if token:
            try:
                ok = self.binding.transport.healthy(token=token, timeout=3.0)
                outcome = (
                    "reachable"
                    if ok is True and self._token() == token
                    else "unavailable"
                )
            except Exception:
                outcome = "unavailable"
        _audit(self.workspace, "health", outcome, int(bool(token)))
        return outcome

    def lookup(self, *, customer_id, reference):
        token = self._token()
        for attempt in (1, 2):
            if not token or self._token() != token:
                _audit(self.workspace, "order_read", "unconfigured", attempt - 1)
                break
            if not self.authorized():
                _audit(self.workspace, "order_read", "revoked", attempt - 1)
                break
            try:
                result = self.binding.transport.lookup(
                    token=token,
                    customer_id=customer_id,
                    reference=reference,
                    timeout=3.0,
                )
            except TransientReadError:
                _audit(self.workspace, "order_read", "transient", attempt)
                continue
            except Exception:
                _audit(self.workspace, "order_read", "unavailable", attempt)
                break
            if self._token() != token:
                _audit(self.workspace, "order_read", "revoked", attempt)
                break
            _audit(self.workspace, "order_read", "returned", attempt)
            return result
        raise ConnectorUnavailable()
