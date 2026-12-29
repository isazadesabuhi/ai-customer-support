"""Bounded text extractor. The upload parser invokes this module in a child process."""

import json
import re
import sys
from io import BytesIO
from pathlib import PurePosixPath
from xml.etree import ElementTree
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

MAX_BINARY_BYTES = 1024 * 1024
MAX_EXTRACTED_CHARACTERS = 256 * 1024
MAX_SOURCE_PARTS = 50
MAX_EXPANDED_BYTES = 8 * 1024 * 1024
MAX_PDF_STREAM_BYTES = 2 * 1024 * 1024
MAX_XML_BYTES = 1024 * 1024
MAX_ZIP_MEMBERS = 256
EXTRACTION_TIMEOUT_SECONDS = 10
_WORD_NAMESPACES = (
    "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
    "http://purl.oclc.org/ooxml/wordprocessingml/main",
)
_TYPES = "{http://schemas.openxmlformats.org/package/2006/content-types}"
_DOCX_MAIN_TYPE = (
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"
)


class ExtractionError(Exception):
    pass


def _pdf_sections(payload):
    from pypdf import PdfReader, apply_configuration

    if not payload.startswith(b"%PDF-"):
        raise ExtractionError("invalid")
    with apply_configuration(
        maximum_declared_stream_length=MAX_PDF_STREAM_BYTES,
        array_based_stream_maximum_output_length=MAX_PDF_STREAM_BYTES,
        zlib_maximum_output_length=MAX_PDF_STREAM_BYTES,
        lzw_maximum_output_length=MAX_PDF_STREAM_BYTES,
        run_length_maximum_output_length=MAX_PDF_STREAM_BYTES,
        ascii85_maximum_output_length=MAX_PDF_STREAM_BYTES,
        stream_decoding_work_maximum_length=MAX_EXPANDED_BYTES,
        page_tree_maximum_page_entries=MAX_SOURCE_PARTS,
        jbig2dec_binary=None,
    ):
        reader = PdfReader(
            BytesIO(payload), strict=True, xref_stream_maximum_entries=20000
        )
        if reader.is_encrypted:
            raise ExtractionError("encrypted")
        for number, page in enumerate(reader.pages, start=1):
            if number > MAX_SOURCE_PARTS:
                raise ExtractionError("expanded")
            yield f"Page {number}", page.extract_text()


def _read_xml(archive, name):
    with archive.open(name) as part:
        payload = part.read(MAX_XML_BYTES + 1)
    if len(payload) > MAX_XML_BYTES:
        raise ExtractionError("expanded")
    encoding = (
        "utf-16" if payload.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig"
    )
    text = payload.decode(encoding)
    if re.search(r"<!\s*(?:DOCTYPE|ENTITY)", text, re.IGNORECASE):
        raise ExtractionError("invalid")
    return ElementTree.fromstring(text)


def _check_archive(archive):
    entries = archive.infolist()
    if (
        len(entries) > MAX_ZIP_MEMBERS
        or sum(entry.file_size for entry in entries) > MAX_EXPANDED_BYTES
    ):
        raise ExtractionError("expanded")
    names = set()
    for entry in entries:
        name = entry.filename
        path = PurePosixPath(name)
        if entry.flag_bits & 1:
            raise ExtractionError("encrypted")
        if "vbaproject" in name.casefold():
            raise ExtractionError("macros")
        if (
            name in names
            or path.is_absolute()
            or ".." in path.parts
            or "\\" in name
            or ":" in name
            or entry.compress_type not in (ZIP_STORED, ZIP_DEFLATED)
        ):
            raise ExtractionError("invalid")
        names.add(name)


def _docx_sections(payload):
    if not payload.startswith(b"PK\x03\x04"):
        raise ExtractionError("invalid")
    with ZipFile(BytesIO(payload)) as archive:
        _check_archive(archive)
        manifest = _read_xml(archive, "[Content_Types].xml")
        if manifest.tag != f"{_TYPES}Types" or not any(
            item.get("PartName") == "/word/document.xml"
            and item.get("ContentType") == _DOCX_MAIN_TYPE
            for item in manifest.findall(f"{_TYPES}Override")
        ):
            raise ExtractionError("invalid")
        document = _read_xml(archive, "word/document.xml")

    namespace = next(
        (f"{{{ns}}}" for ns in _WORD_NAMESPACES if document.tag == f"{{{ns}}}document"),
        None,
    )
    if namespace is None:
        raise ExtractionError("invalid")
    body = document.find(f"{namespace}body")
    if body is None:
        raise ExtractionError("invalid")

    paragraphs = []
    number = 1
    for paragraph in body.iter(f"{namespace}p"):
        content = []
        for element in paragraph.iter():
            if element.tag == f"{namespace}t" and element.text:
                content.append(element.text)
            elif element.tag == f"{namespace}tab":
                content.append("\t")
            elif element.tag == f"{namespace}br":
                content.append("\n")
        paragraphs.append("".join(content))
        if paragraph.find(f"{namespace}pPr/{namespace}sectPr") is not None:
            yield f"Section {number}", "\n".join(paragraphs)
            paragraphs.clear()
            number += 1
            if number > MAX_SOURCE_PARTS:
                raise ExtractionError("expanded")
    if paragraphs:
        yield f"Section {number}", "\n".join(paragraphs)


def extract_sections(kind, payload):
    if len(payload) > MAX_BINARY_BYTES:
        raise ExtractionError("expanded")
    extractor = {"pdf": _pdf_sections, "docx": _docx_sections}[kind]
    extracted = []
    count = 0
    for label, text in extractor(payload):
        if not text.strip():
            continue
        count += len(text) + 2
        if count > MAX_EXTRACTED_CHARACTERS:
            raise ExtractionError("expanded")
        extracted.append((label, text))
    if not any(re.search(r"\w", text) for _, text in extracted):
        raise ExtractionError("no_text")
    return extracted


def _run():
    from pypdf.errors import LimitReachedError

    if sys.platform.startswith("linux"):
        import resource

        limit = 384 * 1024 * 1024
        _, hard = resource.getrlimit(resource.RLIMIT_AS)
        if hard != resource.RLIM_INFINITY:
            limit = min(limit, hard)
        resource.setrlimit(resource.RLIMIT_AS, (limit, limit))
    try:
        payload = sys.stdin.buffer.read(MAX_BINARY_BYTES + 1)
        return {"sections": extract_sections(sys.argv[1], payload)}
    except ExtractionError as error:
        return {"error": str(error)}
    except (MemoryError, LimitReachedError):
        return {"error": "expanded"}
    except Exception:
        return {"error": "invalid"}


if __name__ == "__main__":
    print(json.dumps(_run()))
