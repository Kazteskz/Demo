"""Прогон «Схем СКС» (этап 1: PDF → Excel) на КЖ ПС Туркибас из docs/ (локально; без файла тест пропускается).

«КЖ_пример_эталон.xlsx» в docs — только образец оформления, к этому PDF не относится: построчно не сверяется.
"""

from pathlib import Path

import pytest
from ezdxf.entities.text import Text
from ezdxf.filemanagement import readfile
from openpyxl import Workbook
from python_calamine import CalamineWorkbook

from app.domain.tools.kj.sks_scheme import layout
from app.domain.tools.kj.sks_scheme.journal import OUTPUT_SHEET
from app.tools.base import ToolFile
from app.tools.kj.sks_scheme import SksSchemeTool, load_rules
from tests.domain.kj.test_sks_scheme_layout import check_frame, check_routes, crossings
from tests.tools.kj.test_sks_scheme_dxf import check_labels_between_lines, check_simple, check_text_inside

DOCS = Path(__file__).resolve().parents[4] / "docs" / "Создание кж и скс схем"
PDF = DOCS / "1102796-2025-1-1-CC_КЖ.pdf"
OLD_DIRECTORY = DOCS / "ПС Туркибас Помещения-шкафы. Ред 3.xlsx"


def turkibas_directory(folder: Path) -> Path:
    """Справочник Туркибаса в нынешнем формате: есть только старый, полное наименование собирается из его
    столбцов «Помещение» и «Экспликация»."""
    old = CalamineWorkbook.from_path(str(OLD_DIRECTORY))
    header, *rows = old.get_sheet_by_name("Шкафы").to_python()
    code, room, name = (header.index(title) for title in ("Присоединение", "Помещение", "Экспликация"))
    book = Workbook()
    cabinets = book.create_sheet("Шкафы")
    cabinets.append(["Присоединение", "Полное наименование в проекте PAS"])
    for row in rows:
        cabinets.append([row[code], ": ".join(str(row[i]).strip() for i in (room, name) if row[i])])
    rooms = book.create_sheet("Помещения")
    for row in old.get_sheet_by_name("Помещения").to_python():
        rooms.append(["" if value == "ШИФР" else value for value in row])
    for sheet in (cabinets, rooms):  # коды «=…» — текст, а не формулы
        for cells in sheet.iter_rows():
            for c in cells:
                if c.data_type == "f":
                    c.data_type = "s"
    path = folder / "ПС Туркибас. Наименование шкафов.xlsx"
    book.save(path)
    return path


def test_default_rules_load() -> None:
    rules, issues = load_rules()
    assert issues == [] and rules is not None
    assert rules.groups.classify("=HRS-03*") is not None
    cases = {  # номера со скриншотов КЖ ПС Мусрепов, «WS и W8 — оптика, WB — метеостанция»
        ("=D00-WS4*", "=X00+W1", "=X00+A_PATCH"): "Оптические кабели",
        ("=D00-WS22", "=X00+C_PATCH", "=H03+U1"): "Оптические кабели",
        ("=E05-W801a", "=X00+A_PATCH", "=E01+U1"): "Оптические кабели",
        ("=D00-W5", "=X00+A_PATCH", "=E01+U1"): "Оптические кабели",
        ("=D00-WB600*", "=X00+EXT", "=X00+W1"): "MODBUS RTU. Сеть передачи данных с Метеостанцией",
        ("=D00-WB200*", "=X00+EXT", "=X00+W1"): "MODBUS RTU. Сеть передачи данных с Метеостанцией",
        (
            "=D00-WB200*",
            "=X00+W1",
            "=X00+W1",
        ): "МЭК 60870-5-103. Сеть передачи данных с изм. датчиков SIMEAS T",
        ("=D00-WS3*", "=X00+W1", "=X00+A_PATCH"): (
            "МЭК 60870-5-103. Сеть передачи данных с изм. датчиков SIMEAS T"
        ),
        ("=D00-WBT113_2", "=D00+W53", "=D00+W54"): (  # ПС Кемпірсай: вторая часть WBT113
            "МЭК 60870-5-103. Сеть передачи данных с изм. датчиков SIMEAS T"
        ),
        ("=D00-W1001_2*", "=X00+W1", "=H01+U1"): "МЭК 60870-5-103. Сеть передачи данных REG-DA",
        ("=B00-W1R01*", "=X00+W1", "=B_014+U1"): "Двойное оптоволоконное кольцо МЭК 61850 №1",  # ПС Алматы
        ("=B00-W186*", "=X00+W1", "=X00+EXT"): "Кабели ОПУ (цепи дискретных входов/выходов DI/DO)",
        ("=B00-WBT105.1", "=B00+W53", "=B00+W53"): (
            "МЭК 60870-5-103. Сеть передачи данных с изм. датчиков SIMEAS T"
        ),
        ("=B00-WDB401", "=PA00+R7", "=PA00+R8"): "Сеть DIGSI. Шина №1",
        ("=K102+S1-WCB1", "=K102+S1", "=K10+U1"): "КРУ",
        ("=K202+S1-WDB1.1", "=K202+S1", "=K10+U1"): "КРУ",
        ("=L05+S1-WCB1", "=L05+S1", "=L10+U1"): "КРУ",
        ("=WCB101", "=K101+S1", "=K102+S1"): "КРУ",
        ("=D00-WDB109", "=D05+U1", "=K10+U1"): "Сеть DIGSI. Шина №1",
        ("=D00-WS1*", "=X00+W1", "=X00+A_PATCH"): "МЭК 60870-5-103. Сеть передачи данных REG-DA",
    }
    for (number, *cabinets), name in cases.items():
        found = rules.groups.classify(number, cabinets)
        assert found is not None and found.name == name, number
    assert rules.schemes.rules[rules.schemes.classify("509427", "8x0,25") or 0].name == "Коммуникации"
    # Шина RS485 между ячейками (Siemens)
    bus = rules.schemes.classify("7XV5103", "", "=L102+S1-WDB1", ("=L102+S1", "=L201+S1"))
    assert bus is not None and rules.schemes.rules[bus].name == "Коммуникации"


@pytest.mark.skipif(not (PDF.exists() and OLD_DIRECTORY.exists()), reason="нет docs/ с КЖ в PDF")
def test_real_pdf(tmp_path: Path) -> None:
    tool = SksSchemeTool()
    files = {"kj": ToolFile(PDF), "directory": ToolFile(turkibas_directory(tmp_path))}
    prepared = tool.prepare(files)
    # Шкафы без справочника (ТЗ, п. 4.3); =X00+W4, =X00+EXT и =D00+RR в справочник добавлены
    assert {i.value for i in prepared.issues if i.code == "sks.unknown_node"} == {
        "=D00+R12", "=X00+OUTSIDE", "=СГП+RP50S_A74",
    }  # fmt: skip
    other = [(i.code, (i.value or "").split()[0]) for i in prepared.issues if i.code != "sks.unknown_node"]
    assert other == [("sks.no_endpoint", "=D00-PS32*")]  # в КЖ у кабеля пусто «Откуда»
    data = prepared.data
    assert data is not None and data.journal is not None
    existing = {f"=D00-WDB{n}" for n in range(101, 115)} | {"=D00-WBT102", "=D00-WBT202"}

    analysis = data.analysis
    data_groups = data.journal.groups
    assert (analysis.total, len(analysis.intra), len(analysis.no_endpoint), analysis.on_schemes()) == (
        141,
        43,
        1,
        97,
    )
    assert any(c.number == "=D00-WB200*" for c, _ in analysis.intra)  # =X00+W1-B4-P2 → =X00+W1-B41
    assert [s.name for s in analysis.schemes] == ["Оптика", "Коммуникации", "Медь"]
    matches = {n.code: n.match for n in analysis.nodes.values()}
    assert matches["=X00+B_PATCH"] is not None and matches["=X00+B_PATCH"].entry.code == "+В_Patch"
    assert matches["=D00+LER"] is not None and matches["=D00+LER"].entry.name == "ЛАЗ СДТУ"
    comm = analysis.schemes[1]
    assert existing <= {c.number for b in comm.bundles for c in b.cables}
    w1_w2 = next(b for b in comm.bundles if {b.a, b.b} == {"=X00+W1", "=X00+W2"})
    assert [c.number for c in w1_w2.cables] == ["=D00-WE1.5*", "=D00-WE1.6*", "=D00-WE2.4*", "=D00-WE2.5*"]

    for scheme in analysis.schemes:
        drawing = layout.build(scheme, analysis.nodes)
        check_routes(drawing)
        check_frame(drawing)
        assert drawing.scale * layout.TEXT_H > 1.9  # мм: читается на А3
        assert crossings(drawing) == 0, scheme.name

    out, *schemes, report_path = tool.run(files, tmp_path, {})
    assert [p.name for p in schemes] == ["Схема_Оптика.dxf", "Схема_Коммуникации.dxf", "Схема_Медь.dxf"]
    assert report_path.name == "Отчет_проверки.xlsx"
    # Полученный Excel на входе: тот же КЖ и те же кабели на схемах
    excel = files | {"kj": ToolFile(out, OUTPUT_SHEET)}
    again = tool.prepare(excel)
    assert again.data is not None and again.data.analysis.on_schemes() == analysis.on_schemes()
    (tmp_path / "2").mkdir()
    second, *_ = tool.run(excel, tmp_path / "2", {})
    tables = [CalamineWorkbook.from_path(str(p)).get_sheet_by_index(0).to_python() for p in (out, second)]
    assert second.name == out.name and tables[0] == tables[1]
    doc = readfile(schemes[1])
    assert doc.dxfversion == "AC1024"
    assert {layer.dxf.name for layer in doc.layers} >= {
        "NODES",
        "NODES_UNKNOWN",
        "CABLES_BUNDLE",
        "LABELS_CALLOUTS",
    }
    texts = [e.dxf.text for e in doc.modelspace().query("TEXT") if isinstance(e, Text)]
    # Пучок W1–W2: каждый кабель — своя линия и своя подпись
    assert {"(=D00-WE1.5*)", "(=D00-WE1.6*)", "(=D00-WE2.4*)", "(=D00-WE2.5*)"} <= set(texts)
    assert not doc.modelspace().query("LWPOLYLINE[layer=='CABLES_BUNDLE']")
    # Существующие — пунктиром: 16 на «Коммуникациях» и WOP1 между A_Patch и B_Patch на «Оптике»
    lines = [
        [e for e in layout.build(s, analysis.nodes).entities if e.layer == "CABLES_EXIST"]
        for s in analysis.schemes
    ]
    assert [len(items) for items in lines] == [1, 16, 0]
    for path in schemes:
        check_simple(path)
        check_text_inside(path)
        check_labels_between_lines(path)
    assert out.name == "1102796-2025-1-1-CC_КЖ.xlsx"
    book = CalamineWorkbook.from_path(str(out))
    assert book.sheet_names == ["Вновь прокладываемый кабель"]
    rows = book.get_sheet_by_index(0).to_python()
    data = [[v if isinstance(v, float) else str(v) for v in r] for r in rows[2:]]
    assert all(str(r[1]).startswith("(") and str(r[1]).endswith(")") for r in data)  # как в PDF
    numbers = [str(r[1])[1:-1] for r in data]

    # В Excel — все кабели входного файла: и внутри шкафа, и существующие
    assert len(numbers) == 141 == len(set(numbers))
    assert {"=D00-WE1.1*", "=D00-WB200*", "=D00-W2R02*"} <= set(numbers)
    assert {n for n in numbers if not n.endswith("*")} == existing | {"=D00-WOP1"}
    assert numbers[0] == "=DC-W154*"  # DC-W стоит в конце PDF, но первым в своей группе
    excel_groups = [str(r[0]) for r in data if r[0]]
    assert excel_groups == [name for name, _ in data_groups]

    # Монтажные единицы — по docs/Справочник_Монтажные_единицы_кабелей.xlsx
    # (лист «Реестр_кабелей_КЖ»)
    assert {name: len(cables) for name, cables in data_groups} == {
        "Кабель питания": 16,
        "Цепи гарантированного питания (СГП)": 1,
        "Двойное оптоволоконное кольцо МЭК 61850 №1": 11,
        "Двойное оптоволоконное кольцо МЭК 61850 №2": 22,
        "Разветвительные коробки оптоволоконного кабеля (магистраль ОПУ–РЩ)": 1,
        "Коммуникационная сеть (оптический аплинк между шкафами СМиУ)": 2,
        "МЭК 60870-5-103. Сеть передачи данных REG-DA": 6,
        "МЭК 60870-5-103. Сеть передачи данных с изм. датчиков SIMEAS T": 8,
        "MODBUS RTU. Сеть передачи данных с Метеостанцией": 3,
        "Сеть DIGSI. Шина №1": 18,
        "Патч-корды Ethernet": 29,
        "МЭК 60870-5-104. Каналы связи с РДЦ и удалённый доступ (ЛАЗ)": 3,
        "Кабели ОПУ (цепи дискретных входов/выходов DI/DO)": 14,
        "Цепи аналоговых входов (AI)": 5,
        "Сигнализация (внутренняя и наружная сирены)": 2,
    }
    modbus = next(cables for name, cables in data_groups if name.startswith("MODBUS"))
    assert "=HRS-03*" in [c.number for c in modbus]

    by_number = dict(zip(numbers, data, strict=True))
    # Кабель, перенесённый со стр. 2 на стр. 3: берётся первая строка
    # «Откуда»/«Куда»: сверху «Помещение: Название» из справочника, снизу адрес — в одной ячейке
    assert by_number["=D00-W289*"][5:8] == [
        "ОПУ.ГЩУ: Шкаф СМиУ SICAM PAS\n=X00+W1-X1",
        "РЩ: Шкаф УДГР Т-1/2\n=H500+W1-X1",
        110.0,
    ]
    assert by_number["=D00-W501*"][6] == "Метеостанция\n=X00+EXT-H501"  # помещения нет
    assert by_number["=D00-W502*"][6] == "=X00+OUTSIDE-H502"  # шкафа нет в справочнике
    # «Откуда» есть только в строке-продолжении — строки-продолжения не учитываются
    assert by_number["=D00-PS32*"][5] == ""
    assert by_number["=D00-W2R01*"][7] == 30.0
    assert by_number["=D00-W2R02*"][7] == 1.5  # перемычка внутри =H40+U2
    assert by_number["=D00-W272*"][5] == "=СГП+RP50S_A74-XN"
