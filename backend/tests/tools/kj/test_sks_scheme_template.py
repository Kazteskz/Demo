"""Шаблон справочника шкафов: данные ПС Боран (Ред 5), читается инструментом и дополняется по шапке."""

from pathlib import Path
from typing import cast

import openpyxl
import pytest
from openpyxl.cell import Cell
from openpyxl.worksheet.worksheet import Worksheet

from app.domain.tools.kj.sks_scheme.directory import CABINETS_SHEET, ROOMS_SHEET, MatchKind
from app.domain.tools.kj.sks_scheme.links import with_name
from app.tools.kj.sks_scheme import (
    DIRECTORY_TEMPLATE,
    SksSchemeTool,
    _read_directory,  # pyright: ignore[reportPrivateUsage]
)


def write_text(sheet: Worksheet, row: int, column: int, value: str) -> None:
    """Значение текстом, даже если начинается с «=» (как в столбце с форматом «@»)."""
    target = cast(Cell, sheet.cell(row, column))
    target.value, target.data_type = value, "s"


def next_row(sheet: Worksheet, column: int) -> int:
    """Первая строка после последней заполненной в столбце."""
    filled = [c.row for (c,) in sheet.iter_rows(min_col=column, max_col=column) if c.value is not None]
    return max(filled) + 1


TEMPLATE = Path(__file__).parents[3] / "app" / "tools" / "kj" / "templates" / DIRECTORY_TEMPLATE


def test_template_is_offered_for_directory() -> None:
    inputs = {i.key: i.template for i in SksSchemeTool.info.inputs}
    assert inputs == {"kj": None, "directory": DIRECTORY_TEMPLATE}
    assert TEMPLATE.is_file()


DOCS = Path(__file__).parents[4] / "docs" / "Создание кж и скс схем"
BORAN = DOCS / "ПС Боран. Наименование шкафов. Ред 5.xlsx"


def entries(path: Path) -> tuple[dict[str, tuple[str, str]], dict[str, tuple[str, str]]]:
    """Записи справочника: ключ кода → (помещение, наименование), листы «Шкафы» и «Помещения»."""
    directory, issues = _read_directory(path)
    assert issues == []
    assert directory is not None
    return (
        {k: (e.room, e.name) for k, e in directory.cabinets.items()},
        {k: (e.room, e.name) for k, e in directory.rooms.items()},
    )


def test_template_has_boran_data() -> None:
    cabinets, rooms = entries(TEMPLATE)
    assert len(cabinets) > 50 and len(rooms) == 5
    assert cabinets["=X00+W1"] == ("ОПУ. РЩ", "Шкаф СМиУ центрального координатора")
    assert cabinets["=K101+S1"] == ("КРУ", "Шкаф СВ-10")  # формула Борана — готовым значением
    assert rooms["=D00+RR"] == ("ОПУ. РЗА", "Кабинет РЗиЭ")


@pytest.mark.skipif(not BORAN.exists(), reason="нет docs/ со справочником ПС Боран")
def test_template_matches_boran() -> None:
    assert entries(TEMPLATE) == entries(BORAN)


def test_template_names_no_substation() -> None:
    workbook = openpyxl.load_workbook(TEMPLATE)
    assert workbook["Пояснения"]["A2"].value == "ПС <название>"
    formulas = [c.coordinate for ws in workbook for row in ws.iter_rows() for c in row if c.data_type == "f"]
    assert formulas == []


def test_filled_template_is_read(tmp_path: Path) -> None:
    workbook = openpyxl.load_workbook(TEMPLATE)
    cabinets = workbook[CABINETS_SHEET]
    header = [c.value for c in cabinets[1]]
    code_column = header.index("Присоединение") + 1
    row = next_row(cabinets, code_column)
    write_text(cabinets, row, code_column, "=D00+W99")
    write_text(cabinets, row, header.index("Полное наименование в проекте PAS") + 1, "ОПУ: Шкаф ЦК №99")
    rooms = workbook[ROOMS_SHEET]
    row = next_row(rooms, 2)
    for column, value in enumerate(("ОПУ. АКБ", "Аккумуляторная", "АКБ", "=D00+AR"), 2):
        write_text(rooms, row, column, value)
    path = tmp_path / "ПС Тест. Наименование шкафов. Ред 1.xlsx"
    workbook.save(path)

    directory, issues = _read_directory(path)
    assert issues == []
    assert directory is not None
    match = directory.find("=D00+W99")
    assert match is not None and match.kind is MatchKind.CABINETS
    assert with_name("=D00+W99-X1", directory) == "ОПУ: Шкаф ЦК №99\n=D00+W99-X1"
    room = directory.find("=D00+AR")
    assert room is not None and room.kind is MatchKind.ROOMS


def test_code_columns_are_text() -> None:
    workbook = openpyxl.load_workbook(TEMPLATE)
    cabinets, rooms = workbook[CABINETS_SHEET], workbook[ROOMS_SHEET]
    assert cabinets.column_dimensions["D"].number_format == "@"  # «Присоединение»
    assert rooms.column_dimensions["E"].number_format == "@"  # код помещения
