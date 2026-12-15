"""Запись чертежа в DXF R2010 через ezdxf: слои, блоки, ломаные, MTEXT. Только редактируемые примитивы."""

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from ezdxf import units
from ezdxf.enums import MTextEntityAlignment
from ezdxf.filemanagement import new as new_document
from ezdxf.layouts.base import BaseLayout

# Текстовый стиль чертежа: Arial (есть в любой Windows с AutoCAD), кириллица читается
STYLE = "SKS"
_FONT = "arial.ttf"
_ATTACH = {
    "top_left": MTextEntityAlignment.TOP_LEFT,
    "top_center": MTextEntityAlignment.TOP_CENTER,
    "top_right": MTextEntityAlignment.TOP_RIGHT,
    "middle_center": MTextEntityAlignment.MIDDLE_CENTER,
    "bottom_left": MTextEntityAlignment.BOTTOM_LEFT,
    "bottom_center": MTextEntityAlignment.BOTTOM_CENTER,
    "bottom_right": MTextEntityAlignment.BOTTOM_RIGHT,
}


@dataclass(frozen=True)
class DxfLayer:
    """Слой: имя, цвет ACI, толщина (сотые мм), тип линии («Continuous», «DASHED»)."""

    name: str
    color: int
    lineweight: int
    linetype: str


@dataclass(frozen=True)
class DxfPolyline:
    """LWPOLYLINE по точкам; closed — замкнутая."""

    points: tuple[tuple[float, float], ...]
    layer: str
    closed: bool = False


@dataclass(frozen=True)
class DxfText:
    """MTEXT: точка вставки, привязка (ключ _ATTACH), высота, ширина переноса (None — без), поворот, °."""

    x: float
    y: float
    text: str
    height: float
    layer: str
    attach: str
    width: float | None = None
    rotation: float = 0.0


@dataclass(frozen=True)
class DxfInsert:
    """INSERT блока по имени."""

    name: str
    x: float
    y: float
    layer: str


type DxfEntity = DxfPolyline | DxfText | DxfInsert


def _add(layout: BaseLayout, entity: DxfEntity) -> None:
    """Один примитив в пространство layout (модель или определение блока)."""
    match entity:
        case DxfPolyline():
            layout.add_lwpolyline(entity.points, close=entity.closed, dxfattribs={"layer": entity.layer})
        case DxfText():
            attribs: dict[str, object] = {
                "layer": entity.layer,
                "char_height": entity.height,
                "style": STYLE,
                "rotation": entity.rotation,
                "line_spacing_factor": 1.0,
            }
            if entity.width is not None:
                attribs["width"] = entity.width
            mtext = layout.add_mtext(entity.text, dxfattribs=attribs)
            mtext.set_location((entity.x, entity.y), attachment_point=_ATTACH[entity.attach])
        case DxfInsert():
            layout.add_blockref(entity.name, (entity.x, entity.y), dxfattribs={"layer": entity.layer})


def write_dxf(
    path: Path,
    layers: Sequence[DxfLayer],
    blocks: dict[str, Sequence[DxfEntity]],
    entities: Sequence[DxfEntity],
) -> None:
    """Новый DXF R2010 (UTF-8, единицы — мм): слои, определения блоков, примитивы пространства модели."""
    doc = new_document("R2010", setup=["linetypes"], units=units.MM)
    doc.styles.add(STYLE, font=_FONT)
    doc.header["$LWDISPLAY"] = 1  # показывать толщины линий
    for layer in layers:
        doc.layers.add(layer.name, color=layer.color, linetype=layer.linetype, lineweight=layer.lineweight)
    for name, block_entities in blocks.items():
        block = doc.blocks.new(name=name)
        for entity in block_entities:
            _add(block, entity)
    model = doc.modelspace()
    for entity in entities:
        _add(model, entity)
    doc.saveas(path, encoding="utf-8")
