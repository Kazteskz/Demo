"""Правка готовых книг через openpyxl: формат, объединения и формулы исходного файла сохраняются."""

from collections.abc import Iterable, Mapping
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.cell.cell import MergedCell
from openpyxl.styles import PatternFill

# Жёлтая заливка расхождений, как в старых программах
YELLOW = "FFFF00"

type Coord = tuple[int, int]


def edit_workbook(
    src: Path,
    dst: Path,
    values: Mapping[str, Mapping[Coord, str]] | None = None,
    highlights: Mapping[str, Iterable[Coord]] | None = None,
) -> None:
    """Копия книги src в dst: ячейки values {лист: {(строка, столбец): текст}} (с 0) заменены,
    ячейки highlights залиты жёлтым. Формат ячейки (шрифт, перенос, рамки) не меняется.

    Значения пишутся текстом, даже если начинаются с «=». Ячейка внутри объединённой области должна быть
    её левой верхней: остальные Excel не показывает.
    """
    workbook = load_workbook(src)
    try:
        for sheet, cells in (values or {}).items():
            worksheet = workbook[sheet]
            for (row, col), text in cells.items():
                target = worksheet.cell(row=row + 1, column=col + 1)
                if isinstance(target, MergedCell):  # скрытая часть объединения: значение не показывается
                    continue
                target.value = text
                target.data_type = "s"  # иначе «=…» стал бы формулой
        fill = PatternFill(fill_type="solid", fgColor=YELLOW)
        for sheet, coords in (highlights or {}).items():
            worksheet = workbook[sheet]
            for row, col in coords:
                worksheet.cell(row=row + 1, column=col + 1).fill = fill
        workbook.save(dst)
    finally:
        workbook.close()


def highlight_cells(src: Path, dst: Path, cells: Mapping[str, Iterable[Coord]]) -> None:
    """Копия книги src в dst, где ячейки {лист: [(строка, столбец)]} (с 0) залиты жёлтым."""
    edit_workbook(src, dst, highlights=cells)
