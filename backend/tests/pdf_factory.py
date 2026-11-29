"""Build small PDF fixtures in memory (no binary files in the repo: *.pdf is git-ignored).

Pure Python on purpose: importable without FastAPI/SQLAlchemy so the PDF unit
tests can run on their own.
"""

from __future__ import annotations

import io
from typing import Iterable, List

DEFAULT_TEXT = (
    "This thesis proposes a machine learning approach for intrusion detection in IoT networks.",
    "The methodology combines feature extraction with a supervised classification system.",
    "The results show that the proposed approach improves detection accuracy significantly.",
    "In conclusion the system is suitable for deployment on low power smart home gateways.",
)


def _escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _assemble(objects: List[bytes]) -> bytes:
    """Serialise numbered objects with a correct xref table and trailer."""
    out = io.BytesIO()
    out.write(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(out.tell())
        out.write(f"{number} 0 obj\n".encode() + body + b"\nendobj\n")
    xref_at = out.tell()
    out.write(f"xref\n0 {len(objects) + 1}\n".encode())
    out.write(b"0000000000 65535 f \n")
    for offset in offsets:
        out.write(f"{offset:010d} 00000 n \n".encode())
    out.write(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_at}\n%%EOF\n".encode()
    )
    return out.getvalue()


def make_pdf_bytes(lines: Iterable[str] = DEFAULT_TEXT, pages: int = 1) -> bytes:
    """A valid PDF with ``pages`` pages of Helvetica text (extractable by pdfplumber)."""
    lines = list(lines)
    page_count = max(1, pages)
    # Object layout: 1 catalog, 2 pages, 3 font, then (page, content) pairs.
    kids = " ".join(f"{4 + 2 * i} 0 R" for i in range(page_count))
    objects: List[bytes] = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        f"<< /Type /Pages /Kids [{kids}] /Count {page_count} >>".encode(),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    for index in range(page_count):
        content_ref = 5 + 2 * index
        objects.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Resources << /Font << /F1 3 0 R >> >> /Contents {content_ref} 0 R >>".encode()
        )
        ops = ["BT", "/F1 11 Tf", "72 720 Td", "14 TL"]
        for line in lines:
            ops.append(f"({_escape(line)}) Tj T*")
        ops.append("ET")
        stream = "\n".join(ops).encode("latin-1", "replace")
        objects.append(f"<< /Length {len(stream)} >>\nstream\n".encode() + stream + b"\nendstream")
    return _assemble(objects)


def make_zero_page_pdf_bytes() -> bytes:
    """Structurally valid PDF whose page tree is empty."""
    return _assemble([
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [] /Count 0 >>",
    ])


def make_encrypted_pdf_bytes(password: str = "secret") -> bytes:
    """Password-protected PDF produced by pypdf (or PyPDF2 3.x as a fallback)."""
    try:
        from pypdf import PdfReader, PdfWriter  # type: ignore
    except ImportError:  # pragma: no cover
        from PyPDF2 import PdfReader, PdfWriter  # type: ignore

    writer = PdfWriter()
    for page in PdfReader(io.BytesIO(make_pdf_bytes())).pages:
        writer.add_page(page)
    writer.encrypt(password)
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def make_truncated_pdf_bytes() -> bytes:
    """Valid header, but the end of the file (xref, trailer, %%EOF) is missing."""
    data = make_pdf_bytes()
    return data[: len(data) // 2]


def make_garbage_pdf_bytes() -> bytes:
    """Header and EOF markers are present, but there is no real PDF structure."""
    return b"%PDF-1.4\n" + b"this is not a pdf body " * 40 + b"\n%%EOF\n"


# PNG signature + IHDR chunk: a real image renamed to report.pdf
PNG_BYTES = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x06\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\x00IEND\xaeB`\x82"
)
