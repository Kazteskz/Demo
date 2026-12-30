"""Таблица ГКС на чертеже: линии и тексты в миллиметрах 1:1, размеры — с листа +COM/201 (ТЗ, раздел 3).

Ширина столбцов — своя при той же общей (259 мм): EPLAN рисует текст шире, и в столбцы ТЗ он не помещался.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from itertools import accumulate

from app.domain.tools.kj.gks.spec import HEADERS, SpecRow
from app.domain.tools.kj.sks_scheme.text_fit import RESERVE, text_width

LAYER = "GKS_TABLE"
COLOR = 7  # чёрный (на тёмном фоне — белый)
THICK, THIN = 35, 25  # толщина контура и сетки, сотые мм
TITLE = "Групповая спецификация изделий кабельной продукции"
A3_ORIGIN = (88.0, 274.6)  # левый верхний угол таблицы на листе А3

_WIDTHS = (114.0, 31.0, 54.0, 29.0, 31.0)  # в ТЗ — 96, 49, 48, 37, 29
_EPLAN_WIDTH = 1.2  # во сколько раз текст в EPLAN 2.4 шире Arial: по снимку экрана 1,14–1,2
_ROW_HEIGHT = 7.0
_TEXT_HEIGHT = 3.2
_TITLE_HEIGHT = 5.0
_TITLE_GAP = 5.5  # от таблицы до середины заголовка
_PADS = (3.5, 3.0, 3.0, 3.0, 3.0)
_RIGHT_PAD = 1.0  # не ближе к правой линии ячейки


@dataclass(frozen=True)
class Line:
    """Отрезок с толщиной в сотых мм."""

    start: tuple[float, float]
    end: tuple[float, float]
    lineweight: int


@dataclass(frozen=True)
class Text:
    """Надпись в одну строку: точка — середина высоты, слева или (centered) по центру."""

    x: float
    y: float
    text: str
    height: float
    centered: bool = False


def _fit(text: str, width: float) -> float:
    """Высота текста: по ТЗ, а длинному — меньше, чтобы и шрифтом EPLAN был в ячейке."""
    need = text_width(text, _TEXT_HEIGHT) / RESERVE * _EPLAN_WIDTH
    return _TEXT_HEIGHT if need <= width else round(_TEXT_HEIGHT * width / need, 2)


def draw(rows: Sequence[SpecRow], *, title: bool = False, a3_place: bool = False) -> list[Line | Text]:
    """Таблица одного листа с шапкой: вниз от левого верхнего угла — (0, 0) или его места на листе А3."""
    x0, y0 = A3_ORIGIN if a3_place else (0.0, 0.0)
    xs = [x0, *(x0 + width for width in accumulate(_WIDTHS))]
    table = [HEADERS, *(row.texts() for row in rows)]
    bottom = y0 - len(table) * _ROW_HEIGHT

    result: list[Line | Text] = []
    if title:
        result.append(Text((x0 + xs[-1]) / 2, y0 + _TITLE_GAP, TITLE, _TITLE_HEIGHT, centered=True))
    for index in range(len(table) + 1):
        y = y0 - index * _ROW_HEIGHT
        weight = THICK if index in (0, 1, len(table)) else THIN
        result.append(Line((x0, y), (xs[-1], y), weight))
    for index, x in enumerate(xs):
        result.append(Line((x, y0), (x, bottom), THICK if index in (0, len(xs) - 1) else THIN))
    for index, cells in enumerate(table):
        y = y0 - (index + 0.5) * _ROW_HEIGHT
        for x, width, pad, text in zip(xs, _WIDTHS, _PADS, cells, strict=False):
            if text:
                result.append(Text(x + pad, y, text, _fit(text, width - pad - _RIGHT_PAD)))
    return result
