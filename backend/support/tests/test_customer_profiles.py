from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from django.contrib.auth.models import Permission
from django.db import connections
from django.urls import reverse
from rest_framework.test import APIClient

from support.models import Conversation, Customer, CustomerAccountLink

from . import postgres_model_tests

pytestmark = postgres_model_tests


def signed_session(user):
    client = APIClient(enforce_csrf_checks=True)
    client.force_login(user)
    return client, {
        "HTTP_X_CSRFTOKEN": client.get(reverse("accounts:csrf")).json()["csrfToken"]
    }


def test_directory_profile_and_history(
    agent_user, customer, conversation, django_user_model
):
    client, csrf = signed_session(agent_user)
    url = reverse("support:customer-list")
    contact = {"name": "  Ada Example ", "email": " Ada@Example.Test "}
    assert APIClient().get(url).status_code == 403
    assert client.post(url, contact, format="json").status_code == 403
    created = client.post(url, contact, format="json", **csrf)
    assert created.status_code == 201
    profile = created.json()
    assert profile["name"] == "Ada Example" and profile["email"] == "ada@example.test"
    assert (
        client.post(url, contact, format="json", **csrf).json()["code"]
        == "duplicate_email"
    )
    assert client.get(url + "?q=ADA%40").json()["results"][0]["id"] == profile["id"]
    assert client.get(url + "?q=ada&q=other").status_code == 400
    detail = reverse("support:customer-detail", args=[profile["id"]])
    history = reverse("support:customer-conversations", args=[profile["id"]])
    new_customer = Customer.objects.get(pk=profile["id"])
    buyer = django_user_model.objects.create_user(username="internal-buyer")
    link = CustomerAccountLink.objects.create(
        customer=new_customer, user=buyer, is_active=True
    )
    old = Conversation.objects.create(customer=new_customer, subject="First")
    recent = Conversation.objects.create(customer=new_customer, subject="Second")
    assert client.get(detail).json()["account_reference"] == {
        "id": str(link.pk),
        "is_active": True,
    }
    page = client.get(history + "?page_size=1").json()
    assert page["count"] == 2 and page["results"][0]["id"] == str(recent.pk)
    assert client.get(history + "?page_size=1&page=2").json()["results"][0][
        "id"
    ] == str(old.pk)
    assert str(conversation.pk) not in repr(page)

    conflict = client.patch(
        detail,
        {
            "name": "Do not save",
            "email": customer.email.upper(),
            "expected_updated_at": profile["updated_at"],
        },
        format="json",
        **csrf,
    )
    assert conflict.status_code == 409 and conflict.json()["code"] == "duplicate_email"
    assert client.get(detail).json()["name"] == "Ada Example"
    change = {"name": "New Name", "expected_updated_at": profile["updated_at"]}
    updated = client.patch(detail, change, format="json", **csrf)
    assert updated.status_code == 200 and updated.json()["name"] == "New Name"
    assert updated.json()["account_reference"] == {
        "id": str(link.pk),
        "is_active": True,
    }
    assert (
        client.patch(detail, change, format="json", **csrf).json()["code"]
        == "stale_profile"
    )
    assert (
        client.patch(
            detail, {**change, "account_reference": str(link.pk)}, format="json", **csrf
        ).status_code
        == 400
    )
    group = agent_user.groups.get()
    group.permissions.remove(
        Permission.objects.get(
            codename="view_conversation", content_type__app_label="support"
        )
    )
    assert client.get(detail).status_code == 200
    assert client.get(history).status_code == 403


@pytest.mark.parametrize(
    "data",
    [
        {"name": "  ", "email": "a@example.test"},
        {"name": 17, "email": "a@example.test"},
        {"name": "Valid", "email": "not-an-email"},
        {"name": "Valid", "email": "valid@example.test", "id": "forbidden"},
    ],
)
def test_invalid_profile_input(agent_user, data):
    client, csrf = signed_session(agent_user)
    assert (
        client.post(
            reverse("support:customer-list"), data, format="json", **csrf
        ).status_code
        == 400
    )
    assert not Customer.objects.exists()


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("operation", ["create", "update"])
def test_concurrent_profile_writes_are_serialized(agent_user, customer, operation):
    client, _ = signed_session(agent_user)
    detail = reverse("support:customer-detail", args=[customer.pk])
    timestamp = client.get(detail).json()["updated_at"]
    barrier = Barrier(2)

    def submit(name):
        try:
            worker, csrf = signed_session(agent_user)
            barrier.wait(timeout=10)
            if operation == "update":
                return worker.patch(
                    detail,
                    {"name": name, "expected_updated_at": timestamp},
                    format="json",
                    **csrf,
                )
            return worker.post(
                reverse("support:customer-list"),
                {
                    "name": name,
                    "email": "SAME@example.test",
                },
                format="json",
                **csrf,
            )
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(submit, ("First", "Second")))
    assert sorted(result.status_code for result in results) == [
        200 if operation == "update" else 201,
        409,
    ]
    assert [
        result.json()["code"] for result in results if result.status_code == 409
    ] == ["stale_profile" if operation == "update" else "duplicate_email"]
