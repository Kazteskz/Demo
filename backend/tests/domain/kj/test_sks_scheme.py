"""Разбор таблиц КЖ из PDF и раскладка по монтажным единицам на синтетических таблицах."""

import pytest

from app.domain.tools.kj.sks_scheme.directory import parse_directory
from app.domain.tools.kj.sks_scheme.groups import OTHER_GROUP, RulesError, parse_groups
from app.domain.tools.kj.sks_scheme.journal import (
    PageTables,
    build,
    cable_number,
    clean_text,
    name_by_room,
    parse_length,
    read_cables,
    without_wop,
)
from app.domain.tools.kj.sks_scheme.links import with_name

# Шапка как в PDF из Eplan: латинские буквы вместо букв кириллицы, вторая строка — «Проектная / Действит.»
HEADER = [
    ["Hoмep\nкaбeля", "Tип кaбeля", "Жильнocть\nX\nCeчeниe", "Koл-вo\nиcп. жил", "Oткyдa", "Kyдa",
     "Длинa (м)", "", "Пpимeчaниe"],
    ["", "", "", "", "", "", "Пpoeктнaя", "Дeйcтвит.", ""],
]  # fmt: skip
RULES = parse_groups(
    {
        "groups": [
            {"name": "Кабель питания", "patterns": ["^=DC-W", "^=AC-W"]},
            {"name": "Кабели ОПУ", "patterns": [r"^=D00-W\d{1,3}\*?$"]},
        ]
    }
)


def row(number: str, src: str = "=X00+W1-X1", dst: str = "=W00+N2-X1", length: str = "15") -> list[str]:
    return [number, "NYCY", "7x1,5", "4", src, dst, length, "", "Вновь прокладываемый кабель"]


def continuation(src: str = "", dst: str = "") -> list[str]:
    return ["", "", "x", "", src, dst, "", "", ""]


def page(*rows: list[str], number: int = 1) -> PageTables:
    stamp = [["Изм.", "Кол.уч.", "Лист"], ["1", "1", ""]]
    return PageTables(number, True, [stamp, HEADER + list(rows)])


def test_clean_text_joins_broken_brand() -> None:
    assert clean_text("ОВК-Б-нг(А)-\nHF-2Г\nLC-LC") == "ОВК-Б-нг(А)-HF-2Г LC-LC"
    assert clean_text("  Вновь  прокладываемый кабель ") == "Вновь прокладываемый кабель"


def test_cable_number_strips_brackets() -> None:
    assert cable_number("(=D00-W1R01*)") == "=D00-W1R01*"
    assert cable_number("(=D00-\nW1R01*)") == "=D00-W1R01*"


def test_parse_length() -> None:
    assert parse_length("1,5") == 1.5
    assert parse_length("100") == 100
    assert parse_length("") is None
    assert parse_length("-") == "-"


def test_all_cables_by_first_row() -> None:
    cables, issues = read_cables(
        [
            page(
                row("(=D00-W275*)"),
                continuation("=X00+W1-X300", "=W00+N2-X41"),
                row("(=D00-WDB101)"),
                continuation(),
            )
        ]
    )
    assert issues == []
    cable, existing = cables
    assert existing.number == "=D00-WDB101"
    assert (cable.number, cable.source, cable.target, cable.length) == (
        "=D00-W275*",
        "=X00+W1-X1",
        "=W00+N2-X1",
        15,
    )


def test_continuation_between_other_cabinets_is_second_link() -> None:
    # ПС Куат: под номером WB100 — перемычка внутри шкафа и провод между другими шкафами, на другой странице
    cables, issues = read_cables(
        [
            page(row("(=D00-WB100*)", "=X00+W1-B3-P2", "=X00+W1-B31")),
            page(
                continuation("=X00+W4-A700-X6", "=D40+U1-P1"),
                continuation("=D40+U1-P2", "=X00+W4-A700-X7"),  # та же пара шкафов
                number=2,
            ),
        ]
    )
    assert [(c.number, c.source, c.target, c.length) for c in cables] == [
        ("=D00-WB100*", "=X00+W1-B3-P2", "=X00+W1-B31", 15),
        ("=D00-WB100*", "=X00+W4-A700-X6", "=D40+U1-P1", None),
    ]
    assert [(i.code, i.value) for i in issues] == [
        ("kj.second_link", "=D00-WB100* (=X00+W4-A700-X6 → =D40+U1-P1)")
    ]


def test_continuation_with_one_new_cabinet_only_warns() -> None:
    cables, issues = read_cables([page(row("(=D00-W1*)"), continuation("", "=E06+U1-X9"), continuation())])
    assert len(cables) == 1
    assert [(i.code, i.value) for i in issues] == [("kj.branch", "=D00-W1* (? → =E06+U1-X9)")]


def test_cable_split_between_pages() -> None:
    cables, _ = read_cables(
        [
            page(row("(=D00-W289*)"), continuation("=X00+W1-X300")),
            page(continuation("", "=H500+W1-X8"), number=2),
        ]
    )
    assert [c.number for c in cables] == ["=D00-W289*"]


def test_scan_without_text_is_error() -> None:
    _, issues = read_cables([page(row("(=D00-W1*)")), PageTables(2, False, [])])
    assert [i.code for i in issues] == ["pdf.no_text"]
    assert "2" in issues[0].message


def test_no_table_and_no_cables() -> None:
    assert [i.code for i in read_cables([PageTables(1, True, [[["Изм."]]])])[1]] == ["pdf.no_table"]
    assert [i.code for i in read_cables([page()])[1]] == ["pdf.no_cables"]
    assert read_cables([page(row("(=D00-W1)"))])[1] == []  # одни существующие — схемы строятся


def test_length_not_number_and_duplicate_warn() -> None:
    _, issues = read_cables([page(row("(=D00-W1*)", length="-"), row("(=D00-W1*)"))])
    assert sorted(i.code for i in issues) == ["kj.duplicate", "pdf.length"]
    assert all(i.severity == "warning" for i in issues)


def test_groups_order_by_rules_then_pattern_then_pdf() -> None:
    journal, issues = build(
        [page(row("(=AC-W302*)"), row("(=D00-W272*)"), row("(=DC-W154*)"), row("(=XYZ-1*)"))], RULES
    )
    assert journal is not None
    assert [(name, [c.number for c in cables]) for name, cables in journal.groups] == [
        ("Кабель питания", ["=DC-W154*", "=AC-W302*"]),
        ("Кабели ОПУ", ["=D00-W272*"]),
        (OTHER_GROUP, ["=XYZ-1*"]),
    ]
    assert [(i.code, i.value) for i in issues] == [("kj.group", "=XYZ-1* (=X00+W1-X1 → =W00+N2-X1)")]


def test_bad_rules() -> None:
    with pytest.raises(RulesError):
        parse_groups({"groups": [{"name": "A"}]})
    with pytest.raises(RulesError, match="«A»"):
        parse_groups({"groups": [{"name": "A", "patterns": ["("]}]})


def test_numbered_group_and_fallback() -> None:
    rules = parse_groups(
        {
            "groups": [
                {"name": "Кольцо №{1}", "patterns": [r"^=D00-W([1-9]|10)R\d"]},
                {"name": "Кабели ОПУ", "patterns": [r"^=D00-W\d{1,3}\*?$"], "fallback": True},
                {"name": "Аналоговые", "patterns": [r"^=D00-W29[0-2]\*?$"]},
            ]
        }
    )
    journal, _ = build(
        [page(row("(=D00-W10R01*)"), row("(=D00-W2R01*)"), row("(=D00-W291*)"), row("(=D00-W273*)"))], rules
    )
    assert journal is not None
    assert [(name, [c.number for c in cables]) for name, cables in journal.groups] == [
        ("Кольцо №2", ["=D00-W2R01*"]),
        ("Кольцо №10", ["=D00-W10R01*"]),
        ("Кабели ОПУ", ["=D00-W273*"]),  # запасная группа — на своём месте, но W291 не забрала
        ("Аналоговые", ["=D00-W291*"]),
    ]


def test_slot_without_group_in_pattern() -> None:
    with pytest.raises(RulesError, match="скобок"):
        parse_groups({"groups": [{"name": "Кольцо №{1}", "patterns": ["^=D00-W1R"]}]})


def test_groups_by_cabinet() -> None:
    rules = parse_groups(
        {
            "groups": [
                {"name": "Датчики", "patterns": ["^=WB2"]},
                {"name": "Метео", "patterns": [{"number": "^=WB", "address": r"\+EXT"}]},
                {"name": "Оптика", "patterns": [{"address": "PATCH"}]},
                {"name": "DI", "patterns": ["^=W"], "fallback": True},
            ]
        }
    )

    def name(number: str, *cabinets: str) -> str | None:
        match = rules.classify(number, cabinets)
        return match.name if match else None

    assert name("=WB200", "=X00+W1") == "Датчики"
    assert name("=WB200", "=X00+W1", "=X00+EXT") == "Метео"  # номер вместе со шкафом — раньше номера
    assert name("=WB200", "=X00+A_PATCH") == "Датчики"  # номер — раньше шкафа
    assert name("=W1", "=X00+A_PATCH") == "Оптика"  # шкаф — раньше запасной группы
    assert name("=W1", "=X00+W1") == "DI"
    assert name("=K1") is None
    with pytest.raises(RulesError):
        parse_groups({"groups": [{"name": "A", "patterns": [{}]}]})


def test_journal_keeps_existing_inner_and_short_cables() -> None:
    journal, _ = build(
        [
            page(
                row("(=D00-W5)"),  # существующий
                row("(=D00-W6*)", "=X00+W1-B1", "=X00+W1-B2"),  # внутри шкафа
                row("(=D00-W7*)", length="1,5"),  # короткий
            )
        ],
        RULES,
    )
    assert journal is not None
    assert [(n, [c.number for c in cs]) for n, cs in journal.groups] == [
        ("Кабели ОПУ", ["=D00-W5", "=D00-W6*", "=D00-W7*"])
    ]


def test_unknown_number_inside_cabinet_is_grouped_without_warning() -> None:
    journal, issues = build(
        [
            page(
                row("(=XYZ-1*)", "=X00+W1-B4-P1", "=X00+W1-B41"),
                row("(=XYZ-2*)", "=X00+W1-A651.2", "=X00+W2-B41"),
            )
        ],
        RULES,
    )
    assert journal is not None
    assert [(n, [c.number for c in cs]) for n, cs in journal.groups] == [
        (OTHER_GROUP, ["=XYZ-1*", "=XYZ-2*"])
    ]
    assert [i.value for i in issues] == ["=XYZ-2* (=X00+W1-A651.2 → =X00+W2-B41)"]


def test_wop_cables_are_kept_without_warnings() -> None:
    numbers = ("(WOP100**)", "(=WOP101*)", "(=D00-WOP1)", "(=XYZ-1*)")
    journal, issues = build([page(*(row(number) for number in numbers))], RULES)
    assert journal is not None
    assert [c.number for c in journal.groups[0][1]] == ["WOP100**", "=WOP101*", "=D00-WOP1", "=XYZ-1*"]
    assert [i.value for i in without_wop(issues)] == ["=XYZ-1* (=X00+W1-X1 → =W00+N2-X1)"]


def test_cells_group_is_named_by_room() -> None:
    rules = parse_groups({"groups": [{"name": "КРУ", "patterns": ["-WCB"], "cells": True}]})
    journal, _ = build(
        [page(row("(=K102+S1-WCB1)", "=K102+S1-XR1", "=K10+U1-A1"), row("(=K103+S1-WCB1)", "=K103+S1-X1"))],
        rules,
    )
    assert journal is not None

    def groups(*cabinets: tuple[str, str]) -> tuple[list[tuple[str, int]], list[str]]:
        header = ["Присоединение", "Полное наименование в проекте PAS"]
        directory, _ = parse_directory({"Шкафы": [header, *map(list, cabinets)]})
        assert directory is not None
        named, issues = name_by_room(journal, rules, directory)
        return [(name, len(cables)) for name, cables in named.groups], [i.code for i in issues]

    relay = ("=K10+U1", "ОПУ. РЩ: Шкаф СВ-10кВ")
    # Ячеек в справочнике нет, но помещение ячеек в нём одно
    assert groups(relay, ("+D_Patch", "КРУН-10кВ: Оптический бокс")) == ([("КРУН-10кВ", 2)], [])
    # Помещений два: у каждой ячейки своё
    assert groups(("=K102+S1", "ЗРУ-10кВ: яч. 102"), ("=K103+S1", "КРУН-6кВ: яч. 103")) == (
        [("ЗРУ-10кВ", 1), ("КРУН-6кВ", 1)],
        [],
    )
    # В справочнике не указано — всегда КРУ, без предупреждения
    assert groups(relay) == ([("КРУ", 2)], [])
    # Ячеек кабеля нет, а помещений два — КРУ с предупреждением
    assert groups(("=K201+S1", "ЗРУ-10кВ: яч. 1"), ("=K301+S1", "КРУН-6кВ: яч. 2")) == (
        [("КРУ", 2)],
        ["kj.room", "kj.room"],
    )


def test_cell_room_in_cabinet_names() -> None:
    def name(address: str, *cabinets: tuple[str, str]) -> str:
        header = ["Присоединение", "Полное наименование в проекте PAS"]
        directory, _ = parse_directory({"Шкафы": [header, *map(list, cabinets)]})
        assert directory is not None
        return with_name(address, directory)

    other = ("=D00+W1", "ОПУ: Шкаф СМиУ")
    assert name("=K102+S1-X1", ("=K102+S1", "ЗРУ-10кВ: Шкаф Резерв")) == "ЗРУ-10кВ: Шкаф Резерв\n=K102+S1-X1"
    assert name("=K102+S1-X1", ("=K102+S1", "Шкаф Резерв")) == "КРУ: Шкаф Резерв\n=K102+S1-X1"
    assert name("=K102+S1-X1", ("=K102+S1", "Шкаф КРУН яч. 2")) == "Шкаф КРУН яч. 2\n=K102+S1-X1"
    assert name("=L05+Q1-X1", other) == "КРУ\n=L05+Q1-X1"
    assert name("=L05+Q1-X1", ("=L06+Q1", "КРУН-6кВ: Шкаф ТН")) == "КРУН-6кВ\n=L05+Q1-X1"
    assert name("=K10+U1-X1", other) == "=K10+U1-X1"  # секционный выключатель — в релейном щите
    assert name("=X00+W1-X1", other) == "=X00+W1-X1"
    assert name("Моё название\n=K102+S1", other) == "Моё название\n=K102+S1"


def test_note_starting_with_project_is_not_a_header() -> None:
    noted = [*row("(=D00-W1*)")[:-1], "Проект ТН"]
    assert [c.number for c in read_cables([page(noted, row("(=D00-W2*)"))])[0]] == ["=D00-W1*", "=D00-W2*"]
    single = PageTables(1, True, [[HEADER[0], row("(=D00-W1*)"), noted]])  # шапка в одну строку
    assert len(read_cables([single])[0]) == 2


def test_cable_without_number_warns() -> None:
    cables, issues = read_cables([page(row("(=D00-W1*)"), row(""), continuation("=X00+W1-X2"))])
    assert len(cables) == 1
    assert [(i.code, i.value) for i in issues] == [("kj.no_number", "NYCY: =X00+W1-X1 → =W00+N2-X1")]
