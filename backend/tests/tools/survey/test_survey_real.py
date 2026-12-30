"""«Книга обследования» и нарезка на PDF ПС Боран (критерии приёмки ТЗ); без docs/ тест пропускается."""

import io
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from python_calamine import CalamineWorkbook

from app.core.form_book import FormSheet, Formula, column_letter
from app.domain.tools.survey.survey_book.book import CABINETS, IEC103, SENSOR_CHECK, SIMEAS, build_book
from app.domain.tools.survey.survey_book.extract import (
    CHECK_BOM_ONLY,
    CHECK_SCHEME_ONLY,
    Project,
    extract,
)
from app.infra.excel import read_csv, read_workbook, write_form_book, write_table
from app.main import create_app
from app.tools.base import ToolFile
from app.tools.kj.sks_scheme import _read_directory  # pyright: ignore[reportPrivateUsage]
from app.tools.survey.common import load_rules
from app.tools.survey.survey_book import (
    BOOK_AND_FILES,
    SurveyBookTool,
    _issues,  # pyright: ignore[reportPrivateUsage]
    read_pages,
)
from app.tools.survey.survey_merge import SurveyMergeTool
from app.tools.survey.survey_split import XLSX_AND_CSV, SurveySplitTool
from tests.conftest import wrong_patch

DOCS = Path(__file__).resolve().parents[4] / "docs" / "генерация файлов обследования"
PDF = DOCS / "Старый проект Боран SAS.pdf"
pytestmark = pytest.mark.skipif(not PDF.exists(), reason="нет docs/ с PDF ПС Боран")
# Слово с кириллицей и латинскими буквами сразу — «битая» кириллица EPLAN («PDF-проекта» — два слова)
MIXED_RE = re.compile(r"(?=[^\W\d_]*[А-Яа-яЁё])(?=[^\W\d_]*[A-Za-z])[^\W\d_]+")


@pytest.fixture(scope="module")
def project() -> Project:
    pages = read_pages(PDF)
    assert pages is not None
    return extract(pages)


def test_rings(project: Project) -> None:
    ring1 = [t for t in project.rings if t.network == 1]
    ring2 = [t for t in project.rings if t.network == 2]
    assert len(ring1) == 15 and len(ring2) == 13
    assert (ring1[0].cabinet, ring1[0].device) == ("=D02+U1", "-F610")
    assert (ring1[-1].cabinet, ring1[-1].device) == ("=D01+U1", "-F601")
    assert (ring2[0].cabinet, ring2[-1].cabinet, ring2[-1].device) == ("=E04+U1", "=E12+U1", "-F602")
    assert [t.device for t in ring1[:3]] == ["-F610", "-F601", "-F620"]


def test_digsi_keeps_own_order(project: Project) -> None:
    bus1 = [t for t in project.digsi if t.network == 1]
    bus2 = [t for t in project.digsi if t.network == 2]
    assert [t.device for t in bus1[:3]] == ["-F610", "-F620", "-F601"]  # в кольце: -F610, -F601, -F620
    assert ("=E08+U1", "-F650", "7SS522") in {(t.cabinet, t.device, t.series) for t in bus2}
    assert ("=E08+U1", "-F650") not in {(t.cabinet, t.device) for t in project.rings}


def test_iec103_and_sensors(project: Project) -> None:
    found = {(d.kind, d.cabinet, d.device) for d in project.iec103}
    assert found == {
        ("REG-DA", "=D01+U1", "-F604"),
        ("7SS522", "=E08+U1", "-F650"),
        ("A8000", "=D00+W12", "-A100"),
    }
    # В PDF 17 датчиков: 14 на +COM/15 и 3 в ячейках КРУН на +COM/14 (их же 17 в ведомости)
    assert len(project.simeas) == 17
    w52 = {(s.device, s.feeder, s.line) for s in project.simeas if s.location == "=D00+W52"}
    assert w52 == {("-P1", "=D01A+U1", "Уголки"), ("-P2", "=D03+U1", "Янко")}
    assert any(e.value == "=D00+N52-P1" for e in project.log)  # ведомость против схемы


def test_upper_case_code_is_not_a_warning(project: Project) -> None:
    """Код с разным регистром приведён к верхнему: в логе книги запись есть, предупреждения нет."""
    rules, _ = load_rules()
    assert rules is not None
    assert [e.value for e in project.log if e.resolved] == ["=D01A+U1, =D01a+U1"]
    assert "=D01A+U1" in project.cabinets and "=D01a+U1" not in project.cabinets
    issues = _issues(project, rules)
    assert issues and not [i for i in issues if "=D01a+U1" in (i.value or "")]


def test_doubtful_sensors_are_red_rows(project: Project, tmp_path: Path) -> None:
    """Датчики с вопросом: красная строка целиком (снимается ответом «есть»/«нет») и красный ярлык листа."""
    rules, _ = load_rules()
    assert rules is not None
    path = tmp_path / "book.xlsx"
    write_form_book(path, build_book(project, rules, "Боран"))
    workbook = load_workbook(path)
    sheet = workbook[SIMEAS]
    titles = [cell.value for cell in sheet[1]]
    column = titles.index(SENSOR_CHECK.title) + 1
    marked = [r for r in range(2, sheet.max_row + 1) if sheet.cell(r, column).value in SENSOR_CHECK.alert]
    assert len(marked) == 4
    formulas = {str(area.sqref): rule.formula for area in sheet.conditional_formatting for rule in area.rules}
    (formula,) = next(f for area, f in formulas.items() if area.startswith("A2:"))
    assert all(f'${column_letter(column - 1)}2="{text}"' in formula for text in SENSOR_CHECK.alert)
    tab = sheet.sheet_properties.tabColor
    assert tab is not None and tab.rgb == "FFC00000"
    assert workbook[CABINETS].sheet_properties.tabColor is None


def test_sensor_segment_follows_ring(project: Project) -> None:
    """Лист «103»: сегмент датчика — формула от кольца на «SIMIAS T», у остальных приборов пусто."""
    rules, _ = load_rules()
    assert rules is not None
    sheet = next(s for s in build_book(project, rules, "Боран") if s.name == IEC103)
    assert isinstance(sheet, FormSheet)
    segments = {(row[1], row[5]): row[9] for row in sheet.rows}
    for sensor in project.simeas:
        cell = segments[sensor.location, sensor.device]
        assert isinstance(cell, Formula) and cell.value == sensor.ring
    first = segments["=K01+Q1", "-P1"]
    assert isinstance(first, Formula)
    found = "SUMPRODUCT(('SIMIAS T'!$C$2:$C$30=$B4)*('SIMIAS T'!$I$2:$I$30=$F4),'SIMIAS T'!$N$2:$N$30)"
    assert first.expr == f'=IF({found}=0,"",{found})'
    assert [key for key, cell in segments.items() if cell is None] == [
        ("=D01+U1", "-F604"),
        ("=E08+U1", "-F650"),
        ("=D00+W12", "-A100"),
    ]
    counts = [row[2] for row in sheet.summaries[0].rows]
    assert [c.value for c in counts if isinstance(c, Formula)] == [3, 14, 0, 0, 0, 28]


def test_sensor_rings(project: Project) -> None:
    """Как «Шина 1» (КРУН) и «Шина 2» в файле заказчика; порядок — по проводам: последним идёт резистор."""
    rings = {n: [f"{s.location}{s.device}" for s in project.simeas if s.ring == n] for n in (1, 2)}
    assert rings[1] == ["=K01+Q1-P1", "=K02+Q1-P1", "=K04+Q1-P1"]
    assert len(rings[2]) == 14 and rings[2][0] == "=D40+U1-P1"
    assert rings[2][-6:] == [f"=D00+W53-P{n}" for n in (1, 2, 3, 4, 5, 6)]


def test_doubtful_sensors_are_marked(project: Project) -> None:
    marked = {f"{s.location}{s.device}" for s in project.simeas if s.check == CHECK_SCHEME_ONLY}
    assert marked == {"=W00+N52-P1", "=W00+N54-P1"}
    assert {(f"{s.location}{s.device}", s.check) for s in project.bom_only} == {
        ("=D00+N52-P1", CHECK_BOM_ONLY),
        ("=D00+N54-P1", CHECK_BOM_ONLY),
    }


def test_registry(project: Project) -> None:
    codes = {info.code for info in project.cabinets.values()}
    assert {"=D00+W12", "+A_Patch", "=W00+N54", "=K01+Q1"} <= codes
    assert "=D01A+U1" in codes and "=D01a+U1" not in codes  # регистровые дубли слиты в верхний регистр
    assert {t.cabinet for t in (*project.rings, *project.digsi)} <= codes
    e04 = project.cabinets["=E04+U1"]
    assert (e04.panel, e04.object, e04.line) == ("20P", "ВЛ-110кВ", "Куйбышевская")


def test_panels_outside_networks(project: Project) -> None:
    # С подписей «код / наименование / п. N» на листах входов и выходов; написание — как в книгах заказчика
    panels = {code: project.cabinets[code].panel for code in ("=D40+U1", "=E40+U1", "=W00+N1", "=W00+N2")}
    assert panels == {"=D40+U1": "18P", "=E40+U1": "19P", "=W00+N1": "п. №1", "=W00+N2": "п. №2"}
    assert project.cabinets["=W00+N2"].sas_name == "Шкаф ЩПТ №2 СВ"


def test_book_and_split(tmp_path: Path) -> None:
    files = {"pdf": ToolFile(PDF)}
    tool = SurveyBookTool()
    checked = tool.check(files)
    issues, defaults = checked.issues, checked.defaults
    assert defaults == {"substation": "Буран"}  # так в штампе; пользователь правит в форме
    assert all(i.severity == "warning" for i in issues)
    [path] = tool.run(files, tmp_path, {"substation": "Боран"})
    assert path.name == "ПС Боран. Обследование.xlsx"
    assert path.stat().st_size < 200_000

    sheets = read_workbook(path)
    cabinets = sheets["Шкафы"]
    codes = [row[3] for row in cabinets[1:] if row[3]]
    assert "=D00+COM" not in codes and "=D00+SKS" not in codes
    assert len(codes) >= 50
    texts = [str(v) for rows in sheets.values() for row in rows for v in row if isinstance(v, str)]
    assert [t for t in texts if MIXED_RE.search(t)] == []

    out = tmp_path / "split"
    out.mkdir()
    split = SurveySplitTool()
    split_files = {"book": ToolFile(path)}
    split_issues = split.check(split_files).issues
    # Датчики с расхождением: строки есть в книге, а пока их не проверили — предупреждение при нарезке
    assert {(i.code, i.value) for i in split_issues} == {
        ("book.sensor_check", f"{code}-P1") for code in ("=D00+N52", "=D00+N54", "=W00+N52", "=W00+N54")
    }
    full = {row[3]: row[9] for row in cabinets[1:]}
    short = {row[3]: row[10] for row in cabinets[1:]}
    assert full["=E04+U1"] == 'ОПУ. РЩ: ВЛ-110кВ "Куйбышевская" =E04+U1'
    assert short["=E04+U1"] == "ОПУ. РЩ: Куйбышевская =E04+U1"
    assert full["=K01+Q1"] == "КРУ-10кВ: ХПП =K01+Q1"  # объекта нет — без пустого места и кавычек
    # Названия с подписей на схемах и плана расположения вместо шифра
    assert full["=D00+LER"] == "ОПУ. СДТУ: ЛАЗ =D00+LER"
    assert full["=D00+OR"] == "ОПУ. ГЩУ: Комната дежурного =D00+OR"
    assert full["=D40+S0_VT1"] == "ОРУ-220: Шкаф зажимов ячейки =D40+S0_VT1"  # решение инженера, не схема
    assert full["=D40+S2"] == "ОРУ-220: Разъединитель QS2 Шкаф привода =D40+S2"
    assert full["=K104+U1"] == "КРУ-10кВ: Яч. №104 КРУН ТСН-1 =K104+U1"
    # В проекте не назван — название по коду из файла правил
    assert full["=E40+SV2"] == "ОРУ-110: Шкаф зажимов ТН-110кВ 2СШ (DC2) =E40+SV2"
    outdoor = {row[3]: row[2] for row in cabinets[1:] if "+SV" in str(row[3])}
    assert outdoor == {"=E40+SV1": "ОРУ-110", "=E40+SV2": "ОРУ-110"}
    names = {p.name for p in split.run(split_files, out, {})}
    assert names == {
        "ПС Боран. Помещения и шкафы.xlsx",
        "ПС Боран. Наименование шкафов.xlsx",
        "ПС Боран. COM.xlsx",
        "ПС Боран EN-100.xlsx",
        "ПС Боран SIMIAS T.xlsx",
        "ПС Боран REG-DA.xlsx",
        "ПС Боран. Соответствие шкафов.xlsx",
    }
    directory, dir_issues = _read_directory(out / "ПС Боран. Наименование шкафов.xlsx")
    assert directory is not None and dir_issues == []
    match = directory.find("=E04+U1")
    assert match is not None and match.entry.room == "ОПУ. РЩ"
    assert match.entry.name == 'ВЛ-110кВ "Куйбышевская"'  # код в КЖ и на схемах отдельно, второй раз не нужен


def test_merge_reference_files(tmp_path: Path) -> None:
    # Эталоны Борана заполнялись раздельно: сверка находит настоящие расхождения между ними
    paths = tuple(sorted(p for p in DOCS.iterdir() if p.suffix in (".xlsx", ".csv")))
    tool = SurveyMergeTool()
    files = {"files": ToolFile(paths[0], paths=paths)}
    issues = tool.check(files).issues
    assert all(i.severity == "warning" for i in issues)
    unknown = {(i.sheet, i.value) for i in issues if i.code == "merge.unknown_cabinet"}
    assert unknown == {("SIMIAS T", "=K02+Q1")}  # датчик ГРП: шкафа нет ни в одном списке шкафов
    lines = {i.value.split(":")[0] for i in issues if i.code == "merge.line_differs" and i.value}
    assert {"=E04+U1", "=E05+U1", "=W00+N52"} <= lines and "=D00+W52" not in lines
    [path] = tool.run(files, tmp_path, {})
    assert path.name == "ПС Боран. Лог сверки.xlsx"
    assert len(read_workbook(path)["Лог сверки"]) == len(issues) + 1


def test_book_with_files_and_en100_csv(tmp_path: Path) -> None:
    files = {"pdf": ToolFile(PDF)}
    paths = SurveyBookTool().run(files, tmp_path, {"substation": "Боран", "output": BOOK_AND_FILES})
    assert [p.name for p in paths][:2] == ["ПС Боран. Обследование.xlsx", "ПС Боран. Помещения и шкафы.xlsx"]
    assert len(paths) == 8

    out = tmp_path / "split"
    out.mkdir()
    split = SurveySplitTool().run({"book": ToolFile(paths[0])}, out, {"en100_format": XLSX_AND_CSV})
    csv_path = out / "ПС Боран EN-100.csv"
    assert csv_path in split
    assert [t for p in (*paths, *split) if p != csv_path for t in wrong_patch(p)] == []
    rows = read_csv(csv_path)
    assert len(rows) == 1 + 28 and "Ключ_4" not in rows[0]
    assert rows[1][rows[0].index("Присоединение")] == "=D02+U1"


def test_own_en100_directory_through_api(tmp_path: Path) -> None:
    client = TestClient(create_app())
    pdf = ("Боран SAS.pdf", PDF.read_bytes())
    job = client.post("/api/tools/survey-book/jobs", files={"pdf": pdf}).json()
    assert job["status"] == "ready" and "en100" not in job["inputs"]  # справочник необязателен

    directory = tmp_path / "Справочник_EN100.xlsx"
    write_table(directory, "Справочник_EN100", ["Ключ (Модель_HW)", "EN100-Modul"], [["7UT613_EE", "нет"]])
    files = {"pdf": pdf, "en100": (directory.name, directory.read_bytes())}
    job = client.post("/api/tools/survey-book/jobs", files=files).json()
    assert job["status"] == "ready"
    done = client.post(f"/api/jobs/{job['id']}/run", json={"params": {"substation": "Боран"}}).json()
    content = client.get(f"/api/jobs/{job['id']}/files/{done['outputs'][0]}").content
    rows = (
        CalamineWorkbook.from_filelike(io.BytesIO(content)).get_sheet_by_name("Справочник_EN100").to_python()
    )
    assert rows[1:] == [["7UT613_EE", "нет", ""]]  # свой справочник заменил встроенный
