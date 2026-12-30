"""«Мастер сигналов» на ПС Боран: сверка с листами 33–38 нового проекта, разложенными инженером вручную."""

from pathlib import Path
from xml.etree import ElementTree as ET

import pytest
from openpyxl import Workbook, load_workbook

from app.core.errors import AppError
from app.core.issues import has_errors
from app.tools.base import ToolFile
from app.tools.signals.sas_signals import SasSignalsTool
from app.tools.signals.signal_master import DENSE, WHOLE, SignalMasterTool

DOCS = Path(__file__).resolve().parents[4] / "docs"
SAS = DOCS / "сигналы еплан" / "Старый проект Боран SAS.pdf"
SAMPLE = DOCS / "сигналы еплан" / "Боран_33-38.emp"
DIRECTORY = DOCS / "генерация файлов обследования" / "ПС Боран. Наименование шкафов. Ред 5.xlsx"

pytestmark = pytest.mark.skipif(not SAS.exists(), reason="нет docs/ с проектом ПС Боран")

# Листы 33–38 (=X00+W1), сняты глазами: новый шкаф → питание шкафа и {провод: ряд и клемма}.
# Провода =D40+U1 и два сигнала КРУН инженер изменил, в листах они другие, чем в SAS, — здесь их нет.
REFERENCE = {
    "=W00+N1": ("-X13", {"101": "-X1:23", "103": "-X1:2", "109": "-X1:6", "111": "-X41:18", "113": "-X41:?"}),
    "=W00+N3": ("-X14", {"117": "-X14:2", "119": "-X14:6", "121": "-X14:7", "123": "-X14:?"}),
    "=W00+N2": (
        "-X9",
        {
            "105": "-P101:14", "125": "-X:12", "127": "-X:4", "129": "-X:6", "133": "-X9:8", "135": "-X9:2",
            "137": "-X10:2", "139": "-X9:11", "141": "-X9:14", "143": "-X9:?", "145": "-X9:20",
            "165": "-X10:14", "157": "-X10:8", "159": "-X9:5", "161": "-X10:5", "163": "-X10:11",
            "169": "-X10:20",
        },
    ),
    "=K04+Q1": ("-X1", {"121": "-X1:141", "115": "-X2:10"}),
    "=K01+Q1": ("-X104", {"303": "-X104:3"}),
    "=E40+U1": ("-X4", {"501": "-X4:16", "503": "-X4:17", "505": "-X4:19", "507": "-X4:20", "509": "-X4:15"}),
    "=D00+W12": ("-X200", {"40510": "-X200:2"}),
}  # fmt: skip

type Rows = list[dict[str, object]]


@pytest.fixture(scope="module")
def signals(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Книга «Сигналы из SAS»: одна на все тесты."""
    tool, files = SasSignalsTool(), {"pdf": ToolFile(SAS)}
    prepared = tool.prepare(files)
    assert prepared.data is not None
    return tool.produce(prepared.data, files, tmp_path_factory.mktemp("sas"), {"substation": "Боран"})[0]


def _mapping(path: Path) -> Path:
    """Соответствие шкафов с переименованной ячейкой КРУН."""
    book = Workbook()
    sheet = book.active
    assert sheet is not None
    sheet.append(["Код в SAS", "Код в PAS", "Полное наименование в PAS"])
    for row in (("=K104+U1", "=K04+Q1", "КРУ-10кВ: яч. №4 ТСН-1"), ("=W00+N2", "", "ОПУ. РЩ: ЩПТ СВ")):
        sheet.append(row)
        for cell in sheet[sheet.max_row]:
            cell.data_type = "s"
    book.save(path)
    return path


def _build(signals: Path, out_dir: Path, cabinets: Path, layout: str = DENSE) -> dict[str, Rows]:
    """Листы готового мастера строками по заголовкам."""
    tool = SignalMasterTool()
    files = {"signals": ToolFile(signals), "cabinets": ToolFile(cabinets)}
    prepared = tool.prepare(files)
    assert prepared.data is not None and not has_errors(prepared.issues)
    assert prepared.defaults == {"substation": "Боран"}
    params = {p.key: p.default for p in tool.info.params if p.default is not None}
    (path,) = tool.produce(prepared.data, files, out_dir, params | {"substation": "Боран", "layout": layout})
    assert path.name == "ПС Боран. Мастер сигналов.xlsx"
    result: dict[str, Rows] = {}
    for sheet in load_workbook(path):
        header, *rows = sheet.iter_rows(values_only=True)
        result[sheet.title] = [dict(zip(map(str, header), row, strict=True)) for row in rows]
    return result


def test_wiring_matches_manual_sheets(signals: Path, tmp_path: Path) -> None:
    master = _build(signals, tmp_path, _mapping(tmp_path / "map.xlsx"))["Мастер_сигналов"]
    assert list(master[0]) == [
        "Тип места", "Клемма -X300", "Сигнал", "Провод", "Клемма -X1", "Ряд питания", "Клемма питания",
        "Новый шкаф", "Название шкафа", "Ряд зажимов", "Клемма", "Проверить", "Что проверить", "Старый шкаф",
        "Старый вход", "Старое реле", "Лист старого проекта", "Номер кабеля", "Тип кабеля", "Жила сигнала",
        "Жила питания",
    ]  # fmt: skip
    for cabinet, (power, wires) in REFERENCE.items():
        rows = [r for r in master if r["Новый шкаф"] == cabinet]
        found = {r["Провод"]: f"{r['Ряд зажимов']}:{r['Клемма']}" for r in rows}
        assert {wire: found.get(wire) for wire in wires} == wires, cabinet
        starts = [r for r in rows if r["Тип места"] == "NEW_CABINET"]
        assert [r["Ряд питания"] for r in starts] == [power], cabinet
        assert starts[0] is rows[0]


def test_every_input_is_accounted_and_slots_are_continuous(signals: Path, tmp_path: Path) -> None:
    for layout in (DENSE, WHOLE):
        book = _build(signals, tmp_path, _mapping(tmp_path / "map.xlsx"), layout)
        master = book["Мастер_сигналов"]
        moved = [r for r in master if r["Тип места"] != "RESERVE"]
        assert len(moved) + len(book["Исключённые"]) == 256
        assert len(master) % 8 == 0
        assert len({r["Клемма -X300"] for r in master}) == len(master)
        taps = [r["Клемма -X1"] for r in master if r["Клемма -X1"] is not None]
        assert taps == list(range(1, len(taps) + 1))
        # ЩСН остаётся на своём A8000, внутренние сигналы SAS не переносятся
        assert not any(str(r["Старый вход"]).startswith("=D00+W12") for r in moved)
        assert not any("OLM" in str(r["Сигнал"]) for r in moved)


@pytest.mark.skipif(not DIRECTORY.exists(), reason="нет справочника шкафов ПС Боран")
def test_names_from_directory(signals: Path, tmp_path: Path) -> None:
    master = _build(signals, tmp_path, DIRECTORY)["Мастер_сигналов"]
    names = {r["Новый шкаф"]: r["Название шкафа"] for r in master}
    assert names["=W00+N2"] == "ОПУ. РЩ: ЩПТ СВ"
    unknown = next(r for r in master if r["Новый шкаф"] == "=K104+U1")
    assert unknown["Проверить"] == "ДА"


def test_wrong_params_are_explained(signals: Path, tmp_path: Path) -> None:
    tool, files = SignalMasterTool(), {"signals": ToolFile(signals)}
    data = tool.prepare(files).data
    assert data is not None
    params = {"substation": "Боран", "page": "33", "modules": "-A301.9", "power": 1.0, "layout": DENSE}
    with pytest.raises(AppError, match="Первый лист"):
        tool.produce(data, files, tmp_path, params)


@pytest.mark.skipif(not SAMPLE.exists(), reason="нет docs/ с образцом листов ПС Боран")
def test_eplan_sheets_follow_the_master(signals: Path, tmp_path: Path) -> None:
    tool = SignalMasterTool()
    files = {
        "signals": ToolFile(signals), "cabinets": ToolFile(DIRECTORY), "sample": ToolFile(SAMPLE)
    }  # fmt: skip
    prepared = tool.prepare(files)
    assert prepared.data is not None and not has_errors(prepared.issues)
    params = {p.key: p.default for p in tool.info.params if p.default is not None}
    book, sheets = tool.produce(prepared.data, files, tmp_path, params | {"substation": "Боран"})
    assert sheets.name == "ПС Боран. Листы EPLAN.emp"
    master = load_workbook(book)["Мастер_сигналов"]
    header, *rows = master.iter_rows(values_only=True)
    column = [str(h) for h in header].index("Провод")
    expected = [str(r[column]) for r in rows if r[column]]
    pages = list(ET.parse(sheets).getroot().iter("O4"))
    assert [p.get("A1101") for p in pages] == [str(n) for n in range(33, 33 + len(rows) // 8)]
    wires = [
        w.attrib.get("P31011", "")
        for p in pages
        for w in p.findall("O59/P11")
        if "/" not in w.get("P31011", "")
    ]
    assert sorted(w for w in wires if w not in ("", "W1.3+")) == sorted(expected)


def test_wrong_sample_is_an_error(signals: Path) -> None:
    prepared = SignalMasterTool().prepare({"signals": ToolFile(signals), "sample": ToolFile(signals)})
    assert "signal_master.emp_sample" in [i.code for i in prepared.issues if i.severity == "error"]
