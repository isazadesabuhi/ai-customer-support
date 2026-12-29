from concurrent.futures import ThreadPoolExecutor
from importlib import import_module
from threading import Barrier

import pytest
from django.apps import apps
from django.contrib.auth.models import Permission
from django.db import DatabaseError, connection, connections
from django.urls import reverse
from rest_framework.test import APIClient

from accounts.roles import SUPPORT_MANAGER_GROUP
from support.document_ingestion import MAX_DOCUMENT_BYTES
from support.models import KnowledgeDocument, KnowledgePassage

from . import postgres_model_tests
from .document_samples import docx_sample, pdf_sample

pytestmark = postgres_model_tests
DOCUMENTS = reverse("support:knowledge-document-list")
SEARCH = reverse("support:knowledge-search")


@pytest.fixture
def manager(django_user_model, support_groups):
    user = django_user_model.objects.create_user(username="knowledge-manager")
    user.groups.add(support_groups[SUPPORT_MANAGER_GROUP])
    return user


@pytest.fixture
def manager_client(manager):
    client = APIClient(enforce_csrf_checks=True)
    client.force_login(manager)
    return client


def _upload(client, payload=b"Support policy", filename="policy.md", **headers):
    return client.post(
        DOCUMENTS,
        payload,
        content_type="application/octet-stream",
        HTTP_CONTENT_DISPOSITION=f'attachment; filename="{filename}"',
        **headers,
    )


def _csrf(client):
    token = client.get(reverse("accounts:csrf")).json()["csrfToken"]
    return {"HTTP_X_CSRFTOKEN": token}


def test_search_ranks_matching_passages_and_limits_ties(manager_client):
    headers = _csrf(manager_client)
    for i in range(6):
        assert (
            _upload(manager_client, b"refund", f"{i}.md", **headers).status_code == 201
        )
    assert (
        _upload(manager_client, b"refund shipping policy", **headers).status_code == 201
    )
    assert _upload(manager_client, b"refund", "0.md", **headers).status_code == 200
    assert KnowledgePassage.objects.count() == 7
    response = manager_client.post(
        SEARCH, {"query": "REFUND"}, format="json", **headers
    )
    assert response.status_code == 200 and "no-store" in response["Cache-Control"]
    results = response.json()["results"]
    expected = KnowledgeDocument.objects.exclude(filename="policy.md").order_by("id")[
        :5
    ]
    assert [row["document_id"] for row in results] == [str(doc.pk) for doc in expected]
    assert all(row["score"] == 1 and row["text"] == "refund" for row in results)
    result = manager_client.post(
        SEARCH, {"query": "shipping"}, format="json", **headers
    ).json()["results"]
    assert len(result) == 1 and result[0]["filename"] == "policy.md"
    assert result[0]["score"] == pytest.approx(1 / 3**0.5)
    assert result[0]["position"] == 0
    assert manager_client.post(
        SEARCH, {"query": "absent"}, format="json", **headers
    ).json() == {"results": []}


def test_search_permissions_and_validation(
    manager_client, agent_client, support_groups
):
    headers = _csrf(manager_client)
    for client in (APIClient(), agent_client, manager_client):
        assert client.post(SEARCH, {"query": "test"}, format="json").status_code == 403
    for payload in (
        {},
        {"query": 1},
        {"query": "!!!"},
        {"query": "a" * 501},
        {"query": "x", "extra": 1},
    ):
        assert (
            manager_client.post(SEARCH, payload, format="json", **headers).status_code
            == 400
        )
    permission = Permission.objects.get(
        content_type__app_label="support", codename="view_knowledgedocument"
    )
    support_groups[SUPPORT_MANAGER_GROUP].permissions.remove(permission)
    assert (
        manager_client.post(
            SEARCH, {"query": "test"}, format="json", **headers
        ).status_code
        == 403
    )


def test_manager_publication_preview_passages_and_conflicts(
    manager_client, agent_client, support_groups
):
    headers = _csrf(manager_client)
    internal = _upload(
        manager_client, b"refund internal policy", "internal.md", **headers
    ).json()
    public = manager_client.post(
        DOCUMENTS,
        b"refund public policy " * 80,
        content_type="application/octet-stream",
        HTTP_CONTENT_DISPOSITION="attachment; filename*=UTF-8''R%C3%A8gles.md",
        **headers,
    )
    assert public.status_code == 201 and public.json()["filename"] == "Règles.md"
    public_id = public.json()["id"]
    detail = reverse("support:knowledge-document-detail", args=[public_id])
    passages = reverse("support:knowledge-document-passages", args=[public_id])
    assert (
        agent_client.get(detail).status_code
        == agent_client.get(passages).status_code
        == 403
    )
    metadata = manager_client.get(detail).json()
    assert metadata["publication"] == "internal" and metadata["index_status"] == "ready"
    assert metadata["passage_count"] > 1
    assert "content" not in metadata and "uploaded_by" not in metadata
    assert (
        manager_client.get(DOCUMENTS + "?management=1").json()["results"][0] == metadata
    )
    page = manager_client.get(passages + "?page_size=1").json()
    assert page["next"] and page["results"][0]["position"] == 0
    assert "refund public policy" in page["results"][0]["text"]
    preview = {"query": "refund", "scope": "chatbot_approved"}
    assert manager_client.post(SEARCH, preview, format="json", **headers).json() == {
        "results": []
    }

    publish = {
        "publication": "chatbot_approved",
        "expected_updated_at": metadata["updated_at"],
    }
    assert manager_client.patch(detail, publish, format="json").status_code == 403
    saved = manager_client.patch(detail, publish, format="json", **headers).json()
    assert saved["publication"] == "chatbot_approved"
    assert (
        manager_client.patch(detail, publish, format="json", **headers).status_code
        == 409
    )
    assert {
        row["document_id"]
        for row in manager_client.post(
            SEARCH, preview, format="json", **headers
        ).json()["results"]
    } == {public_id}

    withdraw = {"publication": "withdrawn", "expected_updated_at": saved["updated_at"]}
    assert (
        manager_client.patch(detail, withdraw, format="json", **headers).json()[
            "publication"
        ]
        == "withdrawn"
    )
    matches = manager_client.post(
        SEARCH, {"query": "refund"}, format="json", **headers
    ).json()["results"]
    assert {row["document_id"] for row in matches} == {internal["id"]}
    assert manager_client.get(passages).status_code == 200
    grant = Permission.objects.get(
        content_type__app_label="support", codename="change_knowledgedocument"
    )
    support_groups[SUPPORT_MANAGER_GROUP].permissions.remove(grant)
    assert (
        manager_client.patch(detail, publish, format="json", **headers).status_code
        == 403
    )


def test_unsearchable_document_is_visible_in_management(manager_client):
    created = _upload(manager_client, b"...", **_csrf(manager_client))
    assert created.status_code == 201
    url = reverse("support:knowledge-document-detail", args=[created.json()["id"]])
    assert manager_client.get(url).json()["index_status"] == "unsearchable"


@pytest.mark.parametrize(
    ("kind", "sample", "second_source"),
    [("pdf", pdf_sample, "Page 2"), ("docx", docx_sample, "Section 2")],
)
def test_binary_upload_search_and_retry(manager_client, kind, sample, second_source):
    csrf = _csrf(manager_client)
    payload = sample()
    filename = f"reference.{kind}"
    assert _upload(manager_client, b"wrong type", filename, **csrf).status_code == 400
    assert (
        not KnowledgeDocument.objects.exists() and not KnowledgePassage.objects.exists()
    )
    created = _upload(manager_client, payload, filename, **csrf)
    assert created.status_code == 201
    assert _upload(manager_client, payload, filename, **csrf).json() == created.json()
    assert KnowledgeDocument.objects.count() == 1
    doc_id = created.json()["id"]
    metadata = manager_client.get(
        reverse("support:knowledge-document-detail", args=[doc_id])
    ).json()
    assert metadata["source_format"] == kind and metadata["source_size"] == len(payload)
    source = manager_client.get(
        reverse("support:knowledge-document-passages", args=[doc_id])
    ).json()
    assert source["results"][1]["source_label"] == second_source
    assert [item["position"] for item in source["results"]] == [0, 1]
    matches = manager_client.post(
        SEARCH, {"query": "shipping"}, format="json", **csrf
    ).json()["results"]
    assert [(item["document_id"], item["position"]) for item in matches] == [
        (doc_id, 1)
    ]


def test_existing_document_backfill_preserves_text_and_searchable_offsets(
    manager_client,
):
    text = "sample " * 200 + "ending"
    doc = KnowledgeDocument.objects.create(
        content=text, filename="original.md", content_sha256="a" * 64
    )
    migration = import_module("support.migrations.0007_knowledgepassage")
    migration.backfill(apps, connection.schema_editor())
    passages = list(KnowledgePassage.objects.filter(document=doc).order_by("position"))
    assert "".join(p.text for p in passages) == text
    assert all(len(p.text) <= 1000 for p in passages)
    result = manager_client.post(
        SEARCH, {"query": "ending"}, format="json", **_csrf(manager_client)
    ).json()["results"]
    assert result[0]["position"] == len(passages) - 1
    assert result[0]["document_id"] == str(doc.pk)


def test_index_failure_rolls_back_upload(manager_client, monkeypatch):
    def fail(*args, **kwargs):
        raise DatabaseError("test index failure")

    with monkeypatch.context() as patch:
        patch.setattr(KnowledgePassage.objects, "bulk_create", fail)
        assert _upload(manager_client, **_csrf(manager_client)).status_code == 500
    assert not KnowledgeDocument.objects.exists()
    assert _upload(manager_client, **_csrf(manager_client)).status_code == 201


def test_upload_requires_csrf_and_normalizes_text(manager, manager_client):
    assert _upload(manager_client).status_code == 403
    assert not KnowledgeDocument.objects.exists()

    text = "Règles\r\n\tTéléphone\r"
    response = _upload(
        manager_client, text.encode("utf-8-sig"), **_csrf(manager_client)
    )

    assert response.status_code == 201
    assert "no-store" in response.headers["Cache-Control"]
    row = KnowledgeDocument.objects.get()
    assert row.content == "Règles\n\tTéléphone\n"
    assert row.uploaded_by == manager
    assert set(response.json()) == {"id", "filename", "created_at"}
    assert response.json()["id"] == str(row.pk)
    assert response.json()["filename"] == "policy.md"


@pytest.mark.parametrize("identity", ["anonymous", "agent", "unassigned"])
def test_manager_role_is_required_even_with_direct_grants(
    identity, agent_user, reviewer, support_groups
):
    client = APIClient()
    user = {"agent": agent_user, "unassigned": reviewer}.get(identity)
    if user:
        grants = support_groups[SUPPORT_MANAGER_GROUP].permissions.filter(
            content_type__model="knowledgedocument"
        )
        user.user_permissions.set(grants)
        client.force_login(user)

    assert client.get(DOCUMENTS).status_code == 403
    assert _upload(client).status_code == 403
    assert not KnowledgeDocument.objects.exists()


@pytest.mark.parametrize(
    ("method", "codename"),
    [("get", "view_knowledgedocument"), ("post", "add_knowledgedocument")],
)
def test_revoking_document_permission_blocks_an_existing_session(
    method, codename, manager_client, support_groups
):
    headers = _csrf(manager_client)
    permission = Permission.objects.get(
        content_type__app_label="support", codename=codename
    )
    support_groups[SUPPORT_MANAGER_GROUP].permissions.remove(permission)
    response = (
        manager_client.get(DOCUMENTS)
        if method == "get"
        else _upload(manager_client, **headers)
    )
    assert response.status_code == 403
    assert not KnowledgeDocument.objects.exists()


@pytest.mark.parametrize(
    ("payload", "filename"),
    [
        (b"", "policy.txt"),
        (b"\t\r\n", "policy.txt"),
        (b"control\x00", "policy.txt"),
        (b"invalid\xff", "policy.txt"),
        (b"valid", ".md"),
        (b"valid", "../policy.txt"),
        (b"valid", "folder\\policy.txt"),
        (b"valid", "C:policy.txt"),
        (b"valid", " policy.txt"),
        (b"valid", "x" * 197 + ".txt"),
        (b"valid", "policy.pdf"),
    ],
)
def test_invalid_files_create_no_record(payload, filename, manager_client):
    response = _upload(manager_client, payload, filename, **_csrf(manager_client))
    assert response.status_code == 400
    assert set(response.json()) == {"detail"}
    assert not KnowledgeDocument.objects.exists()


def test_unsupported_media_and_missing_filename_are_rejected(manager_client):
    headers = _csrf(manager_client)
    rejected_media = manager_client.post(
        DOCUMENTS, {"text": "source"}, format="json", **headers
    )
    missing_filename = manager_client.post(
        DOCUMENTS, b"source", content_type="application/octet-stream", **headers
    )
    assert rejected_media.status_code == 415
    assert missing_filename.status_code == 400
    assert not KnowledgeDocument.objects.exists()


def test_byte_limit_is_inclusive(manager_client):
    headers = _csrf(manager_client)
    payload = b"x" * MAX_DOCUMENT_BYTES
    assert _upload(manager_client, payload, **headers).status_code == 201
    assert _upload(manager_client, payload + b"x", **headers).status_code == 413
    assert len(KnowledgeDocument.objects.get().content) == MAX_DOCUMENT_BYTES


def test_replays_and_paginated_metadata(manager_client, django_user_model):
    headers = _csrf(manager_client)
    first = _upload(manager_client, b"Private content\r\n", **headers)
    assert first.status_code == 201
    superuser = django_user_model.objects.create_user(
        username="root", is_superuser=True
    )
    replay_client = APIClient(enforce_csrf_checks=True)
    replay_client.force_login(superuser)
    replay = _upload(replay_client, b"Private content\n", **_csrf(replay_client))
    assert replay.status_code == 200 and replay.json() == first.json()
    assert KnowledgeDocument.objects.get().uploaded_by != superuser
    different_text = _upload(manager_client, b"Changed text", **headers)
    different_name = _upload(manager_client, b"Private content\n", "copy.MD", **headers)
    assert different_text.status_code == 201 and different_name.status_code == 201

    listing = replay_client.get(DOCUMENTS, {"page_size": 2})
    assert listing.status_code == 200
    assert "no-store" in listing.headers["Cache-Control"]
    body = listing.json()
    assert body["count"] == 3 and body["previous"] is None and body["next"]
    assert body["results"] == [different_name.json(), different_text.json()]
    page_two = replay_client.get(DOCUMENTS, {"page_size": 2, "page": 2}).json()
    assert page_two["results"] == [first.json()]
    assert replay_client.get(DOCUMENTS, {"page_size": 101}).status_code == 400


def test_failed_insert_rolls_back_and_can_be_retried(manager_client, monkeypatch):
    headers = _csrf(manager_client)
    original_save = KnowledgeDocument.save

    def fail_after_insert(self, *args, **kwargs):
        original_save(self, *args, **kwargs)
        raise DatabaseError("Private failed write")

    with monkeypatch.context() as patch:
        patch.setattr(KnowledgeDocument, "save", fail_after_insert)
        response = _upload(manager_client, **headers)

    assert response.status_code == 500
    assert response.json() == {"detail": "An unexpected server error occurred."}
    assert not KnowledgeDocument.objects.exists()
    assert _upload(manager_client, **headers).status_code == 201


@pytest.mark.django_db(transaction=True)
def test_competing_uploads_create_one_document(manager, monkeypatch):
    barrier = Barrier(2)
    original_save = KnowledgeDocument.save

    def synchronize_insert(self, *args, **kwargs):
        barrier.wait(timeout=10)
        return original_save(self, *args, **kwargs)

    monkeypatch.setattr(KnowledgeDocument, "save", synchronize_insert)

    def submit():
        try:
            client = APIClient(enforce_csrf_checks=True)
            client.force_login(manager)
            return _upload(client, **_csrf(client))
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as executor:
        requests = [executor.submit(submit) for _ in range(2)]
        responses = [request.result(timeout=20) for request in requests]

    assert sorted(response.status_code for response in responses) == [200, 201]
    assert responses[0].json() == responses[1].json()
    assert KnowledgeDocument.objects.count() == 1
