"""«Книга обследования» и нарезка на PDF ПС Боран (критерии приёмки ТЗ); без docs/ тест пропускается."""

import re
from pathlib import Path

import pytest

from app.domain.tools.survey.survey_book.extract import Project, extract
from app.infra.excel import read_workbook
from app.tools.base import ToolFile
from app.tools.kj.sks_scheme import _read_directory  # pyright: ignore[reportPrivateUsage]
from app.tools.survey.survey_book import SurveyBookTool, read_pages
from app.tools.survey.survey_split import SurveySplitTool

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
    assert w52 == {("-P1", "=D01a+U1", "Уголки"), ("-P2", "=D03+U1", "Янко")}
    assert any(e.value == "=D00+N52-P1" for e in project.log)  # ведомость против схемы


def test_registry(project: Project) -> None:
    codes = {info.code for info in project.cabinets.values()}
    assert {"=D00+W12", "+A_Patch", "=W00+N54", "=K01+Q1"} <= codes
    assert "=D01a+U1" in codes and "=D01A+U1" not in codes  # регистровые дубли слиты
    e04 = project.cabinets["=E04+U1"]
    assert (e04.panel, e04.object, e04.line) == ("20P", "ВЛ-110кВ", "Куйбышевская")


def test_book_and_split(tmp_path: Path) -> None:
    files = {"pdf": ToolFile(PDF)}
    tool = SurveyBookTool()
    issues, defaults = tool.check(files)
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
    split_issues, _ = split.check(split_files)
    assert split_issues == []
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
