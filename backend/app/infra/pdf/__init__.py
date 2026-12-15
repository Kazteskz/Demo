"""Единственное место работы с PDF: извлечение линованных таблиц постранично."""

from app.infra.pdf.reader import PdfPage, PdfReadError, read_pdf_tables

__all__ = ["PdfPage", "PdfReadError", "read_pdf_tables"]
