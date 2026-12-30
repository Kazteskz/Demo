"""Проверки тома на листах, собранных вручную."""

import pytest

from app.domain.tools.review.project_check import report
from app.domain.tools.review.project_check.contents import check_contents
from app.domain.tools.review.project_check.layout import check_empty_tables, check_overlaps, check_readable
from app.domain.tools.review.project_check.model import CheckRules, Finding, Level, merge, parse_rules
from app.domain.tools.review.project_check.page import Line, Page, Text
from app.domain.tools.review.project_check.spelling import check_text, similar_words
from app.domain.tools.review.project_check.stamps import check_ciphers, check_stamps, common_cipher

CIPHER = "1199489/2026/1-1-СС"
RULES = parse_rules(
    {"typos": [{"pattern": r"\bбудут\s+подключение\b", "right": "будут подключены"}], "words": ["крун"]}
)
KNOWN = {"модуль", "питание", "шкаф", "подключение", "будут", "метеостанцией", "лист"}


def text(value: str, x: float, y: float, width: float | None = None) -> Text:
    return Text(value, x, x + (width or len(value) * 5), y, y + 10)


def page(
    number: int, sheet: str, *texts: Text, cipher: str = CIPHER, lines: list[Line] | None = None
) -> Page:
    """Лист А3 с малым штампом: шифр, «=X00», «+W1», номер листа под графой «Лист»."""
    stamp = [
        text(cipher, 890, 798),
        text("=X00", 1153, 789),
        text("+W1", 1148, 804),
        text("Лист", 1154, 815),
        text(sheet, 1160, 822, 5),
    ]
    return Page(number, 1191, 843, [*stamp, *texts], lines or [])


def values(findings: list[Finding]) -> list[str]:
    return [item.value for item in findings]


def test_stamp_is_read() -> None:
    assert page(1, "12.1").ref == "=X00+W1/12.1"
    assert page(1, "1,3").ref == "=X00+W1/1,3"
    assert Page(1, 1191, 843, [text("Обложка", 500, 400)]).ref == ""


def test_big_stamp_number_and_total() -> None:
    texts = [
        text("Лист", 1090, 745),
        text("Листов", 1134, 745),
        text("=OD", 1093, 762),
        text("3", 1110, 775, 5),
        text("348", 1143, 769, 14),
    ]
    sheet = Page(1, 1191, 843, texts)
    assert (sheet.ref, sheet.total) == ("=OD/3", "348")


def test_ciphers() -> None:
    own_part = text("1199489-2026-1-1-CC.КЖ.2", 100, 100)  # свой комплект: другие разделители, латинские C
    found = check_ciphers([page(1, "1", own_part, text("1102796/2025/1-1-СС.СО", 100, 200))], CIPHER)
    assert values(found) == ["1102796/2025/1-1-СС.СО"]
    assert found[0].level is Level.CRITICAL
    assert common_cipher(["1102796/2025/1-1-СС", f"{CIPHER} {CIPHER}"]) == CIPHER


def test_other_section_of_same_project() -> None:
    found = check_ciphers([page(1, "1", text("1199489/2026/1-1-РЗ2", 100, 100))], CIPHER)
    assert [(f.rule, f.level) for f in found] == [("Шифр/другой раздел", Level.INFO)]


def test_sheet_without_cipher() -> None:
    assert [f.rule for f in check_ciphers([page(1, "1", cipher="")], CIPHER)] == ["Шифр/нет"]


def test_repeated_sheet_and_unread_stamp() -> None:
    found = check_stamps([page(1, "1"), page(2, "1"), Page(3, 1191, 843, [text("Обложка", 1, 1)])])
    assert {(f.rule, f.value) for f in found} == {
        ("Штамп/повтор", "=X00+W1/1: стр. 1, 2"),
        ("Штамп/нет", "стр. 3"),
    }


def contents(number: int, *entries: tuple[str, str]) -> Page:
    lines = [text("Содержание", 98, 24), text("Cтpaницa", 106, 56)]
    for index, (ref, title) in enumerate(entries):
        lines += [text(ref, 106, 76 + 20 * index), text(title, 244, 76 + 20 * index)]
    return page(number, "100", *lines)


def test_contents() -> None:
    sheets = [
        contents(
            1,
            ("=X00+W1/100", ""),
            ("=X00+W1/1", "ПИТАНИЕ 220В"),
            ("=X00+W1/2", "Обзор"),
            ("=X00+W1/9", "Нет"),
        ),
        page(2, "1", text("ПИTAHИE 220B", 650, 772)),
        page(3, "2", text("Ряд зажимов", 650, 772)),
        page(4, "3"),
    ]
    assert {(f.rule, f.value) for f in check_contents(sheets)} == {
        ("Оглавление/пропуск", "=X00+W1/3"),
        ("Оглавление/лишний", "=X00+W1/9"),
        ("Оглавление/название", "=X00+W1/2: Обзор"),
    }


def grid(tops: list[float], right: float = 900) -> list[Line]:
    return [
        *(Line(100, right, top, top) for top in tops),
        *(Line(x, x, tops[0], tops[-1]) for x in (100, 300, 600, right)),
    ]


def test_empty_table() -> None:
    header = [text("Тип кабеля", 110, 65), text("Длина, м", 310, 65)]
    tops = [60.0 + 20 * n for n in range(8)]
    assert len(check_empty_tables([page(1, "1", *header, lines=grid(tops))])) == 1
    filled = page(1, "1", *header, text("NYCY", 110, 85), lines=grid(tops))
    assert check_empty_tables([filled]) == []


def test_table_with_one_row_and_uneven_header_line() -> None:
    """Линия под шапкой короче остальных на 1,4 пт (лист +W1/87 Борана): строка данных — не шапка."""
    tops = [60.0 + 20 * n for n in range(8)]
    lines = [line for line in grid(tops) if line.top != 80 or line.x0 == line.x1] + [Line(100, 898.6, 80, 80)]
    sheet = page(1, "1", text("Наименование", 110, 65), text("КЛЕММА", 110, 85), lines=lines)
    assert check_empty_tables([sheet]) == []


def test_overlaps() -> None:
    found = check_overlaps([page(1, "1", text("Монтажная", 100, 100), text("панель", 120, 102))])
    assert values(found) == ["Монтажная и панель"]
    twice = page(1, "1", text("POWER", 100, 100), text("POWER", 100.5, 100))
    assert check_overlaps([twice, page(2, "2", text("-X1", 100, 100), text("W1.3+", 113, 100))]) == []


def test_unreadable_sheets() -> None:
    broken = Page(2, 1191, 843, [text("(cid:175)(cid:12)", 1, 1)])
    assert [f.message for f in check_readable([Page(1, 1191, 843, []), broken])] == [
        "Лист не проверен: на листе нет текста, это картинка",
        "Лист не проверен: испорчен шрифт",
    ]


def check(*lines: str) -> list[Finding]:
    texts = [text(line, 100, 100 + 20 * n) for n, line in enumerate(lines)]
    return check_text([page(1, "1", *texts)], RULES, KNOWN.__contains__)


def test_typo_on_two_lines() -> None:
    found = [f for f in check("шкаф, к которому будут", "подключение") if f.rule == "Текст/опечатка"]
    assert values(found) == ["будут подключение"]
    assert len(found[0].boxes) == 2


def test_unknown_words() -> None:
    found = {
        f.value: (f.level, f.advice) for f in check("метеостаницей", "Янко", "КРУН", "Иванчук А.Б.", "шкaф")
    }
    assert found.pop("Янко")[0] is Level.INFO
    assert found.pop("метеостаницей") == (Level.MINOR, "Возможно: метеостанцией")
    # «КРУН» — в списке слов, фамилия — по инициалам, «шкaф» с латинской «a» — только в общей записи
    assert [value[:8] for value in found] == ["слов: 1,"]


def test_name_inside_line_is_not_a_typo() -> None:
    assert [f.level for f in check("шкаф Модуьл")] == [Level.INFO]
    assert [f.level for f in check("Модуьл")] == [Level.MINOR]


def test_codes_are_not_words() -> None:
    assert check("=D00+Шкфа1", "NYCY 2x6", "-10кВ") == []


def test_cyrillic_in_code() -> None:
    found = check("-А301.5", "-A301.5", "=СГП+RP50S_A74", "-220кВ")
    assert [(f.value, f.advice) for f in found if f.rule == "Обозначение/кириллица"] == [
        ("-А301.5", "Наберите латиницей: -A301.5")
    ]


def test_article_forms() -> None:
    found = check("6MF28113AA00", "6MF2811-3AA00", "6MF2811-3AA00", "6MF2811-0AA00")
    assert values(found) == ["6MF28113AA00"]


def test_surnames_are_not_checked() -> None:
    """Фамилия рядом с графой подписи — не опечатка нигде в томе; то же слово без графы — опечатка."""
    word = text("Модльев", 960, 760)
    assert values(
        check_text([page(1, "1", word)], RULES, {*KNOWN, "модульев", "подпись", "провер"}.__contains__)
    ) == ["Модльев"]
    signed = page(1, "1", text("Провер", 900, 760), word, text("Подпись", 1010, 760))
    assert not check_text(
        [signed, page(2, "2", text("Модльев", 100, 100))],
        RULES,
        {*KNOWN, "модульев", "подпись", "провер"}.__contains__,
    )
    initials = page(1, "1", text("А.У. Модльев", 100, 100))
    assert not check_text([initials], RULES, {*KNOWN, "модульев", "подпись", "провер"}.__contains__)


def test_similar_words() -> None:
    assert similar_words("модль", {"модуль", "шкаф"}.__contains__) == ["модуль"]


def test_key_ignores_page_number() -> None:
    one = Finding("Правило", Level.MINOR, "м", "слово", sheet="=X00+W1/1", page=5, boxes=((0, 0, 1, 1),))
    moved = Finding("Правило", Level.MINOR, "м", "слово", sheet="=X00+W1/1", page=9, boxes=((2, 2, 3, 3),))
    assert one.key == moved.key
    # Рамки остаются на своих страницах: у листов без штампа ключ один на все
    (item,) = merge([one, moved, one])
    assert [page for page, _ in item.places] == [5, 5, 9]


def test_accepted_findings_survive_two_reports() -> None:
    findings = [Finding("П", Level.MINOR, "м", str(n), sheet="=X00+W1/1") for n in range(3)]
    second = report.split_accepted(findings, {findings[1].key: "так задумано"})
    assert values(second.findings) == ["0", "2"]
    sheets = {}
    for sheet in report.build_book(second):
        sheets[sheet.name] = [[column.title for column in sheet.columns], *map(list, sheet.rows)]
    sheets["Замечания"][1][8] = "да"
    assert report.read_accepted(sheets) == {findings[0].key: "", findings[1].key: "так задумано"}
    assert report.read_accepted({"Лист1": [["Кабель"]]}) is None


@pytest.mark.parametrize("data", [{}, {"typos": [{"pattern": "("}], "words": []}])
def test_bad_rules(data: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        parse_rules(data)


def test_rules_type() -> None:
    assert isinstance(RULES, CheckRules)


def test_issue_value_has_page() -> None:
    items = [
        Finding("П", Level.CRITICAL, "м", "=X00+COM/90", sheet="=X00+COM/90", page=45),
        Finding("П", Level.MINOR, "м", "слово", sheet="=OD/3", page=3),
        Finding("П", Level.INFO, "м", "слов: 5"),
    ]
    found = report.issues(report.split_accepted(items, {}))
    assert [i.value for i in found] == ["=X00+COM/90, стр. 45", "слово (=OD/3, стр. 3)", "слов: 5"]


def test_volume_with_other_stamps() -> None:
    """Старый проект SAS: одно замечание вместо сотен о каждом листе."""
    other = [Page(n, 1191, 843, [text("Док.No", 900, 800)], []) for n in (1, 2, 3)]
    found = check_stamps([*other, page(4, "4")])
    assert [(f.rule, f.value) for f in found if f.rule != "Штамп/листов"] == [
        ("Штамп/другой вид", "листов: 3 из 4")
    ]
    assert [f.rule for f in check_stamps([other[0], page(2, "2"), page(3, "3")])] == ["Штамп/нет"]
