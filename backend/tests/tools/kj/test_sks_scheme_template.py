"""Пустой шаблон справочника шкафов: заполненный по шапке, он читается инструментом."""

from pathlib import Path
from typing import cast

import openpyxl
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


TEMPLATE = Path(__file__).parents[3] / "app" / "tools" / "kj" / "templates" / DIRECTORY_TEMPLATE


def test_template_is_offered_for_directory() -> None:
    inputs = {i.key: i.template for i in SksSchemeTool.info.inputs}
    assert inputs == {"kj": None, "directory": DIRECTORY_TEMPLATE}
    assert TEMPLATE.is_file()


def test_template_is_empty() -> None:
    directory, issues = _read_directory(TEMPLATE)
    assert issues == []
    assert directory is not None and not directory.cabinets and not directory.rooms


def test_filled_template_is_read(tmp_path: Path) -> None:
    workbook = openpyxl.load_workbook(TEMPLATE)
    cabinets = workbook[CABINETS_SHEET]
    header = [c.value for c in cabinets[1]]
    write_text(cabinets, 2, header.index("Присоединение") + 1, "=D00+W1")
    write_text(cabinets, 2, header.index("Полное наименование в проекте PAS") + 1, "ОПУ: Шкаф ЦК №1")
    rooms = workbook[ROOMS_SHEET]
    for column, value in enumerate(("ОПУ. СДТУ", "Комната СДТУ", "СДТУ", "=D00+LER"), 2):
        write_text(rooms, 2, column, value)
    path = tmp_path / "ПС Тест. Наименование шкафов. Ред 1.xlsx"
    workbook.save(path)

    directory, issues = _read_directory(path)
    assert issues == []
    assert directory is not None
    match = directory.find("=D00+W1")
    assert match is not None and match.kind is MatchKind.CABINETS
    assert with_name("=D00+W1-X1", directory) == "ОПУ: Шкаф ЦК №1\n=D00+W1-X1"
    room = directory.find("=D00+LER")
    assert room is not None and room.kind is MatchKind.ROOMS


def test_code_columns_are_text() -> None:
    workbook = openpyxl.load_workbook(TEMPLATE)
    cabinets, rooms = workbook[CABINETS_SHEET], workbook[ROOMS_SHEET]
    assert cabinets.column_dimensions["D"].number_format == "@"  # «Присоединение»
    assert rooms.column_dimensions["E"].number_format == "@"  # код помещения
