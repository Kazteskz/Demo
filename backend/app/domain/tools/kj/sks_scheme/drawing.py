"""Модель чертежа схемы без привязки к формату: слои, линии, тексты. Запись в DXF — infra/dxf.

Единица чертежа — 1 мм, ось Y направлена вверх, всё в пространстве модели, без блоков (INSERT).
"""

import math
from dataclasses import dataclass, field
from itertools import pairwise
from typing import Literal

type Attach = Literal[
    "top_left", "top_center", "top_right", "middle_center", "bottom_left", "bottom_center", "bottom_right"
]


@dataclass(frozen=True)
class Layer:
    """Слой: имя, цвет AutoCAD (ACI), толщина линий в сотых мм, точный цвет RGB (None — только ACI)."""

    name: str
    color: int
    lineweight: int
    rgb: tuple[int, int, int] | None = None


# Чёрный — и на тёмном фоне (решение пользователя): цвет 7 там становится белым. 250 — самый тёмный серый ACI,
# для программ, которые не читают RGB
_ACI_BLACK, _BLACK = 250, (0, 0, 0)

# Слои по ТЗ, п. 6.5; оранжевым остаются только шкафы, которых нет в справочнике
NODES = Layer("NODES", _ACI_BLACK, 25, _BLACK)
NODES_UNKNOWN = Layer("NODES_UNKNOWN", 30, 30)
CABLES_NEW = Layer("CABLES_NEW", _ACI_BLACK, 20, _BLACK)
# Пунктир — отдельными штрихами (dashes), а не типом линии: EPLAN P8 2.4 тип линии из DXF не показывает
CABLES_EXIST = Layer("CABLES_EXIST", _ACI_BLACK, 20, _BLACK)
# Пучки не рисуются толстой линией: каждый кабель — своя тонкая линия на CABLES_NEW; слой остаётся по ТЗ
CABLES_BUNDLE = Layer("CABLES_BUNDLE", _ACI_BLACK, 40, _BLACK)
LABELS = Layer("LABELS_CALLOUTS", _ACI_BLACK, 18, _BLACK)
LAYERS = (NODES, NODES_UNKNOWN, CABLES_NEW, CABLES_EXIST, CABLES_BUNDLE, LABELS)

DASH, DASH_GAP = 3.0, 1.5  # штрих и промежуток пунктира, мм


@dataclass(frozen=True)
class Polyline:
    """Ломаная (LWPOLYLINE) по точкам; closed — замкнутая (прямоугольник)."""

    points: tuple[tuple[float, float], ...]
    layer: str
    closed: bool = False


@dataclass(frozen=True)
class Text:
    """Текст: точка вставки, привязка, высота прописных букв, поворот в градусах против часовой стрелки.
    Строки разделены «\n», других переносов нет."""

    x: float
    y: float
    text: str
    height: float
    layer: str
    attach: Attach = "middle_center"
    rotation: float = 0.0


type Entity = Polyline | Text


@dataclass
class Drawing:
    """Чертёж: примитивы пространства модели."""

    entities: list[Entity] = field(default_factory=list)


def dashes(line: Polyline) -> list[Polyline]:
    """Пунктир отдельными отрезками. Каждый прямой участок начинается и кончается штрихом: углы и концы
    у шкафов видны; промежуток постоянный, штрих подгоняется под длину участка."""
    result: list[Polyline] = []
    for (x1, y1), (x2, y2) in pairwise(line.points):
        length = math.hypot(x2 - x1, y2 - y1)
        if not length:
            continue
        count = max(1, round((length + DASH_GAP) / (DASH + DASH_GAP)))
        dash = (length - (count - 1) * DASH_GAP) / count
        ux, uy = (x2 - x1) / length, (y2 - y1) / length
        for index in range(count):
            start = index * (dash + DASH_GAP)
            end = start + dash
            points = ((x1 + ux * start, y1 + uy * start), (x1 + ux * end, y1 + uy * end))
            result.append(Polyline(points, line.layer))
    return result
