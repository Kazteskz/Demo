"""Единственное место работы с PDF: таблицы и раскладка страниц (слова, линии), печать листов А3,
пометки поверх PDF."""

from app.infra.pdf.annotate import PdfMark, annotate_pdf
from app.infra.pdf.drawing_font import text_width
from app.infra.pdf.grid import write_grid_pdf
from app.infra.pdf.layout import PdfLayoutPage, PdfLine, PdfWord, read_pdf_layout
from app.infra.pdf.reader import PdfPage, PdfReadError, read_pdf_tables
from app.infra.pdf.strings import PdfCircle, PdfSlant, PdfString, PdfStringPage, read_pdf_strings
from app.infra.pdf.text import read_pdf_text

__all__ = [
    "PdfCircle",
    "PdfLayoutPage",
    "PdfLine",
    "PdfMark",
    "PdfPage",
    "PdfReadError",
    "PdfSlant",
    "PdfString",
    "PdfStringPage",
    "PdfWord",
    "annotate_pdf",
    "read_pdf_layout",
    "read_pdf_strings",
    "read_pdf_tables",
    "read_pdf_text",
    "text_width",
    "write_grid_pdf",
]
