from io import BytesIO
from subprocess import TimeoutExpired
from types import SimpleNamespace

import pytest
from rest_framework.exceptions import ParseError

from support.document_extraction import MAX_BINARY_BYTES, MAX_EXPANDED_BYTES
from support.document_ingestion import (
    MAX_DOCUMENT_BYTES,
    DocumentTooLarge,
    KnowledgeDocumentUploadParser,
)

from .document_samples import docx_sample, pdf_sample


def test_short_read_does_not_ingest_truncated_text():
    request = SimpleNamespace(
        headers={
            "Content-Length": "20",
            "Content-Disposition": 'attachment; filename="policy.txt"',
        }
    )
    with pytest.raises(ParseError, match="body length"):
        KnowledgeDocumentUploadParser().parse(
            BytesIO(b"Short text"), parser_context={"request": request}
        )


def test_stream_read_is_bounded_even_without_a_declared_length():
    request = SimpleNamespace(headers={})
    stream = BytesIO(b"x" * (MAX_DOCUMENT_BYTES + 2))
    with pytest.raises(DocumentTooLarge):
        KnowledgeDocumentUploadParser().parse(
            stream, parser_context={"request": request}
        )
    assert stream.tell() == MAX_DOCUMENT_BYTES + 1


@pytest.mark.parametrize(
    ("name", "sample", "labels"),
    [
        ("guide.PDF", pdf_sample, ("Page 1", "Page 2")),
        ("guide.docx", docx_sample, ("Section 1", "Section 2")),
    ],
)
def test_binary_extraction_returns_ordered_provenance(name, sample, labels):
    payload = sample()
    request = SimpleNamespace(
        headers={"Content-Disposition": f'attachment; filename="{name}"'}
    )
    result = KnowledgeDocumentUploadParser().parse(
        BytesIO(payload), parser_context={"request": request}
    )
    assert result["source_size"] == len(payload)
    assert [label for label, _ in result["source_sections"]] == list(labels)
    assert result["source_sections"][0][1].strip() == "Refund policy"
    assert result["source_sections"][1][1].strip() == "Shipping rules"


@pytest.mark.parametrize(
    ("extension", "sample", "match"),
    [
        ("pdf", lambda: pdf_sample(encrypted=True), "unencrypted"),
        ("pdf", lambda: pdf_sample(blank=True), "No searchable text"),
        ("pdf", lambda: b"%PDF-1.7\nbroken", "could not be read"),
        (
            "docx",
            lambda: docx_sample(extra=("word/vbaProject.bin", b"sample")),
            "without macros",
        ),
        (
            "docx",
            lambda: docx_sample(declaration="<!DOCTYPE sample>"),
            "could not be read",
        ),
        (
            "docx",
            lambda: docx_sample(extra=("../outside.xml", b"sample")),
            "could not be read",
        ),
    ],
)
def test_binary_rejections_are_actionable(extension, sample, match):
    request = SimpleNamespace(
        headers={"Content-Disposition": f'attachment; filename="guide.{extension}"'}
    )
    with pytest.raises(ParseError, match=match):
        KnowledgeDocumentUploadParser().parse(
            BytesIO(sample()), parser_context={"request": request}
        )


def test_binary_size_and_expansion_limits():
    request = SimpleNamespace(
        headers={"Content-Disposition": 'attachment; filename="guide.docx"'}
    )
    stream = BytesIO(b"x" * (MAX_BINARY_BYTES + 2))
    with pytest.raises(DocumentTooLarge):
        KnowledgeDocumentUploadParser().parse(
            stream, parser_context={"request": request}
        )
    assert stream.tell() == MAX_BINARY_BYTES + 1
    expanded = docx_sample(extra=("word/extra.xml", b" " * MAX_EXPANDED_BYTES))
    with pytest.raises(DocumentTooLarge, match="expanded"):
        KnowledgeDocumentUploadParser().parse(
            BytesIO(expanded), parser_context={"request": request}
        )


def test_parser_timeout_clears_the_request(monkeypatch):
    def timeout(*args, **kwargs):
        assert kwargs["timeout"] == 10
        raise TimeoutExpired(args[0], kwargs["timeout"])

    monkeypatch.setattr("support.document_ingestion.subprocess.run", timeout)
    request = SimpleNamespace(
        headers={"Content-Disposition": 'attachment; filename="guide.pdf"'}
    )
    with pytest.raises(ParseError, match="took too long"):
        KnowledgeDocumentUploadParser().parse(
            BytesIO(b"%PDF-"), parser_context={"request": request}
        )
