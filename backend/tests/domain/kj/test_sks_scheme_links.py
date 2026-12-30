"""Справочник шкафов, шкафы кабелей, деление на схемы и пучки — на синтетических данных."""

import pytest

from app.domain.tools.kj.sks_scheme.directory import (
    Directory,
    DirectoryEntry,
    Match,
    MatchKind,
    code_key,
    parse_directory,
    split_codes,
)
from app.domain.tools.kj.sks_scheme.drawing import Polyline
from app.domain.tools.kj.sks_scheme.groups import parse_groups
from app.domain.tools.kj.sks_scheme.journal import JournalCable
from app.domain.tools.kj.sks_scheme.layout import build
from app.domain.tools.kj.sks_scheme.links import (
    Cable,
    analyze,
    autofixes,
    cabinet_title,
    issues,
    natural_key,
    node_code,
    with_name,
)
from app.domain.tools.kj.sks_scheme.report import build_report
from app.domain.tools.kj.sks_scheme.schemes import UNASSIGNED_NAME, parse_schemes
from app.domain.tools.kj.sks_scheme.sheet import from_journal, read_sheet

CABINETS = [
    ["№", "Помещение", "Присоединение", "Полное наименование \nв проекте PAS"],
    [1, "ОПУ", "=X00+W1", "ОПУ.ГЩУ: Шкаф СМиУ SICAM PAS"],
    [2, "ОПУ", "=X00+W2", "ОПУ.ГЩУ: Шкаф СМиУ SICAM WINCC"],
    [3, "РЩ", "+В_Patch", "РЩ: Оптическая коробка"],
    [4, "РЩ", "=D00+W1", "РЩ: Шкаф центрального координатора №1"],
    [5, "ОПУ.ЛАЗ", "", "ОПУ.ЛАЗ: ЗССС"],
]
ROOMS = [["№", "Помещение", "Расшифровка", ""], [1, "ОПУ.ЛАЗ", "ЛАЗ СДТУ", "=D00+LER"]]
RULES = parse_schemes(
    {
        "schemes": [
            {"name": "Оптика", "file": "Схема_Оптика", "brand": ["ОВК"], "cores": [r"FO\b"]},
            {"name": "Коммуникации", "file": "Схема_Коммуникации", "brand": ["LiYCY", "RJ45"]},
            {"name": "Медь", "file": "Схема_Медь", "brand": ["NYCY"]},
        ]
    }
)

GROUPS = parse_groups({"groups": [{"name": "ОПУ", "patterns": [r"^=D00-W\d+\*?$"]}]})


def directory():
    result, problems = parse_directory({"Шкафы": CABINETS, "Помещения": ROOMS})
    assert problems == [] and result is not None
    return result


def cable(
    number: str, source: str, target: str, brand: str = "NYCY", cores: str = "7x1,5", note: str = ""
) -> Cable:
    return Cable(number, brand, cores, source, target, note or "Вновь прокладываемый кабель")


def test_node_code() -> None:
    assert node_code("=H02A+U1-F601-CH1") == "=H02A+U1"
    assert node_code("=X00+A_PATCH-C4") == "=X00+A_PATCH"
    assert node_code("=СГП+RP50S A74-XN") == "=СГП+RP50S A74"
    assert node_code("РЩ: Шкаф СМиУ №1\n=D00+W1-X1") == "=D00+W1"
    assert node_code("") == ""


def test_code_key() -> None:
    assert code_key("+В_Patch") == code_key("+B_PATCH")
    assert code_key("=X00+B PATCH") == "=X00+B_PATCH"
    assert code_key("=B-014+U1") == code_key("=B_014+U1")


def test_split_codes() -> None:
    assert split_codes("=B00+228P (по SAS 2014)\n=B00+229P (по SAS 2007)") == ["=B00+228P", "=B00+229P"]
    assert split_codes("=B-023+U1 (фото)\n'=B023+U13 (по SAS 2014)") == ["=B-023+U1", "=B023+U13"]
    assert split_codes("=X00+B PATCH") == ["=X00+B PATCH"]
    assert split_codes("+A_Patch") == ["+A_Patch"]
    assert split_codes("-") == split_codes("") == []


def test_code_with_remark_and_shared_cell() -> None:
    cabinets = [
        ["Присоединение", "Полное наименование в проекте PAS"],
        ["=B00+228P (по SAS 2014)\n=B00+229P (по SAS 2007)", "ОПУ: Шкаф ПРМ №516"],
        ["=B00+228P (по SAS 2014)", "ОПУ: Шкаф ПРМ №692"],
        ["=B-014+U1", "ОПУ: Шкаф АТ-1"],
        ["=B00+239P", "ОПУ:"],
    ]
    d, problems = parse_directory({"Шкафы": cabinets, "Помещения": ROOMS})
    assert d is not None
    names = {c: m.entry.name for c in ("=B00+228P", "=B00+229P", "=B_014+U1") if (m := d.find(c))}
    # 228P — из строки, где этот код единственный; строка с двумя кодами — в предупреждении
    assert names == {"=B00+228P": "Шкаф ПРМ №692", "=B00+229P": "Шкаф ПРМ №516", "=B_014+U1": "Шкаф АТ-1"}
    assert [(p.code, p.row, p.value) for p in problems] == [("dir.duplicate", 2, "=B00+228P")]
    analysis = analyze([cable("=B00-W1*", "=B_014+U1-X1", "=B00+239P-X1", "КВВГ")], d, RULES)
    assert [(i.code, i.value) for i in issues(analysis) if i.column == "Шкаф"] == [
        ("sks.no_name", "=B00+239P")
    ]


def test_find_order_and_suffix_only_without_installation() -> None:
    d = directory()
    assert d.find("=X00+W1").kind is MatchKind.CABINETS  # pyright: ignore[reportOptionalMemberAccess]
    assert d.find("=D00+LER").kind is MatchKind.ROOMS  # pyright: ignore[reportOptionalMemberAccess]
    match = d.find("=X00+B_PATCH")
    assert match is not None and match.kind is MatchKind.SUFFIX and match.entry.code == "+В_Patch"
    # «=D00+W1» есть, но с установкой: «=Y00+W1» с ним не совпадает
    assert d.find("=Y00+W1") is None


def test_directory_without_cabinets_sheet_is_error() -> None:
    result, problems = parse_directory({"Лист1": []})
    assert result is None and [p.code for p in problems] == ["dir.no_sheet"]


def test_analyze_intra_bundles_and_balance() -> None:
    cables = [
        cable("=D00-WE1.6*", "=X00+W1-B1", "=X00+W2-A6", "STP Cord RJ45"),
        cable(
            "=D00-WE1.5*", "=X00+W2-A5", "=X00+W1-B1", "STP Cord RJ45"
        ),  # обратное направление — тот же пучок
        cable("=D00-WE1.10*", "=X00+W1-B1", "=X00+W2-A6", "STP Cord RJ45"),
        cable("=D00-W351*", "=X00+W2-X211", "=X00+W1-F231"),
        cable("=D00-PS10*", "=X00+W1-X220", "=X00+W1-SAC1"),
        cable("=D00-PS32*", "", "=X00+W3-SAC2"),
        cable("=D00-W1R01*", "=X00+B_PATCH-C4", "=H02A+U1-F601-CH1", "ОВК-Б-нг(А)-HF-2Г LC-ST", "2xFO"),
        cable("=HRS-03*", "=X00+W1-X2", "=X00+W2-B01", "509427", "8x0,25"),
    ]
    a = analyze(cables, directory(), RULES)
    assert [s.name for s in a.schemes] == ["Оптика", "Коммуникации", "Медь", UNASSIGNED_NAME]
    comm = a.schemes[1]
    [bundle] = comm.bundles
    assert [c.number for c in bundle.cables] == ["=D00-WE1.5*", "=D00-WE1.6*", "=D00-WE1.10*"]
    assert [c.number for c, _ in a.intra] == ["=D00-PS10*"]
    assert [c.number for c in a.no_endpoint] == ["=D00-PS32*"]
    assert [c.number for c in a.unassigned] == ["=HRS-03*"]
    assert a.on_schemes() + len(a.intra) + len(a.no_endpoint) == a.total
    assert {i.code: i.value for i in issues(a)} == {
        "sks.unknown_node": "=H02A+U1",
        "sks.no_endpoint": "=D00-PS32* (? → =X00+W3-SAC2)",
        "sks.unassigned": "=HRS-03*: 509427",
    }
    assert [code for code, _, _ in autofixes(a)] == ["=X00+B_PATCH"]
    summary = build_report(a)[0]
    assert summary.rows[-1] == ("Баланс кабелей", "сходится")


def test_status_mismatch() -> None:
    a = analyze(
        [cable("=D00-W1*", "=X00+W1-X1", "=X00+W2-X1", note="Существующий кабель")], directory(), RULES
    )
    assert [i.code for i in issues(a)] == ["sks.status"]


def test_natural_key() -> None:
    assert sorted(["=D00-WE10*", "=D00-WE2*", "=D00-WE1.10*", "=D00-WE1.9*"], key=natural_key) == [
        "=D00-WE1.9*",
        "=D00-WE1.10*",
        "=D00-WE2*",
        "=D00-WE10*",
    ]


def test_only_cables_inside_cabinet_are_not_drawn() -> None:
    cables = [
        cable("=D00-WB200*", "=X00+W1-B4-P2", "=X00+W1-B41"),  # разные приборы, один шкаф
        cable("=D00-W1*", "=X00+W1-X1", "=X00+W2-X1"),
        cable("=X9", "=X00+W1-X1", "=X00+W2-X1", "неизвестная марка", "?"),
    ]
    a = analyze(cables, directory(), RULES)
    assert [c.number for c, _ in a.intra] == ["=D00-WB200*"]
    drawn = [c.number for s in a.schemes for b in s.bundles for c in b.cables]
    assert drawn == ["=D00-W1*", "=X9"]  # марка не распознана — кабель всё равно на схеме


def test_scheme_by_number_and_cabinet() -> None:
    rules = parse_schemes(
        {
            "schemes": [
                {"name": "Оптика", "file": "О", "number": [r"-W8\d\d$"], "address": ["PATCH"]},
                {"name": "Медь", "file": "М", "brand": ["NYCY"]},
            ]
        }
    )
    cables = [
        cable("=D00-W1", "=X00+W1-X1", "=X00+С_Patch-C1"),  # «С» кириллицей
        cable("=D00-W2", "=X00+W1-PATCH", "=X00+W2-X1"),  # PATCH в приборе, а не в шкафу
        cable("=E05-W801", "=X00+W1-X1", "=X00+W2-X1"),
    ]
    a = analyze(cables, directory(), rules)
    assert {s.name: sorted(c.number for b in s.bundles for c in b.cables) for s in a.schemes} == {
        "Оптика": ["=D00-W1", "=E05-W801"],
        "Медь": ["=D00-W2"],
    }


def test_with_name() -> None:
    d = directory()
    assert with_name("=X00+W1-X110", d) == "ОПУ.ГЩУ: Шкаф СМиУ SICAM PAS\n=X00+W1-X110"
    assert with_name("старое имя\n=X00+W1-X110", d) == "ОПУ.ГЩУ: Шкаф СМиУ SICAM PAS\n=X00+W1-X110"
    assert with_name("=D00+LER-X1", d) == "ОПУ.ЛАЗ: ЛАЗ СДТУ\n=D00+LER-X1"
    assert with_name("=X00+W9-X1", d) == "=X00+W9-X1"
    assert with_name("", d) == ""
    assert node_code(with_name("=X00+W1-X110", d)) == "=X00+W1"  # такой КЖ снова читается на входе


@pytest.mark.parametrize(
    ("name", "title"),
    [
        ("Л-Кулан", "Шкаф Л-Кулан"),
        ("ЩПТ ЗУ-1", "Шкаф ЩПТ ЗУ-1"),
        ("Шкaф yчeтa", "Шкaф yчeтa"),  # латинские «a», «y», «e»
        ("Распред. шкаф ЩПТ", "Распред. шкаф ЩПТ"),
        ("Kpocc-пaнeль", "Kpocc-пaнeль"),
        ("Панель учета 220кВ", "Панель учета 220кВ"),
        ("Оптическая коробка", "Оптическая коробка"),
        ("Комната персонала РЗА", "Комната персонала РЗА"),
        ("Метеостанция", "Метеостанция"),
        ("", ""),
    ],
)
def test_cabinet_title(name: str, title: str) -> None:
    entry = DirectoryEntry("=H10A+U1", "РЩ", name, "Шкафы", 2)
    assert cabinet_title(Match(entry, MatchKind.CABINETS)) == title


def test_stub_codes_repeats_and_unnamed_room_code() -> None:
    cabinets = [
        ["№", "Присоединение", "Полное наименование в проекте PAS"],
        [1, "+A1_Patch", "ОПУ: Оптическая коробка"],
        [2, "=E13+U1", "ОПУ. РЩ: АТ-2"],
        [3, "=E13+U1", "ОПУ. РЩ: АТ-2"],  # одинаковый повтор — без предупреждения
        [4, "-", "ОПУ. РЩ: УСПД"],  # заглушка вместо кода
    ]
    rooms = [
        ["№", "Помещение", "Расшифровка", "Табличка", ""],
        [1, "ОПУ", "Общеподстанционный пункт управления", "", ""],
        [3, "ОПУ. СДТУ", "Комната СДТУ", "СДТУ", "=D00+LER"],
    ]
    d, problems = parse_directory({"Шкафы": cabinets, "Помещения": rooms})
    assert problems == [] and d is not None
    assert len(d.cabinets) == 2
    e13 = d.find("=E13+U1")
    assert e13 is not None and (e13.entry.room, e13.entry.name) == ("ОПУ. РЩ", "АТ-2")
    ler = d.find("=D00+LER")
    assert ler is not None and ler.kind is MatchKind.ROOMS and ler.entry.room == "ОПУ. СДТУ"
    assert with_name("=E13+U1-X1", d) == "ОПУ. РЩ: Шкаф АТ-2\n=E13+U1-X1"


def test_duplicate_with_other_data_is_warning_without_row_in_text() -> None:
    cabinets = [
        ["Присоединение", "Полное наименование в проекте PAS"],
        ["=X00+W1", "ОПУ: А"],
        ["=X00+W1", "РЩ: Б"],
    ]
    _, problems = parse_directory({"Шкафы": cabinets, "Помещения": ROOMS})
    assert [(p.code, p.row, p.value) for p in problems] == [("dir.duplicate", 3, "=X00+W1")]
    assert not any(ch.isdigit() for ch in problems[0].message)


def test_existing_are_drawn_and_dismantled_are_not() -> None:
    cables = [
        cable("=D00-WDB100*", "=X00+W1-X1", "=X00+W2-X1", "LiYCY"),
        cable("=D00-WDB101", "=X00+W1-X1", "=X00+W2-X1", "LiYCY", note="Существующий кабель"),
        cable("=D00-WDB102", "=X00+W1-X1", "=X00+W2-X1", "LiYCY", note="Демонтируемый кабель"),
        cable("=D00-WDB103", "=X00+W1-X1", "=X00+W2-X1", "LiYCY"),  # без «*», а примечание «Вновь»
    ]
    a = analyze(cables, directory(), RULES)
    [bundle] = a.schemes[0].bundles
    assert [c.number for c in bundle.cables] == ["=D00-WDB100*", "=D00-WDB101", "=D00-WDB103"]
    assert (a.total, a.existing, [c.number for c in a.dismantled]) == (4, 3, ["=D00-WDB102"])
    assert [(i.code, i.value) for i in issues(a)] == [("sks.status", "=D00-WDB103")]
    assert build_report(a)[0].rows[-1] == ("Баланс кабелей", "сходится")
    drawing = build(a.schemes[0], a.nodes)
    layers = [e.layer for e in drawing.entities if isinstance(e, Polyline)]
    assert (layers.count("CABLES_NEW"), layers.count("CABLES_EXIST")) == (1, 2)


def test_sheet_takes_all_cables() -> None:
    header = ["Номер кабеля", "Тип кабеля", "Жильность X Сечение", "Откуда", "Куда", "Примечание"]
    ends = ["LiYCY", "2x1", "=X00+W1-X1", "=X00+W2-X1"]
    rows = [
        header,
        ["Сеть DIGSI", "", "", "", "", ""],
        ["=D00-W1*", *ends, "Вновь"],
        ["=D00-W2", *ends, "Существующий"],
    ]
    journal, problems = read_sheet(rows, "КЖ", GROUPS)
    assert problems == [] and journal is not None
    assert [(n, [c.number for c in cs]) for n, cs in journal.groups] == [("ОПУ", ["=D00-W1*", "=D00-W2"])]
    _, problems = read_sheet([header, ["=D00-W2", *ends, "Демонтируемый кабель"]], "КЖ", GROUPS)
    assert [i.code for i in problems] == ["sks.no_cables"]


def test_sheet_converted_from_pdf() -> None:
    """Шапка с латинскими двойниками букв в две строки: читаются и длины, и примечание."""
    rows = [
        ["№ кабеля", "Tип кaбeля", "Жильнocть X Ceчeниe", "Koл-вo иcп. жил", "Откуда", "Куда", "Длинa (м)",
         "", "Пpимeчaниe"],
        ["", "", "", "", "", "", "Пpoeктнaя", "Дeйcтвит.", ""],
        ["(=D00-W1*)", "NYCY", "7x1,5", "4", "=X00+W1-X1", "=X00+W2-X1", 20.0, 21.5, "Вновь"],
        ["", "", "x", "", "=X00+W1-X2", "", "", "", ""],
        ["(=D00-W1*)", "NYCY", "7x1,5", "4", "=X00+W1-X1", "=X00+W2-X1", "-", "", "Вновь"],
    ]  # fmt: skip
    journal, problems = read_sheet(rows, "Sheet1", GROUPS)
    assert journal is not None
    first, second = journal.groups[0][1]
    assert (first.number, first.used, first.length, first.fact, first.note) == (
        "=D00-W1*",
        "4",
        20,
        21.5,
        "Вновь",
    )
    assert second.length == "-"
    assert [(i.code, i.row, i.value) for i in problems] == [
        ("sks.length", 5, "-"),
        ("kj.duplicate", None, "=D00-W1*"),
    ]


def test_sheet_keeps_units_from_file() -> None:
    """Единица из файла сохраняется, «Прочие кабели» и пустая — определяются по правилам."""
    header = ["Монт. единица", "Номер кабеля", "Тип кабеля", "Жильность", "Откуда", "Куда"]
    ends = ["NYCY", "2x1", "=X00+W1-X1", "=X00+W2-X1"]
    rows = [
        header,
        ["", "=D00-W1*", *ends],
        ["Моя группа", "=D00-W2*", *ends],
        ["", "=D00-W3*", *ends],
        ["Прочие кабели", "=D00-W4*", *ends],
        ["", "=XYZ-5*", *ends],
    ]
    journal, problems = read_sheet(rows, "КЖ", GROUPS)
    assert journal is not None
    assert [(n, [c.number for c in cs]) for n, cs in journal.groups] == [
        ("Моя группа", ["=D00-W2*", "=D00-W3*"]),
        ("ОПУ", ["=D00-W1*", "=D00-W4*"]),
        ("Прочие кабели", ["=XYZ-5*"]),
    ]
    assert [i.code for i in problems] == ["kj.group"]


def test_full_name_gives_room_and_name() -> None:
    """Столбец «Помещение» не читается; лист «Помещения» необязательный."""
    cabinets = [
        ["Присоединение", "Полное наименование\nв проекте PAS", "Помещение"],
        ["=K101+S1", "КРУ: Шкаф СВ-10", "КРУ-10кВ"],
        ["=K103+S1", "Шкаф без помещения", "ОПУ"],
    ]
    d, problems = parse_directory({"Шкафы": cabinets})
    assert problems == [] and d is not None
    assert [(e.room, e.name) for e in d.cabinets.values()] == [
        ("КРУ", "Шкаф СВ-10"),
        ("", "Шкаф без помещения"),
    ]


@pytest.mark.parametrize("name", ["Экспликация", "Объект"])
def test_old_directory_formats_are_rejected(name: str) -> None:
    d, problems = parse_directory({"Шкафы": [["Помещение", "Присоединение", name], ["ОПУ", "=X00+W1", "А"]]})
    assert d is None
    assert [(i.code, i.severity) for i in problems] == [("table.missing_column", "error")]
    assert "«Полное наименование в проекте PAS»" in problems[0].message


def test_patch_is_uppercase_on_scheme_and_in_journal() -> None:
    found = from_journal(
        JournalCable("=D00-W1*", "Patch Cord", "", "", "=X00+W1-X1", "=X00+A_Patch-C1", 1, None, "")
    )
    assert (found.brand, found.target) == ("Patch Cord", "=X00+A_PATCH-C1")
    assert with_name("=X00+A_Patch-C1", Directory()) == "=X00+A_PATCH-C1"


def test_sheet_second_link_in_continuation() -> None:
    header = ["Монт. единица", "Номер кабеля", "Тип кабеля", "Жильность", "Откуда", "Куда"]
    rows = [
        header,
        ["Сеть", "(=D00-WB100*)", "LiYCY", "2x0,34", "=X00+W1-B3", "=X00+W1-B31"],
        ["", "", "", "x", "=X00+W4-A700", "=D40+U1-P1"],
    ]
    journal, problems = read_sheet(rows, "КЖ", GROUPS)
    assert journal is not None
    assert [(n, [c.target for c in cs]) for n, cs in journal.groups] == [
        ("Сеть", ["=X00+W1-B31", "=D40+U1-P1"])
    ]
    assert [i.code for i in problems] == ["kj.second_link"]


def test_natural_key_with_superscript() -> None:
    assert natural_key("²") == ("²",)  # для isdigit это цифра, а для int — нет


def test_cable_without_cabinet_is_reported() -> None:
    cables = [cable("=D00-W1*", "=X00+W1-X1", ""), cable("=D00-W2*", "=X00+W1-X1", "=X00+W2-X1")]
    analysis = analyze(cables, directory(), RULES)
    found = [i for i in issues(analysis) if i.code == "sks.no_endpoint"]
    assert [i.value for i in found] == ["=D00-W1* (=X00+W1-X1 → ?)"]
    [listed] = [s for s in build_report(analysis) if s.sheet == "Без шкафа"]
    assert [r[0] for r in listed.rows] == ["=D00-W1*"]


def test_sheet_title_above_header_is_not_a_column() -> None:
    header = ["Номер кабеля", "Тип кабеля", "Жильность", "Откуда", "Куда", "Длина (м)", "Примечание"]
    ends = ["=X00+W1-X1", "=X00+W2-X1"]
    rows = [
        ["Проект ПС Боран"],
        header,
        ["=D00-W1*", "NYCY", "x", *ends, 20, "Вновь"],
        ["", "NYCY", "7x1,5", *ends, 30, ""],
    ]
    journal, problems = read_sheet(rows, "КЖ", GROUPS)
    assert journal is not None
    [(_, [found])] = journal.groups
    assert (found.length, found.cores) == (20, "")
    assert [(i.code, i.row) for i in problems] == [("kj.no_number", 4)]
