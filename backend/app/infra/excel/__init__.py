"""Единственное место работы с xlsx: чтение, правка готовых книг, новые отчёты."""

from app.infra.excel.editor import highlight_cells
from app.infra.excel.reader import (
    CellRange,
    Rows,
    WorkbookReadError,
    merged_ranges,
    read_workbook,
    sheet_names,
)
from app.infra.excel.writer import write_table

__all__ = [
    "CellRange",
    "Rows",
    "WorkbookReadError",
    "highlight_cells",
    "merged_ranges",
    "read_workbook",
    "sheet_names",
    "write_table",
]
