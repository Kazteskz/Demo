"""Модель чертежа схемы без привязки к формату: слои, линии, тексты, блоки шкафов. Запись в DXF — infra/dxf.

Единица чертежа — 1 мм, ось Y направлена вверх, всё в пространстве модели.
"""

from dataclasses import dataclass, field
from typing import Literal

type Attach = Literal[
    "top_left", "top_center", "top_right", "middle_center", "bottom_left", "bottom_center", "bottom_right"
]


@dataclass(frozen=True)
class Layer:
    """Слой: имя, цвет AutoCAD (ACI), толщина линий в сотых мм, тип линии."""

    name: str
    color: int
    lineweight: int
    linetype: str = "Continuous"


# Слои по ТЗ, п. 6.5
NODES = Layer("NODES", 5, 25)
NODES_UNKNOWN = Layer("NODES_UNKNOWN", 30, 30)
CABLES_NEW = Layer("CABLES_NEW", 7, 20)
CABLES_EXIST = Layer("CABLES_EXIST", 8, 20, "DASHED")
# Пучки не рисуются толстой линией: каждый кабель — своя тонкая линия на CABLES_NEW; слой остаётся по ТЗ
CABLES_BUNDLE = Layer("CABLES_BUNDLE", 7, 40)
LABELS = Layer("LABELS_CALLOUTS", 7, 18)
LAYERS = (NODES, NODES_UNKNOWN, CABLES_NEW, CABLES_EXIST, CABLES_BUNDLE, LABELS)

# Слой «0» внутри блока: примитивы берут слой вставки (NODES или NODES_UNKNOWN)
BLOCK_LAYER = "0"


@dataclass(frozen=True)
class Polyline:
    """Ломаная (LWPOLYLINE) по точкам; closed — замкнутая (прямоугольник)."""

    points: tuple[tuple[float, float], ...]
    layer: str
    closed: bool = False


@dataclass(frozen=True)
class Text:
    """Многострочный текст (MTEXT): точка вставки, привязка, высота букв, ширина переноса (None — без),
    поворот в градусах против часовой стрелки."""

    x: float
    y: float
    text: str
    height: float
    layer: str
    attach: Attach = "middle_center"
    width: float | None = None
    rotation: float = 0.0


@dataclass(frozen=True)
class BlockRef:
    """Вставка блока (INSERT) по имени; базовая точка блока — его левый верхний угол."""

    name: str
    x: float
    y: float
    layer: str


type Entity = Polyline | Text


@dataclass
class Drawing:
    """Чертёж: определения блоков {имя: примитивы} и примитивы пространства модели."""

    blocks: dict[str, list[Entity]] = field(default_factory=dict)
    entities: list[Entity | BlockRef] = field(default_factory=list)
