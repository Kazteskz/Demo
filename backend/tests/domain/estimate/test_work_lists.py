"""Ведомости работ: разбор СВС, отбор изделий, расчёты, предупреждения; листы А4."""

import json

import pytest

from app.domain.tools.estimate.smeta_sheets.listing import Entry, Position, Section
from app.domain.tools.estimate.work_lists.logic import (
    Calculated,
    Inputs,
    Source,
    build,
    calculate,
    source_issues,
)
from app.domain.tools.estimate.work_lists.rules import RulesError, parse_rules
from app.domain.tools.estimate.work_lists.svs import Part, Row, Svs, split_parts, tn_svs
from app.domain.tools.estimate.work_sheets.listing import read_listing
from app.domain.tools.estimate.work_sheets.pages import FIRST_PAGE_LINES, GRID, NEXT_PAGE_LINES
from app.domain.tools.estimate.work_sheets.pages import build as sheets
from app.domain.tools.kj.a3_format.pages import Person, Stamp
from app.tools.estimate.work_lists import RULES_PATH

RULES = parse_rules(json.loads(RULES_PATH.read_text(encoding="utf-8")))
NOTHING = Calculated(0, 0, 0, 0, 0, 0)
HEADER = ["Поз.", "Наименование работ", "Ед. изм.", "Кол-во", "Примечание"]


def _row(part: Part, name: str, quantity: float | str | None = 1.0, unit: str = "шт.", mark: str = "") -> Row:
    return Row(part, name, mark, unit, quantity)


def _build(source: Source, **changes: object):
    values = {"slabs_oru": 1, "slabs_opu": 1, "cover": 1, "values": NOTHING, "tn_summary": True} | changes
    return build(source, Inputs(**values), RULES)  # pyright: ignore[reportArgumentType]


def _position(name: str, unit: str = "м", quantity: float | None = 1) -> Position:
    return Position((None, name, None, None, None, unit, quantity, None, None))


def test_parts_by_title() -> None:
    titles = [
        "Коммуникационная сеть (Раздел =Х00+COM)",
        "Аппаратура наружной установки",
        "Кабельная продукция (Раздел =KAB)",
        "Монтажные изделия и материалы",
        "Демонтаж оборудования и кабельной продукции",
        "Прочее",
    ]
    entries: list[Entry] = [_position("до раздела")]
    for title in titles:
        entries += [Section(title), _position("x", quantity=5.600000000000001)]
    rows, issues = split_parts(entries)
    assert [row.part for row in rows] == [Part.EQUIPMENT, *Part, Part.EQUIPMENT]
    assert rows[1].quantity == 5.6
    assert [i.code for i in issues] == ["wl.no_section", "wl.section"]


@pytest.mark.parametrize(
    ("name", "file", "label", "codes"),
    [
        ("Шкаф управления ТН 110кВ I и II с.ш.", "x.xlsx", "ТН 110кВ", []),
        ("Шкаф ТН-35 кВ", "x.xlsx", "ТН 35кВ", []),
        ("Реле", "ТН_220кВ_COM.xlsx", "ТН 220кВ", ["wl.no_tn_cabinet"]),
        ("Реле", "x.xlsx", "ТН", ["wl.no_tn_cabinet"]),
    ],
)
def test_tn_label(name: str, file: str, label: str, codes: list[str]) -> None:
    svs, issues = tn_svs([Section("Шкафы ТН"), _position(name)], file, RULES)
    assert (svs.label, [i.code for i in issues]) == (label, codes)


def test_equipment_selection() -> None:
    rows = (
        _row(Part.EQUIPMENT, "Шкаф СМиУ"),
        _row(Part.EQUIPMENT, "Шкаф управления ТН 110кВ"),
        _row(Part.EQUIPMENT, "Модули EN-100", 59.0, mark="EN100_61850_OPTIC"),
        _row(Part.EQUIPMENT, "Мышь"),
        _row(Part.EQUIPMENT, "Неизвестный прибор"),
        _row(Part.OUTDOOR, "Крепление для GNS-антенны"),
        _row(Part.OUTDOOR, "GPS/GLONASS Антенна"),
        _row(Part.CABLES, "NYCY", 10.0, "м"),
    )
    tn = Svs("ТН 110кВ", (_row(Part.EQUIPMENT, "Шкаф ТН 110кВ"),), 110)
    lists, issues = _build(Source(Svs("СВС СС", rows), (tn,)))
    names = [work.name for work in lists.works[0].works]
    assert names[:5] == [
        "Шкаф СМиУ",
        "Неизвестный прибор",
        "GPS/GLONASS Антенна",
        "NYCY",
        "Модули EN-100 EN100_61850_OPTIC",
    ]
    assert [work.name for work in lists.works[0].works if work.attention] == ["Неизвестный прибор"]
    assert [row.name for row in lists.skipped] == [
        "Шкаф управления ТН 110кВ",
        "Мышь",
        "Крепление для GNS-антенны",
    ]
    assert {"wl.tn_cabinet", "wl.unknown", "wl.skipped", "wl.zero"} == {i.code for i in issues}
    # Без СВС ТН шкаф остаётся в разделе PAS и считается в монтаже шкафов
    lists, _ = _build(Source(Svs("СВС СС", rows), ()))
    works = {work.name: work.quantity for work in lists.works[0].works}
    assert works["Шкаф управления ТН 110кВ"] == 1 and works["Монтаж шкафа управления и регулирования"] == 1


def test_calculated_quantities() -> None:
    main = Svs(
        "СВС СС",
        (
            _row(Part.CABLES, "NYCY", 100.0, "м"),
            _row(Part.CABLES, "ОВК", 7.0),
            _row(Part.CABLES, "без длины", None, "м"),
            _row(Part.MATERIALS, "Трубка", 5.6, "м", "LM-TU 436L"),
            _row(Part.MATERIALS, "Труба ПП гибкая", 30.5, "м"),
        ),
    )
    counted, issues = calculate(Source(main, ()), RULES)
    assert (counted.tray, counted.cores, counted.patch) == (69.5, 112, 7)
    assert issues == []
    short = Svs("СВС СС", (_row(Part.CABLES, "NYCY", 10.0, "м"),))
    assert [i.code for i in calculate(Source(short, ()), RULES)[1]] == ["wl.no_pipe", "wl.no_tube"]


def test_coaxial_length_from_name() -> None:
    rows = (
        _row(Part.OUTDOOR, "Кабель коаксиальный LMR-400-FR 7,62 м (25 ft)"),
        _row(Part.OUTDOOR, "Кабель коаксиальный LMR-400-FR 50м (165 ft)", 2.0),
        _row(Part.OUTDOOR, "Кабель коаксиальный"),
    )
    lists, issues = _build(Source(Svs("СВС СС", rows), ()))
    assert [w.quantity for w in lists.works[0].works if w.unit == "м кабеля"] == [107.62]
    assert "wl.coaxial" in {i.code for i in issues}


def test_dismantling_and_missing_civil_values() -> None:
    main = Svs("СВС СС", (_row(Part.DISMANTLED, "Кабель", None, "м"),))
    tn = Svs("ТН 35кВ", (_row(Part.DISMANTLED, "Кабель ТН", 5.0, "м"),), 35)
    lists, issues = _build(Source(main, (tn,)), slabs_oru=0, cover=0)
    assert [w.name for w in lists.works[-1].works][:2] == ["Кабель", "Кабель ТН"]
    assert [w.note for w in lists.works[-1].works][2:] == ["ОПУ"]
    assert lists.works[-1].works[0].attention
    assert [s.title for s in lists.dismantling] == ["Демонтажные работы PAS", "Демонтажные работы ТН 35кВ"]
    assert [i.value for i in issues if i.code == "wl.no_civil"] == ["Плиты канала ОРУ", "Крышка лотка ПХВ"]


def test_tn_summary_is_optional_and_repeated_tn_is_reported() -> None:
    tn = Svs("ТН 35кВ", (_row(Part.EQUIPMENT, "Шкаф ТН 35кВ"),), 35)
    source = Source(Svs("СВС СС", (_row(Part.EQUIPMENT, "Шкаф"),)), (tn, tn))
    notes = [[w.note for w in _build(source, tn_summary=on)[0].works[0].works] for on in (True, False)]
    assert ["ТН" in found for found in notes] == [True, False]
    assert [(i.code, i.value) for i in source_issues(source)] == [("wl.same_tn", "ТН 35кВ")]


def test_broken_rules_are_explained() -> None:
    with pytest.raises(RulesError):
        parse_rules({"works": {}})


def test_listing_is_renumbered() -> None:
    rows = [[], HEADER, ["Раздел"], [1.0, "А", "м", 5.600000000000001, ""], [15.0, "Б", "", None, "ОРУ"]]
    entries, issues = read_listing(rows)
    assert entries == [
        Section("Раздел"),
        Position((1.0, "А", "м", 5.6, None)),
        Position((2.0, "Б", None, None, "ОРУ")),
    ]
    assert [(i.code, i.row, i.value) for i in issues] == [
        ("ws.number", 5, "15 → 2"),
        ("ws.no_quantity", 5, "Б"),
        ("ws.no_unit", 5, "Б"),
    ]


def test_a3_sheets_do_not_overlap() -> None:
    empty = Person("", "")
    people = (Person("Разраб.", "Иванов", "developer"), empty, empty, empty, empty, empty)
    stamp = Stamp("1/2-ВР", "Проект", "ПС", "Ведомость", "РП", "ТОО", "16.03.2026", people)
    entries: list[Entry] = [
        Section("Раздел"),
        *[Position((float(i), "Кабель", "м", 1.5, None)) for i in range(FIRST_PAGE_LINES + NEXT_PAGE_LINES)],
    ]
    pages = sheets(entries, stamp, lambda text, size: len(text) * size * 0.5)
    assert len(pages) == 3
    for page in pages:
        taken: set[tuple[int, int]] = set()
        for cell in page.cells:
            area = {
                (r, c) for r in range(cell.row, cell.last_row + 1) for c in range(cell.col, cell.last_col + 1)
            }
            assert not taken & area
            assert cell.last_row < GRID.rows and cell.last_col < len(GRID.columns)
            taken |= area
    assert [image.name for image in pages[0].images] == ["developer"] and not pages[1].images
