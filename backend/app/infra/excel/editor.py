"""Правка готовых книг через openpyxl: формат, объединения и формулы исходного файла сохраняются."""

from collections.abc import Iterable, Mapping
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.styles import PatternFill

# Жёлтая заливка расхождений, как в старых программах
YELLOW = "FFFF00"


def highlight_cells(src: Path, dst: Path, cells: Mapping[str, Iterable[tuple[int, int]]]) -> None:
    """Копия книги src в dst, где ячейки {лист: [(строка, столбец)]} (с 0) залиты жёлтым.

    Ячейка внутри объединённой области должна быть её левой верхней: заливку остальных Excel не показывает.
    """
    workbook = load_workbook(src)
    try:
        fill = PatternFill(fill_type="solid", fgColor=YELLOW)
        for sheet, coords in cells.items():
            worksheet = workbook[sheet]
            for row, col in coords:
                worksheet.cell(row=row + 1, column=col + 1).fill = fill
        workbook.save(dst)
    finally:
        workbook.close()
