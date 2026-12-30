"""Единственное место работы с DXF (AutoCAD): запись чертежа из простых примитивов и показ картинкой."""

from app.infra.dxf.preview import DxfReadError, dxf_to_svg
from app.infra.dxf.writer import DxfGroup, DxfLayer, DxfLine, DxfPolyline, DxfText, write_dxf

__all__ = [
    "DxfGroup",
    "DxfLayer",
    "DxfLine",
    "DxfPolyline",
    "DxfReadError",
    "DxfText",
    "dxf_to_svg",
    "write_dxf",
]
