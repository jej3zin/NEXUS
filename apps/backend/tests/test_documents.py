from pathlib import Path

import pytest

from nexus.documents import extract_text


def test_text_attachment_requires_utf8_and_limits_excerpt():
    assert extract_text("txt", b"\xef\xbb\xbf  text") == "text"
    assert len(extract_text("txt", b"x" * 20_000)) == 12_000
    for invalid in (b"", b"\xff", b"text\x00"):
        with pytest.raises(ValueError):
            extract_text("txt", invalid)


@pytest.mark.skipif(
    not all(Path(path).is_file() for path in ("/usr/bin/pdftotext", "/usr/bin/prlimit")),
    reason="Requires Poppler and util-linux",
)
def test_real_pdf_text_extraction():
    stream = b"BT /F1 12 Tf 72 720 Td (NEXUS PDF test) Tj ET"
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
    ]
    data = bytearray(b"%PDF-1.4\n")
    offsets = []
    for index, obj in enumerate(objects, 1):
        offsets.append(len(data))
        data.extend(b"%d 0 obj\n" % index + obj + b"\nendobj\n")
    xref = len(data)
    data.extend(b"xref\n0 6\n0000000000 65535 f \n")
    for offset in offsets:
        data.extend(b"%010d 00000 n \n" % offset)
    data.extend(b"trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % xref)
    assert extract_text("pdf", bytes(data)) == "NEXUS PDF test"
    with pytest.raises(ValueError):
        extract_text("pdf", b"%PDF-1.4\ninvalid")
