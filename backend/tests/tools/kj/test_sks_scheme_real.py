"""Прогон «Схем СКС» (этап 1: PDF → Excel) на КЖ ПС Туркибас из docs/ (локально; без файла тест пропускается).

«КЖ_пример_эталон.xlsx» в docs — только образец оформления, к этому PDF не относится: построчно не сверяется.
"""

from pathlib import Path

import pytest
from ezdxf.entities.mtext import MText
from ezdxf.filemanagement import readfile
from python_calamine import CalamineWorkbook

from app.domain.tools.kj.sks_scheme import layout
from app.tools.base import ToolFile
from app.tools.kj.sks_scheme import SksSchemeTool, load_rules
from tests.domain.kj.test_sks_scheme_layout import check_routes, crossings

DOCS = Path(__file__).resolve().parents[4] / "docs"
PDF = DOCS / "1102796-2025-1-1-CC_КЖ.pdf"
DIRECTORY = DOCS / "ПС Туркибас Помещения-шкафы. Ред 3.xlsx"


def test_default_rules_load() -> None:
    rules, issues = load_rules()
    assert issues == [] and rules is not None
    assert rules.groups.classify("=HRS-03*") is not None
    assert rules.schemes.rules[rules.schemes.classify("509427", "8x0,25") or 0].name == "Коммуникации"


@pytest.mark.skipif(not (PDF.exists() and DIRECTORY.exists()), reason="нет docs/ с КЖ в PDF")
def test_real_pdf(tmp_path: Path) -> None:
    tool = SksSchemeTool()
    files = {"kj": ToolFile(PDF), "directory": ToolFile(DIRECTORY)}
    prepared = tool.prepare(files)
    # Шкафы без справочника (ТЗ, п. 4.3); =X00+W4, =X00+EXT и =D00+RR в справочник добавлены
    assert {i.value for i in prepared.issues if i.code == "sks.unknown_node"} == {
        "=D00+R12", "=X00+OUTSIDE", "=СГП+RP50S_A74",
    }  # fmt: skip
    assert all(i.code == "sks.unknown_node" for i in prepared.issues)
    data = prepared.data
    assert data is not None and data.journal is not None
    # WDB101–WDB114, WBT102, WBT202; существующий WOP1 (A_Patch → B_Patch) берётся
    assert data.journal.skipped_existing == 16

    analysis = data.analysis
    data_groups = data.journal.groups
    assert (analysis.total, len(analysis.intra), len(analysis.no_endpoint), analysis.on_schemes()) == (
        125,
        43,
        1,
        81,
    )
    # Все 1,5-метровые перемычки колец (W2R02, W2R04 …) — внутри одного шкафа; коротких между шкафами нет
    assert analysis.short == []
    assert any(c.number == "=D00-WB200*" for c, _ in analysis.intra)  # =X00+W1-B4-P2 → =X00+W1-B41
    assert [s.name for s in analysis.schemes] == ["Оптика", "Коммуникации", "Медь"]
    matches = {n.code: n.match for n in analysis.nodes.values()}
    assert matches["=X00+B_PATCH"] is not None and matches["=X00+B_PATCH"].entry.code == "+В_Patch"
    assert matches["=D00+LER"] is not None and matches["=D00+LER"].entry.name == "ЛАЗ СДТУ"
    comm = analysis.schemes[1]
    w1_w2 = next(b for b in comm.bundles if {b.a, b.b} == {"=X00+W1", "=X00+W2"})
    assert [c.number for c in w1_w2.cables] == ["=D00-WE1.5*", "=D00-WE1.6*", "=D00-WE2.4*", "=D00-WE2.5*"]

    for scheme in analysis.schemes:
        drawing = layout.build(scheme, analysis.nodes)
        check_routes(drawing)
        assert crossings(drawing) == 0, scheme.name

    out, *schemes, report_path = tool.run(files, tmp_path, {})
    assert [p.name for p in schemes] == ["Схема_Оптика.dxf", "Схема_Коммуникации.dxf", "Схема_Медь.dxf"]
    assert report_path.name == "Отчет_проверки.xlsx"
    doc = readfile(schemes[1])
    assert doc.dxfversion == "AC1024"
    assert {layer.dxf.name for layer in doc.layers} >= {
        "NODES",
        "NODES_UNKNOWN",
        "CABLES_BUNDLE",
        "LABELS_CALLOUTS",
    }
    texts = [e.text for e in doc.modelspace().query("MTEXT") if isinstance(e, MText)]
    # Пучок W1–W2: каждый кабель — своя линия и своя подпись
    assert {"=D00-WE1.5*", "=D00-WE1.6*", "=D00-WE2.4*", "=D00-WE2.5*"} <= set(texts)
    assert not doc.modelspace().query("LWPOLYLINE[layer=='CABLES_BUNDLE']")
    # Существующий WOP1 между A_Patch и B_Patch — пунктиром на CABLES_EXIST
    optics = readfile(schemes[0])
    assert len(optics.modelspace().query("LWPOLYLINE[layer=='CABLES_EXIST']")) == 1
    assert out.name == "1102796-2025-1-1-CC_КЖ.xlsx"
    book = CalamineWorkbook.from_path(str(out))
    assert book.sheet_names == ["Вновь прокладываемый кабель"]
    rows = book.get_sheet_by_index(0).to_python()
    data = [[v if isinstance(v, float) else str(v) for v in r] for r in rows[2:]]
    numbers = [str(r[1]) for r in data]

    # Внутри одного шкафа (=X00+W1-B1 → =X00+W1-B2 и т. п.) и короткие кабели в Excel не выводятся
    assert len(numbers) == 125 - 43 == len(set(numbers))
    assert not set(numbers) & analysis.not_drawn()
    assert "=D00-WE1.1*" not in numbers and "=D00-WB200*" not in numbers
    # Без «*» — только существующий кабель между оптическими коробками
    assert [n for n in numbers if not n.endswith("*")] == ["=D00-WOP1"]
    assert numbers[0] == "=DC-W154*"  # DC-W стоит в конце PDF, но первым в своей группе
    excel_groups = [str(r[0]) for r in data if r[0]]
    assert excel_groups == [name for name, _ in data_groups if name in excel_groups]

    # Монтажные единицы (до исключения внутришкафных) — по docs/Справочник_Монтажные_единицы_кабелей.xlsx
    # (лист «Реестр_кабелей_КЖ»)
    assert {name: len(cables) for name, cables in data_groups} == {
        "Кабель питания": 16,
        "Цепи гарантированного питания (СГП)": 1,
        "Двойное оптоволоконное кольцо МЭК 61850 №1": 11,
        "Двойное оптоволоконное кольцо МЭК 61850 №2": 22,
        "Разветвительные коробки оптоволоконного кабеля (магистраль ОПУ–РЩ)": 1,
        "Коммуникационная сеть (оптический аплинк между шкафами СМиУ)": 2,
        "МЭК 60870-5-103. Сеть передачи данных REG-DA": 6,
        "МЭК 60870-5-103. Сеть передачи данных с изм. датчиков SIMEAS T": 6,
        "MODBUS RTU. Сеть передачи данных с Метеостанцией": 3,
        "Сеть DIGSI. Шина №1": 4,
        "Патч-корды Ethernet": 29,
        "МЭК 60870-5-104. Каналы связи с РДЦ и удалённый доступ (ЛАЗ)": 3,
        "Кабели ОПУ (цепи дискретных входов/выходов DI/DO)": 14,
        "Цепи аналоговых входов (AI)": 5,
        "Сигнализация (внутренняя и наружная сирены)": 2,
    }
    modbus = next(cables for name, cables in data_groups if name.startswith("MODBUS"))
    assert "=HRS-03*" in [c.number for c in modbus]

    by_number = {r[1]: r for r in data}
    # Кабель, перенесённый со стр. 2 на стр. 3: берётся первая строка
    # «Откуда»/«Куда»: сверху «Помещение: Экспликация» из справочника, снизу адрес — в одной ячейке
    assert by_number["=D00-W289*"][5:8] == [
        "ОПУ.ГЩУ: Шкаф СМиУ SICAM PAS\n=X00+W1-X1",
        "РЩ: УДГР Т-1/2\n=H500+W1-X1",
        110.0,
    ]
    assert by_number["=D00-W501*"][6] == "Метеостанция\n=X00+EXT-H501"  # помещения нет
    assert by_number["=D00-W502*"][6] == "=X00+OUTSIDE-H502"  # шкафа нет в справочнике
    # «Откуда» есть только в строке-продолжении — строки-продолжения не учитываются
    assert by_number["=D00-PS32*"][5] == ""
    assert by_number["=D00-W2R01*"][7] == 30.0
    assert "=D00-W2R02*" not in by_number  # перемычка 1,5 м внутри =H40+U2
    assert by_number["=D00-W272*"][5] == "=СГП+RP50S_A74-XN"
