"""Разбор PDF SAS и нарезка книги обследования на синтетических данных."""

from app.core.form_book import FormSheet, Formula
from app.domain.tools.survey.survey_book import book
from app.domain.tools.survey.survey_book.extract import extract
from app.domain.tools.survey.survey_book.page import Kind, Segment, Word, build_page
from app.domain.tools.survey.survey_book.rules import read_en100_directory
from app.domain.tools.survey.survey_book.text import clean_code, code_key, normalize_text, normalize_word
from app.domain.tools.survey.survey_split.split import read_book
from app.infra.excel import read_workbook
from app.tools.survey.common import RULES_PATH, load_rules

DASH_DOT = (6.4, 0.8, 0.25, 0.8)


TEMPLATES = RULES_PATH.with_name("templates")


def test_normalize_mixed_words() -> None:
    assert normalize_word("BЛ-220кB") == "ВЛ-220кВ"
    assert normalize_word("Kyйбышeвcкaя") == "Куйбышевская"
    assert normalize_word("KOЛЬЦO") == "КОЛЬЦО"
    # Коды и латинские марки не трогаются
    assert normalize_word("=D02+U1") == "=D02+U1"
    assert normalize_word("-F610") == "-F610"
    assert normalize_word("7UT613", full=True) == "7UT613"
    assert normalize_word("PROFIBUS", full=True) == "PROFIBUS"


def test_normalize_full_only_for_captions() -> None:
    assert normalize_word("CB-220") == "CB-220"
    assert normalize_word("CB-220", full=True) == "СВ-220"
    assert normalize_word("AT-1", full=True) == "АТ-1"
    assert normalize_word("A8000", full=True) == "A8000"  # одна буква — марка, не слово
    assert normalize_text('BЛ 220 кB "Yгoлки"', full=True) == 'ВЛ 220 кВ "Уголки"'


def test_codes_to_latin() -> None:
    assert clean_code("=D01а+U1") == "=D01a+U1"  # «а» кириллицей
    assert code_key("=D01a+U1") == code_key("=D01A+U1")


def _w(text: str, x: float, top: float, size: float = 10) -> Word:
    return Word(text, x, x + 6 * len(text), top, top + size, size)


def _frame(x0: float, x1: float, top: float, bottom: float) -> list[Segment]:
    return [Segment(x0, x1, top, top, DASH_DOT), Segment(x0, x1, bottom, bottom, DASH_DOT)]


def _ring_page(number: int, ring: int, columns: list[tuple[str, list[tuple[str, str]], str]]) -> list[Word]:
    """Лист кольца: рамка на шкаф, приборы сверху вниз, внизу подпись и панель; штамп с названием."""
    words = [_w("PROFIBUS", 630, 760), _w("KOЛЬЦO", 680, 760), _w(f"N{ring}", 720, 760)]
    for index, (code, devices, caption) in enumerate(columns):
        x = 100 + index * 200
        words.append(_w(code, x + 5, 140))
        for row, (device, series) in enumerate(devices):
            words += [_w(device, x + 50, 400 + row * 90), _w(series, x + 50, 409 + row * 90)]
        words += [_w(caption, x + 60, 698), _w("N", x + 60, 710), _w(f"{30 - index}P", x + 70, 710)]
    return words


def _segments(count: int) -> list[Segment]:
    return [s for index in range(count) for s in _frame(100 + index * 200, 290 + index * 200, 134, 725)]


def test_ring_order_and_captions() -> None:
    first = _ring_page(
        1,
        1,
        [
            ("=D02+U1", [("-F610", "7UT613"), ("-F601", "7SJ645")], "CB-220"),
            ("=D03+U1", [("-F603", "7SA611")], "Янкo"),
        ],
    )
    second = _ring_page(2, 1, [("=E09+U1", [("-F613", "7SJ622")], "AT-1")])
    pages = [
        build_page(1, 1143, 802, first, _segments(2)),
        build_page(2, 1143, 802, second, _segments(1)),
    ]
    assert pages[0].kind is Kind.RING and pages[0].index == 1
    project = extract(pages)
    assert [(t.cabinet, t.device, t.order) for t in project.rings] == [
        ("=D02+U1", "-F610", 1),
        ("=D02+U1", "-F601", 2),
        ("=D03+U1", "-F603", 3),
        ("=E09+U1", "-F613", 4),  # кольцо на втором листе продолжает нумерацию
    ]
    d02 = project.cabinets["=D02+U1"]
    assert (d02.panel, d02.object, d02.line) == ("30P", "СВ-220", "")
    assert project.cabinets["=E09+U1"].object == "АТ-1"


def test_device_outside_frame_is_ignored() -> None:
    words = [
        *_ring_page(1, 2, [("=E04+U1", [("-F601", "7SJ635")], "BЛ-110кB")]),
        _w("-F699", 900, 400),
        _w("7SA611", 900, 409),
    ]
    project = extract([build_page(1, 1143, 802, words, _segments(1))])
    assert [t.device for t in project.rings] == ["-F601"]


def test_book_and_split_round_trip() -> None:
    words = _ring_page(1, 1, [("=D02+U1", [("-F610", "7UT613")], "CB-220")])
    project = extract([build_page(1, 1143, 802, words, _segments(1))])
    rules, issues = load_rules()
    assert rules is not None and issues == []
    sheets = book.build_book(project, rules, "Тест")
    assert [s.name for s in sheets] == list(book.SHEETS)

    # Как прочитает книгу calamine: значения формул вместо выражений
    def values(sheet: FormSheet | object) -> list[list[object]]:
        if not isinstance(sheet, FormSheet):
            return [["Книга обследования"], ["ПС Тест"]]
        header: list[object] = [c.title for c in sheet.columns]
        data: list[list[object]] = [
            [v.value if isinstance(v, Formula) else v for v in row] for row in sheet.rows
        ]
        return [header, *data]

    survey, split_issues = read_book({s.name: values(s) for s in sheets})
    assert survey is not None and split_issues == []
    assert survey.substation == "Тест"
    [cabinet] = [r for r in survey.tables[book.CABINETS] if r["Присоединение"] == "=D02+U1"]
    assert cabinet["Полное наименование в PAS"] == "ОПУ. РЩ: СВ-220"
    [terminal] = survey.tables[book.EN100]
    assert terminal["Панель"] == "30P" and terminal["Кольцо"] == 1


def test_split_requires_sheets() -> None:
    survey, issues = read_book({"Лист1": [["a"]]})
    assert survey is None
    assert issues[0].code == "book.sheets"


def test_en100_directory() -> None:
    header = ["Ключ (Модель_HW)", "EN100-Modul", "Примечание"]
    entries, issues = read_en100_directory(
        {
            "Справочник_EN100": [
                header,
                ["7UT613_EE", "да", "Дифзащита"],
                ["7SA6__FF", "нет", ""],
                ["", "", ""],
                ["7UT613_EE", "да", ""],  # повтор — предупреждение
                ["7SJ6-EE", "да", ""],  # не по формату — формулы не найдут
            ]
        }
    )
    assert entries is not None and [(e.key, e.value) for e in entries] == [
        ("7UT613_EE", "да"),
        ("7SA6__FF", "нет"),
        ("7SJ6-EE", "да"),
    ]
    assert [(i.code, i.row) for i in issues] == [("en100.duplicate", 5), ("en100.key_format", 6)]

    # Вкладка из книги обследования (столбец «Комментарий») и лист с другим именем
    entries, issues = read_en100_directory(
        {"Лист1": [["Ключ (Модель_HW)", "EN100-Modul", "Комментарий"], ["6MD664_EE", "да", "x"]]}
    )
    assert entries is not None and entries[0].comment == "x" and issues == []

    entries, issues = read_en100_directory({"Лист1": [header, ["7UT613_EE", "да"], ["7UT613_EE", "нет"]]})
    assert entries is None and [i.code for i in issues] == ["en100.conflict"]
    assert read_en100_directory({"Лист1": [["A", "B"]]})[1][0].code == "en100.columns"
    assert read_en100_directory({"Лист1": [header]})[1][0].code == "en100.empty"


def test_en100_template_matches_builtin() -> None:
    rules, _ = load_rules()
    assert rules is not None
    entries, issues = read_en100_directory(read_workbook(TEMPLATES / "Справочник_EN100.xlsx"))
    assert entries == rules.en100 and issues == []
