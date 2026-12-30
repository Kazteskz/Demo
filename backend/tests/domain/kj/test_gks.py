"""Тесты ГКС: группировка по типу, патч-корды поштучно, существующие кабели и проверки листа."""

from app.domain.tools.kj.gks import drawing, logic, spec
from app.domain.tools.kj.gks.logic import SpecCable
from app.domain.tools.kj.gks.pdf import read_pdf
from app.domain.tools.kj.gks.spec import BLANK, SpecOptions, SpecRow
from app.domain.tools.kj.sks_scheme.journal import PageTables

SHEET = logic.DEFAULT_SHEET
HEADER: list[list[object]] = [
    ["Монт. единица", "№  кабеля", "Марка кабеля", "Жильность x сечение", "Кол-во", "Направление", "",
     "Длина (м)", "", "Примечание"],
    ["", "", "", "", "", "Откуда", "Куда", "проект", "факт", ""],
]  # fmt: skip


def gks_rows(*cables: tuple[str, str, object, str]) -> list[list[object]]:
    """Лист КЖ с кабелями (марка, жильность, длина проект, примечание)."""
    data: list[list[object]] = [
        ["", f"=K{i}", brand, cores, 2, "=D01+U1", "=X00+W1", length, "", note]
        for i, (brand, cores, length, note) in enumerate(cables, start=1)
    ]
    return HEADER + data


def build(rows: list[list[object]]) -> list[SpecRow]:
    """Спецификация после проверки без ошибок."""
    layout, issues = logic.validate(rows, SHEET)
    assert [i for i in issues if i.severity == "error"] == []
    assert layout is not None
    return spec_rows(logic.read_cables(rows, layout))


def spec_rows(cables: list[SpecCable], groups: list[str] | None = None) -> list[SpecRow]:
    """Спецификация без разделителей по группам (по умолчанию — входящим сами)."""
    chosen = logic.select(cables, logic.default_groups(cables) if groups is None else groups)
    return spec.build(chosen, SpecOptions(separators=False))


def test_spec_groups_cables_and_counts_patch_cords() -> None:
    rows = gks_rows(
        ("NYCY", "10x1.5", 30, ""),
        ("6XV8100 LC-LC", "2xFO", "7", ""),
        ("NYCY", "10x1,5", "12,5", ""),
        ("6XV8100 LC-LC", "2xFO", 1.5, ""),
        ("6XV8100 LC-LC", "2xFO", 7, ""),
        ("LiYCY", "3x0.14+SH", "", ""),
        ("LiYCY", "3x0.14+SH", "", "Существующий кабель"),
    )
    assert build(rows) == [
        SpecRow("6XV8100 LC-LC 1,5 м", "", "SIEMENS", 1.5, 1),
        SpecRow("6XV8100 LC-LC 7,0 м", "", "SIEMENS", 7.0, 2),
        SpecRow("LiYCY 3x0,14+SH", length=0.0),
        SpecRow("NYCY 10x1,5", length=42.5),
    ]


def test_dash_in_length_and_missing_brand_are_errors() -> None:
    rows = gks_rows(("NYCY", "3x1.5", "-", ""), ("", "3x1.5", 5, ""))
    _, issues = logic.validate(rows, SHEET)
    assert [(i.code, i.row) for i in issues] == [("length.not_number", 3), ("gks.no_brand", 4)]


def test_data_right_of_note_is_warning() -> None:
    rows = gks_rows(("NYCY", "3x1.5", 5, ""))
    rows[2].append("лишнее")
    _, issues = logic.validate(rows, SHEET)
    assert [(i.severity, i.code, i.row) for i in issues] == [("warning", "gks.outside_table", 3)]


def test_missing_columns() -> None:
    layout, issues = logic.validate([["№ кабеля", "Откуда"]], SHEET)
    assert layout is None
    assert {i.code for i in issues} == {"table.missing_column"}
    assert "шаблонный КЖ" in issues[0].message


def test_column_order_does_not_matter() -> None:
    rows = gks_rows(
        ("NYCY", "3x1.5", 5, ""), ("6XV8100", "2xFO", 7, ""), ("LiYCY", "2x1", "", "Существующий кабель")
    )
    order = [9, 3, 7, 0, 2, 5, 1, 8, 6, 4]  # «Примечание» — первым, «Марка» и «Жильность» — местами
    shuffled = [[row[i] for i in order] for row in rows]
    layout, issues = logic.validate(shuffled, SHEET)
    assert issues == []
    assert layout is not None
    assert spec_rows(logic.read_cables(shuffled, layout)) == build(rows)


def test_eplan_header_with_latin_lookalikes() -> None:
    header: list[object] = ["Hoмep кaбeля", "Tип кaбeля", "Жильнocть X Ceчeниe", "Пpoeктнaя", "Пpимeчaниe"]
    rows = [header, ["(=D00-W1*)", "NYCY", "3x1,5", 5, "Вновь прокладываемый кабель"]]
    assert build(rows) == [SpecRow("NYCY 3x1,5", length=5.0)]


def pdf_page(*rows: tuple[str, str, str, str, str, str, str]) -> list[PageTables]:
    """Страница PDF: (номер, тип, жильность, откуда, куда, длина, примечание)."""
    header = [
        "Hoмep кaбeля",
        "Tип кaбeля",
        "Жильнocть X Ceчeниe",
        "Oткyдa",
        "Kyдa",
        "Длинa (м)",
        "Пpимeчaниe",
    ]
    return [PageTables(1, True, [[header, *(list(row) for row in rows)]])]


A, B, NEW, OLD = "=X00+W1-X1", "=X00+W2-X1", "Вновь прокладываемый кабель", "Существующий кабель"


def test_pdf_cables_counted_once() -> None:
    cables, issues = read_pdf(
        pdf_page(
            ("(=D00-W1*)", "ОВК-HF-2Г", "2xFO", A, B, "7", NEW),
            ("", "", "x", "=X00+W3-X1", "=X00+W4-X1", "", ""),  # второе соединение под тем же номером
            ("(=D00-W2*)", "ОВК-HF-1Г", "2xFO", A, B, "1,5", NEW),
            ("(=D00-W3*)", "NYCY", "3x1,5", A, B, "", NEW),
            ("(=D00-W4)", "7XV5103", "2x0,14", A, B, "4", "Новый"),
            ("(=D00-W5)", "NYCY", "3x1,5", A, B, "-", OLD),
            ("(=D00-W6)", "NYCY", "3x1,5", A, B, "9", "Демонтируемый кабель"),
        )
    )
    assert cables is not None
    assert [(i.severity, i.code) for i in issues] == [
        ("warning", "kj.second_link"),
    ]
    defaults = logic.default_groups(cables)
    assert [i.code for i in logic.selection_issues(cables, defaults)] == ["gks.dismantled"]
    assert [(i.code, i.value) for i in logic.check_cables(cables)] == [
        ("gks.no_length", "=D00-W3*"),
        ("gks.unmarked", "=D00-W4 (Новый)"),
    ]
    assert [(r.cable_type, r.length, r.quantity) for r in spec_rows(cables)] == [
        ("NYCY 3x1,5", 0.0, None),
        ("ОВК-HF-1Г 1,5 м", 1.5, 2),
        ("ОВК-HF-2Г 7,0 м", 7.0, 1),
        ("7XV5103 2x0,14", 4.0, None),
    ]


def test_other_project_cables_are_left_out_unless_chosen() -> None:
    other = "Новый каб.по проекту реконструкции КРУ-10кВ"
    cables, issues = read_pdf(
        pdf_page(
            ("(=D00-W1*)", "NYCY", "3x1,5", A, B, "5", "Вновь прокладываемый по проекту"),
            ("(=WCB101)", "", "2x0,14", A, B, "-", other),
            ("(=D00-W2**)", "NYCY", "3x1,5", A, B, "50", other),
        )
    )
    assert cables is not None and issues == []
    assert logic.check_cables(cables) == []
    defaults = logic.default_groups(cables)
    assert [(i.code, i.value) for i in logic.selection_issues(cables, defaults)] == [
        ("gks.other_project", f"=WCB101 ({other})"),
        ("gks.other_project", f"=D00-W2** ({other})"),
    ]
    assert spec_rows(cables) == [SpecRow("NYCY 3x1,5", length=5.0)]
    # Инженер включил и чужие: их ошибки чтения становятся предупреждениями
    both = [*defaults, other]
    assert [(i.severity, i.code) for i in logic.selection_issues(cables, both)] == [
        ("warning", "length.not_number"),
        ("warning", "gks.no_brand"),
    ]
    assert spec_rows(cables, both) == [SpecRow("NYCY 3x1,5", length=55.0), SpecRow("2x0,14", length=0.0)]


def test_note_groups() -> None:
    def cable(number: str, note: str) -> SpecCable:
        return SpecCable(number, "NYCY", "3x1,5", 5, note)

    cables = [cable("W1*", NEW), cable("W2*", NEW), cable("W3**", NEW), cable("W4", OLD), cable("W5", "")]
    cables.append(cable("W6", "Демонтируемый кабель"))
    assert [(g.name, g.count, g.default) for g in logic.note_groups(cables)] == [
        (NEW, 2, True),
        ("Без примечания", 1, True),
        (f"{NEW} (номер с «**»)", 1, False),
        ("Демонтируемый кабель", 1, False),
        (OLD, 1, False),
    ]


def test_pdf_errors() -> None:
    _, issues = read_pdf(
        pdf_page(("(=W1*)", "NYCY", "3x1,5", A, B, "-", NEW), ("(=W2*)", "", "3x1,5", A, B, "5", NEW))
    )
    assert [(i.severity, i.code, i.value) for i in issues] == [
        ("error", "length.not_number", "=W1*: -"),
        ("error", "gks.no_brand", "=W2*"),
    ]
    assert [i.code for i in read_pdf([PageTables(1, False, [])])[1]] == ["pdf.no_text"]


def test_dismantling_journal_is_counted_and_existing_only_is_error() -> None:
    cables, issues = read_pdf(pdf_page(("(=W1)", "NYCY", "3x1,5", A, B, "5", "Демонтируемый кабель")))
    assert cables is not None and issues == [] and len(spec_rows(cables)) == 1
    cables, _ = read_pdf(pdf_page(("(=W1)", "NYCY", "3x1,5", A, B, "5", OLD)))
    assert cables is not None
    assert [(i.severity, i.code) for i in logic.check_cables(cables)] == [("warning", "gks.no_new")]
    assert [(i.severity, i.code) for i in logic.check_cables([])] == [("error", "gks.no_cables")]


def test_blocks_order_names_and_options() -> None:
    def cable(brand: str, cores: str, length: float) -> SpecCable:
        return SpecCable("W*", brand, cores, length, NEW)

    cables = [
        cable("509427", "8x0.25", 10),
        cable("NYCY", "10x1,5", 5),
        cable("NYCY", "2х6", 5),  # «х» — буква кириллицы
        cable("NYCY", "2x6", 0.5),
        cable("STP Cord RJ45", "8x0,14", 3),
        cable("LiYCY", "2x0,34+SH", 1),
        cable("ОВК-Б-нг(А)-HF-1Г ST-ST", "2xFO", 3),
        cable("ОВК-Б-нг(А)-HF-2Г LC-LC", "2xFO", 100),
        cable("ОВК-Б-нг(А)-HF-2Г LC-LC", "2xFO", 7),
        cable("ОВК-Б-нг(А)-HF-1Г LC-LC", "2xFO", 1.5),
    ]
    assert [r.texts()[0::3] + r.texts()[4:] for r in spec.build(cables)] == [
        ("ОВК-Б-нг(А) HF – 1Г – 0,5 кН LC-LC 1,5 м", "1,5", "2"),
        ("ОВК-Б-нг(А) HF – 2Г – 2,7 кН LC-LC 7,0 м", "7", "1"),
        ("ОВК-Б-нг(А) HF – 2Г – 2,7 кН LC-LC 100,0 м", "100", "1"),
        ("", "", ""),
        ("ОВК-Б-нг(А) HF – 1Г – 0,5 кН ST-ST 3,0 м", "3", "2"),
        ("", "", ""),
        ("LiYCY 2x0,34+SH", "1", ""),
        ("", "", ""),
        ("NYCY 2x6", "5,5", ""),
        ("NYCY 10x1,5", "5", ""),
        ("", "", ""),
        ("STP Cord RJ45 8x0,14", "3", ""),
        ("", "", ""),
        ("509427 8x0,25", "10", ""),
        ("", "", ""),
    ]
    plain = spec.build(cables, SpecOptions(double_single_fiber=False, separators=False, hide_optional=True))
    assert len(plain) == 8 and plain[0].quantity == 1


def test_pages() -> None:
    row = SpecRow("NYCY 3x1,5", length=1.0)
    assert [len(p) for p in spec.paginate([row] * 29 + [BLANK])] == [30]
    assert [len(p) for p in spec.paginate([row] * 30 + [BLANK])] == [30]  # пустая последняя не помещается
    assert [len(p) for p in spec.paginate([row] * 31 + [BLANK])] == [30, 2]
    assert spec.paginate([row] * 29 + [BLANK, row]) == [[row] * 29, [row]]  # стык листов — без пустых
    assert spec.paginate([BLANK, row, BLANK, BLANK, row]) == [[row, BLANK, row]]
    assert spec.paginate([BLANK]) == []


def test_edited_table_is_read_back() -> None:
    rows = [SpecRow("NYCY 3x1,5", length=334.5), BLANK, SpecRow("ОВК", "", "SIEMENS", 7.0, 2)]
    table: list[list[object]] = [list(spec.TABLE_HEADERS), *(list(r) for r in spec.table_rows(rows))]
    assert spec.read_table(table) == rows
    table[1] = [1, "", None, "", "", ""]  # инженер стёр строку: она уходит вместе с номером
    table[2] = ["", "Новый кабель", "", "", "по месту", ""]
    assert spec.read_table(table) == [SpecRow("Новый кабель", length="по месту"), rows[2]]
    assert spec.read_table([["Другое"], *table[1:]]) is None


def test_drawing_fits_eplan_font() -> None:
    """Ширина надписей в EPLAN 2.4 снята со снимка экрана: при буквах 3,2 мм они не выходят за столбец."""
    widths = {
        "ОВК-Б-нг(А) HF – 2Г – 2,7 кН ST-ST 100,0 м": 107.2,
        "Код заказа": 26.8,
        "Завод-изготовитель": 48.8,
        "Длина, м": 24.4,
        "Кол-во, шт": 25.8,
    }
    items = drawing.draw([SpecRow(next(iter(widths)), "", "", 100.0, 1)])
    edges = sorted({i.start[0] for i in items if isinstance(i, drawing.Line) and i.start[0] == i.end[0]})
    texts = {i.text: i for i in items if isinstance(i, drawing.Text)}
    for text, width in widths.items():
        assert texts[text].height == 3.2
        assert texts[text].x + width < min(edge for edge in edges if edge > texts[text].x)


def test_drawing_size_and_long_text() -> None:
    long = "Очень длинное название завода-изготовителя кабеля"
    items = drawing.draw([SpecRow("NYCY 3x1,5", "", long, 5.0)] * 30, title=True, a3_place=True)
    lines = [i for i in items if isinstance(i, drawing.Line)]
    texts = [i for i in items if isinstance(i, drawing.Text)]
    xs = [x for line in lines for x in (line.start[0], line.end[0])]
    ys = [y for line in lines for y in (line.start[1], line.end[1])]
    assert (min(xs), max(xs), max(ys), round(min(ys), 3)) == (88.0, 347.0, 274.6, 57.6)
    assert sum(line.lineweight == drawing.THICK for line in lines) == 5
    assert texts[0].text == drawing.TITLE and texts[0].centered
    assert {t.height for t in texts if t.text == "NYCY 3x1,5"} == {3.2}
    assert {t.height < 3.2 for t in texts if t.text == long} == {True}
