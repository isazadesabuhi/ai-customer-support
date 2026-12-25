import re
from hashlib import sha256

from django.utils.http import parse_header_parameters
from rest_framework import status
from rest_framework.exceptions import APIException, ParseError
from rest_framework.parsers import BaseParser

from config.workspace import workspace_atomic

from .document_vectors_v1 import passages
from .models import DOCUMENT_FILENAME_MAX_LENGTH, KnowledgeDocument, KnowledgePassage

MAX_DOCUMENT_BYTES = 256 * 1024
FILENAME_CONTROLS = re.compile(r"[\x00-\x1f\x7f-\x9f]")
TEXT_CONTROLS = re.compile(r"[\x00-\x08\x0b-\x0c\x0e-\x1f\x7f-\x9f]")


class DocumentTooLarge(APIException):
    status_code = status.HTTP_413_REQUEST_ENTITY_TOO_LARGE
    default_detail = "Upload a file no larger than 256 KiB."


def parse_filename(header):
    error = "Provide an attachment filename ending in .txt or .md."
    try:
        disposition, parameters = parse_header_parameters(header)
    except ValueError:
        raise ParseError(error) from None
    filename = parameters.get("filename", "")
    stem, _, extension = filename.rpartition(".")
    if (
        disposition != "attachment"
        or extension.lower() not in {"txt", "md"}
        or not stem.strip()
        or len(filename) > DOCUMENT_FILENAME_MAX_LENGTH
        or filename != filename.strip()
        or any(separator in filename for separator in ("/", "\\", ":"))
        or FILENAME_CONTROLS.search(filename)
    ):
        raise ParseError(error)
    return filename


def normalize_document(payload):
    try:
        text = payload.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ParseError("Upload a valid UTF-8 text file.") from None
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    if not text.strip() or TEXT_CONTROLS.search(text):
        raise ParseError(
            "Upload non-empty text without unsupported control characters."
        )
    return text


class KnowledgeDocumentUploadParser(BaseParser):
    media_type = "application/octet-stream"

    def parse(self, stream, media_type=None, parser_context=None):
        request = parser_context["request"]
        content_length = request.headers.get("Content-Length")
        try:
            declared_size = int(content_length) if content_length is not None else None
        except ValueError:
            raise ParseError("Provide a valid upload body length.") from None
        if declared_size is not None and declared_size > MAX_DOCUMENT_BYTES:
            raise DocumentTooLarge
        payload = stream.read(MAX_DOCUMENT_BYTES + 1)
        if len(payload) > MAX_DOCUMENT_BYTES:
            raise DocumentTooLarge
        if declared_size is not None and len(payload) != declared_size:
            raise ParseError("Upload body length does not match Content-Length.")
        return {
            "filename": parse_filename(request.headers.get("Content-Disposition")),
            "content": normalize_document(payload),
        }


@workspace_atomic
def ingest_document(*, filename, content, uploaded_by):
    digest = sha256(content.encode("utf-8")).hexdigest()
    document, created = KnowledgeDocument.objects.get_or_create(
        filename=filename,
        content_sha256=digest,
        defaults={"content": content, "uploaded_by": uploaded_by},
    )
    if created:
        KnowledgePassage.objects.bulk_create(
            KnowledgePassage(document=document, position=i, text=text, vector=vector)
            for i, (text, vector) in enumerate(passages(content))
        )
    return document, created
