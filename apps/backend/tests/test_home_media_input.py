from io import BytesIO
from zipfile import ZipFile
import pytest
from nexus.documents import extract_text
from nexus.media_input import _read_output


def docx(xml):
    buffer = BytesIO()
    with ZipFile(buffer, "w") as archive:
        archive.writestr("word/document.xml", xml)
    return buffer.getvalue()


def test_docx_reads_text_only():
    xml = b'<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>Texto local</w:t></w:r></w:p></w:body></w:document>'
    assert extract_text("docx", docx(xml)) == "Texto local"


def test_docx_rejects_entities_and_oversized_xml():
    with pytest.raises(ValueError):
        extract_text("docx", docx(b'<!DOCTYPE document [<!ENTITY x SYSTEM "file:///etc/passwd">]><document>&x;</document>'))
    with pytest.raises(ValueError):
        extract_text("docx", docx(b"x" * 262145))


def test_media_output_is_bounded_and_does_not_follow_symlinks(tmp_path):
    original = tmp_path / "original"
    original.write_bytes(b"abc")
    assert _read_output(original, 3) == b"abc"
    with pytest.raises(ValueError):
        _read_output(original, 2)
    link = tmp_path / "link"
    link.symlink_to(original)
    with pytest.raises(OSError):
        _read_output(link, 3)
