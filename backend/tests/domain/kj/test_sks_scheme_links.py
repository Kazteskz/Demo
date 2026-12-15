"""Справочник шкафов, шкафы кабелей, деление на схемы и пучки — на синтетических данных."""

from app.domain.tools.kj.sks_scheme.directory import MatchKind, code_key, parse_directory
from app.domain.tools.kj.sks_scheme.links import (
    Cable,
    analyze,
    autofixes,
    is_patch_link,
    issues,
    natural_key,
    node_code,
    with_name,
)
from app.domain.tools.kj.sks_scheme.report import build_report
from app.domain.tools.kj.sks_scheme.schemes import UNASSIGNED_NAME, parse_schemes

CABINETS = [
    ["№", "Помещение", "Присоединение", "Линия", "Экспликация"],
    [1, "ОПУ.ГЩУ", "=X00+W1", "", "Шкаф СМиУ SICAM PAS"],
    [2, "ОПУ.ГЩУ", "=X00+W2", "", "Шкаф СМиУ SICAM WINCC"],
    [3, "РЩ", "+В_Patch", "", "Оптическая коробка"],
    [4, "РЩ", "=D00+W1", "", "Шкаф центрального координатора №1"],
    [5, "ОПУ.ЛАЗ", "", "", "ЗССС"],
]
ROOMS = [["№", "Помещение", "Расшифровка", "ШИФР"], [1, "ОПУ.ЛАЗ", "ЛАЗ СДТУ", "=D00+LER"]]
RULES = parse_schemes(
    {
        "schemes": [
            {"name": "Оптика", "file": "Схема_Оптика", "brand": ["ОВК"], "cores": [r"FO\b"]},
            {"name": "Коммуникации", "file": "Схема_Коммуникации", "brand": ["LiYCY", "RJ45"]},
            {"name": "Медь", "file": "Схема_Медь", "brand": ["NYCY"]},
        ]
    }
)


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
        "sks.unassigned": "=HRS-03*: 509427",
    }
    assert [code for code, _, _ in autofixes(a)] == ["=X00+B_PATCH"]
    summary = build_report(a, None)[0]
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


def test_same_cabinet_and_short_cables_are_not_drawn() -> None:
    rules = parse_schemes({"schemes": [{"name": "Медь", "file": "Схема_Медь", "brand": ["NYCY"]}],
                           "short_cables": {"min": 1.5, "max": 2}})  # fmt: skip
    cables = [
        cable("=D00-WB200*", "=X00+W1-B4-P2", "=X00+W1-B41"),  # разные приборы, один шкаф
        Cable("=D00-W1*", "NYCY", "7x1,5", "=X00+W1-X1", "=X00+W2-X1", "", 1.5),
        Cable("=D00-W2*", "NYCY", "7x1,5", "=X00+W1-X1", "=X00+W2-X1", "", 2.0),
        Cable("=D00-W3*", "NYCY", "7x1,5", "=X00+W1-X1", "=X00+W2-X1", "", 2.5),
        Cable("=D00-W4*", "NYCY", "7x1,5", "=X00+W1-X1", "=X00+W2-X1", "", 1.0),
        Cable("=D00-W5*", "NYCY", "7x1,5", "=X00+W1-X1", "=X00+W2-X1", ""),  # длины нет
    ]
    a = analyze(cables, directory(), rules)
    assert [c.number for c, _ in a.intra] == ["=D00-WB200*"]
    assert [c.number for c in a.short] == ["=D00-W1*", "=D00-W2*"]
    assert [c.number for b in a.schemes[0].bundles for c in b.cables] == ["=D00-W3*", "=D00-W4*", "=D00-W5*"]
    sheets = {s.sheet: s for s in build_report(a, None)}
    assert sheets["Сводка"].rows[-1][1] == "сходится"
    assert [r[:2] for r in sheets["Короткие"].rows] == [("=D00-W1*", "1,5"), ("=D00-W2*", "2")]


def test_short_cables_off_without_rule() -> None:
    a = analyze([Cable("=D00-W1*", "NYCY", "7x1,5", "=X00+W1-X1", "=X00+W2-X1", "", 1.5)], directory(), RULES)
    assert a.short == [] and a.on_schemes() == 1


def test_with_name() -> None:
    d = directory()
    assert with_name("=X00+W1-X110", d) == "ОПУ.ГЩУ: Шкаф СМиУ SICAM PAS\n=X00+W1-X110"
    assert with_name("старое имя\n=X00+W1-X110", d) == "ОПУ.ГЩУ: Шкаф СМиУ SICAM PAS\n=X00+W1-X110"
    assert with_name("=D00+LER-X1", d) == "ОПУ.ЛАЗ: ЛАЗ СДТУ\n=D00+LER-X1"
    assert with_name("=X00+W9-X1", d) == "=X00+W9-X1"
    assert with_name("", d) == ""
    assert node_code(with_name("=X00+W1-X110", d)) == "=X00+W1"  # такой КЖ снова читается на входе


def test_new_format_object_column_and_unnamed_room_code() -> None:
    cabinets = [
        ["№", "Номер панели", "Помещение", "Присоединение", "Линия", "Объект"],
        [1, "-", "ОПУ", "+A1_Patch", "", "Оптическая коробка"],
        [2, "15P", "ОПУ. РЩ", "=E13+U1", "", "АТ-2"],
        [3, "15P", "ОПУ. РЩ", "=E13+U1", "", "АТ-2"],  # одинаковый повтор — без предупреждения
        [4, "-", "ОПУ. РЩ", "-", "", "УСПД"],  # заглушка вместо кода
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
    assert with_name("=E13+U1-X1", d) == "ОПУ. РЩ: АТ-2\n=E13+U1-X1"


def test_duplicate_with_other_data_is_warning_without_row_in_text() -> None:
    cabinets = [
        ["Помещение", "Присоединение", "Экспликация"],
        ["ОПУ", "=X00+W1", "А"],
        ["РЩ", "=X00+W1", "Б"],
    ]
    _, problems = parse_directory({"Шкафы": cabinets, "Помещения": ROOMS})
    assert [(p.code, p.row, p.value) for p in problems] == [("dir.duplicate", 3, "=X00+W1")]
    assert not any(ch.isdigit() for ch in problems[0].message)


def test_existing_patch_to_patch_is_drawn_without_status_warning() -> None:
    assert is_patch_link("=X00+A_PATCH-C1", "=X00+B_Patch-C1")
    assert not is_patch_link("=X00+A_PATCH-C1", "=X00+W1-X1")
    wop = cable("=D00-WOP1", "=X00+A_PATCH-C1", "=X00+B_PATCH-C1", note="Существующий кабель")
    a = analyze([wop], directory(), RULES)
    assert a.on_schemes() == 1 and a.status_mismatch == []
