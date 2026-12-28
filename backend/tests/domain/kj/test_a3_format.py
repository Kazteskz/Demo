"""Оформление А3: разбор КЖ, деление на листы, штампы, подбор кегля."""

from app.core.print_grid import GridSheet, fit_size, wrap_text
from app.domain.tools.kj.a3_format.journal import (
    DISMANTLED_TITLE,
    NEW_TITLE,
    CableRow,
    UnitRow,
    document_title,
    parse,
    select_rows,
)
from app.domain.tools.kj.a3_format.pages import Person, Stamp, build, paginate
from app.domain.tools.kj.sks_scheme.journal import OUTPUT_HEADER

NEW = "Вновь прокладываемый кабель"
EMPTY = Person("", "")
STAMP = Stamp(
    code="1/2-СС.КЖ.1",
    project="Модернизация",
    system="SICAM",
    title=NEW_TITLE,
    stage="РП",
    organization="ТОО\nг. Караганда, 2026г.",
    date="17.12.2026",
    people=(Person("Разраб.", "Иванов", "developer"), EMPTY, EMPTY, EMPTY, EMPTY, EMPTY),
)


def measure(text: str, size: float) -> float:
    """Моноширинный шрифт: знак — половина кегля."""
    return len(text) * size / 2


def cable(
    unit: str = "", number: str = "(=D00-W1*)", length: object = 9.5, note: str = "Вновь"
) -> list[object]:
    return [unit, number, "NYCY", "2x6", "2", "ОПУ: Шкаф №1\n=X00+W1", "=W00+N2", length, "", note]


def texts(sheet: GridSheet) -> dict[tuple[int, int], object]:
    return {(c.row, c.col): c.text for c in sheet.cells if c.text not in (None, "")}


def test_parse_units_numbers_and_endpoints() -> None:
    rows = [*OUTPUT_HEADER, cable("Питание"), cable(number="=D00-W2"), cable("Кольцо", "W3", "1,5")]
    journal, issues = parse(rows, NEW)
    assert issues == [] and journal is not None
    assert [r.name if isinstance(r, UnitRow) else r.number for r in journal.rows] == [
        "Питание", "(=D00-W1*)", "(=D00-W2)", "Кольцо", "W3",
    ]  # fmt: skip
    first, last = journal.rows[1], journal.rows[-1]
    assert isinstance(first, CableRow) and isinstance(last, CableRow)
    assert first.source == "ОПУ: Шкаф №1\n=X00+W1"
    assert (first.length, last.length, last.fact) == (9.5, 1.5, None)


def test_parse_reports_problems() -> None:
    rows = [*OUTPUT_HEADER, cable(length="-"), cable(number=""), cable()]
    _, issues = parse(rows, NEW)
    assert [(i.code, i.severity, i.row) for i in issues] == [
        ("length.not_number", "error", 3),
        ("a3.no_number", "warning", 4),
    ]
    assert [i.code for i in parse(list(OUTPUT_HEADER), NEW)[1]] == ["a3.no_cables"]
    journal, issues = parse([["Откуда", "Куда"]], NEW)
    assert journal is None and {i.code for i in issues} == {"table.missing_column"}


def test_only_cables_of_chosen_document() -> None:
    rows = [
        *OUTPUT_HEADER,
        cable("DIGSI", "=D00-W1", note="Существующий кабель"),
        cable("Кольцо", "=D00-W2*", note="Вновь прокладываемый кабель в ПВХ гофре"),
        cable(number="=D00-W3", note="Существующий кабель"),
        cable(number="(=D00-W4*)", note=""),
        cable(number="=D00-W5", note="Вновь прокладываемый кабель"),
        cable("Старое", "=D00-W6", note="Демонтируемый кабель"),
        cable(number="=D00-W7", note=""),
    ]
    journal, issues = parse(rows, NEW)
    assert journal is not None
    assert [(i.code, i.value) for i in issues] == [("a3.unmarked", "(=D00-W7)")]

    def names(title: str) -> list[str]:
        return [r.name if isinstance(r, UnitRow) else r.number for r in select_rows(journal.rows, title)]

    assert names(NEW_TITLE) == ["Кольцо", "(=D00-W2*)", "(=D00-W4*)", "(=D00-W5)"]
    assert names(DISMANTLED_TITLE) == ["Старое", "(=D00-W6)", "(=D00-W7)"]


def test_title_by_sheet_then_by_notes() -> None:
    assert document_title(NEW, ["Демонтируемый кабель"]) == (NEW_TITLE, True)
    assert document_title("Демонтируемый кабель", []) == (DISMANTLED_TITLE, True)
    assert document_title("КЖ", ["Демонтируемый кабель"] * 2 + [""]) == (DISMANTLED_TITLE, False)
    assert document_title("КЖ", ["Вновь прокладываемый"]) == (NEW_TITLE, False)


def test_page_count() -> None:
    for count, pages in ((1, 1), (21, 1), (22, 2), (46, 2), (47, 3)):
        assert len(paginate([UnitRow(str(n)) for n in range(count)])) == pages


def test_unit_title_is_not_left_at_page_bottom() -> None:
    def row(number: str) -> CableRow:
        return CableRow(number, "", "", "", "", "", None, None, "")

    cables = [row(str(n)) for n in range(60)]
    unit, other = UnitRow("Кольцо №2"), UnitRow("Кольцо №3")
    # Последняя строка листа 1 — заголовок: уходит на лист 2 вместе со своими кабелями
    pages = paginate([*cables[:20], unit, *cables[20:30]])
    assert [len(p) for p in pages] == [20, 11] and pages[1][0] == unit
    # Под заголовком поместился хотя бы один кабель — остаётся на месте
    pages = paginate([*cables[:19], unit, *cables[19:30]])
    assert [len(p) for p in pages] == [21, 10] and pages[0][19] == unit
    # Лист 2 и два заголовка подряд
    pages = paginate([*cables[:44], unit, other, *cables[44:50]])
    assert [len(p) for p in pages] == [21, 23, 8] and pages[2][:2] == [unit, other]


def test_stamps_and_sheet_numbers() -> None:
    first, second, third = build([UnitRow(str(n)) for n in range(50)], STAMP, measure)
    big = texts(first)
    assert (big[47, 14], big[53, 19], big[53, 20]) == ("1/2-СС.КЖ.1", 1, 3)
    assert (big[55, 14], big[55, 18]) == (NEW_TITLE, "ТОО\nг. Караганда, 2026г.")
    assert [texts(s)[55, 14] for s in (second, third)] == ["1/2-СС.КЖ.1"] * 2
    assert [texts(s)[56, 20] for s in (second, third)] == [2, 3]
    assert [i.name for i in first.images] == ["developer"] and second.images == []


def test_cells_do_not_overlap() -> None:
    for sheet in build([UnitRow(str(n)) for n in range(30)], STAMP, measure):
        taken = [
            (r, c)
            for cell in sheet.cells
            for r in range(cell.row, cell.last_row + 1)
            for c in range(cell.col, cell.last_col + 1)
        ]
        assert len(taken) == len(set(taken))


def test_fit_size_keeps_whole_text() -> None:
    assert wrap_text("аа бб вв\nгг", 30, 10, measure) == ["аа бб", "вв", "гг"]
    assert fit_size("коротко", 200, 28, 12, measure, wrap=True) == 12
    size = fit_size("ОПУ: Шкаф центрального координатора №1\n=D00+W1-A599", 170, 28, 12, measure, wrap=True)
    assert 6 <= size < 12


def test_patch_is_uppercase_in_endpoints() -> None:
    row = list(cable("Кольцо"))
    row[5] = "ОПУ: Бокс +A_Patch\n=X00+A_Patch-C1"
    journal, _ = parse([*OUTPUT_HEADER, row], NEW)
    assert journal is not None and isinstance(journal.rows[1], CableRow)
    assert journal.rows[1].source == "ОПУ: Бокс +A_PATCH\n=X00+A_PATCH-C1"
