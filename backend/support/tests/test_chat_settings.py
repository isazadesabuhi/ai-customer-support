from datetime import UTC, datetime, time

import pytest
from django.urls import reverse

from support.chat_settings import within_office_hours
from support.models import ChatWidget

from . import postgres_model_tests
from .test_chat_api import ORIGIN, OTHER_ORIGIN, _url, create_visitor, origin_client
from .test_draft_api import manager as manager
from .test_draft_api import session

pytestmark = postgres_model_tests
LIST = reverse("support:chat-settings-list")


def _detail(widget):
    return reverse("support:chat-settings-detail", args=[widget.pk])


def test_manager_creates_and_updates_with_csrf_and_revision(manager, agent_user):
    lead, csrf = session(manager)
    agent, agent_csrf = session(agent_user)
    assert agent.get(LIST).status_code == 403
    assert agent.post(LIST, {}, format="json", **agent_csrf).status_code == 403
    assert lead.post(LIST, {}, format="json").status_code == 403
    new = lead.post(LIST, {}, format="json", **csrf)
    assert new.status_code == 201
    assert new.json()["enabled"] is False
    assert new.json()["supported_languages"] == ["en", "fr"]
    widget = ChatWidget.objects.get()
    uri = _detail(widget)
    settings = {
        "revision": 0,
        "title": "Help desk",
        "enabled": True,
        "allowed_origins": ["https://SHOP.example.test:443"],
        "default_language": "fr",
        "supported_languages": ["fr"],
        "office_days": [0, 1, 2, 3, 4],
        "office_timezone": "Europe/Paris",
        "office_start": "08:30",
        "office_end": "17:15",
        "handoff_enabled": False,
    }
    changed = lead.patch(uri, settings, format="json", **csrf)
    assert changed.status_code == 200
    assert changed.json()["allowed_origins"] == [ORIGIN]
    assert changed.json()["revision"] == 1
    assert changed.json()["office_start"] == "08:30"
    assert lead.patch(uri, settings, format="json", **csrf).status_code == 409
    assert lead.get(LIST).json()["results"] == [changed.json()]


@pytest.mark.parametrize(
    "invalid",
    [
        {"allowed_origins": ["https://*.example.test"]},
        {"allowed_origins": ["https://example.test/with-path"]},
        {"accent_color": "red; background:url(example.test)"},
        {"default_language": "es"},
        {"supported_languages": ["fr"]},
        {"supported_languages": ["en", "en"]},
        {"office_timezone": "../UTC"},
        {"office_start": "18:00"},
        {"office_days": [7]},
        {"title": "\u0000"},
    ],
)
def test_invalid_widget_settings_do_not_change_revision(manager, invalid):
    widget = ChatWidget.objects.create()
    client, csrf = session(manager)
    assert (
        client.patch(
            _detail(widget), {"revision": 0, **invalid}, format="json", **csrf
        ).status_code
        == 400
    )
    widget.refresh_from_db()
    assert widget.revision == 0


def test_public_projection_and_language_fallback(settings):
    settings.CHAT_PILOT_ENABLED = True
    widget = ChatWidget.objects.create(
        enabled=True,
        allowed_origins=[ORIGIN],
        title="<b>Support</b>",
        welcome_text="Bonjour!",
        default_language="fr",
    )
    config = _url(widget, "config")
    client = origin_client()
    assert origin_client(OTHER_ORIGIN).get(config).status_code == 404
    data = client.get(config).json()
    assert data == {
        "title": "<b>Support</b>",
        "welcome_text": "Bonjour!",
        "accent_color": "#174e55",
        "default_language": "fr",
        "supported_languages": ["en", "fr"],
        "has_office_hours": False,
        "office_open": True,
        "handoff_enabled": True,
    }
    visitor, auth = create_visitor(client, widget)
    assert visitor["language"] == "fr"
    uri = _url(widget, "session")
    assert (
        client.patch(uri, {"language": "en"}, format="json", **auth).json()["language"]
        == "en"
    )
    widget.supported_languages = ["fr"]
    widget.save(update_fields=["supported_languages"])
    assert client.get(uri, **auth).json()["language"] == "fr"
    assert (
        client.patch(uri, {"language": "en"}, format="json", **auth).status_code == 400
    )


def test_office_hours_account_for_timezone_and_daylight_saving():
    widget = ChatWidget(
        office_timezone="Europe/Paris",
        office_days=[0],
        office_start=time(9),
        office_end=time(17),
    )
    assert within_office_hours(widget, datetime(2026, 12, 21, 8, tzinfo=UTC))
    assert within_office_hours(widget, datetime(2026, 7, 6, 7, tzinfo=UTC))
    assert not within_office_hours(widget, datetime(2026, 7, 6, 15, tzinfo=UTC))
    assert not within_office_hours(widget, datetime(2026, 7, 5, 9, tzinfo=UTC))
