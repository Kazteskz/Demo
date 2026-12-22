"""Модель чертежа схемы без привязки к формату: слои, линии, тексты. Запись в DXF — infra/dxf.

Единица чертежа — 1 мм, ось Y направлена вверх, всё в пространстве модели.
Блок — только у пунктирной линии.
"""

import math
from dataclasses import dataclass, field
from itertools import pairwise
from typing import Literal

type Attach = Literal[
    "top_left",
    "top_center",
    "top_right",
    "middle_left",
    "middle_center",
    "middle_right",
    "bottom_left",
    "bottom_center",
    "bottom_right",
]


@dataclass(frozen=True)
class Layer:
    """Слой: имя, цвет AutoCAD (ACI), толщина линий в сотых мм."""

    name: str
    color: int
    lineweight: int


_BLUE = 5  # всё синее: и кабели, и шкафы, и надписи (решение пользователя)

# Слои по ТЗ, п. 6.5
NODES = Layer("NODES", _BLUE, 25)
NODES_UNKNOWN = Layer("NODES_UNKNOWN", _BLUE, 30)
CABLES_NEW = Layer("CABLES_NEW", _BLUE, 20)
# Пунктир — отдельными штрихами (dashes), а не типом линии: EPLAN P8 2.4 тип линии из DXF не показывает.
# Штрихи одного кабеля — в своём блоке, чтобы линия выделялась целиком
CABLES_EXIST = Layer("CABLES_EXIST", _BLUE, 20)
# Пучки не рисуются толстой линией: каждый кабель — своя тонкая линия на CABLES_NEW; слой остаётся по ТЗ
CABLES_BUNDLE = Layer("CABLES_BUNDLE", _BLUE, 40)
LABELS = Layer("LABELS_CALLOUTS", _BLUE, 18)
LAYERS = (NODES, NODES_UNKNOWN, CABLES_NEW, CABLES_EXIST, CABLES_BUNDLE, LABELS)

DASH, DASH_GAP = 3.0, 1.5  # штрих и промежуток пунктира, мм


@dataclass(frozen=True)
class Polyline:
    """Ломаная (LWPOLYLINE) по точкам; closed — замкнутая (прямоугольник);
    cable — номер кабеля, если это его линия."""

    points: tuple[tuple[float, float], ...]
    layer: str
    closed: bool = False
    cable: str = ""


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
