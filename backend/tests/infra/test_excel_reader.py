"""Чтение книг: лист, «размеченный» до последней строки Excel, читается потоком и без лишней памяти."""

from pathlib import Path

import xlsxwriter

from app.infra.excel import read_workbook, write_csv
from app.infra.excel.reader import read_csv


def test_sparse_sheet_is_streamed(tmp_path: Path) -> None:
    path = tmp_path / "book.xlsx"
    workbook = xlsxwriter.Workbook(str(path))
    small = workbook.add_worksheet("Малый")
    small.write_row(0, 0, ["№", "Код"])
    small.write_number(1, 0, 1)
    small.write_string(1, 1, "=D02+U1")  # write_row сделал бы из кода формулу
    big = workbook.add_worksheet("DIGSI")
    big.write_row(0, 0, ["№", "Присоединение"])
    big.write_number(2, 0, 7)
    big.write_string(2, 1, "=E04+U1")
    big.write_string(1_048_520, 6, "=X00+W1-A655")  # случайное значение в последней строке Excel
    workbook.close()

    sheets = read_workbook(path)
    assert sheets["Малый"] == [["№", "Код"], [1.0, "=D02+U1"]]
    rows = sheets["DIGSI"]
    assert len(rows) == 1_048_521
    assert rows[0][:2] == ["№", "Присоединение"]
    assert rows[1] == []  # пустая строка
    assert rows[2][:2] == [7.0, "=E04+U1"]  # числа — float, как у calamine
    assert rows[-1][6] == "=X00+W1-A655" and rows[-1][0] == ""
    assert [r for r in rows[:4] if r] == [rows[0], rows[2]]


def test_csv_keeps_line_breaks_in_cells(tmp_path: Path) -> None:
    path = tmp_path / "book.csv"
    write_csv(path, [["ОПУ\n=D00+W1", 2], ["а", None]])
    assert read_csv(path) == [["ОПУ\n=D00+W1", "2"], ["а", ""]]
