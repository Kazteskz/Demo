"""Предпросмотр книги: текст по формату, заливки, рамки, объединения, скрытое и непосчитанные формулы."""

from datetime import date
from pathlib import Path

import pytest
from openpyxl import Workbook
from openpyxl.styles import Border, Color, Font, PatternFill, Side

from app.core.sheet_preview import CellStyle, SheetPreview
from app.infra.excel import WorkbookReadError, read_preview
from app.infra.excel.display import cell_text


def cell_at(sheet: SheetPreview, row: int, col: int):
    """Ячейка листа по адресу."""
    line = next(r for r in sheet.rows if r.number == row)
    return next(c for c in line.cells if c.col == col)


def style_at(sheet: SheetPreview, row: int, col: int) -> CellStyle:
    """Оформление ячейки по адресу."""
    return sheet.styles[cell_at(sheet, row, col).style]


@pytest.fixture
def book(tmp_path: Path) -> Path:
    workbook = Workbook()
    sheet = workbook.active
    assert sheet is not None
    sheet.title = "КЖ"
    sheet["A1"], sheet["B1"], sheet["C1"], sheet["D1"] = "№ кабеля", "Направление", None, "Длина"
    sheet.merge_cells("B1:C1")
    sheet.merge_cells("A1:A2")
    sheet["B2"], sheet["C2"] = "Откуда", "Куда"
    sheet["A3"] = "W1"
    sheet["A3"].fill = PatternFill(fill_type="solid", fgColor="FFFF00")
    sheet["B3"].fill = PatternFill(fill_type="solid", fgColor=Color(theme=0, tint=-0.5))
    sheet["C3"].border = Border(left=Side(style="thin"))
    sheet["D3"], sheet["D3"].number_format, sheet["D3"].font = 1234.5, "#,##0.00", Font(bold=True)
    sheet["D4"] = "=SUM(D3:D3)"
    sheet["E3"] = "скрыто"
    sheet.column_dimensions["E"].hidden = True
    sheet.column_dimensions["A"].width = 20
    sheet["A6"] = "после пустой строки"
    sheet["A1048521"] = "случайное"
    workbook.create_sheet("Скрытый").sheet_state = "hidden"
    path = tmp_path / "book.xlsx"
    workbook.save(path)
    return path


def test_text_format_and_merges(book: Path) -> None:
    preview = read_preview(book)
    assert [s.name for s in preview.sheets] == ["КЖ"]  # скрытый лист не показывается
    sheet = preview.sheets[0]
    assert [c.letter for c in sheet.columns] == ["A", "B", "C", "D"]  # скрытый столбец — тоже
    assert sheet.columns[0].width == 145
    assert sheet.header_row == 2  # закрепления нет: шапка найдена по заполненности и объединению A1:A2
    assert {(m.top, m.left, m.bottom, m.right) for m in sheet.merges} == {(1, 1, 2, 1), (1, 2, 1, 3)}
    assert cell_at(sheet, 3, 4).text == "1\u00a0234,50"
    assert style_at(sheet, 3, 4).bold and style_at(sheet, 3, 4).align == "right"
    assert style_at(sheet, 3, 1).fill == "#ffff00"
    assert style_at(sheet, 3, 2).fill == "#808080"  # белый темы, на 50 % темнее
    assert style_at(sheet, 3, 2).right  # левая рамка соседа


def test_pending_formula_and_row_gaps(book: Path) -> None:
    sheet = read_preview(book).sheets[0]
    assert cell_at(sheet, 4, 4).pending and not cell_at(sheet, 3, 4).pending
    # Короткий промежуток сохранён, миллион пустых строк — нет
    assert [r.number for r in sheet.rows] == [1, 2, 3, 4, 5, 6, 1_048_521]
    assert not sheet.truncated


def test_long_sheet_is_truncated(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.infra.excel.preview.MAX_ROWS", 3)
    workbook = Workbook()
    sheet = workbook.active
    assert sheet is not None
    for row in range(1, 6):
        sheet.cell(row, 1, row)
    workbook.save(tmp_path / "long.xlsx")
    shown = read_preview(tmp_path / "long.xlsx").sheets[0]
    assert shown.truncated and len(shown.rows) == 3


def test_csv_and_broken_file(tmp_path: Path) -> None:
    path = tmp_path / "ПС.csv"
    path.write_text("Код;Имя\n=E01;Ввод\n", encoding="utf-8-sig")
    sheet = read_preview(path).sheets[0]
    assert [[c.text for c in r.cells] for r in sheet.rows] == [["Код", "Имя"], ["=E01", "Ввод"]]
    broken = tmp_path / "broken.xlsx"
    broken.write_bytes(b"not a zip")
    with pytest.raises(WorkbookReadError):
        read_preview(broken)


@pytest.mark.parametrize(
    ("value", "number_format", "text"),
    [
        (9.5, "0", "10"),
        (2.5, "0", "3"),
        (0.084, "0.0%", "8,4%"),
        (12.0, "General", "12"),
        (0.1 + 0.2, "General", "0,3"),
        (1.5, "0.0##", "1,5"),
        (-1234567, "#,##0", "-1\u00a0234\u00a0567"),
        (5, '0" м"', "5"),
        (True, "General", "ИСТИНА"),
        (date(2026, 12, 22), "dd.mm.yyyy", "22.12.2026"),
        ("=D02+U1", "@", "=D02+U1"),
        (None, "General", ""),
    ],
)
def test_cell_text(value: object, number_format: str, text: str) -> None:
    assert cell_text(value, number_format) == text
