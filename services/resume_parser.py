"""
services/resume_parser.py
Extracts and validates text from uploaded PDF (PyMuPDF) and DOCX (python-docx) resumes.
Processes files strictly in memory without saving originals permanently on disk.
"""

from dataclasses import dataclass
import io
import re
from typing import Tuple

import docx
import pymupdf


class ResumeValidationError(Exception):
    """Raised when an uploaded resume fails format, size, or integrity checks."""


class ScannedPDFError(ResumeValidationError):
    """Raised when a PDF appears to be scanned/image-only without selectable text."""


@dataclass
class ParsedResume:
    filename: str
    file_type: str
    page_count: int
    character_count: int
    word_count: int
    extracted_text: str


ALLOWED_EXTENSIONS = {"pdf", "docx"}
MIN_MEANINGFUL_TEXT_CHARS = 50


def sanitize_untrusted_text(text: str, max_chars: int = 40000) -> str:
    """
    Sanitize text extracted from resumes or job descriptions.
    Removes NUL bytes and non-printable control characters, normalizes whitespace,
    and neutralizes XML-like boundary tags used in LLM prompts.
    """
    if not text:
        return ""
    # Strip NUL and control characters except newline and tab
    cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", text)
    # Neutralize prompt boundary tag spoofing inside untrusted text
    cleaned = re.sub(
        r"</?(untrusted_resume_text|untrusted_job_description|system|assistant|developer)[^>]*>",
        "[filtered-tag]",
        cleaned,
        flags=re.IGNORECASE,
    )
    # Collapse excessive blank lines while preserving readable structure
    cleaned = re.sub(r"\r\n?", "\n", cleaned)
    cleaned = re.sub(r"[ \t]+", " ", cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned).strip()
    if len(cleaned) > max_chars:
        cleaned = cleaned[:max_chars]
    return cleaned


def validate_filename(filename: str) -> str:
    """Return normalized lowercase extension if supported, else raise ResumeValidationError."""
    if not filename or "." not in filename:
        raise ResumeValidationError("Unsupported file format. Please upload a PDF or DOCX resume.")
    ext = filename.rsplit(".", 1)[1].lower().strip()
    if ext not in ALLOWED_EXTENSIONS:
        raise ResumeValidationError(
            f"Unsupported file format '.{ext}'. Only PDF (.pdf) and Word (.docx) files are accepted."
        )
    return ext


def _extract_pdf_text(file_bytes: bytes) -> Tuple[str, int]:
    """Extract text from PDF bytes using PyMuPDF and detect scanned image-only PDFs."""
    if not file_bytes.lstrip().startswith(b"%PDF"):
        raise ResumeValidationError("Invalid or corrupted PDF file header.")

    try:
        doc = pymupdf.open(stream=file_bytes, filetype="pdf")
    except Exception as exc:
        raise ResumeValidationError("Could not open PDF file. The file may be corrupted or encrypted.") from exc

    try:
        if doc.is_encrypted:
            raise ResumeValidationError(
                "This PDF is password-protected. Please upload an unlocked PDF resume."
            )

        page_count = doc.page_count
        if page_count == 0:
            raise ResumeValidationError("The uploaded PDF contains no pages.")

        pages_text = []
        image_count = 0
        for page in doc:
            pages_text.append(page.get_text("text") or "")
            image_count += len(page.get_images(full=False))

        combined = "\n".join(pages_text).strip()
        alnum_chars = len(re.sub(r"[^A-Za-z0-9]", "", combined))

        if alnum_chars < MIN_MEANINGFUL_TEXT_CHARS:
            if image_count > 0 or page_count > 0:
                raise ScannedPDFError(
                    "No selectable text could be extracted from this PDF. It appears to be a scanned or image-based PDF, "
                    "and OCR support is not enabled in CareerLens. Please export your resume as a text-based PDF or DOCX."
                )
        return combined, page_count
    finally:
        doc.close()


def _extract_docx_text(file_bytes: bytes) -> Tuple[str, int]:
    """Extract paragraph and table text from DOCX bytes using python-docx."""
    # DOCX files are ZIP archives starting with PK
    if not file_bytes.startswith(b"PK"):
        raise ResumeValidationError("Invalid or corrupted DOCX file.")

    try:
        document = docx.Document(io.BytesIO(file_bytes))
    except Exception as exc:
        raise ResumeValidationError("Could not open DOCX file. The file appears to be corrupted.") from exc

    segments = []
    for para in document.paragraphs:
        text = para.text.strip()
        if text:
            segments.append(text)

    # Also extract content inside resume tables (common in two-column Word resumes)
    for table in document.tables:
        for row in table.rows:
            row_cells = [cell.text.strip() for cell in row.cells if cell.text and cell.text.strip()]
            if row_cells:
                segments.append(" | ".join(dict.fromkeys(row_cells)))

    combined = "\n".join(segments).strip()
    alnum_chars = len(re.sub(r"[^A-Za-z0-9]", "", combined))
    if alnum_chars < MIN_MEANINGFUL_TEXT_CHARS:
        raise ResumeValidationError(
            "The DOCX file does not contain enough readable resume text (minimum 50 alphanumeric characters)."
        )

    # DOCX doesn't have fixed page breaks in XML; estimate pages roughly for UI metadata
    estimated_pages = max(1, (len(combined) + 2999) // 3000)
    return combined, estimated_pages


def parse_resume_bytes(
    file_bytes: bytes,
    filename: str,
    max_upload_bytes: int = 5 * 1024 * 1024,
    max_resume_chars: int = 40000,
) -> ParsedResume:
    """Validate and extract clean text from an uploaded PDF or DOCX byte buffer."""
    ext = validate_filename(filename)

    if not file_bytes or len(file_bytes) == 0:
        raise ResumeValidationError("The uploaded file is empty.")

    if len(file_bytes) > max_upload_bytes:
        max_mb = max_upload_bytes / (1024 * 1024)
        raise ResumeValidationError(
            f"The uploaded file is too large ({len(file_bytes) / (1024 * 1024):.2f} MB). Maximum allowed size is {max_mb:.0f} MB."
        )

    if ext == "pdf":
        raw_text, page_count = _extract_pdf_text(file_bytes)
    else:
        raw_text, page_count = _extract_docx_text(file_bytes)

    cleaned_text = sanitize_untrusted_text(raw_text, max_chars=max_resume_chars)
    if len(re.sub(r"[^A-Za-z0-9]", "", cleaned_text)) < MIN_MEANINGFUL_TEXT_CHARS:
        raise ResumeValidationError("The uploaded resume contains insufficient readable text.")

    words = re.findall(r"\S+", cleaned_text)
    return ParsedResume(
        filename=filename,
        file_type=ext.upper(),
        page_count=page_count,
        character_count=len(cleaned_text),
        word_count=len(words),
        extracted_text=cleaned_text,
    )
