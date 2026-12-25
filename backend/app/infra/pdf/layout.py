"""Чтение раскладки страниц PDF через pdfplumber: слова с координатами и кеглем, отрезки линий со штрихом.

Без толкования содержимого: что из этого шкафы и приборы, решает domain.
"""

from dataclasses import dataclass
from pathlib import Path

import pdfplumber
from pdfminer.pdfparser import PDFSyntaxError
from pdfplumber.page import Page
from pdfplumber.utils.exceptions import MalformedPDFException, PdfminerException

from app.infra.pdf.reader import PdfReadError


@dataclass(frozen=True)
class PdfWord:
    """Слово страницы: текст, рамка в пунктах (начало координат — левый верхний угол) и кегль."""

    text: str
    x0: float
    x1: float
    top: float
    bottom: float
    size: float


@dataclass(frozen=True)
class PdfLine:
    """Прямой отрезок: координаты как у слова и рисунок штриха (пусто — сплошная линия)."""

    x0: float
    x1: float
    top: float
    bottom: float
    dash: tuple[float, ...]


@dataclass(frozen=True)
class PdfLayoutPage:
    """Страница: номер (с 1), размер в пунктах, слова (только горизонтальные) и отрезки линий."""

    number: int
    width: float
    height: float
    words: list[PdfWord]
    lines: list[PdfLine]


def dash_pattern(line: dict[str, object]) -> tuple[float, ...]:
    """Рисунок штриха отрезка из pdfplumber («([6.4, 0.8], 0)» → (6.4, 0.8)); сплошная — ()."""
    dash = line.get("dash")
    if isinstance(dash, tuple | list) and dash and isinstance(dash[0], list | tuple):
        return tuple(float(value) for value in dash[0])
    return ()


def _page(index: int, page: Page) -> PdfLayoutPage:
    """Раскладка одной страницы: горизонтальные слова с кеглем и отрезки линий."""
    return PdfLayoutPage(
        number=index,
        width=float(page.width),
        height=float(page.height),
        words=[
            PdfWord(
                w["text"],
                float(w["x0"]),
                float(w["x1"]),
                float(w["top"]),
                float(w["bottom"]),
                float(w["size"]),
            )
            for w in page.extract_words(extra_attrs=["size"])
            if w.get("upright", True)
        ],
        lines=[
            PdfLine(
                float(line["x0"]),
                float(line["x1"]),
                float(line["top"]),
                float(line["bottom"]),
                dash_pattern(line),
            )
            for line in page.lines
        ],
    )


def read_pdf_layout(path: Path) -> list[PdfLayoutPage]:
    """Все страницы PDF. Повёрнутый текст пропускается; скан без текстового слоя даёт страницы без слов.

    Страница закрывается сразу после разбора: pdfplumber иначе держит все её символы и объекты в памяти
    до закрытия файла (на 244 страницах — сотни МБ), а нам нужны только слова и линии.
    """
    try:
        with pdfplumber.open(path) as pdf:
            result: list[PdfLayoutPage] = []
            for index, page in enumerate(pdf.pages, start=1):
                result.append(_page(index, page))
                page.close()
            return result
    except (PdfminerException, MalformedPDFException, PDFSyntaxError, OSError, ValueError) as exc:
        raise PdfReadError(str(exc)) from exc
