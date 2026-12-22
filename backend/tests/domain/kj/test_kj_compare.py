"""Тесты сравнения редакций КЖ: сопоставление по номеру, заливка, удалённые и новые кабели."""

from collections.abc import Sequence

from app.domain.tools.kj.kj_compare import logic
from app.domain.tools.kj.kj_compare.logic import KjSheet
from tests.conftest import NEW_SHEET, kj_rows

OLD_ROWS = kj_rows(
    ("=K1", "Шкаф 1\n=D01+U1-F1", "=X00+W1-B1"),
    ("=K2", "=D02+U1", "=X00+W1"),
    ("=K3", "=D03+U1", "=X00+W2"),
)


def copy(rows: Sequence[Sequence[object]]) -> list[list[object]]:
    """Изменяемая копия строк листа."""
    return [list(r) for r in rows]


def run(old: KjSheet, new: KjSheet) -> logic.Comparison:
    """Сравнивает два листа, предварительно убедившись, что проверка пройдена."""
    plan, issues = logic.plan(old, new)
    assert [i for i in issues if i.severity == "error"] == []
    assert plan is not None
    return logic.compare(plan, old, new)


def sheets(old: list[list[object]], new: list[list[object]]) -> tuple[KjSheet, KjSheet]:
    """Пара листов NEW_SHEET без объединённых ячеек."""
    return KjSheet(NEW_SHEET, old), KjSheet(NEW_SHEET, new)


def test_same_journal_has_no_changes() -> None:
    result = run(*sheets(OLD_ROWS, OLD_ROWS))
    assert (result.highlights, result.changes) == (set(), [])


def test_cabinet_name_is_ignored_but_designation_is_compared() -> None:
    new = kj_rows(
        ("=K1", "Другое имя\n=D01+U1-F1", "=X00+W1-B1"),
        ("=K2", "=D02+U1", "=X00+W3"),
        ("=K3", "=D03+U1", "=X00+W2"),
    )
    assert run(*sheets(OLD_ROWS, new)).highlights == {(3, 6)}


def test_cables_are_matched_by_number_not_by_row() -> None:
    cables = [(str(r[1]), str(r[5]), str(r[6])) for r in OLD_ROWS[2:]]
    new = kj_rows(cables[2], cables[0], cables[1])
    assert run(*sheets(OLD_ROWS, new)).highlights == set()


def test_other_columns_and_numbers_compared_as_values() -> None:
    new = copy(OLD_ROWS)
    new[2][7] = "10"  # было число 10 — это не изменение
    new[3][7] = 12
    assert run(*sheets(OLD_ROWS, new)).highlights == {(3, 7)}


def test_brackets_around_number_are_ignored() -> None:
    new = copy(OLD_ROWS)
    for row in new[2:]:
        row[1] = f"({row[1]})"
    new[4][1] = "(=K9)"
    result = run(*sheets(OLD_ROWS, new))
    assert result.highlights == {(4, 1)}
    assert [(c.number, c.error) for c in result.changes] == [("=K3", logic.REMOVED), ("(=K9)", logic.ADDED)]


def test_new_and_removed_cables() -> None:
    new = kj_rows(("=K1", "Шкаф 1\n=D01+U1-F1", "=X00+W1-B1"), ("=K9", "=D09+U1", "=X00+W1"))
    result = run(*sheets(OLD_ROWS, new))
    assert result.highlights == {(3, 1)}  # у нового кабеля — только номер
    assert [(c.row, c.number, c.error) for c in result.changes] == [
        (4, "=K2", logic.REMOVED),
        (5, "=K3", logic.REMOVED),
        (4, "=K9", logic.ADDED),
    ]


def test_merged_cell_is_read_and_highlighted_by_its_top_left() -> None:
    old, new = copy(OLD_ROWS), copy(OLD_ROWS)
    old[2][0], new[2][0] = "Группа", "Группа 2"
    merged = [(2, 0, 4, 0)]
    result = run(KjSheet(NEW_SHEET, old, merged), KjSheet(NEW_SHEET, new, merged))
    assert result.highlights == {(2, 0)}


def test_sheets_with_different_names_can_be_compared() -> None:
    result = run(KjSheet("Кабель Ред 3", OLD_ROWS), KjSheet(NEW_SHEET, OLD_ROWS))
    assert result.changes == []


def test_validation_tags_file_and_checks_both() -> None:
    bad = kj_rows(("=K1", "=Е01+U1", "=X00+W1"))  # кириллическая «Е»
    _, issues = logic.plan(*sheets(bad, OLD_ROWS))
    assert [(i.file, i.code, i.row) for i in issues] == [(logic.OLD_LABEL, "endpoint.cyrillic", 3)]


def test_header_mismatch_is_error() -> None:
    new = copy(OLD_ROWS)
    new[0][2] = "Тип кабеля"
    plan, issues = logic.plan(*sheets(OLD_ROWS, new))
    assert plan is None
    assert [i.code for i in issues] == ["compare.header_mismatch"]


def test_sheet_without_table_is_error_for_its_file() -> None:
    plan, issues = logic.plan(KjSheet("Штамп", [["ПС"]]), KjSheet(NEW_SHEET, OLD_ROWS))
    assert plan is None
    assert {(i.file, i.code) for i in issues} == {(logic.OLD_LABEL, "table.missing_column")}
