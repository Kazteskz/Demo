"""«Мастер сигналов»: раскладка по листам, клеммы, питание шкафов и чтение проверенной таблицы."""

import pytest

from app.core.issues import Severity
from app.domain.tools.kj.dismantling.page import build_page
from app.domain.tools.signals.sas_signals.model import Channel, Kind
from app.domain.tools.signals.sas_signals.transfer import (
    Stay,
    mark_by_form,
    mark_staying,
    mark_stop_words,
    parse_stop_words,
)
from app.domain.tools.signals.signal_master.cabinets import OLD, CabinetMap, cabinet_issues, read_cabinets
from app.domain.tools.signals.signal_master.cables import lay_cables, parse_cable
from app.domain.tools.signals.signal_master.plan import (
    Plan,
    Settings,
    SettingsError,
    SlotType,
    build_plan,
    parse_modules,
    parse_page,
)
from app.domain.tools.signals.signal_master.report import build_book
from app.domain.tools.signals.signal_master.source import Signal, read_source


def _signals(*cabinets: str, power: tuple[str, ...] = ("-X9:1",)) -> list[Signal]:
    """По сигналу на каждый код шкафа, провода — по порядку."""
    return [
        Signal(
            i, f"Сигнал {i}", cabinet, "", "-X1", str(i), power, str(100 + i), "-A404", "E0.0", "", "стр. 1"
        )
        for i, cabinet in enumerate(cabinets, start=2)
    ]


def _settings(modules: str = "-A301.9", whole: bool = False) -> Settings:
    """Начало с листа 33 и клеммы -X1:1."""
    return Settings(*parse_page("=X00+W1/33"), parse_modules(modules), whole=whole)


def _codes(plan: Plan) -> list[str]:
    """Коды предупреждений раскладки."""
    return [i.code.removeprefix("signal_master.") for i in plan.issues]


def test_cabinets_go_together_and_get_power_once() -> None:
    signals = _signals("=A+1", "=B+1", "=A+1", *["=B+1"] * 8)
    plan = build_plan(signals, CabinetMap(), _settings())
    placed = [s for s in plan.slots if s.signal]
    assert [s.cabinet.code for s in placed if s.cabinet] == ["=A+1"] * 2 + ["=B+1"] * 9
    assert len(plan.slots) == 16 and [s.type for s in plan.slots[11:]] == [SlotType.RESERVE] * 5
    starts = {s.cabinet.code: s for s in placed if s.cabinet and s.type is SlotType.NEW_CABINET}
    assert {code: (s.index, s.power_terminal) for code, s in starts.items()} == {
        "=A+1": (1, 1),
        "=B+1": (3, 2),
    }
    assert starts["=A+1"].field_power == ("-X9", "1")
    ninth = plan.slots[8]  # шкаф продолжается на следующем листе без второго отвода
    assert (ninth.page, ninth.byte, ninth.index, ninth.terminal) == ("=X00+W1/34", 2, 1, "1.09")
    assert ninth.type is SlotType.CONTINUE


def test_whole_cabinet_starts_on_new_page() -> None:
    signals = _signals(*["=A+1"] * 6, *["=B+1"] * 3)
    plan = build_plan(signals, CabinetMap(), _settings(whole=True))
    assert [bool(s.signal) for s in plan.slots] == [True] * 6 + [False] * 2 + [True] * 3 + [False] * 5
    dense = build_plan(signals, CabinetMap(), _settings())
    assert [bool(s.signal) for s in dense.slots] == [True] * 9 + [False] * 7


def test_terminals_restart_on_another_rack() -> None:
    signals = _signals(*["=A+1"] * 33)
    plan = build_plan(signals, CabinetMap(), _settings("-A301.11 1.33, -A302.7 2.17"))
    assert [plan.slots[i].terminal for i in (0, 15, 16, 32)] == ["1.33", "1.48", "2.17", "2.33"]
    assert plan.slots[32].module == "-A302.8" and _codes(plan) == ["extra_module"]
    default = build_plan(signals[:17], CabinetMap(), _settings("-A301.9, -A302.6"))
    assert default.slots[16].terminal == "2.01"
    clash = build_plan(signals[:17], CabinetMap(), _settings("-A301.9, -A301.10 1.16"))
    assert _codes(clash) == ["same_x300"]


def test_missing_and_ambiguous_power_is_reported() -> None:
    assert _codes(build_plan(_signals("=A+1", power=()), CabinetMap(), _settings())) == ["no_power"]
    several = build_plan(_signals("=A+1", power=("-X16:", "-X10:1", "-X10:17")), CabinetMap(), _settings())
    assert _codes(several) == ["many_powers"] and several.slots[0].field_power == ("-X10", "1")


def test_signal_without_cabinet_is_last() -> None:
    plan = build_plan(_signals("", "=A+1"), CabinetMap(), _settings())
    assert [s.signal.row for s in plan.slots if s.signal] == [3, 2]
    assert plan.slots[1].type is SlotType.CONTINUE and plan.slots[1].power_terminal is None


@pytest.mark.parametrize("text", ["", "A301", "-A301.9; что-то", "-A301.9, -A301.9"])
def test_wrong_modules(text: str) -> None:
    with pytest.raises(SettingsError):
        parse_modules(text)


def test_wrong_page() -> None:
    assert parse_page("=Х00+W1/33") == ("=X00+W1", 33)  # буква «Х» кириллицей
    with pytest.raises(SettingsError):
        parse_page("33")


def test_cabinet_mapping() -> None:
    header = [OLD, "Код в PAS", "Помещение", "Полное наименование в PAS"]
    rows = [
        header,
        ["=K104+U1", "=K04+Q1", "", "КРУ-10кВ: яч. №4 ТСН-1 =K04+Q1"],
        ["=W00+N1", "", "", "ВПИСАТЬ НАЗВАНИЕ"],
        ["=E40+S0", "", "", "ОРУ-110: Шкaф TH-110кВ"],  # «a», «TH» латиницей
        ["=K104+U1", "=K05+Q1", "", ""],
    ]
    cabinets, issues = read_cabinets({"Соответствие_шкафов": rows})
    assert cabinets is not None
    assert {i.code for i in issues} == {"signal_master.no_name", "signal_master.duplicate"}
    renamed = cabinets.find("=К104+U1", "Яч. №104")  # «К» кириллицей
    assert (renamed.code, renamed.name) == ("=K04+Q1", "КРУ-10кВ: яч. №4 ТСН-1")
    assert cabinets.find("=W00+N1", "ЩПТ ЗУ-1").name == "ЩПТ ЗУ-1"
    assert cabinets.find("=E40+S0", "").name == "ОРУ-110: Шкаф ТН-110кВ"
    unknown = cabinets.find("=E40+U1", "ТН")
    assert (unknown.code, unknown.name, unknown.known) == ("=E40+U1", "ТН", False)
    assert [i.value for i in cabinet_issues(_signals("=K104+U1", "=E40+U1", "=E40+U1"), cabinets)] == [
        "=E40+U1"
    ]
    assert read_cabinets({"Лист1": [["№"]]})[0] is None


HEADER = [
    "Проверить", "Что проверить", "Переносить", "Почему не переносится", "Сигнал", "Полевой шкаф",
    "Наименование шкафа", "Ряд зажимов", "Клемма", "Клемма питания", "Провод", "Контроллер", "Вход", "Реле",
    "Лист проекта",
]  # fmt: skip


def _line(check: str, move: str, text: str, pin: object, wire: str = "101") -> list[object]:
    """Строка листа «Сигналы» шкафа =W00+N1."""
    return [
        check,
        "",
        move,
        "",
        text,
        "=W00+N1",
        "ЩПТ",
        "-X1",
        pin,
        "-X13:1",
        wire,
        "=D00+W2-A404",
        "E0.0",
        "",
        "",
    ]


def test_checked_table_is_read() -> None:
    sheets = {
        "Сигналы": [
            HEADER,
            _line("НЕТ", "ДА", "ОТКЛ F1", 23.0),
            _line("ДА", "да", "ОТКЛ Q2", "?"),
            _line("НЕТ", "ДА", "", "4", wire=""),
            _line("НЕТ", "ДА", "ОТКЛ Q3", "?"),
            _line("НЕТ", "НЕТ", "Неисправность OLM", "5"),
            ["НЕТ", "", "ДА"],
        ],
        "Исключённые входы": [
            ["Контроллер", "Вход", "Причина", "Лист проекта"],
            ["-A404", "E0.1", "Резерв: …", ""],
        ],
        "Сводка": [["Контроллер", "Всего входов"], ["Итого", 7.0]],
    }
    source, issues = read_source(sheets)
    assert source is not None and (len(source.signals), len(source.kept), len(source.spare)) == (4, 1, 1)
    assert source.signals[0].pin == "23" and not source.signals[0].doubt
    assert source.signals[3].pin == "?" and not source.signals[3].doubt  # «?» — без предупреждения
    codes = [i.code.removeprefix("signal_master.") for i in issues]
    assert codes == ["unchecked", "no_text", "no_wire", "balance"]
    book = build_book(source, CabinetMap(), build_plan(source.signals, CabinetMap(), _settings()))
    assert all(len(row) == len(sheet.columns) for sheet in book for row in sheet.rows)


def test_wrong_answer_and_foreign_book() -> None:
    source, issues = read_source({"Сигналы": [HEADER, _line("НЕТ", "?", "ОТКЛ F1", "2")]})
    assert source is None and issues[0].severity is Severity.ERROR and issues[0].row == 2
    assert read_source({"Лист1": []})[0] is None
    assert read_source({"Сигналы": [HEADER, _line("НЕТ", "НЕТ", "ОТКЛ F1", "2")]})[1][0].code.endswith(
        "empty"
    )


def test_staying_signals_are_proposed() -> None:
    def channel(module: str, model: str, text: str, cabinet: str) -> Channel:
        page = build_page(1, 100, 100, [], [])
        return Channel(page, module, model, "E0.0", text=text, cabinet=cabinet, kind=Kind.SIGNAL)

    old = "6MD1021-0AA00"
    channels = [
        channel("=D00+W2-A404", old, "ОТКЛ 2SF3 ШУ2 SAS п. №3", "=W00+N2"),
        channel("=D00+W2-A404", old, "Потеря питания", "=D00+W2"),
        channel("=D00+W2-A404", old, "Неисправность OSM -A633", "=D00+W3"),
        channel("=D00+W12-A102", "DI-8113", "QF1 ОТКЛ", "=W00+NIII"),
    ]
    mark_staying(channels)
    mark_stop_words(channels, parse_stop_words("osm, -A611; ,"))
    assert [c.stay for c in channels] == ["", Stay.INTERNAL, Stay.STOP_WORD, Stay.ON_A8000]
    # фраза — только слова подряд и целиком; другой список снимает прежнюю отметку, но не остальные причины
    mark_stop_words(channels, parse_stop_words("ШУ2 SAS\nSF3 SAS, OS"))
    assert [c.stay for c in channels] == [Stay.STOP_WORD, Stay.INTERNAL, "", Stay.ON_A8000]
    mark_stop_words(channels, parse_stop_words(""))
    assert [c.stay for c in channels] == ["", Stay.INTERNAL, "", Stay.ON_A8000]
    mark_by_form(channels, "", "+n2; =D00+W12")
    assert [c.stay for c in channels] == [Stay.CABINET, Stay.INTERNAL, "", Stay.ON_A8000]
    mark_by_form(channels, "", "=D00+W1")  # код с «=» — целиком: =D00+W12 и =D00+W2 не затронуты
    assert Stay.CABINET not in [c.stay for c in channels]
    mark_by_form(channels, "OSM", "")
    assert [c.stay for c in channels] == ["", Stay.INTERNAL, Stay.STOP_WORD, Stay.ON_A8000]


def test_full_rack_continues_on_next_one() -> None:
    plan = build_plan(_signals(*["=A+1"] * 40), CabinetMap(), _settings("-A301.11, -A302.5"))
    assert [plan.slots[i].module for i in (0, 16, 32)] == ["-A301.11", "-A302.5", "-A302.6"]
    plan = build_plan(_signals(*["=A+1"] * 17), CabinetMap(), _settings("-A301.11"))
    assert (plan.slots[16].module, plan.slots[16].terminal) == ("-A302.5", "2.01")
    assert _codes(plan) == ["extra_module"]


def test_cables_have_reserve_and_rising_numbers() -> None:
    signals = _signals(*["=A+1"] * 19, *["=B+1"] * 5, *["=C+1"] * 25, "")
    slots = build_plan(signals, CabinetMap(), _settings("-A301.9, -A301.10, -A301.11, -A302.5")).slots
    laid = lay_cables(slots, "(=D00-W212*)", "1,5")
    cables = {s.cable.number: s.cable for s in laid if s.cable}
    # занято 20 → 24; 6 → 7; 26 жил в один кабель с запасом не помещаются
    assert [(c.number, c.type, c.used) for c in cables.values()] == [
        ("=D00-W212*", "NYCY (24x1,5)", 20),
        ("=D00-W213*", "NYCY (7x1,5)", 6),
        ("=D00-W214*", "NYCY (24x1,5)", 21),
        ("=D00-W215*", "NYCY (7x1,5)", 5),
    ]
    assert [(s.power_core, s.core) for s in laid[:3]] == [(1, 2), (None, 3), (None, 4)]
    for number, cable in cables.items():
        rows = [s for s in laid if s.cable and s.cable.number == number]
        assert sorted(c for s in rows for c in (s.power_core, s.core) if c) == [*range(1, cable.used + 1)]
    assert [s.cable for s in laid if s.signal and not s.signal.cabinet] == [None]


def test_wrong_cable_number() -> None:
    assert parse_cable("=D00-W212") == ("=D00-W", 212)
    with pytest.raises(SettingsError):
        parse_cable("W")
