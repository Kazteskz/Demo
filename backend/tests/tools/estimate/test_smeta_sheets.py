"""«Оформление СВС» целиком: книга «Задания сметчику» → Excel и PDF; сверка переносов с эталоном из docs/."""

from datetime import date
from pathlib import Path

import pdfplumber
import pytest
from openpyxl import load_workbook

from app.core.form_book import Fill, FormColumn, FormSheet
from app.domain.tools.estimate.smeta_sheets.listing import COLUMNS, Position, read_listing
from app.domain.tools.estimate.smeta_sheets.pages import split_lines
from app.infra.excel import read_workbook, write_form_book
from app.tools.base import ToolFile
from app.tools.estimate.smeta_sheets import SmetaSheetsTool

REFERENCE = (
    Path(__file__).resolve().parents[4]
    / "docs"
    / "генератор свс сметчику"
    / "СМиУ. ПС Сатпаева. СВС. V4 COM.xlsm"
)


def _book(path: Path) -> Path:
    """Книга такого же вида, как результат «Задания сметчику»."""
    columns = [
        FormColumn(title, 12, Fill.AUTO, text=title not in ("Количество", "Масса")) for title in COLUMNS
    ]
    rows = [
        ["Раздел 1", *[None] * 8],
        [None, "Реле", "РП", "541-504-0102", "Siemens", "шт.", 2, None, None],
        [None, "Кабель", "NYCY 7x2,5", None, None, "м", 6.9, None, None],
    ]
    stamp = [["J3", "Шифр", "1/2-СС.СО"], ["J5", "Объект", "ПС"], ["J8", "Подстанция", "ПС 220кВ Сатпаев"]]
    stamp_columns = [FormColumn(title, 12, Fill.AUTO) for title in ("Ячейка", "Реквизит", "Значение")]
    listing = FormSheet(
        "Listing", columns, rows, reserve=0, row_fills=[Fill.AUTO, None, Fill.MANUAL], colored=False
    )
    write_form_book(path, [listing, FormSheet("Stamp_Data", stamp_columns, stamp, reserve=0, colored=False)])
    return path


def test_excel_and_pdf(tmp_path: Path) -> None:
    tool, files = SmetaSheetsTool(), {"listing": ToolFile(_book(tmp_path / "ПС_COM.xlsx"))}
    prepared = tool.prepare(files)
    assert [(i.code, i.row) for i in prepared.issues] == [("svs.marked", 4)]
    params = {
        p.key: prepared.defaults.get(p.key, p.with_auto_default(date(2026, 3, 16)).default) or ""
        for p in tool.info.params
    }
    xlsx, pdf = tool.run(files, tmp_path, params)
    assert (xlsx.name, pdf.name) == ("1-2-СС.СО.xlsx", "1-2-СС.СО.pdf")
    cells = [c for row in load_workbook(xlsx)["Лист 1"].iter_rows() for c in row if c.value is not None]
    assert [(c.number_format, c.data_type) for c in cells if c.value == 6.9] == [("0.0", "n")]
    with pdfplumber.open(pdf) as document:
        [page] = document.pages
        assert (round(page.width), round(page.height)) == (1191, 842)
        words = [w["text"] for w in page.extract_words()]
    assert {"6,9", "2", "541-504-0102", "1/2-СС.СО"} <= set(words)


def test_wrong_book_is_explained(tmp_path: Path) -> None:
    columns = [FormColumn("Другое", 12, Fill.AUTO)]
    path = tmp_path / "other.xlsx"
    write_form_book(path, [FormSheet("Лист", columns, [["а"]], reserve=0)])
    [issue] = SmetaSheetsTool().prepare({"listing": ToolFile(path)}).issues
    assert issue.code == "svs.no_sheet"


@pytest.mark.skipif(not REFERENCE.exists(), reason="нет docs/ с эталоном")
def test_lines_match_reference() -> None:
    """Specificator переносит текст по 39 знаков (марку — по 21): при той же мере строки совпадают."""
    book = read_workbook(REFERENCE)
    entries, _ = read_listing(book["Listing"])
    positions = [entry for entry in entries if isinstance(entry, Position)]
    widths = [39.0 if title == "Наименование" else 21.0 for title in COLUMNS]
    ours = [
        str(line[1])
        for position in positions
        for line in split_lines(position, widths, lambda text, _: len(text))
        if isinstance(line, tuple) and line[1]
    ]
    printed = [
        " ".join(str(row[7]).split())
        for number in range(1, 11)
        for row in book[f"Spec{number}"][2:41]
        if len(row) > 7 and row[7] not in (None, "")
    ]
    assert len(printed) > 200
    assert ours == printed
