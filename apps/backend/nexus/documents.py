"""Extract bounded text from files without executing document content."""

from pathlib import Path
import subprocess
from tempfile import TemporaryFile

MAX_DOCUMENT_CHARS = 12_000


def extract_text(kind: str, data: bytes) -> str:
    if kind == "txt":
        text = data.decode("utf-8-sig")
        if "\x00" in text:
            raise ValueError("Invalid text attachment")
    else:
        text = extract_pdf(data)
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
