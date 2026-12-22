"""Просмотр DXF: картинка с линиями и текстом, чёрный цвет на белом, работа без системных шрифтов."""

from pathlib import Path

import pytest
from ezdxf.fonts.fonts import font_manager

from app.infra.dxf import DxfLayer, DxfPolyline, DxfReadError, DxfText, dxf_to_svg, write_dxf


@pytest.fixture
def drawing(tmp_path: Path) -> Path:
    path = tmp_path / "Схема.dxf"
    write_dxf(
        path,
        [DxfLayer("CABLES", 7, 20, "Continuous")],
        {},
        [
            DxfPolyline(((0, 0), (100, 0)), "CABLES"),
            DxfText(0, 10, "Шкаф", 3, "CABLES", "bottom_left"),
        ],
    )
    return path


def test_svg_is_black_on_white(drawing: Path) -> None:
    svg = dxf_to_svg(drawing)
    assert 'width="110mm"' in svg  # 100 мм чертежа и поля
    assert "stroke: #000000" in svg and "fill: #000000" in svg


def test_text_without_system_fonts(drawing: Path) -> None:
    cache = font_manager.dumps()
    font_manager.clear()
    try:
        svg = dxf_to_svg(drawing)
        assert font_manager.has_font("arial.ttf")
        assert " q " in svg or " c " in svg  # буквы — кривые, а не прямоугольники
    finally:
        font_manager.clear()
        font_manager.loads(cache)


def test_not_dxf(tmp_path: Path) -> None:
    path = tmp_path / "broken.dxf"
    path.write_text("не чертёж", encoding="utf-8")
    with pytest.raises(DxfReadError):
        dxf_to_svg(path)
