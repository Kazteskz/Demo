"""Описание печатного листа сеткой ячеек: одно на Excel и PDF, чтобы оба файла выглядели одинаково.

Ячейки, рамки и картинки задаются в координатах сетки (строка и столбец с 0);
файлы пишут infra/excel и infra/pdf.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

type Line = Literal["", "thin", "medium"]
# Ширина текста в пунктах: (текст, кегль) → ширина
type Measure = Callable[[str, float], float]

LINE_SPACING = 1.3  # межстрочный интервал чертёжного шрифта, в долях кегля
_PADDING = 2.0  # отступ текста от рамки слева и справа, пт
_STYLED_WIDER = 1.04  # полужирный и курсив против прямого: по переносам в эталонных PDF
_MIN_SIZE = 5.0
_SIZE_STEP = 0.5


@dataclass(frozen=True)
class GridCell:
    """Ячейка (row, col)–(last_row, last_col) включительно; больше одной — объединённая.

    Число показывается округлённым до decimals знаков (половина — вверх), в Excel хранится точным.
    Линии рамки — left, right, top, bottom; rotated — текст снизу вверх
    (valign="bottom" — начинается от нижнего края).
    """

    row: int
    col: int
    last_row: int
    last_col: int
    text: str | float | None = None
    size: float = 12
    bold: bool = False
    italic: bool = False
    align: Literal["left", "center"] = "center"
    valign: Literal["center", "bottom"] = "center"
    wrap: bool = False
    rotated: bool = False
    left: Line = ""
    right: Line = ""
    top: Line = ""
    bottom: Line = ""
    decimals: int = 0


@dataclass(frozen=True)
class GridImage:
    """Картинка name поверх сетки: положение и размер в пикселях (96 dpi) от левого верхнего угла листа."""

    name: str
    x: float
    y: float
    width: float
    height: float


@dataclass(frozen=True)
class GridFormat:
    """Сетка листа: ширины столбцов в пикселях Excel, число строк и их общая высота в пунктах.

    paper — бумага: А3 печатается альбомной, А4 — книжной.
    """

    columns: tuple[int, ...]
    rows: int
    row_height: float
    paper: Literal["A3", "A4"] = "A3"


@dataclass(frozen=True)
class GridSheet:
    """Один печатный лист: имя вкладки Excel, ячейки и картинки."""

    name: str
    cells: list[GridCell]
    images: list[GridImage]


def wrap_text(text: str, width: float, size: float, measure: Measure) -> list[str]:
    """Строки текста с переносом по пробелам под ширину width; слово длиннее ширины остаётся целым."""
    lines: list[str] = []
    for paragraph in text.split("\n"):
        current = ""
        for word in paragraph.split():
            candidate = f"{current} {word}".strip()
            if current and measure(candidate, size) > width:
                lines.append(current)
                current = word
            else:
                current = candidate
        lines.append(current)
    return lines


def text_area(width: float, styled: bool = False) -> float:
    """Ширина, доступная тексту в ячейке шириной width (за вычетом отступов), пт.

    styled — полужирный или курсив: Excel считает его шире, поэтому и переносит раньше.
    """
    return (width - 2 * _PADDING) / (_STYLED_WIDER if styled else 1)


def fit_size(
    text: str, width: float, height: float, size: float, measure: Measure, wrap: bool, styled: bool = False
) -> float:
    """Наибольший кегль не больше size, при котором текст целиком помещается в ячейку width × height, пт."""
    available = text_area(width, styled)
    while size > _MIN_SIZE:
        lines = wrap_text(text, available, size, measure) if wrap else [text]
        tall = size * (1 + LINE_SPACING * (len(lines) - 1))
        if tall <= height and all(measure(line, size) <= available for line in lines):
            break
        size -= _SIZE_STEP
    return size
