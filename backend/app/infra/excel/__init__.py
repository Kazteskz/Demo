"""Единственное место работы с xlsx: чтение, правка готовых книг, новые отчёты."""

from app.infra.excel.editor import edit_workbook, highlight_cells
from app.infra.excel.reader import (
    CellRange,
    Rows,
    WorkbookReadError,
    merged_ranges,
    read_workbook,
    sheet_names,
)
from app.infra.excel.report import Formula, ReportCell, write_report
from app.infra.excel.writer import write_table

__all__ = [
    "CellRange",
    "Formula",
    "ReportCell",
    "Rows",
    "WorkbookReadError",
    "edit_workbook",
    "highlight_cells",
    "merged_ranges",
    "read_workbook",
    "sheet_names",
    "write_report",
    "write_table",
]
