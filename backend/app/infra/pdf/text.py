"""Текст страниц PDF построчно — для документов без таблиц по линиям (каталог АГСК-3).

Читает pypdfium2, а не pdfplumber: в полном выпуске каталога больше 5000 страниц, это секунды вместо минут.
"""

from pathlib import Path

import pypdfium2 as pdfium

from app.infra.pdf.pdfium import PDFIUM_LOCK
from app.infra.pdf.reader import PdfReadError


def read_pdf_text(path: Path) -> list[str]:
    """Текст каждой страницы (пусто у скана). Страница закрывается сразу, чтобы не копить её в памяти."""
    try:
        with PDFIUM_LOCK:
            document = pdfium.PdfDocument(path)
            try:
                result: list[str] = []
                for index in range(len(document)):
                    page = document[index]
                    text = page.get_textpage()
                    result.append(text.get_text_range().replace("\r\n", "\n"))
                    text.close()
                    page.close()
                return result
            finally:
                document.close()
    except (pdfium.PdfiumError, OSError, ValueError) as exc:
        raise PdfReadError(str(exc)) from exc
