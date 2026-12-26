import io
from pathlib import PurePath

from docx import Document
from pypdf import PdfReader
from pypdf.errors import PyPdfError

from app.core.errors import CvImportError

MAXIMUM_BYTES = 5_000_000
PLAIN_SUFFIXES = (".txt", ".md")


def read_cv_text(filename: str, data: bytes) -> str:
    """Plain text of an uploaded CV (PDF, Word or text file)."""
    if len(data) > MAXIMUM_BYTES:
        raise CvImportError("The file is larger than 5 MB.")
    suffix = PurePath(filename).suffix.lower()
    try:
        if suffix == ".pdf":
            text = "\n".join(
                page.extract_text() or "" for page in PdfReader(io.BytesIO(data)).pages
            )
        elif suffix == ".docx":
            text = "\n".join(paragraph.text for paragraph in Document(io.BytesIO(data)).paragraphs)
        elif suffix in PLAIN_SUFFIXES:
            text = data.decode("utf-8", errors="replace")
        else:
            raise CvImportError(f"'{filename}' is not a PDF, Word (.docx) or text file.")
    except (PyPdfError, ValueError, KeyError) as error:
        raise CvImportError(f"'{filename}' could not be read: {error}") from error
    if not text.strip():
        raise CvImportError(f"No text was found in '{filename}'.")
    return text
