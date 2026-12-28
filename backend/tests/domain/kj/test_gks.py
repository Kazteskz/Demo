"""Тесты ГКС: группировка по типу, патч-корды поштучно, существующие кабели и проверки листа."""

from app.domain.tools.kj.gks import logic
from app.domain.tools.kj.gks.logic import SpecRow
from app.domain.tools.kj.gks.pdf import read_pdf
from app.domain.tools.kj.sks_scheme.journal import PageTables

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
    return logic.build(logic.read_cables(rows, layout))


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
    assert logic.build(logic.read_cables(shuffled, layout)) == build(rows)


def test_eplan_header_with_latin_lookalikes() -> None:
    header: list[object] = ["Hoмep кaбeля", "Tип кaбeля", "Жильнocть X Ceчeниe", "Пpoeктнaя", "Пpимeчaниe"]
    rows = [header, ["(=D00-W1*)", "NYCY", "3x1,5", 5, "Вновь прокладываемый кабель"]]
    assert build(rows) == [SpecRow("NYCY 3x1,5", "", "", 5.0, 1)]


def pdf_page(*rows: tuple[str, str, str, str, str, str, str]) -> list[PageTables]:
    """Страница PDF: (номер, тип, жильность, откуда, куда, длина, примечание)."""
    header = [
        "Hoмep кaбeля",
        "Tип кaбeля",
        "Жильнocть X Ceчeниe",
        "Oткyдa",
        "Kyдa",
        "Длинa (м)",
        "Пpимeчaниe",
    ]
    return [PageTables(1, True, [[header, *(list(row) for row in rows)]])]


A, B, NEW, OLD = "=X00+W1-X1", "=X00+W2-X1", "Вновь прокладываемый кабель", "Существующий кабель"


def test_pdf_cables_counted_once() -> None:
    cables, issues = read_pdf(
        pdf_page(
            ("(=D00-W1*)", "ОВК-HF-2Г", "2xFO", A, B, "7", NEW),
            ("", "", "x", "=X00+W3-X1", "=X00+W4-X1", "", ""),  # второе соединение под тем же номером
            ("(=D00-W2*)", "ОВК-HF-1Г", "2xFO", A, B, "1,5", NEW),
            ("(=D00-W3*)", "NYCY", "3x1,5", A, B, "", NEW),
            ("(=D00-W4)", "7XV5103", "2x0,14", A, B, "4", "Новый"),
            ("(=D00-W5)", "NYCY", "3x1,5", A, B, "-", OLD),
            ("(=D00-W6)", "NYCY", "3x1,5", A, B, "9", "Демонтируемый кабель"),
        )
    )
    assert cables is not None
    assert [(i.severity, i.code) for i in issues] == [
        ("warning", "kj.second_link"),
        ("warning", "gks.dismantled"),
    ]
    assert [(i.code, i.value) for i in logic.check_cables(cables)] == [
        ("gks.no_length", "=D00-W3*"),
        ("gks.unmarked", "=D00-W4 (Новый)"),
    ]
    assert [(r.cable_type, r.length, r.quantity) for r in logic.build(cables)] == [
        ("ОВК-HF-1Г 1.5 м", 1.5, 2),
        ("ОВК-HF-2Г 7 м", 7.0, 1),
        ("7XV5103 2x0,14", 4.0, 1),
        ("NYCY 3x1,5", 0.0, 1),
    ]


def test_other_project_cables_are_left_out() -> None:
    other = "Новый каб.по проекту реконструкции КРУ-10кВ"
    cables, issues = read_pdf(
        pdf_page(
            ("(=D00-W1*)", "NYCY", "3x1,5", A, B, "5", "Вновь прокладываемый по проекту"),
            ("(=WCB101)", "", "2x0,14", A, B, "-", other),
            ("(=D00-W2**)", "NYCY", "3x1,5", A, B, "50", other),
        )
    )
    assert cables is not None and issues == []
    assert [(i.code, i.value) for i in logic.check_cables(cables)] == [
        ("gks.other_project", f"=WCB101 ({other})"),
        ("gks.other_project", f"=D00-W2** ({other})"),
    ]
    assert logic.build(cables) == [SpecRow("NYCY 3x1,5", "", "", 5.0, 1)]


def test_pdf_errors() -> None:
    _, issues = read_pdf(
        pdf_page(("(=W1*)", "NYCY", "3x1,5", A, B, "-", NEW), ("(=W2*)", "", "3x1,5", A, B, "5", NEW))
    )
    assert [(i.severity, i.code, i.value) for i in issues] == [
        ("error", "length.not_number", "=W1*: -"),
        ("error", "gks.no_brand", "=W2*"),
    ]
    assert [i.code for i in read_pdf([PageTables(1, False, [])])[1]] == ["pdf.no_text"]


def test_dismantling_journal_is_counted_and_existing_only_is_error() -> None:
    cables, issues = read_pdf(pdf_page(("(=W1)", "NYCY", "3x1,5", A, B, "5", "Демонтируемый кабель")))
    assert cables is not None and issues == [] and len(logic.build(cables)) == 1
    cables, _ = read_pdf(pdf_page(("(=W1)", "NYCY", "3x1,5", A, B, "5", OLD)))
    assert cables is not None
    assert [i.code for i in logic.check_cables(cables)] == ["gks.no_cables"]
