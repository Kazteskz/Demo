from app.domain.tools.survey.survey_merge.merge import (
    check,
    read_tables,
    skipped_sheets,
    substation,
)

CABINETS = [
    ["№", "Номер панели", "Помещение", "Присоединение", "Линия"],
    [1, "20P", "ОПУ. РЩ", "=E04+U1", "Мусирепов"],
    [2, "32P", "ОПУ. РЩ", "=D02+U1", ""],
    ["", "", "", "", ""],
]
EN100 = [
    ["№", "Присоединение", "Линия", "Номер устройства"],
    [1, "=E04+U1", "Мусирепoв", "-F601"],  # латинская «o» — та же линия
    [2, "=D02+U1", "", "-F610"],
    [3, "=E99+U1", "", "-F601"],
    [],
    ["Кольцо", "Терминалов", "Лимит"],  # сводка под таблицей не читается
    [1, 2, 30],
]


def test_reads_tables_by_sheet_and_header() -> None:
    sheets = {"Пояснения": [["Таблица"], ["ПС Боран"]], "Шкафы": CABINETS, "EN-100": EN100, "Прочее": [["x"]]}
    tables = read_tables("ПС Боран. COM", sheets)
    assert [(t.kind, len(t.rows)) for t in tables] == [("Шкафы", 2), ("EN-100", 3)]
    assert tables[1].rows[2].number == 4
    assert substation("файл.xlsx", sheets) == "Боран"
    assert substation("ПС Боран EN-100. Ред.5.csv", {}) == "Боран"


def test_unknown_cabinet_and_lines() -> None:
    tables = read_tables("A", {"Шкафы": CABINETS}) + read_tables("B", {"EN-100": EN100})
    issues = check(tables)
    assert [(i.code, i.value, i.row) for i in issues] == [("merge.unknown_cabinet", "=E99+U1", 4)]

    simeas = [
        ["№", "Расположение", "Присоединение", "Линия"],
        [1, "=D00+W52", "=E04+U1", "Куйбышевская"],
    ]
    issues = check(tables + read_tables("C", {"SIMIAS T": simeas}))
    assert {i.value for i in issues if i.code == "merge.unknown_cabinet"} == {"=E99+U1", "=D00+W52"}
    [line] = [i for i in issues if i.code == "merge.line_differs"]
    assert line.value is not None and line.value.startswith("=E04+U1: «Мусирепов» — A / Шкафы, B / EN-100")


def test_several_lines_of_one_cabinet_in_one_table_are_not_a_conflict() -> None:
    meters = [
        ["№", "Присоединение", "Линия"],
        [1, "=E04+U1", "Янко"],
        [2, "=E04+U1", "Уголки"],
    ]
    tables = read_tables("A", {"Шкафы": CABINETS}) + read_tables("B", {"103": meters})
    assert check(tables) == []


def test_cabinet_lists_differ_and_no_cabinets() -> None:
    other = [CABINETS[0], [1, "20P", "ОПУ. РЩ", "=E04+U1", "Мусирепов"]]
    issues = check(read_tables("A", {"Шкафы": CABINETS}) + read_tables("B", {"Шкафы": other}))
    assert [(i.code, i.file, i.value) for i in issues] == [("merge.cabinet_missing", "B", "=D02+U1")]
    [error] = check(read_tables("B", {"EN-100": EN100}))
    assert error.code == "merge.no_cabinets" and error.severity == "error"


def test_code_without_sign_and_sheet_without_header() -> None:
    en100 = [*EN100[:2], [2, "D02+U1", "", "-F610"], ["№ кольца", "Сеть"], [1, "Кольцо EN-100"]]
    tables = read_tables("A", {"Шкафы": CABINETS, "EN-100": en100})
    assert [(i.code, i.value, i.row) for i in check(tables)] == [("merge.no_sign", "D02+U1", 3)]
    assert skipped_sheets({"Шкафы": CABINETS, "DIGSI": [["№", "Код"]], "Прочее": []}) == ["DIGSI"]
