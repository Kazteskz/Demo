"""Печатные листы А3 и А4 в Excel по описанию core/print_grid: ячейки, рамки, картинки, параметры печати."""

import struct
from collections.abc import Mapping, Sequence
from pathlib import Path

import xlsxwriter
from xlsxwriter.format import Format

from app.core.print_grid import GridCell, GridFormat, GridSheet

FONT = "ISOCPEUR"
_PAPER = {"A3": 8, "A4": 9}  # коды форматов бумаги в Excel
_MARGINS = {"A3": (5, 5, 10, 5), "A4": (2, 2, 4, 4)}  # поля, мм: левое, правое, верхнее, нижнее
_BORDER = {"": 0, "thin": 1, "medium": 2}
_MM_PER_INCH = 25.4
_PX_PER_PT = 96 / 72


def _png_size(path: Path) -> tuple[int, int]:
    """Ширина и высота PNG в пикселях из заголовка файла."""
    width, height = struct.unpack(">II", path.read_bytes()[16:24])
    return width, height


def _properties(cell: GridCell) -> dict[str, str | float | bool]:
    """Формат xlsxwriter для ячейки; числа показываются с cell.decimals знаками."""
    return {
        "font_name": FONT,
        "font_size": cell.size,
        "bold": cell.bold,
        "italic": cell.italic,
        "align": cell.align,
        "valign": "vcenter" if cell.valign == "center" else "bottom",
        "text_wrap": cell.wrap,
        "rotation": 90 if cell.rotated else 0,
        "left": _BORDER[cell.left],
        "right": _BORDER[cell.right],
        "top": _BORDER[cell.top],
        "bottom": _BORDER[cell.bottom],
    } | ({"num_format": f"{0:.{cell.decimals}f}"} if isinstance(cell.text, int | float) else {})


def write_grid(path: Path, grid: GridFormat, sheets: Sequence[GridSheet], images: Mapping[str, Path]) -> None:
    """Книга, в которой каждый лист печатается на одной странице: А3 альбомная или А4 книжная.

    images — файлы PNG по имени. Текст — write_string, поэтому «=D00+W1» не станет формулой.
    """
    workbook = xlsxwriter.Workbook(str(path))
    formats: dict[tuple[object, ...], Format] = {}
    row_px = grid.row_height * _PX_PER_PT
    try:
        for sheet in sheets:
            worksheet = workbook.add_worksheet(sheet.name)
            worksheet.hide_gridlines(2)
            worksheet.set_paper(_PAPER[grid.paper])
            if grid.paper == "A3":
                worksheet.set_landscape()
            left, right, top, bottom = (mm / _MM_PER_INCH for mm in _MARGINS[grid.paper])
            worksheet.set_margins(left=left, right=right, top=top, bottom=bottom)
            worksheet.center_horizontally()
            worksheet.center_vertically()
            worksheet.set_pagebreak_view()
            worksheet.fit_to_pages(1, 1)
            worksheet.print_area(0, 0, grid.rows - 1, len(grid.columns) - 1)
            for col, width in enumerate(grid.columns):
                worksheet.set_column_pixels(col, col, width)
            for row in range(grid.rows):
                worksheet.set_row(row, grid.row_height)

            for cell in sheet.cells:
                properties = _properties(cell)
                key = tuple(properties.items())
                if key not in formats:
                    formats[key] = workbook.add_format(properties)
                style = formats[key]
                if (cell.row, cell.col) != (cell.last_row, cell.last_col):
                    worksheet.merge_range(cell.row, cell.col, cell.last_row, cell.last_col, "", style)
                if isinstance(cell.text, str):
                    worksheet.write_string(cell.row, cell.col, cell.text, style)
                elif cell.text is None:
                    worksheet.write_blank(cell.row, cell.col, None, style)
                else:
                    worksheet.write_number(cell.row, cell.col, cell.text, style)

            for image in sheet.images:
                width, height = _png_size(images[image.name])
                row, y_offset = divmod(image.y, row_px)
                worksheet.insert_image(
                    int(row),
                    0,
                    str(images[image.name]),
                    {
                        "x_offset": image.x,
                        "y_offset": y_offset,
                        "x_scale": image.width / width,
                        "y_scale": image.height / height,
                        "object_position": 1,
                    },
                )
    finally:
        workbook.close()
