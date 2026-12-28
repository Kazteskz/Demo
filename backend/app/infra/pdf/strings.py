"""Чтение исходных строк PDF из САПР: надпись EPLAN — одна строка, даже если соседние наложены друг на друга.

В отличие от read_pdf_layout, берётся и повёрнутый текст, а символы не перегруппировываются по координатам:
склеиваются подряд идущие в файле. Поэтому наложенные ячейки таблиц не смешиваются.
"""

from dataclasses import dataclass, field
from pathlib import Path

import pdfplumber
from pdfminer.pdfparser import PDFSyntaxError
from pdfplumber.page import Page
from pdfplumber.utils.exceptions import MalformedPDFException, PdfminerException

from app.infra.pdf.layout import PdfLine, dash_pattern
from app.infra.pdf.reader import PdfReadError

_GAP = 0.6  # наибольший промежуток между символами одной строки, доля высоты
_OVERLAP = 1.0  # насколько символ может зайти на предыдущий, пт
_SHIFT = 0.5  # допуск базовой линии, пт
_HEIGHT = 0.3  # допуск высоты символов, пт
_CIRCLE = (2.0, 9.0)  # диаметр кружка клеммы, пт
_ROUND = 0.3  # насколько ширина кружка может отличаться от высоты, пт


@dataclass(frozen=True)
class PdfString:
    """Строка текста: рамка в пунктах от левого верхнего угла. vertical — повёрнута, снизу вверх."""

    text: str
    x0: float
    x1: float
    top: float
    bottom: float
    vertical: bool


@dataclass(frozen=True)
class PdfCircle:
    """Маленький незакрашенный кружок (клемма на схеме): центр и радиус в пунктах."""

    x: float
    y: float
    radius: float


@dataclass(frozen=True)
class PdfSlant:
    """Наклонный отрезок с его настоящими концами: рамка PdfLine не говорит, в какую сторону наклон."""

    a: tuple[float, float]
    b: tuple[float, float]


@dataclass(frozen=True)
class PdfStringPage:
    """Страница: номер (с 1), размер, строки, отрезки линий (стороны прямоугольников — тоже отрезки),
    кружки клемм и наклонные отрезки (они есть и в lines)."""

    number: int
    width: float
    height: float
    strings: list[PdfString]
    lines: list[PdfLine]
    circles: list[PdfCircle] = field(default_factory=list)
    slants: list[PdfSlant] = field(default_factory=list)


def _strings(page: Page) -> list[PdfString]:
    """Строки страницы в порядке файла; пустые пропускаются."""
    result: list[PdfString] = []
    parts: list[str] = []
    box = [0.0, 0.0, 0.0, 0.0]
    state: tuple[bool, float] | None = None

    def flush() -> None:
        """Закончить текущую строку."""
        text = "".join(parts).strip()
        if state is not None and text:
            result.append(PdfString(text, *box, vertical=state[0]))

    for char in page.chars:
        vertical = not char["upright"]
        x0, x1, top, bottom = (float(char[key]) for key in ("x0", "x1", "top", "bottom"))
        height = x1 - x0 if vertical else bottom - top
        if state is not None and state[0] == vertical and abs(state[1] - height) < _HEIGHT:
            if vertical:
                near = abs(x1 - box[1]) < _SHIFT and -_OVERLAP <= box[2] - bottom < height * _GAP
            else:
                near = abs(bottom - box[3]) < _SHIFT and -_OVERLAP <= x0 - box[1] < height * _GAP
            if near:
                parts.append(char["text"])
                box = [min(box[0], x0), max(box[1], x1), min(box[2], top), max(box[3], bottom)]
                continue
        flush()
        parts, box, state = [char["text"]], [x0, x1, top, bottom], (vertical, height)
    flush()
    return result


def _lines(page: Page) -> list[PdfLine]:
    """Отрезки линий и стороны прямоугольников."""
    lines = [
        PdfLine(
            float(line["x0"]),
            float(line["x1"]),
            float(line["top"]),
            float(line["bottom"]),
            dash_pattern(line),
        )
        for line in page.lines
    ]
    for rect in page.rects:
        x0, x1, top, bottom = (float(rect[key]) for key in ("x0", "x1", "top", "bottom"))
        dash = dash_pattern(rect)
        lines += [
            PdfLine(x0, x1, top, top, dash),
            PdfLine(x0, x1, bottom, bottom, dash),
            PdfLine(x0, x0, top, bottom, dash),
            PdfLine(x1, x1, top, bottom, dash),
        ]
    return lines


def _circles(page: Page) -> list[PdfCircle]:
    """Кружки клемм: незакрашенные кривые, у которых ширина равна высоте."""
    result: list[PdfCircle] = []
    for curve in page.curves:
        x0, x1, top, bottom = (float(curve[key]) for key in ("x0", "x1", "top", "bottom"))
        width, height = x1 - x0, bottom - top
        if not curve["fill"] and _CIRCLE[0] <= width <= _CIRCLE[1] and abs(width - height) <= _ROUND:
            result.append(PdfCircle((x0 + x1) / 2, (top + bottom) / 2, width / 2))
    return result


def _slants(page: Page) -> list[PdfSlant]:
    """Наклонные сплошные отрезки."""
    result: list[PdfSlant] = []
    for line in page.lines:
        (ax, ay), (bx, by) = line["pts"][0], line["pts"][-1]
        if min(abs(ax - bx), abs(ay - by)) > _SHIFT and not dash_pattern(line):
            result.append(PdfSlant((float(ax), float(ay)), (float(bx), float(by))))
    return result


def read_pdf_strings(path: Path) -> list[PdfStringPage]:
    """Все страницы PDF; страница закрывается сразу после разбора (память — см. read_pdf_layout)."""
    try:
        with pdfplumber.open(path) as pdf:
            result: list[PdfStringPage] = []
            for index, page in enumerate(pdf.pages, start=1):
                result.append(
                    PdfStringPage(
                        index,
                        float(page.width),
                        float(page.height),
                        _strings(page),
                        _lines(page),
                        _circles(page),
                        _slants(page),
                    )
                )
                page.close()
            return result
    except (PdfminerException, MalformedPDFException, PDFSyntaxError, OSError, ValueError) as exc:
        raise PdfReadError(str(exc)) from exc
