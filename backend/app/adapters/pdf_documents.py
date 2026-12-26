from typing import Protocol

from fpdf import FPDF

REPLACEMENTS = {
    "\u2013": "-",
    "\u2014": "-",
    "\u2018": "'",
    "\u2019": "'",
    "\u201c": '"',
    "\u201d": '"',
    "\u2026": "...",
    "\u00b7": "-",
    "\u2022": "-",
    "\u00a0": " ",
}
FONT = "Helvetica"
BODY_SIZE = 11
HEADING_SIZE = 14
MARGIN_MM = 20
LINE_HEIGHT_MM = 5.5


class PdfRenderer(Protocol):
    def render(self, heading: str, paragraphs: list[str]) -> bytes: ...


class FpdfRenderer:
    def render(self, heading: str, paragraphs: list[str]) -> bytes:
        document = FPDF(format="A4")
        document.set_margins(MARGIN_MM, MARGIN_MM, MARGIN_MM)
        document.add_page()
        if heading:
            document.set_font(FONT, "B", HEADING_SIZE)
            document.multi_cell(
                0, LINE_HEIGHT_MM + 1, to_latin1(heading), new_x="LMARGIN", new_y="NEXT"
            )
            document.ln(3)
        document.set_font(FONT, "", BODY_SIZE)
        for paragraph in paragraphs:
            document.multi_cell(
                0, LINE_HEIGHT_MM, to_latin1(paragraph), new_x="LMARGIN", new_y="NEXT"
            )
            document.ln(2)
        return bytes(document.output())


def to_latin1(text: str) -> str:
    for source, target in REPLACEMENTS.items():
        text = text.replace(source, target)
    return text.encode("latin-1", errors="replace").decode("latin-1")
