"""«Оформление СВС»: чтение листа Listing, перенос строк, деление на листы, сетка со штампом."""

from collections.abc import Sequence
from datetime import datetime

from app.core.print_grid import GridCell
from app.domain.tools.estimate.smeta_sheets.listing import (
    COLUMNS,
    Entry,
    Position,
    Section,
    read_listing,
    read_stamp,
)
from app.domain.tools.estimate.smeta_sheets.pages import (
    FIRST_PAGE_LINES,
    GRID,
    NEXT_PAGE_LINES,
    build,
    paginate,
    split_lines,
)
from app.domain.tools.kj.a3_format.pages import Person, Stamp

EMPTY = Person("", "")
STAMP = Stamp(
    code="1/2-СС.СО",
    project="Модернизация",
    system="ПС 220кВ Сатпаев",
    title="Сводная спецификация оборудования",
    stage="РП",
    organization="ТОО\nг. Караганда, 2026г.",
    date="16.03.2026",
    people=(Person("Разраб.", "Иванов", "developer"), EMPTY, EMPTY, EMPTY, EMPTY, EMPTY),
)
HEADER = [
    "Позиция", "Наименование и техническая характеристика", "Тип, марка, обозначение документа",
    "Код оборудования", "Завод-изготовитель", "Единица измерения", "Количество", "Масса единицы, кг.",
    "Примечание",
]  # fmt: skip
WIDTHS = [10.0] * len(COLUMNS)


def chars(text: str, _: float) -> float:
    """Ширина — число знаков."""
    return len(text)


def _position(name: str = "Реле", count: float | str | None = 1) -> Position:
    return Position((None, name, None, None, None, "шт.", count, None, None))


def _long(lines: int) -> Position:
    """Позиция на столько строк таблицы."""
    return _position(" ".join(["слово12345"] * lines))


def _texts(cells: Sequence[GridCell]) -> list[str | float]:
    return [cell.text for cell in cells if cell.text is not None]


def test_listing_columns_by_header_and_numbers() -> None:
    header = [*HEADER[:2], "Цена", *HEADER[2:]]
    row = [None, "Реле\xa0 РП", 5.0, 93951.0, "541-504-0102", "", "м", "6,9", None, None]
    entries, issues = read_listing([["Задание"], header, [], ["Раздел 1"], row])
    assert entries == [
        Section("Раздел 1"),
        Position((None, "Реле РП", "93951", "541-504-0102", None, "м", 6.9, None, None)),
    ]
    assert issues == []


def test_listing_problems() -> None:
    rows = [
        HEADER,
        ["", "Без количества", "", "", "", "шт.", None],
        ["", "Текст", "", "", "", "шт.", "по месту"],
        ["", "", "Марка", "", "", "", 2],
    ]
    _, issues = read_listing(rows)
    assert [(i.code, i.row, i.value) for i in issues] == [
        ("svs.no_quantity", 2, "Без количества"),
        ("svs.quantity", 3, "по месту"),
        ("svs.no_name", 4, "Марка"),
        ("svs.no_unit", 4, "Марка"),
    ]
    assert [i.code for i in read_listing([["Другая таблица"]])[1]] == ["svs.header"]
    assert [i.code for i in read_listing([HEADER, ["Раздел"]])[1]] == ["svs.empty"]


def test_stamp_fields() -> None:
    rows = [
        ["Ячейка", "Реквизит", "Значение"],
        ["J3", "Шифр", "1/2-СС.СО"],
        ["D10", "ГИП", None],
        ["I8", "Дата", datetime(2026, 3, 16)],
        ["O11", "Организация", "ТОО\nг. Караганда"],
    ]
    fields, issues = read_stamp({"Stamp_Data": rows})
    assert fields == {
        "code": "1/2-СС.СО",
        "date": "2026-03-16",
        "year": 2026.0,
        "organization": "ТОО",
        "city": "г. Караганда",
    }
    assert [(i.code, i.value) for i in issues] == [("svs.stamp_field", "ГИП")]
    assert [i.code for i in read_stamp({})[1]] == ["svs.no_stamp"]


def test_long_texts_take_several_lines() -> None:
    position = Position((None, "один два три четыре", None, "521-101 -0015", None, "шт.", 4, None, None))
    lines = split_lines(position, WIDTHS, chars)
    assert lines == [
        (None, "один два", None, "521-101", None, "шт.", 4, None, None),
        (None, "три четыре", None, "-0015", None, None, None, None, None),
    ]


def test_position_and_heading_stay_on_one_sheet() -> None:
    entries: list[Entry] = [
        _long(FIRST_PAGE_LINES - 2),
        _long(3),
        _long(NEXT_PAGE_LINES - 5),
        Section("Р"),
        _long(1),
    ]
    pages = paginate(entries, WIDTHS, chars)
    assert [len(page) for page in pages] == [FIRST_PAGE_LINES - 2, NEXT_PAGE_LINES - 2, 3]
    assert pages[2][:2] == [Section("Р"), None]  # вверху листа — без пустой строки над заголовком
    assert paginate([Section("Р"), _long(1)], WIDTHS, chars)[0][:3] == [None, Section("Р"), None]


def test_position_longer_than_sheet_continues() -> None:
    pages = paginate([_long(FIRST_PAGE_LINES + NEXT_PAGE_LINES + 1)], WIDTHS, chars)
    assert [len(page) for page in pages] == [FIRST_PAGE_LINES, NEXT_PAGE_LINES, 1]


def test_section_without_positions_is_printed() -> None:
    [page] = paginate([_long(1), Section("Пустой")], WIDTHS, chars)
    assert page[1:] == [None, Section("Пустой"), None]


def test_sheets_do_not_overlap_and_numbered() -> None:
    entries: list[Entry] = [Section("Раздел"), *[_position(f"Реле {i}", 6.9) for i in range(40)]]
    sheets = build(entries, STAMP, lambda text, size: len(text) * size * 0.5)
    assert [sheet.name for sheet in sheets] == ["Лист 1", "Лист 2"]
    for sheet in sheets:
        taken: set[tuple[int, int]] = set()
        for cell in sheet.cells:
            area = {
                (r, c) for r in range(cell.row, cell.last_row + 1) for c in range(cell.col, cell.last_col + 1)
            }
            assert not taken & area
            assert cell.last_row < GRID.rows and cell.last_col < len(GRID.columns)
            taken |= area
    first, second = (_texts(sheet.cells) for sheet in sheets)
    assert "ПС 220кВ Сатпаев" in first and 2 in first
    assert "1/2-СС.СО" in second and 2 in second
    quantities = [cell for cell in sheets[0].cells if cell.text == 6.9]
    assert len(quantities) == FIRST_PAGE_LINES - 3 and {cell.decimals for cell in quantities} == {1}
    assert [image.name for image in sheets[0].images] == ["developer"] and not sheets[1].images
