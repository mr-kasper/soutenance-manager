"""Unit tests for app.core.pdf_validation (BUG-02 / BUG-03). No web stack needed."""

import io
import re

import pytest

from app.core import pdf_validation as v
from pdf_factory import (
    PNG_BYTES,
    make_encrypted_pdf_bytes,
    make_garbage_pdf_bytes,
    make_pdf_bytes,
    make_truncated_pdf_bytes,
    make_zero_page_pdf_bytes,
)


def _write(tmp_path, data: bytes):
    path = tmp_path / "candidate.pdf"
    path.write_bytes(data)
    return path


# --------------------------------------------------------------------- 415
@pytest.mark.parametrize("filename", ["rapport.pdf", "RAPPORT.PDF", "my report.v2.pdf"])
def test_declared_type_accepts_pdf_names(filename):
    v.check_declared_type(filename, "application/pdf")


@pytest.mark.parametrize("filename", [None, "", "rapport.txt", "rapport.pdf.exe", "rapport", "pdf"])
def test_declared_type_rejects_wrong_extension_with_415(filename):
    with pytest.raises(v.UnsupportedPDFTypeError) as err:
        v.check_declared_type(filename, "application/pdf")
    assert err.value.status_code == 415
    assert isinstance(err.value.detail, str)


@pytest.mark.parametrize("content_type", ["text/plain", "image/png", "application/octet-stream", "text/html"])
def test_declared_type_rejects_wrong_mime_with_415(content_type):
    with pytest.raises(v.UnsupportedPDFTypeError) as err:
        v.check_declared_type("rapport.pdf", content_type)
    assert err.value.status_code == 415


@pytest.mark.parametrize("content_type", [None, "", "application/pdf", "Application/PDF", "application/pdf; charset=binary", "application/x-pdf"])
def test_declared_type_accepts_pdf_mime_variants(content_type):
    v.check_declared_type("rapport.pdf", content_type)


# --------------------------------------------------------------------- 413
def test_stream_to_file_accepts_exact_limit(tmp_path):
    data = b"x" * 1000
    written = v.stream_to_file(io.BytesIO(data), tmp_path / "f.part", max_bytes=1000, chunk_size=64)
    assert written == 1000
    assert (tmp_path / "f.part").read_bytes() == data


def test_stream_to_file_rejects_one_byte_over_limit_and_cleans_up(tmp_path):
    target = tmp_path / "f.part"
    with pytest.raises(v.PDFTooLargeError) as err:
        v.stream_to_file(io.BytesIO(b"x" * 1001), target, max_bytes=1000, chunk_size=64)
    assert err.value.status_code == 413
    assert "maximum size" in err.value.detail
    assert not target.exists()


def test_stream_to_file_stops_reading_once_limit_is_exceeded(tmp_path):
    class CountingStream(io.BytesIO):
        reads = 0

        def read(self, size=-1):
            CountingStream.reads += 1
            return super().read(size)

    stream = CountingStream(b"x" * (10 * 1024))
    with pytest.raises(v.PDFTooLargeError):
        v.stream_to_file(stream, tmp_path / "f.part", max_bytes=1024, chunk_size=256)
    # 1024 bytes allowed -> the 5th chunk crosses the limit; no need to read 40 chunks.
    assert CountingStream.reads == 5


def test_stream_to_file_rejects_empty_upload_with_400(tmp_path):
    target = tmp_path / "f.part"
    with pytest.raises(v.InvalidPDFError) as err:
        v.stream_to_file(io.BytesIO(b""), target)
    assert err.value.status_code == 400
    assert not target.exists()


def test_human_readable_limit_in_message(tmp_path):
    with pytest.raises(v.PDFTooLargeError) as err:
        v.stream_to_file(io.BytesIO(b"x" * (v.MAX_UPLOAD_BYTES + 1)), tmp_path / "f.part")
    assert "10 MB" in err.value.detail


# --------------------------------------------------------------------- 400
def test_valid_pdf_is_accepted(tmp_path):
    assert v.validate_pdf_file(_write(tmp_path, make_pdf_bytes())) == 1


def test_multi_page_pdf_reports_page_count(tmp_path):
    assert v.validate_pdf_file(_write(tmp_path, make_pdf_bytes(pages=3))) == 3


@pytest.mark.parametrize(
    "data, fragment",
    [
        (PNG_BYTES, "%PDF-"),
        (b"Just a text file renamed to .pdf\n%%EOF", "%PDF-"),
        (make_truncated_pdf_bytes(), "%%EOF"),
        (make_garbage_pdf_bytes(), "corrupt"),
        (make_encrypted_pdf_bytes(), "Encrypted"),
        (make_zero_page_pdf_bytes(), "page"),
    ],
    ids=["png-renamed", "text-renamed", "truncated", "garbage-body", "encrypted", "zero-pages"],
)
def test_invalid_pdfs_are_rejected_with_400(tmp_path, data, fragment):
    with pytest.raises(v.InvalidPDFError) as err:
        v.validate_pdf_file(_write(tmp_path, data))
    assert err.value.status_code == 400
    assert fragment in err.value.detail
    assert str(tmp_path) not in err.value.detail  # never leak server paths


def test_empty_file_is_rejected(tmp_path):
    with pytest.raises(v.InvalidPDFError):
        v.validate_pdf_file(_write(tmp_path, b""))


# ------------------------------------------------------------ title / names
def test_normalize_title_strips_and_limits():
    assert v.normalize_title("  Mon titre  ") == "Mon titre"
    with pytest.raises(v.PDFValidationError) as err:
        v.normalize_title("   ")
    assert err.value.status_code == 400
    with pytest.raises(v.PDFValidationError):
        v.normalize_title("x" * (v.MAX_TITLE_LENGTH + 1))
    assert v.normalize_title("x" * v.MAX_TITLE_LENGTH) == "x" * v.MAX_TITLE_LENGTH


@pytest.mark.parametrize(
    "title, expected",
    [
        ("Plateforme E-commerce IA", "Plateforme_E-commerce_IA"),
        ("../../etc/passwd", "etc_passwd"),
        ("a/b\\c", "a_b_c"),
        ("Système de détection d'intrusion", "Systeme_de_detection_dintrusion"),
        ("<script>alert(1)</script>", "scriptalert1_script"),
        ("   ", "report"),
        ("....", "report"),
        ("日本語のタイトル", "report"),
    ],
)
def test_slugify_title(title, expected):
    assert v.slugify_title(title) == expected


def test_slug_is_truncated():
    assert len(v.slugify_title("a" * 400)) == v.MAX_SLUG_LENGTH


FILENAME_RE = re.compile(r"^report_student_(\d+)_([A-Za-z0-9_-]+)_([0-9a-f]{12})\.pdf$")


@pytest.mark.parametrize("title", ["Simple", "../../../../tmp/x", "x" * 400, "é/è\\à", ""])
def test_build_report_filename_keeps_historical_pattern(title):
    name = v.build_report_filename(42, title)
    match = FILENAME_RE.match(name)
    assert match, name
    assert match.group(1) == "42"
    assert "/" not in name and "\\" not in name and ".." not in name
    assert len(name) < 120


def test_build_report_filename_is_unique():
    assert len({v.build_report_filename(1, "same") for _ in range(200)}) == 200


def test_resolve_inside_refuses_traversal(tmp_path):
    assert v.resolve_inside(tmp_path, "a.pdf") == (tmp_path / "a.pdf").resolve()
    # Directory components are dropped, so traversal collapses to the base dir.
    assert v.resolve_inside(tmp_path, "../../etc/passwd") == (tmp_path / "passwd").resolve()
    with pytest.raises(v.InvalidPDFError):
        v.resolve_inside(tmp_path, "..")
