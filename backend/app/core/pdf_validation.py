"""Validation helpers for uploaded PDF reports (Member 3 - BUG-02 / BUG-03).

This module deliberately has no FastAPI / SQLAlchemy dependency so it can be
unit-tested in isolation. Routers translate :class:`PDFValidationError` into an
``HTTPException`` using ``status_code`` and ``detail`` (always a plain string,
because the frontend displays ``response.data.detail`` as text).

Status codes:
    413 -> file larger than the configured limit (checked while streaming)
    415 -> wrong extension or declared MIME type
    400 -> empty, not a PDF, truncated, corrupt, encrypted or without pages
"""

from __future__ import annotations

import logging
import re
import unicodedata
import uuid
from pathlib import Path
from typing import BinaryIO, Optional

try:  # pypdf is the maintained successor of PyPDF2; both expose PdfReader.
    from pypdf import PdfReader  # type: ignore
except ImportError:  # pragma: no cover - depends on the environment
    try:
        from PyPDF2 import PdfReader  # type: ignore
    except ImportError:  # pragma: no cover
        PdfReader = None  # type: ignore

logger = logging.getLogger(__name__)

MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB, same limit as the frontend dropzone
CHUNK_SIZE = 64 * 1024
ALLOWED_PDF_CONTENT_TYPES = frozenset(
    {"application/pdf", "application/x-pdf", "application/acrobat", "applications/vnd.pdf"}
)
PDF_HEADER = b"%PDF-"
PDF_EOF = b"%%EOF"
HEADER_SEARCH_WINDOW = 1024  # PDF readers accept the header within the first 1 KB
EOF_SEARCH_WINDOW = 2048  # tolerate trailing whitespace / garbage after %%EOF
MAX_SLUG_LENGTH = 60
MAX_TITLE_LENGTH = 350  # ThesisDefense.title is String(350)


class PDFValidationError(Exception):
    """Base error. ``detail`` is safe to show to end users (no server paths)."""

    status_code = 400

    def __init__(self, detail: str):
        super().__init__(detail)
        self.detail = detail


class PDFTooLargeError(PDFValidationError):
    status_code = 413


class UnsupportedPDFTypeError(PDFValidationError):
    status_code = 415


class InvalidPDFError(PDFValidationError):
    status_code = 400


def _human_size(num_bytes: int) -> str:
    if num_bytes >= 1024 * 1024:
        return f"{num_bytes / (1024 * 1024):g} MB"
    return f"{num_bytes} bytes"


def check_declared_type(filename: Optional[str], content_type: Optional[str]) -> None:
    """Reject anything that does not *claim* to be a PDF (415).

    The client-provided values are not trusted on their own: the content is
    checked afterwards by :func:`validate_pdf_file`.
    """
    if not filename or not filename.lower().endswith(".pdf"):
        raise UnsupportedPDFTypeError("Only PDF files (.pdf) are accepted")
    if content_type:
        media_type = content_type.split(";", 1)[0].strip().lower()
        if media_type not in ALLOWED_PDF_CONTENT_TYPES:
            raise UnsupportedPDFTypeError("Invalid content type: a PDF file is required")


def stream_to_file(
    source: BinaryIO,
    destination: Path,
    *,
    max_bytes: int = MAX_UPLOAD_BYTES,
    chunk_size: int = CHUNK_SIZE,
) -> int:
    """Copy ``source`` into ``destination`` chunk by chunk, enforcing ``max_bytes``.

    The partially written file is removed when the limit is exceeded or the
    upload is empty, so callers never have to clean up after a rejection.
    Returns the number of bytes written.
    """
    written = 0
    destination = Path(destination)
    try:
        with destination.open("wb") as out:
            while True:
                chunk = source.read(chunk_size)
                if not chunk:
                    break
                written += len(chunk)
                if written > max_bytes:
                    raise PDFTooLargeError(f"File too large: the maximum size is {_human_size(max_bytes)}")
                out.write(chunk)
        if written == 0:
            raise InvalidPDFError("The uploaded file is empty")
    except BaseException:
        destination.unlink(missing_ok=True)
        raise
    return written


def validate_pdf_file(path: Path) -> int:
    """Check that ``path`` is a readable, unencrypted PDF with at least one page.

    Returns the page count (0 if no parser library is installed, in which case
    only the structural header/EOF checks are applied).
    """
    path = Path(path)
    size = path.stat().st_size
    if size == 0:
        raise InvalidPDFError("The uploaded file is empty")

    with path.open("rb") as handle:
        head = handle.read(HEADER_SEARCH_WINDOW)
        handle.seek(max(0, size - EOF_SEARCH_WINDOW))
        tail = handle.read()

    if PDF_HEADER not in head:
        raise InvalidPDFError("The file is not a valid PDF (missing %PDF- header)")
    if PDF_EOF not in tail:
        raise InvalidPDFError("The PDF file is truncated or corrupt (missing %%EOF marker)")

    if PdfReader is None:  # pragma: no cover - PyPDF2 is in requirements.txt
        logger.warning("No PDF parser installed; only header/EOF checks were applied")
        return 0

    try:
        reader = PdfReader(str(path), strict=False)
        if reader.is_encrypted:
            raise InvalidPDFError("Encrypted or password-protected PDFs are not accepted")
        page_count = len(reader.pages)
    except PDFValidationError:
        raise
    except Exception as exc:  # parser errors vary between pypdf / PyPDF2 versions
        logger.info("PDF parser rejected upload: %s", exc.__class__.__name__)
        raise InvalidPDFError("The PDF file is corrupt or could not be read") from exc

    if page_count < 1:
        raise InvalidPDFError("The PDF file does not contain any page")
    return page_count


def normalize_title(title: Optional[str]) -> str:
    """Strip a submitted title and enforce the database length limit (HTTP 400)."""
    cleaned = (title or "").strip()
    if not cleaned:
        raise PDFValidationError("Title is required")
    if len(cleaned) > MAX_TITLE_LENGTH:
        raise PDFValidationError(f"Title is too long (maximum {MAX_TITLE_LENGTH} characters)")
    return cleaned


def slugify_title(title: str, max_length: int = MAX_SLUG_LENGTH) -> str:
    """Turn any user title into a short ASCII slug safe for file names.

    ``"../../etc/passwd"`` -> ``"etc_passwd"``, ``"Système d'IA"`` -> ``"Systeme_dIA"``.
    """
    ascii_title = unicodedata.normalize("NFKD", title or "").encode("ascii", "ignore").decode("ascii")
    ascii_title = re.sub(r"[\\/]+", " ", ascii_title)
    ascii_title = re.sub(r"\s+", "_", ascii_title.strip())
    ascii_title = re.sub(r"[^A-Za-z0-9_-]", "", ascii_title)
    ascii_title = re.sub(r"[_-]{2,}", "_", ascii_title)
    slug = ascii_title[:max_length].strip("_-")
    return slug or "report"


def build_report_filename(student_id: int, title: str) -> str:
    """Keep the historical ``report_student_{id}_{slug}_{uuid}.pdf`` pattern."""
    return f"report_student_{int(student_id)}_{slugify_title(title)}_{uuid.uuid4().hex[:12]}.pdf"


def resolve_inside(directory: Path, file_name: str) -> Path:
    """Resolve ``file_name`` inside ``directory`` and refuse path traversal."""
    base = Path(directory).resolve()
    candidate = (base / Path(file_name).name).resolve()
    if candidate.parent != base:
        raise InvalidPDFError("Invalid report file name")
    return candidate
