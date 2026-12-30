"""Пометки поверх готового PDF: цветные рамки с комментарием (аннотации, содержимое страниц не меняется).

Пишет pypdfium2: pypdf копирует документ рекурсивно и падает на томах EPLAN, где листы ссылаются
друг на друга.
"""

import ctypes
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import pypdfium2 as pdfium
import pypdfium2.raw as raw

from app.infra.pdf.reader import PdfReadError

_MARGIN = 3.0  # отступ рамки от надписи, пт
_BORDER = 2.0
_ALPHA = 90  # непрозрачность 0…255: текст под рамкой читается


@dataclass(frozen=True)
class PdfMark:
    """Рамка: страница (с 1), место (x0, верх, x1, низ — от левого верхнего угла, как у PdfString), цвет
    (0…255), заголовок и текст комментария."""

    page: int
    box: tuple[float, float, float, float]
    color: tuple[int, int, int]
    title: str
    text: str


def _rect(page: pdfium.PdfPage, box: tuple[float, float, float, float]) -> raw.FS_RECTF:
    """Место рамки в координатах PDF: начало — левый нижний угол листа до поворота страницы."""
    left, bottom, right, top = page.get_mediabox() or (0.0, 0.0, *page.get_size())
    width, height = right - left, top - bottom
    x0, y0, x1, y1 = box[0] - _MARGIN, box[1] - _MARGIN, box[2] + _MARGIN, box[3] + _MARGIN
    match page.get_rotation():
        case 90:
            rect = (y0, x0, y1, x1)
        case 180:
            rect = (width - x1, y0, width - x0, y1)
        case 270:
            rect = (width - y1, height - x1, width - y0, height - x0)
        case _:
            rect = (x0, height - y1, x1, height - y0)
    return raw.FS_RECTF(
        left=rect[0] + left, bottom=rect[1] + bottom, right=rect[2] + left, top=rect[3] + bottom
    )


def _wide(text: str) -> ctypes.Array[ctypes.c_ushort]:
    """Строка для pdfium: UTF-16LE с нулём в конце."""
    data = text.encode("utf-16-le") + b"\0\0"
    return (ctypes.c_ushort * (len(data) // 2)).from_buffer_copy(data)


def _add(page: pdfium.PdfPage, mark: PdfMark) -> None:
    """Аннотация-прямоугольник с полупрозрачной заливкой, печатается вместе со страницей."""
    note = raw.FPDFPage_CreateAnnot(page, raw.FPDF_ANNOT_SQUARE)
    if not note:
        raise PdfReadError(f"не удалось поставить рамку на странице {mark.page}")
    try:
        for kind in (raw.FPDFANNOT_COLORTYPE_Color, raw.FPDFANNOT_COLORTYPE_InteriorColor):
            raw.FPDFAnnot_SetColor(note, kind, *mark.color, _ALPHA)
        raw.FPDFAnnot_SetBorder(note, 0, 0, _BORDER)
        raw.FPDFAnnot_SetRect(note, _rect(page, mark.box))
        raw.FPDFAnnot_SetFlags(note, raw.FPDF_ANNOT_FLAG_PRINT)
        raw.FPDFAnnot_SetStringValue(note, b"T", _wide(mark.title))
        raw.FPDFAnnot_SetStringValue(note, b"Contents", _wide(mark.text))
    finally:
        raw.FPDFPage_CloseAnnot(note)


def annotate_pdf(source: Path, target: Path, marks: Sequence[PdfMark]) -> None:
    """Копия source с пометками; исходный файл не меняется. PdfReadError — PDF не читается."""
    by_page: dict[int, list[PdfMark]] = defaultdict(list)
    for mark in marks:
        by_page[mark.page].append(mark)
    try:
        document = pdfium.PdfDocument(source)
        try:
            for number, items in by_page.items():
                page = document[number - 1]
                for mark in items:
                    _add(page, mark)
                page.close()
            document.save(target)
        finally:
            document.close()
    except (pdfium.PdfiumError, OSError, ValueError) as exc:
        raise PdfReadError(str(exc)) from exc
