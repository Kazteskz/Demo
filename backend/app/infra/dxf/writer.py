"""Запись чертежа в DXF R2010 через ezdxf: слои, ломаные, однострочные тексты.

Только простые примитивы пространства модели, цвет — у каждого свой: старые САПР (EPLAN P8 2.4) теряют
свойства «по слою», типы линий и переносы в MTEXT.
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from ezdxf import units
from ezdxf.colors import rgb2int
from ezdxf.enums import TextEntityAlignment
from ezdxf.filemanagement import new as new_document
from ezdxf.layouts.layout import Modelspace

# Текстовый стиль чертежа: Arial (есть в любой Windows с AutoCAD), кириллица читается
STYLE = "SKS"
_FONT = "arial.ttf"
_ATTACH = {
    "top_left": TextEntityAlignment.TOP_LEFT,
    "top_center": TextEntityAlignment.TOP_CENTER,
    "top_right": TextEntityAlignment.TOP_RIGHT,
    "middle_center": TextEntityAlignment.MIDDLE_CENTER,
    "bottom_left": TextEntityAlignment.BOTTOM_LEFT,
    "bottom_center": TextEntityAlignment.BOTTOM_CENTER,
    "bottom_right": TextEntityAlignment.BOTTOM_RIGHT,
}


@dataclass(frozen=True)
class DxfLayer:
    """Слой: имя, цвет ACI, толщина (сотые мм), точный цвет RGB (None — только ACI)."""

    name: str
    color: int
    lineweight: int
    rgb: tuple[int, int, int] | None = None


@dataclass(frozen=True)
class DxfPolyline:
    """LWPOLYLINE по точкам; closed — замкнутая."""

    points: tuple[tuple[float, float], ...]
    layer: str
    closed: bool = False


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


type DxfEntity = DxfPolyline | DxfText


def _color(layer: DxfLayer) -> dict[str, int]:
    """Цвет слоя для примитива: ACI и, если задан, RGB (программы, которые его читают, берут RGB)."""
    return {"color": layer.color} | ({} if layer.rgb is None else {"true_color": rgb2int(layer.rgb)})


def _add_text(model: Modelspace, text: DxfText, color: dict[str, int]) -> None:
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
            dxfattribs={"layer": text.layer, "style": STYLE, **color},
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
        doc.layers.add(
            layer.name,
            color=layer.color,
            true_color=None if layer.rgb is None else rgb2int(layer.rgb),
            lineweight=layer.lineweight,
        )
    colors = {layer.name: _color(layer) for layer in layers}
    model = doc.modelspace()
    for entity in entities:
        color = colors[entity.layer]
        match entity:
            case DxfPolyline():
                model.add_lwpolyline(
                    entity.points, close=entity.closed, dxfattribs={"layer": entity.layer, **color}
                )
            case DxfText():
                _add_text(model, entity, color)
    doc.saveas(path, encoding="utf-8")
