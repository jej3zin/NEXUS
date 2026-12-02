"""Extract bounded text from files without executing document content."""

from pathlib import Path
from io import BytesIO
from zipfile import ZipFile, BadZipFile
from xml.etree import ElementTree as ET
import subprocess
from tempfile import TemporaryFile

MAX_DOCUMENT_CHARS = 12_000


def extract_text(kind: str, data: bytes) -> str:
    if kind == "txt":
        text = data.decode("utf-8-sig")
        if "\x00" in text:
            raise ValueError("Invalid text attachment")
    elif kind == "docx":
        text = extract_docx(data)
    elif kind == "pdf":
        text = extract_pdf(data)
    else:
        raise ValueError("Unsupported document type")
    text = text.strip()
    if not text:
        raise ValueError("No readable text")
    return text[:MAX_DOCUMENT_CHARS]


def extract_pdf(data: bytes) -> str:
    if not data.startswith(b"%PDF-"):
        raise ValueError("Invalid PDF")
    if not all(Path(path).is_file() for path in ("/usr/bin/pdftotext", "/usr/bin/prlimit")):
        raise RuntimeError("Install Poppler and util-linux to read PDF attachments")
    with TemporaryFile() as output:
        try:
            subprocess.run(
                [
                    "/usr/bin/prlimit", "--as=268435456", "--fsize=131072", "--cpu=3",
                    "--", "/usr/bin/pdftotext", "-f", "1", "-l", "10",
                    "-enc", "UTF-8", "-", "-",
                ],
                input=data, stdout=output, stderr=subprocess.DEVNULL,
                timeout=5, check=True,
                env={"PATH": "/usr/bin", "LC_ALL": "C.UTF-8"},
            )
        except subprocess.CalledProcessError as error:
            raise ValueError("Invalid, encrypted or oversized PDF") from error
        except subprocess.TimeoutExpired as error:
            raise ValueError("PDF extraction timed out") from error
        output.seek(0)
        return output.read(131072).decode("utf-8")


def extract_docx(data: bytes) -> str:
    """Read only the main OOXML document; no macros, relationships or external links."""
    try:
        with ZipFile(BytesIO(data)) as archive:
            entries = archive.infolist()
            if len(entries) > 256:
                raise ValueError("Too many archive entries")
            documents = [entry for entry in entries if entry.filename == "word/document.xml"]
            if len(documents) != 1 or documents[0].file_size > 262144:
                raise ValueError("Invalid or oversized DOCX document")
            with archive.open(documents[0]) as stream:
                raw = stream.read(262145)
        if len(raw) > 262144 or b"<!" in raw or b"\x00" in raw:
            raise ValueError("Unsupported DOCX XML")
        root = ET.fromstring(raw)
        ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
        if root.tag != ns + "document":
            raise ValueError("Invalid DOCX root")
        return "\n".join("".join(node.text or "" for node in p.iter(ns + "t")) for p in root.iter(ns + "p"))
    except (BadZipFile, ET.ParseError, RuntimeError, NotImplementedError, KeyError) as error:
        raise ValueError("Invalid DOCX") from error
