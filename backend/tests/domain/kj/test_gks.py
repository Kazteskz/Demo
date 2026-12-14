"""Тесты ГКС: группировка по типу, патч-корды поштучно, существующие кабели и проверки листа."""

from app.domain.tools.kj.gks import logic
from app.domain.tools.kj.gks.logic import SpecRow

SHEET = logic.DEFAULT_SHEET
HEADER: list[list[object]] = [
    ["Монт. единица", "№  кабеля", "Марка кабеля", "Жильность x сечение", "Кол-во", "Направление", "",
     "Длина (м)", "", "Примечание"],
    ["", "", "", "", "", "Откуда", "Куда", "проект", "факт", ""],
]  # fmt: skip


def gks_rows(*cables: tuple[str, str, object, str]) -> list[list[object]]:
    """Лист КЖ с кабелями (марка, жильность, длина проект, примечание)."""
    data: list[list[object]] = [
        ["", f"=K{i}", brand, cores, 2, "=D01+U1", "=X00+W1", length, "", note]
        for i, (brand, cores, length, note) in enumerate(cables, start=1)
    ]
    return HEADER + data


def build(rows: list[list[object]]) -> list[SpecRow]:
    """Спецификация после проверки без ошибок."""
    layout, issues = logic.validate(rows, SHEET)
    assert [i for i in issues if i.severity == "error"] == []
    assert layout is not None
    return logic.build(rows, layout)


def test_spec_groups_cables_and_counts_patch_cords() -> None:
    rows = gks_rows(
        ("NYCY", "10x1.5", 30, ""),
        ("6XV8100 LC-LC", "2xFO", "7", ""),
        ("NYCY", "10x1,5", "12,5", ""),
        ("6XV8100 LC-LC", "2xFO", 1.5, ""),
        ("6XV8100 LC-LC", "2xFO", 7, ""),
        ("LiYCY", "3x0.14+SH", "", ""),
        ("LiYCY", "3x0.14+SH", "", "Существующий кабель"),
    )
    assert build(rows) == [
        SpecRow("6XV8100 LC-LC 1.5 м", "", "SIEMENS", 1.5, 1),
        SpecRow("6XV8100 LC-LC 7 м", "", "SIEMENS", 7.0, 2),
        SpecRow("LiYCY 3x0,14+SH", "", "", 0.0, 1),
        SpecRow("NYCY 10x1,5", "", "", 42.5, 1),
    ]


def test_dash_in_length_and_missing_brand_are_errors() -> None:
    rows = gks_rows(("NYCY", "3x1.5", "-", ""), ("", "3x1.5", 5, ""))
    _, issues = logic.validate(rows, SHEET)
    assert [(i.code, i.row) for i in issues] == [("length.not_number", 3), ("gks.no_brand", 4)]


def test_data_right_of_note_is_warning() -> None:
    rows = gks_rows(("NYCY", "3x1.5", 5, ""))
    rows[2].append("лишнее")
    _, issues = logic.validate(rows, SHEET)
    assert [(i.severity, i.code, i.row) for i in issues] == [("warning", "gks.outside_table", 3)]


def test_missing_columns() -> None:
    layout, issues = logic.validate([["№ кабеля", "Откуда"]], SHEET)
    assert layout is None
    assert {i.code for i in issues} == {"table.missing_column"}
    assert "шаблонный КЖ" in issues[0].message


def test_column_order_does_not_matter() -> None:
    rows = gks_rows(
        ("NYCY", "3x1.5", 5, ""), ("6XV8100", "2xFO", 7, ""), ("LiYCY", "2x1", "", "Существующий кабель")
    )
    order = [9, 3, 7, 0, 2, 5, 1, 8, 6, 4]  # «Примечание» — первым, «Марка» и «Жильность» — местами
    shuffled = [[row[i] for i in order] for row in rows]
    layout, issues = logic.validate(shuffled, SHEET)
    assert issues == []
    assert layout is not None
    assert logic.build(shuffled, layout) == build(rows)
