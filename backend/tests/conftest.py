"""Общие фикстуры: временная папка данных вместо data/ и генерация тестовых КЖ."""

import re
from collections.abc import Iterator, Sequence
from pathlib import Path

import pytest
import xlsxwriter
from openpyxl import load_workbook

from app.core.config import get_settings

KJ_HEADER = [
    [
        "Монт. единица",
        "№  кабеля",
        "Марка кабеля",
        "Жильность",
        "Кол-во",
        "Направление кабеля",
        "",
        "Длина (м)",
    ],
    ["", "", "", "", "", "Откуда", "Куда", "проект"],
]
NEW_SHEET = "Вновь прокладываемый кабель"


@pytest.fixture(autouse=True)
def data_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    """Каждый тест пишет задания во временную папку, а не в настоящую data/."""
    monkeypatch.setenv("APP_DATA_DIR", str(tmp_path / "data"))
    get_settings.cache_clear()
    yield tmp_path / "data"
    get_settings.cache_clear()


def wrong_patch(path: Path) -> list[str]:
    """Ячейки и формулы книги, где код оптического бокса записан не «PATCH» (в результатах их нет)."""
    texts = [str(v) for s in load_workbook(path) for row in s.iter_rows(values_only=True) for v in row if v]
    return [t for t in texts if re.search(r"[+_][^\s-]*(?!PATCH)(?i:patch)", t)]


def kj_rows(*cables: tuple[str, str, str]) -> list[list[object]]:
    """Строки листа КЖ (шапка в две строки + кабели (номер, откуда, куда)) как их отдаёт read_workbook."""
    header: list[list[object]] = [list(r) for r in KJ_HEADER]
    data: list[list[object]] = [["", num, "NYCY", "2x6", 2, src, dst, 10] for num, src, dst in cables]
    return header + data


def write_kj(path: Path, rows: Sequence[Sequence[object]], sheet: str = NEW_SHEET) -> Path:
    """Сохраняет строки как xlsx-файл КЖ с одним листом."""
    return write_kj_sheets(path, {sheet: rows})


def write_kj_sheets(path: Path, sheets: dict[str, Sequence[Sequence[object]]]) -> Path:
    """Сохраняет xlsx с несколькими листами {имя: строки} в заданном порядке."""
    workbook = xlsxwriter.Workbook(str(path))
    for sheet, rows in sheets.items():
        worksheet = workbook.add_worksheet(sheet)
        for r, row in enumerate(rows):
            for c, value in enumerate(row):
                if isinstance(value, str):
                    worksheet.write_string(r, c, value)
                else:
                    worksheet.write(r, c, value)
    workbook.close()
    return path
