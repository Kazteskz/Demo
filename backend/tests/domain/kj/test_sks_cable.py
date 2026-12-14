"""Тесты логики «Кабель СКС»: отбор, порядок шкафов, сортировка, проверки."""

from app.domain.tools.kj.sks_cable import logic
from tests.conftest import kj_rows


def build(*cables: tuple[str, str, str]) -> list[tuple[str, str, str]]:
    """Прогоняет validate + build и возвращает строки результата кортежами."""
    rows = kj_rows(*cables)
    layout, issues = logic.validate(rows)
    assert layout is not None, issues
    return [(c.number, c.from_cabinet, c.to_cabinet) for c in logic.build(rows, layout)]


def test_cabinets_without_names_and_devices() -> None:
    assert build(
        ("(=D00-W1R01*)", "ОПУ: Шкаф СМиУ №1\n=X00+W1-B1-17", "ОПУ: Шкаф AT-1\n=D03+U1-F602-CH1")
    ) == [("=D00-W1R01*", "=X00+W1", "=D03+U1")]


def test_cable_inside_cabinet_is_dropped() -> None:
    assert build(("=W1", "=D03+U1-F602-CH2", "=D03+U1-F603-CH1")) == []


def test_priority_cabinet_goes_to_from() -> None:
    assert build(
        ("=A1", "=D03+U1-X1", "=X00+W1-X1"),
        ("=A2", "=X00+W3-X1", "=X00+W2-X1"),
        ("=A3", "=X00+W2-X1", "=X00+W1-X1"),
        ("=A4", "=X00+W3", "=D00+RR"),
    ) == [
        ("=A1", "=X00+W1", "=D03+U1"),
        ("=A2", "=X00+W2", "=X00+W3"),
        ("=A3", "=X00+W1", "=X00+W2"),
        ("=A4", "=X00+W3", "=D00+RR"),
    ]


def test_other_cabinets_alphabetical() -> None:
    assert build(("=A1", "=D04+U1", "=D01+U1")) == [("=A1", "=D01+U1", "=D04+U1")]


def test_sorted_by_cable_number_as_text() -> None:
    numbers = [c[0] for c in build(
        ("=D00-W300*", "=X00+W1", "=D01+U1"),
        ("=D00-W2R01*", "=X00+W1", "=D01+U1"),
        ("=AC-W302*", "=X00+W1", "=D01+U1"),
        ("=D00-W1R05*", "=X00+W1", "=D01+U1"),
    )]  # fmt: skip
    assert numbers == ["=AC-W302*", "=D00-W1R05*", "=D00-W2R01*", "=D00-W300*"]


def test_duplicate_number_warns_and_keeps_first() -> None:
    rows = kj_rows(("=A1", "=X00+W1", "=D01+U1"), ("=A1", "=X00+W1", "=D02+U1"))
    layout, issues = logic.validate(rows)
    assert [i.code for i in issues] == ["kj.duplicate_cable"]
    assert layout is not None
    assert [c.to_cabinet for c in logic.build(rows, layout)] == ["=D01+U1"]


def test_validate_reports_bad_designation_with_row() -> None:
    _, issues = logic.validate(kj_rows(("=A1", "=X00+W1", "+A_PATCH")))
    [issue] = issues
    assert (issue.code, issue.row, issue.column) == ("endpoint.no_function", 3, "Куда")


def test_rows_without_number_are_ignored() -> None:
    _, issues = logic.validate(kj_rows(("", "мусор", "")))
    assert issues == []


def test_missing_column() -> None:
    rows = kj_rows(("=A1", "=X00+W1", "=D01+U1"))
    rows[1][6] = "Направление"
    layout, issues = logic.validate(rows)
    assert layout is None
    assert [i.code for i in issues] == ["table.missing_column"]


def test_column_order_does_not_matter() -> None:
    rows = kj_rows(("(=K1)", "Шкаф\n=D01+U1-F1", "=X00+W1-B1"), ("=K2", "=D02+U1", "=D03+U1"))
    order = [6, 0, 5, 3, 1, 4, 2, 7]  # «Куда» первым, «№ кабеля» в середине
    shuffled = [[row[i] for i in order] for row in rows]
    layout, issues = logic.validate(rows)
    shuffled_layout, shuffled_issues = logic.validate(shuffled)
    assert layout is not None and shuffled_layout is not None
    assert (shuffled_issues, logic.build(shuffled, shuffled_layout)) == (issues, logic.build(rows, layout))
