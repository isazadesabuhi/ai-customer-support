from io import BytesIO
from types import SimpleNamespace

import pytest
from rest_framework.exceptions import ParseError

from support.document_ingestion import (
    MAX_DOCUMENT_BYTES,
    DocumentTooLarge,
    KnowledgeDocumentUploadParser,
)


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
