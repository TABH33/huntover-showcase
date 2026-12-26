import re
from datetime import date
from pathlib import Path
from typing import Protocol

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Cm, Pt
from pydantic import BaseModel

FONT_NAME = "Calibri"
FONT_SIZE = Pt(11)
SPACE_AFTER = Pt(8)
PAGE_WIDTH = Cm(21.0)
PAGE_HEIGHT = Cm(29.7)
MARGIN = Cm(2.0)


class CoverLetter(BaseModel):
    greeting: str = "Dear Hiring Team,"
    signature_line: str
    company: str
    job_title: str
    written_on: date
    paragraphs: list[str]


class CoverLetterFile(Protocol):
    def save(self, letter: CoverLetter, name: str) -> Path: ...


class DocxCoverLetterFile:
    """Plain paragraphs only (no tables, columns, images, headers or footers) so job-portal
    parsers read it cleanly."""

    def __init__(self, directory: Path) -> None:
        self._directory = directory

    def save(self, letter: CoverLetter, name: str) -> Path:
        document = Document()
        self._apply_house_style(document)
        document.add_paragraph(f"{letter.written_on.day} {letter.written_on:%B %Y}")
        document.add_paragraph(f"Hiring Team\n{letter.company}")
        document.add_paragraph().add_run(f"Application for {letter.job_title}").bold = True
        document.add_paragraph(letter.greeting)
        for text in letter.paragraphs:
            document.add_paragraph(text).alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        document.add_paragraph("Kind regards,")
        document.add_paragraph(letter.signature_line)
        return self._write(document, name)

    def _write(self, document: Document, name: str) -> Path:
        self._directory.mkdir(parents=True, exist_ok=True)
        path = self._directory / name
        document.save(path)
        return path

    @staticmethod
    def _apply_house_style(document: Document) -> None:
        normal = document.styles["Normal"]
        normal.font.name = FONT_NAME
        normal.font.size = FONT_SIZE
        normal.element.rPr.rFonts.set(qn("w:eastAsia"), FONT_NAME)
        normal.paragraph_format.space_after = SPACE_AFTER
        section = document.sections[0]
        section.page_width, section.page_height = PAGE_WIDTH, PAGE_HEIGHT
        section.left_margin = section.right_margin = MARGIN
        section.top_margin = section.bottom_margin = MARGIN


def build_file_name(full_name: str, company: str) -> str:
    return (
        f"{underscored(full_name, 'Applicant')}_{underscored(company, 'Company')}_Cover_Letter.docx"
    )


def underscored(text: str, fallback: str) -> str:
    words = re.findall(r"[^\W_]+", text)
    return "_".join(words) or fallback
