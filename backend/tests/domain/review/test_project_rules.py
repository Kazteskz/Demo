"""Третий этап: нормативы, экраны кабелей, каналы DI/DO и спецификация кабелей на собранных вручную листах."""

import pytest

from app.domain.tools.kj.sks_scheme.journal import JournalCable
from app.domain.tools.review.project_check.cable_spec import check_cable_spec
from app.domain.tools.review.project_check.channels import check_channels
from app.domain.tools.review.project_check.model import Finding, Level, Standards, parse_rules
from app.domain.tools.review.project_check.page import Page, Text
from app.domain.tools.review.project_check.shields import check_shields
from app.domain.tools.review.project_check.standards import check_standards

STANDARDS = Standards(
    ("ПУЭ РК 2025", "СН РК 4.04-07-2023"), ("РД 34.35", "ПУЭ РК 2015"), ("ГОСТ 31996-2012",)
)


def text(value: str, x: float, y: float) -> Text:
    return Text(value, x, x + len(value) * 5, y, y + 10)


def turned(value: str, x: float, y: float, size: float = 10) -> Text:
    return Text(value, x, x + size, y, y + len(value) * 5, vertical=True)


def page(*texts: Text) -> Page:
    return Page(1, 1191, 843, list(texts), [])


def cable(number: str, brand: str, cores: str, length: float | None = 5) -> JournalCable:
    return JournalCable(number, brand, cores, "2", "a", "b", length, None, "Вновь прокладываемый")


def pairs(findings: list[Finding]) -> list[tuple[str, str]]:
    return [(item.rule, item.value) for item in findings]


def test_standards() -> None:
    sheet = page(
        text("Ссылочные документы", 100, 80),
        text("ПУЭ РК 2025 г.", 100, 100),
        text("CH PK 4.04-07-2023 «Электротехнические устройства»", 100, 120),  # латинские двойники
        text("напряжение 0,66/1 кВ ГОСТ 31996-2012, марки", 100, 140),
        text("по РД 34.35 и ГОСТ 23469.0-81", 100, 160),
    )
    assert pairs(check_standards([sheet], STANDARDS)) == [
        ("Нормативы/отменён", "РД 34.35"),
        ("Нормативы/проверьте", "ГОСТ 23469.0-81"),
    ]


def test_required_standard_is_missing() -> None:
    found = check_standards(
        [page(text("Ссылочные документы", 100, 80), text("ПУЭ РК 2015 г.", 100, 100))], STANDARDS
    )
    assert pairs(found) == [
        ("Нормативы/отменён", "ПУЭ РК 2015"),
        ("Нормативы/нет ссылки", "ПУЭ РК 2025"),
        ("Нормативы/нет ссылки", "СН РК 4.04-07-2023"),
    ]


def test_standard_is_not_part_of_other() -> None:
    found = check_standards([page(text("РД 34.351-90", 100, 100))], Standards(deprecated=("РД 34.35",)))
    assert [f.rule for f in found] == ["Нормативы/проверьте", "Нормативы/нет раздела"]


def test_standards_in_rules_file() -> None:
    base = {"typos": [], "words": []}
    assert parse_rules(base).standards == Standards()
    assert parse_rules(base | {"standards": {"known": ["ГОСТ 1"]}}).standards.known == ("ГОСТ 1",)
    with pytest.raises(ValueError, match="deprecated"):
        parse_rules(base | {"standards": {"deprecated": "РД 34.35"}})


def cable_sheet(*extra: Text) -> Page:
    """«Информация о кабеле» =D00-W1*: жилы в строке y≈450, экран — в столбце x=463."""
    return page(
        turned("Инфopмaция o кaбeлe", 105, 506, 20),
        turned("Жилa", 271, 449, 8),
        turned("(=D00-W1*)", 169, 624, 15),
        turned("WH", 304, 447),
        turned("=X00+W1-X301", 303, 543),
        turned("=X00+W1/24.7", 306, 174),
        turned("SH", 463, 447),
        *extra,
    )


def test_shield_without_connection() -> None:
    cables = [cable("=D00-W1*", "LiYCY", "7x1,5+SH")]
    found = check_shields([cable_sheet()], cables)
    assert pairs(found) == [("Экраны/нет подключения", "=D00-W1*: LiYCY 7x1,5+SH")]
    assert found[0].level is Level.INFO and "=X00+W1/24" in found[0].advice
    assert check_shields([cable_sheet(turned("PE-bar", 463, 304))], cables) == []
    # Второй столбец «SH» подключён
    second = turned("SH", 486, 447), turned("=X00+W1-B3", 485, 543)
    assert check_shields([cable_sheet(*second)], cables) == []


def test_shield_without_sheet() -> None:
    cables = [cable(f"=D00-W{n}*", "LiYCY", "7x1,5+SH") for n in (1, 2, 3)]
    assert pairs(check_shields([], cables)) == [("Экраны/нет листа", "=D00-W1* и ещё 2")]
    assert check_shields([], [cable("=D00-W1*", "NYCY", "4x1,5")]) == []


def channel(name: str, *caption: str) -> Page:
    return page(turned(name, 439, 115, 8), *(turned(c, 457 + 12 * i, 427) for i, c in enumerate(caption)))


@pytest.mark.parametrize(
    ("name", "caption", "rule"),
    [
        ("OUT D00", ("Отключение QF1, QS1",), "Сигналы/общий выход"),
        ("OUT D00", ("Шкаф ТН", "Неисправность"), "Сигналы/выход"),
        ("IN D06", ("Активация сирены",), "Сигналы/вход"),
        ("OUT D00", ("Отключение QF1",), None),
        ("OUT D00", ("Активация/Деактивация сирены",), None),
        ("IN D06", ("Шкаф управления ТН", "Неисправность"), None),
    ],
)
def test_channels(name: str, caption: tuple[str, ...], rule: str | None) -> None:
    assert [f.rule for f in check_channels([channel(name, *caption)])] == ([rule] if rule else [])


def cable_spec(*rows: tuple[str, str, str]) -> Page:
    """Групповая спецификация: (тип, длина, количество)."""
    heads = [("Тип кабеля", 266), ("Код заказа", 533), ("Длина, м", 808), ("Кол-во, шт", 910)]
    texts = [text(value, x, 68) for value, x in heads]
    for index, row in enumerate(rows):
        y = 88 + 20 * index
        texts += [text(v, x, y) for v, x in zip(row, (266, 808, 910), strict=True) if v]
    return page(*texts, text("следует принимать с коэффициентом 2 от расчетной длины", 100, 700))


CABLES = [
    cable("=D00-W1R02*", "ОВК-Б-нг(А)-HF-1Г LC-LC", "2xFO", 1.5),
    cable("=D00-W200*", "NYCY", "10x1,5", 30),
    cable("=D00-W201*", "NYCY", "10x1,5", 20),
    cable("=WOP100**", "Multimode", "6xFO", None),  # чужой кабель без длины
]


def test_cable_spec_agrees() -> None:
    sheet = cable_spec(("ОВК-Б-нг(А) HF – 1Г – 0,5 кН LC-LC 1,5 м", "1,5", "2"), ("NYCY 10x1.5", "50", ""))
    assert check_cable_spec([sheet], CABLES) == []


def test_cable_spec_differs() -> None:
    sheet = cable_spec(("ОВК-Б-нг(А) HF – 1Г – 0,5 кН LC-LC 1,5 м", "1,5", "1"), ("LiYCY 2x0,34", "7", ""))
    found = check_cable_spec([sheet], CABLES)
    assert [f.value for f in found] == [
        "ОВК-Б-нг(А) HF – 1Г – 0,5 кН LC-LC 1,5 м: в спецификации 1, по журналу 2",
        "LiYCY 2x0,34: в спецификации 7, по журналу 0",
        "NYCY 10x1,5: в спецификации нет, по журналу 50",
    ]
    assert found[0].advice == "Для 1Г нужен коэффициент 2"


def test_note_about_single_fiber() -> None:
    rules = [f.rule for f in check_cable_spec([], CABLES)]
    assert rules == ["Спецификация/примечание 1Г", "Спецификация/нет кабелей"]
    assert check_cable_spec([], []) == []
