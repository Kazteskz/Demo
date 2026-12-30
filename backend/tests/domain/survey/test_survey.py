"""Разбор PDF SAS и нарезка книги обследования на синтетических данных."""

from app.core.form_book import FormSheet, Formula
from app.domain.tools.survey.survey_book import book
from app.domain.tools.survey.survey_book.extract import extract
from app.domain.tools.survey.survey_book.names import read_names
from app.domain.tools.survey.survey_book.page import (
    Kind,
    Page,
    Segment,
    Word,
    build_page,
    cabinet_prefix,
)
from app.domain.tools.survey.survey_book.rooms import RoomEvidence, RoomFinder, read_lists
from app.domain.tools.survey.survey_book.rules import SurveyRules, read_en100_directory
from app.domain.tools.survey.survey_book.text import clean_code, code_key, normalize_text, normalize_word
from app.domain.tools.survey.survey_split.split import form_values, read_book, split_book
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
    assert [(e.kind, e.value) for e in project.log] == [("Вне рамки", "-F699 7SA611")]  # и предупреждение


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
    assert cabinet["Полное наименование в PAS"] == "ОПУ. РЩ: СВ-220 =D02+U1"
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


def test_builtin_en100_follows_reference_table() -> None:
    """Встроенный справочник — «Опорная таблица» заказчика (Боран EN-100, Ред. 4): важны и модель, и HW."""
    rules, _ = load_rules()
    assert rules is not None
    directory = {entry.key: entry.value for entry in rules.en100}
    assert len(directory) == 198 and set(directory.values()) == {"да", "нет"}
    assert (directory["7UT613_EE"], directory["7UT613_CC"]) == ("да", "нет")
    assert (directory["6MD664_FF"], directory["6MD665_FF"]) == ("да", "нет")
    assert directory["7SS522_FF"] == directory["7SS522_ANY"] == "нет"
    assert directory["7VE6__EE"] == "да"  # в таблице «7VE6X»: формула книги такой ключ не нашла бы


def _rules() -> SurveyRules:
    rules, issues = load_rules()
    assert rules is not None and issues == []
    return rules


def test_every_rule_room_is_in_room_list() -> None:
    rules = _rules()
    names = {room.name for room in rules.rooms}
    assert {rule.room for rule in (*rules.room_rules, *rules.room_captions)} <= names


def _sensor_page() -> Page:
    """Лист «SIMEAS T»: шкаф учёта с двумя датчиками (второй — новый 7KG9661) и подписями линий под ними."""
    words = [_w("60870-5-103", 600, 760), _w("SIMEAS", 680, 760), _w("T", 730, 760)]
    words.append(_w("=D00+W52", 105, 140, 12))
    sensors = ((150, "-P1", "7KG6000-8EB", "Л-2507"), (250, "-P2", "7KG9661", "Л-2377"))
    for x, device, model, line in sensors:
        words += [_w(device, x, 300), _w(model, x, 312), _w("ВЛ-220кВ", x, 345), _w(line, x, 357)]
    words.append(_w("7KG9661,", 900, 700))  # марка в примечании — не датчик
    return build_page(2, 1143, 802, words, _frame(100, 400, 134, 420))


def _bus_page(number: int, source: str, rows: list[tuple[float, int]], resistor: bool) -> Page:
    """Лист датчиков: на каждой высоте rows — своя линия с count датчиками; source — стрелка у первой линии,
    resistor — резистор в конце каждой."""
    words = [_w("SIMEAS", 680, 760), _w("T", 730, 760)]
    segments: list[Segment] = []
    for index, (top, count) in enumerate(rows):
        words.append(_w(f"=D0{index}+W5{number}", 105, top - 45, 12))
        segments += _frame(100, 700, top - 50, top + 110)
        if index == 0 and source:
            words.append(_w(f"{source}/A", 106, top))
        segments.append(Segment(135, 600, top, top))
        for i in range(count):
            x = 150 + i * 100
            words += [_w(f"-P{i + 1}", x + 10, top + 60), _w("7KG6000-8EB", x + 10, top + 72)]
            segments += [
                Segment(x, x, top, top + 32),  # отвод линии заходит в рамку датчика
                Segment(x - 20, x + 60, top + 30, top + 30),
                Segment(x - 20, x + 60, top + 90, top + 90),
            ]
        if resistor:
            words.append(_w("-R1", 610, top))
    return build_page(number, 1143, 802, words, segments)


def test_sensor_rings_follow_wires() -> None:
    """Кольцо — соединённые проводом датчики: два на одном листе, продолжение на следующем листе — то же."""
    project = extract(
        [
            _bus_page(1, "12.3", [(150, 3)], resistor=False),
            _bus_page(2, "13.8", [(150, 2), (400, 2)], resistor=True),
            _bus_page(3, "12.3", [(150, 2)], resistor=True),
        ]
    )
    assert [(s.page, s.device, s.ring, s.order) for s in project.simeas] == [
        (1, "-P1", 1, 1),
        (1, "-P2", 1, 2),
        (1, "-P3", 1, 3),
        (2, "-P1", 1, 4),
        (2, "-P2", 1, 5),
        (2, "-P1", 2, 1),
        (2, "-P2", 2, 2),
        (3, "-P1", 3, 1),
        (3, "-P2", 3, 2),
    ]
    assert not [e for e in project.log if "ольц" in e.kind]


def test_simeas_sheet_by_series_name() -> None:
    ring = _ring_page(1, 1, [("=D01+U1", [("-F610", "7SA611")], "Л-2507")])
    page = _sensor_page()
    assert page.kind is Kind.SIMEAS  # не МЭК-103, хотя протокол в штампе есть
    project = extract([build_page(1, 1143, 802, ring, _segments(1)), page])
    # Линия первого датчика есть на кольце — присоединение найдено; у второго остаётся подпись
    assert [(s.location, s.device, s.feeder, s.line) for s in project.simeas] == [
        ("=D00+W52", "-P1", "=D01+U1", "ВЛ-220кВ Л-2507"),
        ("=D00+W52", "-P2", "=D00+W52", "ВЛ-220кВ Л-2377"),
    ]
    assert project.cabinets["=D00+W52"].line == ""
    assert [(e.kind, e.value) for e in project.log] == [
        ("Кольцо не определено", "датчиков 7KG6000: 2"),  # проводов на листе нет
        ("Нет присоединения", "=D00+W52-P2: ВЛ-220кВ Л-2377"),
    ]


def test_unknown_series_and_switchgear_names_are_logged() -> None:
    words = _ring_page(1, 1, [("=L02+S1", [("-F601", "7SJ635"), ("-F602", "XYZ")], "BЛ-6кB")])
    words += [_w("ЗРУ-6кВ", 700, 200), _w("КРУ-6кВ", 700, 230), _w("ЗРУ-6кВ", 700, 260)]
    project = extract([build_page(1, 1143, 802, words, _segments(1))])
    assert [(e.kind, e.value) for e in project.log] == [
        ("Нет серии", "=L02+S1 -F602"),
        ("Разные названия РУ", "ЗРУ-6кВ — 2 раз, КРУ-6кВ — 1 раз"),
    ]


def test_cabinet_names_from_captions_and_lists() -> None:
    under = [_w("=D00+OR", 100, 100), _w("Koмнaтa", 100, 113), _w("дeжypнoгo", 140, 113)]
    assert read_names([build_page(1, 1143, 802, under, [])])["=D00+OR"].text == "Комната дежурного"
    # План: название над кодом; один такой шкаф на листе — случайный текст, а не план
    plan = [
        w for i in range(3) for w in (_w("ЩСН", 100 + i * 200, 90), _w(f"=D00+N5{i}", 100 + i * 200, 105))
    ]
    assert read_names([build_page(1, 1143, 802, plan[:2], [])]) == {}
    assert read_names([build_page(1, 1143, 802, plan, [])])["=D00+N51"].text == "ЩСН"
    # Перечень панелей: столбец «Наименование», код набран по кускам, следующий столбец не попадает
    listed = [_w("ПЕРЕЧЕНЬ", 600, 760), _w("ПАНЕЛЕЙ", 680, 760), _w("ОПУ", 740, 760)]
    listed += [_w("Наименование", 400, 50), _w("Кол.", 700, 50), _w("=E", 200, 100), _w("01+U1", 215, 100)]
    listed += [_w("Л-119", 400, 100), _w("1", 705, 100)]
    assert read_names([build_page(1, 1143, 802, listed, [])])["=E01+U1"].text == "Л-119"


def test_losses_are_logged() -> None:
    # Контроллер без обозначения, код необычного вида и нечитаемый шрифт не должны пропадать молча
    words = [_w("60870-5-103", 600, 760), _w("=L00+W1", 105, 140), _w("miniRTU", 150, 300)]
    words.append(_w("=PA01+R1", 500, 300))
    project = extract([build_page(1, 1143, 802, words, _frame(100, 400, 134, 420))])
    assert [(e.kind, e.value) for e in project.log] == [
        ("Не распознан", "=L00+W1 miniRTU"),
        ("Другой код", "=PA01+R1"),
    ]
    assert not project.broken_text
    stamp = [_w("Ko¦¦y§", 600, 760), _w("\uf041\uf042", 680, 760)]
    assert extract([build_page(1, 1143, 802, stamp, [])]).broken_text


def _list_page(number: int, room: str, words: list[Word]) -> Page:
    title = [_w("Перечень", 600, 760), _w("панелей", 660, 760), _w(room, 720, 760)]
    return build_page(number, 1143, 802, [*title, *words], [])


def test_rooms_from_panel_lists() -> None:
    # Код в перечне бывает набран по кускам: «=E 0 1 +U1»; дальше в строке — наименование
    pieces = [_w("=E", 100, 200), _w("0", 114, 200), _w("1", 122, 200), _w("+U1", 130, 200)]
    listed = [*pieces, _w("ВЛ-110кВ", 260, 200), _w("=K02+U1", 100, 230)]
    lists = read_lists([_list_page(5, "РЩ", listed), _list_page(6, "ОПУ", [])])
    assert [(item.room, item.page, item.codes) for item in lists] == [
        ("РЩ", 5, frozenset({"=E01+U1", "=K02+U1"})),
        ("ОПУ", 6, frozenset()),
    ]
    finder = RoomFinder(RoomEvidence(lists=lists), _rules(), ["=E01+U1", "=D01+U1", "=K02+U1"])
    assert finder.find("=E01+U1").room == "ОПУ. РЩ" and not finder.find("=E01+U1").check
    assert finder.find("=K02+U1").room == "ОПУ. РЩ"  # секционный выключатель — не в КРУ
    # Перечень ОПУ — картинка: чего нет в перечне РЩ, то в ОПУ, но проверить
    other = finder.find("=D01+U1")
    assert (other.room, other.check) == ("ОПУ", True)


def test_rooms_by_code_and_captions() -> None:
    evidence = RoomEvidence(captions={"=E05+U1": ("РЩ-110кВ", 14), "=D01+U1": ("ОПУ-3", 14)})
    evidence.switchgear.update({("КРУ", "6"): 8, ("ЗРУ", "6"): 16})
    codes = ["=E05+U1", "=D01+U1", "=L02+S1"]
    finder = RoomFinder(evidence, _rules(), codes)
    rooms = {code: finder.find(code).room for code in (*codes, "+C_Patch", "+D_Patch", "=K00+W1")}
    assert rooms == {
        "=E05+U1": "РЩ-110",
        "=D01+U1": "ОПУ",
        "=L02+S1": "ЗРУ-6кВ",
        "+C_Patch": "РЩ-110",
        "+D_Patch": "ЗРУ-6кВ",  # на ПС только 6 кВ, и проект называет его ЗРУ
        "=K00+W1": "ЗРУ-6кВ",
    }
    outdoor = {
        code: finder.find(code).room for code in ("=B40+S1A", "=D40+S0_VT1", "=E40+SV1", "=H40+SO_VT1")
    }
    assert list(outdoor.values()) == ["ОРУ-500", "ОРУ-220", "ОРУ-110", "ОРУ-35"]
    assert finder.find("=W00+NIV").check
    assert finder.find("=D00+KEG").room == "УТОЧНИТЬ"


def test_book_lists_only_rooms_of_substation() -> None:
    words = _ring_page(1, 1, [("=H02+U1", [("-F610", "7SJ645")], "BЛ-35кB")])
    words.append(_w("=H40+S1", 500, 300))
    project = extract([build_page(1, 1143, 802, words, _segments(1))])
    sheets = {s.name: s for s in book.build_book(project, _rules(), "Тест")}
    rooms, cabinets = sheets[book.ROOMS], sheets[book.CABINETS]
    assert isinstance(rooms, FormSheet) and isinstance(cabinets, FormSheet)
    names = [row[1] for row in rooms.rows]
    assert "ОРУ-35" in names and not {"ОРУ-110", "ОРУ-220", "КРУ-10кВ"} & set(names)
    assert {row[3]: row[-1] for row in cabinets.rows} == {
        "=H02+U1": "по коду — проверить",
        "=H40+S1": "по коду",
    }


def test_clamp_cabinet_named_by_code() -> None:
    """Шкаф зажимов ТН (до 4 секций) назван по коду; название из проекта важнее, без правила — «ВПИСАТЬ»."""
    codes = ("=E40+SV1", "=E40+SV4", "=E40+SV5", "=E40+S0_VT1", "=D40+SV2")
    words = [_w(code, 300, 300 + 60 * i) for i, code in enumerate(codes)]
    words += [_w("Привод", 300, 492), _w("Шкаф", 300, 552)]
    project = extract([build_page(1, 1143, 802, words, _segments(1))])
    names = {row.code: row.name for row in book.cabinet_rows(project, _rules())}
    assert names == {
        "=E40+SV1": "Шкаф зажимов ТН-110кВ 1СШ (DC2)",
        "=E40+SV4": "Шкаф зажимов ТН-110кВ 4СШ (DC2)",
        "=E40+SV5": book.NO_NAME,
        "=E40+S0_VT1": "Шкаф зажимов ячейки",  # инженеры называют так, подпись схемы не берётся
        "=D40+SV2": "Шкаф",
    }


def test_patch_box_code_in_any_case() -> None:
    assert [cabinet_prefix(c) for c in ("+A_Patch-C1", "+A_PATCH-C1")] == ["+A_Patch", "+A_PATCH"]


def test_unread_panel_and_sensor_without_designation_are_logged() -> None:
    panel = [_w("=W00+N1", 100, 100), _w("ЩПТ", 100, 110), _w("п.", 100, 120), _w("П-1", 114, 120)]
    bom = [_w("Ведомость", 500, 760), _w("оборудования", 570, 760), _w("коммуникационных", 660, 760)]
    bom += [_w("сетей", 780, 760), _w("7KG6000-8EB", 100, 100), _w("15", 300, 100)]
    pages = [build_page(1, 1143, 802, panel, []), build_page(2, 1143, 802, bom, [])]
    assert [(e.kind, e.value) for e in extract(pages).log] == [
        ("Панель не распознана", "=W00+N1: «П-1»"),
        ("Не распознан", "7KG6000-8EB"),
    ]


def _filled_book() -> dict[str, list[list[object]]]:
    """Книга с одним терминалом кольца №1, как её прочитает нарезка."""
    words = _ring_page(1, 1, [("=D02+U1", [("-F610", "7UT613")], "CB-220")])
    project = extract([build_page(1, 1143, 802, words, _segments(1))])
    return form_values(book.build_book(project, _rules(), "Тест"))


def test_split_summaries_have_values() -> None:
    sheets = _filled_book()
    extra: dict[str, object] = {"Присоединение": "=D02+U1", "СЕГМЕНТ": 6, "Число абонентов": 9}
    header = sheets[book.IEC103][0]
    sheets[book.IEC103].append([extra.get(str(title)) for title in header])
    survey, _ = read_book(sheets)
    assert survey is not None
    [com] = [f for f in split_book(survey, _rules().limits) if f.name.endswith("COM.xlsx")]
    totals = {
        s.name: [[c.value if isinstance(c, Formula) else c for c in r][2] for r in s.summaries[0].rows]
        for s in com.sheets
        if isinstance(s, FormSheet)
    }
    assert totals == {book.EN100: [1], book.DIGSI: [0, 0], book.IEC103: [0, 0, 0, 0, 0, 9, 9]}


def test_split_warns_about_missing_and_repeated_codes() -> None:
    sheets = _filled_book()
    cabinets = sheets[book.CABINETS]
    [source] = [r for r in cabinets if r[3] == "=D02+U1"]
    cabinets += [list(source), [None, None, None, None, "Новый шкаф"], [99]]
    _, issues = read_book(sheets)
    assert [(i.code, i.value, i.row) for i in issues] == [
        ("book.no_code", "Новый шкаф", len(cabinets) - 1),
        ("book.repeated_cabinet", "=D02+U1", None),
    ]


def test_en100_row_without_key_warns() -> None:
    rows = [["Ключ (Модель_HW)", "EN100-Modul"], ["7UT613_EE", "да"], ["", "нет"], ["", ""]]
    entries, issues = read_en100_directory({"Справочник_EN100": rows})
    assert entries is not None and len(entries) == 1
    assert [(i.code, i.row) for i in issues] == [("en100.no_key", 3)]


def test_patch_box_room_does_not_depend_on_case() -> None:
    rooms = [RoomFinder(RoomEvidence(), _rules(), []).find(code).room for code in ("+A_Patch", "+A_PATCH")]
    assert rooms[0] == rooms[1]
