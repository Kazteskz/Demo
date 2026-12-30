"""Таблицы листа по линиям сетки: строки и столбцы с надписями и их местами."""

from collections.abc import Sequence
from itertools import pairwise

from app.domain.tools.review.project_check.page import Line, Page, Text, rows

_MIN_LINES = 3  # горизонталей в таблице не меньше: шапка и хотя бы одна строка
_MIN_WIDTH = 0.3  # ширина таблицы, доля листа
_EDGE = 3.0  # концы линий одной таблицы расходятся не больше, пт

type Cell = list[Text]


def grids(page: Page) -> list[tuple[float, float, list[float]]]:
    """Сетки: (лево, право, высоты горизонталей) — горизонтали одной длины друг под другом."""
    groups: dict[tuple[float, float], set[float]] = {}
    for line in page.lines:
        if abs(line.top - line.bottom) < 0.5 and line.x1 - line.x0 > page.width * _MIN_WIDTH:
            same = (k for k in groups if abs(k[0] - line.x0) < _EDGE and abs(k[1] - line.x1) < _EDGE)
            groups.setdefault(next(same, (line.x0, line.x1)), set()).add(round(line.top, 1))
    return [(x0, x1, sorted(tops)) for (x0, x1), tops in groups.items() if len(tops) >= _MIN_LINES]


def verticals(lines: Sequence[Line], x0: float, x1: float, top: float, bottom: float) -> list[float]:
    """Вертикали внутри сетки слева направо (без её краёв), близкие слиты."""
    found: list[float] = []
    for x in sorted(
        line.x0
        for line in lines
        if abs(line.x0 - line.x1) < 0.5
        and x0 + _EDGE < line.x0 < x1 - _EDGE
        and line.top < bottom - _EDGE
        and line.bottom > top + _EDGE
    ):
        if not found or x - found[-1] > _EDGE:
            found.append(x)
    return found


def read_tables(page: Page) -> list[list[list[Cell]]]:
    """Таблицы листа: строки → столбцы → надписи ячейки. Штамп не читается."""
    result = []
    for x0, x1, tops in grids(page):
        inner = verticals(page.lines, x0, x1, tops[0], tops[-1])
        if len(inner) < 2:
            continue
        edges = [x0, *inner, x1]
        body = [t for t in page.texts if x0 <= t.cx <= x1 and not page.in_stamp(t)]
        table = []
        for top, bottom in pairwise(tops):
            band = [t for t in body if top <= t.cy < bottom]
            # Столбец — по началу надписи: длинная вылезает вправо
            table.append(
                [[t for t in band if left - 1 <= t.x0 < right - 1] for left, right in pairwise(edges)]
            )
        result.append(table)
    return result


def cell_text(cell: Cell) -> str:
    """Текст ячейки одной строкой, сверху вниз."""
    return " ".join(t.text for row in rows(cell, gap=2) for t in row)
