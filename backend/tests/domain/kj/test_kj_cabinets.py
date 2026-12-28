"""Тесты «КЖ + шкафы»: Словарь, проверка листов, подстановка названий и ненайденные шкафы."""

from app.domain.tools.kj.kj_cabinets import logic
from tests.conftest import kj_rows

NEW, OLD = logic.KJ_SHEETS
DICT_HEADER: list[object] = ["Номер шкафа", "Название шкафа"]


def dictionary(*entries: tuple[str, str]) -> list[list[object]]:
    """Лист «Словарь» с шапкой и записями (номер, название)."""
    return [DICT_HEADER] + [[number, name] for number, name in entries]


def test_dictionary_reads_numbers_without_invisible_chars() -> None:
    cabinets, issues = logic.read_dictionary(dictionary(("​=D00+W1", "ОПУ: Шкаф СМиУ №1")))
    assert issues == []
    assert cabinets == {"=D00+W1": logic.Cabinet("=D00+W1", "ОПУ: Шкаф СМиУ №1")}


def test_dictionary_errors() -> None:
    _, issues = logic.read_dictionary(
        dictionary(
            ("=Е10+U1", "Кириллица"),
            ("=D01+U1", ""),
            ("=D02+U1", "Шкаф 1"),
            ("=D02+U1", "Шкаф 2"),
            ("=D02+U1", "Шкаф 1"),  # повтор с тем же названием — не ошибка
        )
    )
    assert [(i.code, i.row, i.file) for i in issues] == [
        ("endpoint.cyrillic", 2, "Словарь"),
        ("dict.no_name", 3, "Словарь"),
        ("dict.conflict", 5, "Словарь"),
    ]


def test_dictionary_without_columns() -> None:
    _, issues = logic.read_dictionary([["Шкаф", "Имя"]])
    assert {i.code for i in issues} == {"table.missing_column"}
    assert "«Номер шкафа» и «Название шкафа»" in issues[0].message


def test_sheets_check() -> None:
    issues = logic.check_sheets({NEW: [], "Лист1": []}, {"Лист1": []})
    assert [(i.file, i.severity, i.code) for i in issues] == [
        ("КЖ", "error", "file.no_sheet"),
        ("КЖ", "warning", "kj.extra_sheet"),
        ("Словарь", "error", "file.no_sheet"),
    ]


def test_fill_names_replaces_name_and_drops_device() -> None:
    kj = {
        NEW: kj_rows(("=K1", "Старое имя\n=D03+U1-F602-CH1", "=X00+W1-B1")),
        OLD: kj_rows(("=K2", "=X00+W1", "=D09+U1")),
    }
    cabinets, _ = logic.read_dictionary(dictionary(("=D03+U1", "ОПУ: Шкаф AT-1"), ("=X00+W1", "ОПУ: СМиУ")))
    layouts, issues = logic.plan(kj)
    assert issues == []

    result = logic.fill_names(kj, layouts, cabinets)
    assert result.values[NEW] == {(2, 5): "ОПУ: Шкаф AT-1\n=D03+U1", (2, 6): "ОПУ: СМиУ\n=X00+W1"}
    assert result.values[OLD] == {(2, 5): "ОПУ: СМиУ\n=X00+W1"}
    assert result.highlights == {NEW: set(), OLD: {(2, 6)}}
    assert result.misses == [logic.Miss(OLD, 3, "=D09+U1", "=D09+U1")]

    [warning] = logic.missing_cabinets(kj, layouts, cabinets)
    assert (warning.code, warning.sheet, warning.row, warning.column) == ("dict.missing", OLD, 3, "Куда")


def test_cyrillic_cabinet_gets_both_error_and_missing_warning() -> None:
    kj = {NEW: kj_rows(("=K1", "=Е08+U1", "=X00+W1")), OLD: kj_rows()}  # кириллическая «Е»
    cabinets, _ = logic.read_dictionary(dictionary(("=E08+U1", "ОПУ: АТ-1"), ("=X00+W1", "ОПУ: СМиУ")))
    layouts, issues = logic.plan(kj)
    issues += logic.missing_cabinets(kj, layouts, cabinets)
    assert [(i.code, i.row) for i in issues] == [("endpoint.cyrillic", 3), ("dict.missing", 3)]


def test_column_order_does_not_matter() -> None:
    order = [6, 0, 5, 3, 1, 4, 2, 7]
    rows = kj_rows(("=K1", "=D03+U1-F1", "=X00+W1"))
    kj = {NEW: [[row[i] for i in order] for row in rows], OLD: kj_rows()}
    cabinets, _ = logic.read_dictionary(dictionary(("=D03+U1", "ОПУ: АТ-1"), ("=X00+W1", "ОПУ: СМиУ")))
    layouts, issues = logic.plan(kj)
    assert issues == []
    result = logic.fill_names(kj, layouts, cabinets)
    assert result.values[NEW] == {(2, 2): "ОПУ: АТ-1\n=D03+U1", (2, 0): "ОПУ: СМиУ\n=X00+W1"}


def test_dictionary_columns_order_does_not_matter() -> None:
    cabinets, issues = logic.read_dictionary([["Название шкафа", "Номер шкафа"], ["ОПУ: АТ-1", "=D03+U1"]])
    assert (issues, list(cabinets)) == ([], ["=D03+U1"])


def test_patch_in_dictionary_name_is_uppercase() -> None:
    kj = {NEW: kj_rows(("=K1", "=X00+A_PATCH-C1", "=X00+W1-B1")), OLD: kj_rows()}
    cabinets, _ = logic.read_dictionary(
        dictionary(("=X00+A_PATCH", "ОПУ: Бокс +A_Patch"), ("=X00+W1", "ОПУ: СМиУ"))
    )
    layouts, _ = logic.plan(kj)
    values = logic.fill_names(kj, layouts, cabinets).values[NEW].values()
    assert "ОПУ: Бокс +A_PATCH\n=X00+A_PATCH" in values
