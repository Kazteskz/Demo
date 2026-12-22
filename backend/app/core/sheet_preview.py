"""Модель предпросмотра книги: видимые листы с текстом ячеек, форматом и объединениями. Читает infra/excel,
показывает фронтенд. Строки и столбцы нумеруются с 1, как в Excel."""

from typing import Literal

from pydantic import BaseModel


class CellStyle(BaseModel):
    """Оформление ячейки. Цвета — «#rrggbb» или None; right/bottom — рамка справа и снизу (рамки соседних
    ячеек уже учтены); vertical — текст повёрнут на 90°."""

    fill: str | None = None
    color: str | None = None
    bold: bool = False
    italic: bool = False
    size: float = 11
    align: Literal["left", "center", "right"] = "left"
    valign: Literal["top", "middle", "bottom"] = "bottom"
    wrap: bool = False
    vertical: bool = False
    right: bool = False
    bottom: bool = False


class PreviewCell(BaseModel):
    """Ячейка: столбец, текст как в Excel и номер оформления в SheetPreview.styles.

    pending — формула, значения которой в файле нет: его посчитает Excel при открытии.
    """

    col: int
    text: str = ""
    style: int = 0
    pending: bool = False


class PreviewRow(BaseModel):
    """Строка: номер в Excel, высота в пунктах (None — по содержимому) и непустые или оформленные ячейки."""

    number: int
    height: float | None = None
    cells: list[PreviewCell]


class PreviewColumn(BaseModel):
    """Видимый столбец: номер, буква и ширина в пикселях."""

    index: int
    letter: str
    width: int


class MergedRange(BaseModel):
    """Объединённая область, границы включительно; текст и оформление — у левой верхней ячейки."""

    top: int
    left: int
    bottom: int
    right: int


class SheetPreview(BaseModel):
    """Лист книги. header_row — последняя строка шапки (0 — шапки нет); truncated — показан не весь лист."""

    name: str
    columns: list[PreviewColumn]
    rows: list[PreviewRow]
    merges: list[MergedRange]
    styles: list[CellStyle]
    header_row: int
    gridlines: bool = True
    truncated: bool = False


class WorkbookPreview(BaseModel):
    """Видимые листы книги в порядке вкладок."""

    sheets: list[SheetPreview]
