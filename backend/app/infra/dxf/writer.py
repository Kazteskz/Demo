"""Запись чертежа в DXF R2010 через ezdxf: слои, ломаные, однострочные тексты, группы линий блоками.

Только простые примитивы пространства модели, цвет — у каждого свой: старые САПР (EPLAN P8 2.4) теряют
свойства «по слою», типы линий и переносы в MTEXT.
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from ezdxf import units
from ezdxf.document import Drawing
from ezdxf.enums import TextEntityAlignment
from ezdxf.filemanagement import new as new_document
from ezdxf.layouts.base import BaseLayout
from ezdxf.layouts.layout import Modelspace

# Текстовый стиль чертежа: Arial (есть в любой Windows с AutoCAD), кириллица читается
STYLE = "SKS"
_FONT = "arial.ttf"
_ATTACH = {
    "top_left": TextEntityAlignment.TOP_LEFT,
    "top_center": TextEntityAlignment.TOP_CENTER,
    "top_right": TextEntityAlignment.TOP_RIGHT,
    "middle_left": TextEntityAlignment.MIDDLE_LEFT,
    "middle_center": TextEntityAlignment.MIDDLE_CENTER,
    "middle_right": TextEntityAlignment.MIDDLE_RIGHT,
    "bottom_left": TextEntityAlignment.BOTTOM_LEFT,
    "bottom_center": TextEntityAlignment.BOTTOM_CENTER,
    "bottom_right": TextEntityAlignment.BOTTOM_RIGHT,
}


@dataclass(frozen=True)
class DxfLayer:
    """Слой: имя, цвет ACI, толщина (сотые мм)."""

    name: str
    color: int
    lineweight: int


@dataclass(frozen=True)
class DxfPolyline:
    """LWPOLYLINE по точкам; closed — замкнутая."""

    points: tuple[tuple[float, float], ...]
    layer: str
    closed: bool = False


@dataclass(frozen=True)
class DxfLine:
    """Отрезок LINE со своей толщиной (сотые мм), а не толщиной слоя."""

    start: tuple[float, float]
    end: tuple[float, float]
    layer: str
    lineweight: int


@dataclass(frozen=True)
class DxfText:
    """Текст: точка вставки, привязка всех строк вместе (ключ _ATTACH), высота, поворот, °.
    Каждая строка («\n») — отдельный TEXT."""

    x: float
    y: float
    text: str
    height: float
    layer: str
    attach: str
    rotation: float = 0.0
    line_step: float = 1.6  # шаг строк в высотах букв


@dataclass(frozen=True)
class DxfGroup:
    """Ломаные одного слоя, которые выделяются вместе: свой блок и одна его вставка."""

    name: str
    lines: tuple[DxfPolyline, ...]


type DxfEntity = DxfPolyline | DxfLine | DxfText | DxfGroup


def _add_line(layout: BaseLayout, line: DxfPolyline, color: int, dx: float = 0, dy: float = 0) -> None:
    """Ломаная со сдвигом."""
    points = [(x + dx, y + dy) for x, y in line.points]
    layout.add_lwpolyline(points, close=line.closed, dxfattribs={"layer": line.layer, "color": color})


def _add_group(doc: Drawing, group: DxfGroup, color: int) -> None:
    """Блок с базовой точкой в начале первой ломаной и его вставка; имя — латиница и цифры, без повторов."""
    base = "".join(ch if ch.isascii() and ch.isalnum() else "_" for ch in group.name)
    name, index = base, 2
    while name in doc.blocks:
        name, index = f"{base}_{index}", index + 1
    block = doc.blocks.new(name)
    x, y = group.lines[0].points[0]
    for line in group.lines:
        _add_line(block, line, color, -x, -y)
    attribs = {"layer": group.lines[0].layer, "color": color}
    doc.modelspace().add_blockref(name, (x, y), dxfattribs=attribs)


def _add_text(model: Modelspace, text: DxfText, color: int) -> None:
    """Строки текста друг под другом (с учётом поворота) от точки вставки."""
    lines = text.text.split("\n")
    first = {"top": 0.0, "middle": (len(lines) - 1) / 2, "bottom": len(lines) - 1.0}[
        text.attach.split("_")[0]
    ]
    angle = math.radians(text.rotation)
    for index, line in enumerate(lines):
        shift = (first - index) * text.line_step * text.height
        model.add_text(
            line,
            height=text.height,
            rotation=text.rotation,
            dxfattribs={"layer": text.layer, "color": color, "style": STYLE},
        ).set_placement(
            (text.x - math.sin(angle) * shift, text.y + math.cos(angle) * shift),
            align=_ATTACH[text.attach],
        )


def write_dxf(path: Path, layers: Sequence[DxfLayer], entities: Sequence[DxfEntity]) -> None:
    """Новый DXF R2010 (UTF-8, единицы — мм): слои и примитивы пространства модели."""
    doc = new_document("R2010", units=units.MM)
    doc.styles.add(STYLE, font=_FONT)
    doc.header["$LWDISPLAY"] = 1  # показывать толщины линий
    for layer in layers:
        doc.layers.add(layer.name, color=layer.color, lineweight=layer.lineweight)
    colors = {layer.name: layer.color for layer in layers}
    model = doc.modelspace()
    for entity in entities:
        match entity:
            case DxfPolyline():
                _add_line(model, entity, colors[entity.layer])
            case DxfLine():
                attribs = {
                    "layer": entity.layer,
                    "color": colors[entity.layer],
                    "lineweight": entity.lineweight,
                }
                model.add_line(entity.start, entity.end, dxfattribs=attribs)
            case DxfText():
                _add_text(model, entity, colors[entity.layer])
            case DxfGroup():
                _add_group(doc, entity, colors[entity.lines[0].layer])
    doc.saveas(path, encoding="utf-8")
