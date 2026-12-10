"""Единственное место работы с xlsx: чтение, правка готовых книг, новые отчёты."""

from app.infra.excel.reader import Rows, WorkbookReadError, read_workbook, sheet_names
from app.infra.excel.writer import write_table

__all__ = ["Rows", "WorkbookReadError", "read_workbook", "sheet_names", "write_table"]
