"""Единственное место работы с PDF: извлечение линованных таблиц постранично и печать листов А3."""

from app.infra.pdf.drawing_font import text_width
from app.infra.pdf.grid import write_grid_pdf
from app.infra.pdf.reader import PdfPage, PdfReadError, read_pdf_tables

__all__ = ["PdfPage", "PdfReadError", "read_pdf_tables", "text_width", "write_grid_pdf"]
