from io import BytesIO
from zipfile import ZIP_DEFLATED, ZipFile

from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

_CONTENT_TYPES = """<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
</Types>"""
_WORD_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"


def pdf_sample(*, encrypted=False, blank=False):
    writer = PdfWriter()
    for text in ("Refund policy", "Shipping rules"):
        page = writer.add_blank_page(width=200, height=200)
        if blank:
            continue
        font = DictionaryObject(
            {
                NameObject("/Type"): NameObject("/Font"),
                NameObject("/Subtype"): NameObject("/Type1"),
                NameObject("/BaseFont"): NameObject("/Helvetica"),
            }
        )
        page[NameObject("/Resources")] = DictionaryObject(
            {NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})}
        )
        content = DecodedStreamObject()
        content.set_data(f"BT /F1 12 Tf 20 100 Td ({text}) Tj ET".encode())
        page.replace_contents(content)
    if encrypted:
        writer.encrypt("sample-password")
    output = BytesIO()
    writer.write(output)
    return output.getvalue()


def docx_sample(*, extra=None, declaration=""):
    output = BytesIO()
    with ZipFile(output, "w", ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", _CONTENT_TYPES)
        archive.writestr(
            "word/document.xml",
            f'{declaration}<w:document xmlns:w="{_WORD_NS}"><w:body>'
            "<w:p><w:pPr><w:sectPr/></w:pPr><w:r><w:t>Refund policy</w:t></w:r></w:p>"
            "<w:p><w:r><w:t>Shipping rules</w:t></w:r></w:p></w:body></w:document>",
        )
        if extra is not None:
            archive.writestr(*extra)
    return output.getvalue()
