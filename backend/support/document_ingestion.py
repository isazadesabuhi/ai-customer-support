import json
import re
import subprocess
import sys
from hashlib import sha256
from os import environ
from pathlib import Path

from django.utils.http import parse_header_parameters
from rest_framework import status
from rest_framework.exceptions import APIException, ParseError
from rest_framework.parsers import BaseParser

from config.workspace import workspace_atomic

from .document_extraction import (
    EXTRACTION_TIMEOUT_SECONDS,
    MAX_BINARY_BYTES,
    MAX_EXTRACTED_CHARACTERS,
    MAX_SOURCE_PARTS,
)
from .document_vectors_v1 import passages
from .models import DOCUMENT_FILENAME_MAX_LENGTH, KnowledgeDocument, KnowledgePassage

MAX_DOCUMENT_BYTES = 256 * 1024
FILENAME_CONTROLS = re.compile(r"[\x00-\x1f\x7f-\x9f]")
TEXT_CONTROLS = re.compile(r"[\x00-\x08\x0b-\x0c\x0e-\x1f\x7f-\x9f]")
_BINARY_FORMATS = frozenset({"pdf", "docx"})


class DocumentTooLarge(APIException):
    status_code = status.HTTP_413_REQUEST_ENTITY_TOO_LARGE
    default_detail = "Upload a file no larger than 256 KiB."


def parse_filename(header):
    error = "Provide an attachment filename ending in .txt, .md, .pdf, or .docx."
    try:
        disposition, parameters = parse_header_parameters(header)
    except ValueError:
        raise ParseError(error) from None
    filename = parameters.get("filename", "")
    stem, _, extension = filename.rpartition(".")
    if (
        disposition != "attachment"
        or extension.lower() not in {"txt", "md", *_BINARY_FORMATS}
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
    return _normalize_text(text)


def _normalize_text(text):
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    if not text.strip() or TEXT_CONTROLS.search(text):
        raise ParseError(
            "Upload non-empty text without unsupported control characters."
        )
    return text


def _extract_binary(payload, kind):
    parser = Path(__file__).with_name("document_extraction.py").resolve()
    environment = {
        name: environ[name]
        for name in ("SYSTEMROOT", "WINDIR", "TEMP", "TMP")
        if name in environ
    }
    try:
        completed = subprocess.run(
            [sys.executable, "-I", str(parser), kind],
            input=payload,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=EXTRACTION_TIMEOUT_SECONDS,
            env=environment,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            check=False,
        )
    except subprocess.TimeoutExpired:
        raise ParseError(
            "Text extraction took too long. Try a shorter document."
        ) from None
    except OSError:
        raise ParseError("Text extraction is temporarily unavailable.") from None
    invalid = "The file could not be read as a supported PDF or DOCX document."
    if completed.returncode != 0:
        raise ParseError(invalid)
    try:
        result = json.loads(completed.stdout)
    except (ValueError, UnicodeError):
        raise ParseError(invalid) from None
    if not isinstance(result, dict):
        raise ParseError(invalid)
    error = result.get("error")
    if error == "expanded":
        raise DocumentTooLarge(
            "The document exceeds the page, section, or expanded content limit."
        )
    if error == "encrypted":
        raise ParseError("Upload an unencrypted PDF or DOCX file.")
    if error == "macros":
        raise ParseError("Upload a DOCX file without macros.")
    if error == "no_text":
        raise ParseError(
            "No searchable text was found. Upload a text-based PDF or DOCX file."
        )
    sections = result.get("sections")
    if (
        not isinstance(sections, list)
        or not 1 <= len(sections) <= MAX_SOURCE_PARTS
        or any(
            not isinstance(section, list)
            or len(section) != 2
            or not isinstance(section[0], str)
            or not re.fullmatch(r"(?:Page|Section) [1-9][0-9]?", section[0])
            or not isinstance(section[1], str)
            for section in sections
        )
    ):
        raise ParseError(invalid)
    normalized = [(label, _normalize_text(text)) for label, text in sections]
    if sum(len(text) + 2 for _, text in normalized) > MAX_EXTRACTED_CHARACTERS:
        raise DocumentTooLarge("The document exceeds the expanded content limit.")
    return normalized


class KnowledgeDocumentUploadParser(BaseParser):
    media_type = "application/octet-stream"

    def parse(self, stream, media_type=None, parser_context=None):
        request = parser_context["request"]
        content_length = request.headers.get("Content-Length")
        try:
            declared_size = int(content_length) if content_length is not None else None
        except ValueError:
            raise ParseError("Provide a valid upload body length.") from None
        try:
            filename = parse_filename(request.headers.get("Content-Disposition", ""))
        except ParseError as error:
            filename = None
            filename_error = error
        kind = filename.rpartition(".")[2].lower() if filename else ""
        binary = kind in _BINARY_FORMATS
        limit = MAX_BINARY_BYTES if binary else MAX_DOCUMENT_BYTES
        size_error = (
            "Upload a PDF or DOCX file no larger than 1 MiB." if binary else None
        )
        if declared_size is not None and declared_size > limit:
            raise DocumentTooLarge(size_error)
        payload = stream.read(limit + 1)
        if len(payload) > limit:
            raise DocumentTooLarge(size_error)
        if declared_size is not None and len(payload) != declared_size:
            raise ParseError("Upload body length does not match Content-Length.")
        if filename is None:
            raise filename_error
        if not binary:
            return {
                "filename": filename,
                "content": normalize_document(payload),
                "source_size": len(payload),
            }
        sections = _extract_binary(payload, kind)
        return {
            "filename": filename,
            "content": "\n\n".join(text for _, text in sections),
            "source_size": len(payload),
            "source_digest": sha256(payload).hexdigest(),
            "source_sections": sections,
        }


@workspace_atomic
def ingest_document(
    *,
    filename,
    content,
    uploaded_by,
    source_size=None,
    source_digest=None,
    source_sections=None,
):
    digest = source_digest or sha256(content.encode("utf-8")).hexdigest()
    document, created = KnowledgeDocument.objects.get_or_create(
        filename=filename,
        content_sha256=digest,
        defaults={
            "content": content,
            "uploaded_by": uploaded_by,
            "source_size": source_size,
        },
    )
    if created:
        sections = source_sections or [(None, content)]
        indexed = (
            (label, text, vector)
            for label, section in sections
            for text, vector in passages(section)
        )
        KnowledgePassage.objects.bulk_create(
            KnowledgePassage(
                document=document,
                position=i,
                text=text,
                vector=vector,
                source_label=label,
            )
            for i, (label, text, vector) in enumerate(indexed)
        )
    return document, created
