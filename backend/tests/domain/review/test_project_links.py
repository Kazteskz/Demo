"""Сверки между листами тома (спецификации, клеммы, шкафы, кабели) на данных, собранных вручную."""

from dataclasses import replace
from itertools import pairwise

from app.domain.tools.kj.sks_scheme.journal import JournalCable
from app.domain.tools.review.project_check.cabinets import check_addresses, check_captions, check_numbering
from app.domain.tools.review.project_check.cables import check_cables
from app.domain.tools.review.project_check.devices import read_spec, split_refs
from app.domain.tools.review.project_check.equipment import check_equipment
from app.domain.tools.review.project_check.model import Finding, Level
from app.domain.tools.review.project_check.page import Line, Page, Text
from app.domain.tools.review.project_check.terminals import (
    check_strip_cables,
    check_terminals,
    read_terminals,
)

EDGES = [90, 115, 540, 690, 830, 1060, 1120]
HEADS = ["№ п/п", "Наименование", "Номер заказа", "Завод-изготовитель", "Обозначение по схеме", "К-во"]


def text(value: str, x: float, y: float) -> Text:
    return Text(value, x, x + len(value) * 5, y, y + 10)


def turned(value: str, x: float, y: float, size: float = 8) -> Text:
    return Text(value, x, x + size, y, y + len(value) * 5, vertical=True)


def page(number: int, *texts: Text, lines: list[Line] | None = None) -> Page:
    """Лист «=X00+W1/<номер>» с малым штампом."""
    stamp = [
        text("=X00", 1153, 789),
        text("+W1", 1148, 804),
        text("Лист", 1154, 815),
        Text(str(number), 1160, 1165, 822, 832),
    ]
    return Page(number, 1191, 843, [*stamp, *texts], lines or [])


def spec(number: int, *rows: tuple[str, str, str, str]) -> Page:
    """«Ведомость оборудования»: строки (наименование, номер заказа, обозначение, количество)."""
    table = [HEADS, *(["1", name, order, "Siemens", tag, count] for name, order, tag, count in rows)]
    texts = [
        text(value, x + 2, 50 + 34 * i)
        for i, row in enumerate(table)
        for x, value in zip(EDGES, row, strict=False)
    ]
    bottom = 40 + 34 * len(table)
    lines = [Line(90, 1120, 40 + 34 * i, 40 + 34 * i) for i in range(len(table) + 1)]
    lines += [Line(x, x, 40, bottom) for x in EDGES]
    return page(number, text("Ведомость оборудования", 500, 20), *texts, lines=lines)


def cable(number: str, source: str, target: str, brand: str = "NYCY", cores: str = "4x1,5") -> JournalCable:
    return JournalCable(number, brand, cores, "2", source, target, 5.0, None, "")


def values(findings: list[Finding], rule: str) -> list[str]:
    return [item.value for item in findings if item.rule == rule]


def test_refs() -> None:
    assert split_refs("-A55;-A72") == ("-A55", "-A72")
    assert split_refs("-F601...-F603; -K1 /71.6") == ("-F601", "-F602", "-F603", "-K1")


def test_spec_rows() -> None:
    row = read_spec([spec(1, ("Модуль AI-8320", "6MF2832-0AA00", "-A302.6 /71.6", "1"))])[0]
    assert (row.cabinet, row.tags, row.order, row.quantity) == ("=X00+W1", ("-A302.6",), "6MF2832-0AA00", 1)


def test_type_differs_from_scheme() -> None:
    sheets = [
        spec(1, ("Модуль AI-8320", "6MF2832-0AA00", "-A302.6", "1"), ("Реле", "3RQ2 118-1AM00", "-K1", "1")),
        page(2, text("-A302.6", 100, 100), text("6MF2811-3AA00", 100, 125)),
        # Запись без дефиса и пробела — тот же артикул
        page(3, text("-K1", 100, 100), text("3RQ2118-1AM00", 100, 120)),
    ]
    found = check_equipment(sheets)
    assert values(found, "Спецификация/тип") == ["-A302.6: в ведомости 6MF2832-0AA00, на схеме 6MF2811-3AA00"]
    assert found[0].level is Level.CRITICAL and "=X00+W1/2" in found[0].advice


def test_supply_current() -> None:
    sheets = [
        spec(1, ("Блок питания SITOP 2.5 А", "6EP1 332-5BA00", "-U1", "1")),
        page(2, text("-U1", 100, 100), text("ПОСТ.ТОКА/4А", 100, 130)),
    ]
    assert values(check_equipment(sheets), "Питание/ток") == ["-U1: в ведомости 2.5 А, в подписи 4 А"]
    sheets[1] = page(2, text("-U1", 100, 100), text("ПОСТ.ТОКА/2,5А", 100, 130))
    assert not values(check_equipment(sheets), "Питание/ток")


def test_group_quantity() -> None:
    def group(tags: str, count: str) -> Page:
        return page(
            1,
            text("Перечень аппаратуры", 400, 20),
            text("Наименование", 350, 50),
            text("Обозначение по схеме", 200, 50),
            text("Кол-во", 950, 50),
            text(tags, 215, 100),
            text("принтер", 360, 100),
            text(count, 962, 100),
        )

    assert values(check_equipment([group("-A55;-A72", "3")]), "Спецификация/количество") == [
        "-A55; -A72: приборов 2, количество 3"
    ]
    assert not values(check_equipment([group("-A55;-A72", "2")]), "Спецификация/количество")
    # Один и тот же «-F601» стоит в двух шкафах: количество 2 верно
    places = page(2, text("=D01+U1-F601", 100, 100), text("=D02+U1-F601", 100, 200))
    assert not values(check_equipment([group("-F601", "2"), places]), "Спецификация/количество")


def strip(number: int, *columns: tuple[str, str]) -> Page:
    """Лист «Ряды зажимов»: столбцы (клемма, разъём прибора)."""
    texts = [turned("РЯДЫ ЗАЖИМОВ", 100, 350, 11), turned("=X00+W1-X300", 124, 340, 15)]
    for index, (terminal, device) in enumerate(columns):
        x = 297 + 34 * index
        texts += [turned(terminal, x, 375, 15), turned(device, x + 2, 250), turned("1", x + 2, 215)]
    return page(number, *texts)


def test_terminal_of_two_modules() -> None:
    sheets = [
        strip(1, ("2.17", "-A302.7-X1"), ("2.18", "-A302.7-X1")),
        strip(2, ("2.17", "-A302.8-X1"), ("2.18", "-K5"), ("2.19", "-A302.8-X1")),
    ]
    terminals = read_terminals(sheets)
    assert [(t.number, t.device, t.pin) for t in terminals][:2] == [
        ("2.17", "-A302.7-X1", "1"),
        ("2.18", "-A302.7-X1", "1"),
    ]
    found = check_terminals(terminals)
    # 2.18 — модуль и реле на одной клемме: обычная схема
    assert [f.value for f in found] == ["=X00+W1-X300: 2.17 — -A302.7, -A302.8"] * 2
    assert [f.page for f in found] == [1, 2]


def test_missing_sheets_are_reported() -> None:
    rules = [f.rule for f in (*check_terminals([]), *check_equipment([]), *check_cables([], []))]
    assert rules == ["Клеммы/нет", "Спецификация/нет", "Кабели/нет журнала"]


def test_strip_cables_against_journal() -> None:
    sheet = strip(1, ("1", "-K1"))
    sheet.texts.extend(
        [
            text("(=D00-W1*)", 94, 570),
            text("NYCY 4x1,5 мм²", 173, 570),
            text("(=D00-W2*)", 94, 582),
            text("NYCY 7x1,5 мм²", 173, 582),
            text("(=D00-W3*)", 94, 594),
        ]
    )
    found = check_strip_cables([sheet], [cable("=D00-W1*", "a", "b"), cable("=D00-W2*", "a", "b")])
    assert values(found, "Кабели/тип") == ["=D00-W2*: на листе NYCY 7x1,5, в журнале NYCY 4x1,5"]
    assert values(found, "Кабели/нет в журнале") == ["=D00-W3*"]


def test_one_code_for_two_cabinets() -> None:
    sheet = page(
        1,
        text("=W00+N2", 100, 100),
        text("ЩПТ, шк. №2", 100, 112),
        text("=W00+N2", 500, 100),
        text("ЩПТ, шк. №1", 500, 112),
    )
    assert [f.value for f in check_captions([sheet])] == ["=W00+N2: ЩПТ, шк. №1; ЩПТ, шк. №2"]


def test_roman_numbering() -> None:
    sheets = [
        page(1, text("=W00+N52", 100, 100)),
        page(2, text("=W00+NII-X1", 100, 100), text("=W00+NXX", 100, 200)),
        page(3, text("=W00+NII", 100, 100)),
    ]
    found = check_numbering(sheets)
    assert [(f.value, f.page) for f in found] == [("=W00+NII", 2)]  # «NXX» — условный номер
    assert "=X00+W1/3" in found[0].advice


def test_addresses() -> None:
    sheet = page(
        1,
        text("10.5.39.200", 100, 100),
        text(".10.5.139.1", 100, 200),
        text("Маска:255.255.255.0", 100, 220),
        text("10.5.39.300", 100, 300),
        text("IP:192.168.xxx.xxx", 100, 400),
    )
    levels = {f.rule: f.level for f in check_addresses([sheet])}
    assert levels == {
        "Сеть/адрес": Level.MAJOR,
        "Сеть/подсети": Level.INFO,
        "Сеть/не заполнен": Level.INFO,
    }


def ring() -> list[JournalCable]:
    """Кольцо из шести терминалов в трёх шкафах, между двумя коммутаторами."""
    devices = [f"=D0{n}+U1-F60{k}" for n in (1, 2, 3) for k in (1, 2)]
    ends = ["=X00+W1-B1-17", *(f"{d}-CH{p}" for d in devices for p in (1, 2)), "=X00+W1-B2-17"]
    result = []
    for index, (source, target) in enumerate(list(pairwise(ends))[::2], start=1):
        kind = "1Г" if source.partition("-")[0] == target.partition("-")[0] else "2Г"
        result.append(cable(f"=D00-W1R{index:02}*", source, target, f"ОВК-Б-нг(А)-HF-{kind} LC-LC", "2xFO"))
    return result


def test_ring() -> None:
    good = ring()
    assert check_cables([], good) == []
    assert values(check_cables([], good[:3] + good[4:]), "Кольца/разрыв")
    same_port = [*good[:-1], replace(good[-1], source=good[0].target)]
    assert values(check_cables([], same_port), "Кольца/порт")
    no_switch = [replace(good[0], source="=D09+U1-F601-CH1"), *good[1:]]
    messages = [f.message for f in check_cables([], no_switch)]
    assert "Кольцо 1 не приходит на коммутатор двумя концами" in messages


def test_ring_through_patch_boxes() -> None:
    """Магистраль между A_PATCH и B_PATCH в кольцо не входит: разрыва нет (КЖ Туркибаса)."""
    good = ring()
    first, last = good[0], good[-1]
    through = [
        replace(first, target="=X00+A_PATCH-C4"),
        replace(first, number="=D00-W1R08*", source="=X00+B_PATCH-C4"),
        *good[1:-1],
        replace(last, target="=X00+B_PATCH-C6"),
        replace(last, number="=D00-W1R09*", source="=X00+A_PATCH-C6"),
    ]
    assert check_cables([], through) == []


def test_ring_cable_of_other_kind() -> None:
    def pair(index: int, kind: str) -> JournalCable:
        ends = f"=X00+W1-B1-{index}", f"=X00+W2-B2-{index}"
        return cable(f"=D00-W{index}R01*", *ends, f"ОВК-HF-{kind} LC-LC", "2xFO")

    found = check_cables([], [*(pair(n, "2Г") for n in range(1, 7)), pair(7, "1Г")])
    assert len(values(found, "Кабели/оптика")) == 1
    # Порядка нет — судить не о чем
    mixed = [pair(n, "1Г" if n % 2 else "2Г") for n in range(1, 9)]
    assert not values(check_cables([], mixed), "Кабели/оптика")


def test_journal_rows() -> None:
    bad = replace(cable("=D00-W1*", "a", "b"), used="5")
    empty = replace(cable("=D00-W2*", "a", ""), length=None)
    foreign = replace(cable("=WOP100**", "a", ""), length=None)
    old = [cable(f"=D00-WBT10{n}", "a", "b", "LiYCY", "3x0,14+SH") for n in range(1, 4)]
    new = cable("=D00-WBT100*", "a", "b", "LiYCY", "2x0,34+SH")
    second = replace(cable("=D00-W1*", "c", "d"), second=True)
    found = check_cables([], [bad, empty, foreign, *old, new, second])
    assert {f.rule: f.value for f in found} == {
        "Кабели/жилы": "=D00-W1*: жил 4, занято 5",
        "Кабели/длина": "=D00-W2*",
        "Кабели/адрес": "=D00-W2*",
        "Кабели/меньше жил": "=D00-WBT100*: LiYCY 2x0,34+SH, у существующих 3x0,14+SH",
    }
    repeated = check_cables([], [bad, bad])
    assert len(values(repeated, "Кабели/повтор")) == 2
