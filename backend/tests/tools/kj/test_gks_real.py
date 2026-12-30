"""Приёмка «ГКС» по ТЗ на КЖ ПС Боран (PDF из EPLAN; локально, без папки docs пропускается)."""

from pathlib import Path

import pytest
from ezdxf.filemanagement import readfile

from app.infra.excel import read_workbook
from app.tools.base import Outputs, ToolFile
from app.tools.kj.gks import GksTool

DOCS = Path(__file__).resolve().parents[4] / "docs"
BORAN = DOCS / "гкс" / "1199489-2026-1-1-СС-КЖ.pdf"
TURKIBAS = DOCS / "Создание кж и скс схем" / "1102796-2025-1-1-CC_КЖ.pdf"
FLAGS = {"double_1g": 1.0, "separators": 1.0, "hide_509427": 0.0, "title": 0.0, "a3_place": 0.0}

# Рисунок 4 ТЗ: тип кабеля, длина, количество
EXPECTED = """
ОВК-Б-нг(А) HF – 1Г – 0,5 кН LC-LC 1,5 м|1,5|44
ОВК-Б-нг(А) HF – 2Г – 2,7 кН LC-LC 7,0 м|7|13
ОВК-Б-нг(А) HF – 2Г – 2,7 кН LC-LC 30,0 м|30|2
ОВК-Б-нг(А) HF – 2Г – 2,7 кН LC-LC 40,0 м|40|2
ОВК-Б-нг(А) HF – 2Г – 2,7 кН LC-LC 50,0 м|50|3
ОВК-Б-нг(А) HF – 2Г – 2,7 кН LC-LC 60,0 м|60|1
ОВК-Б-нг(А) HF – 2Г – 2,7 кН LC-LC 100,0 м|100|4

ОВК-Б-нг(А) HF – 1Г – 0,5 кН ST-ST 1,5 м|1,5|4
ОВК-Б-нг(А) HF – 1Г – 0,5 кН ST-ST 3,0 м|3|2
ОВК-Б-нг(А) HF – 2Г – 2,7 кН ST-ST 100,0 м|100|1

LiYCY 2x0,34+SH|334,5
LiYCY 3x0,14+SH|37
LiYCY 7x1,5+SH|30

NYCY 2x6|100
NYCY 3x1,5|200
NYCY 3x2,5|259
NYCY 4x1,5|70
NYCY 5x1,5|160
NYCY 7x1,5|150
NYCY 10x1,5|147
NYCY 14x1,5|100
NYCY 24x1,5|30

STP Cord RJ45 8x0,14|446

509427 8x0,25|10
"""


def run(path: Path, out_dir: Path) -> tuple[list[str], Outputs, list[str]]:
    """Коды проблем проверки, результат с параметрами по умолчанию и подписи групп примечаний."""
    if not path.exists():
        pytest.skip("нет docs/ с реальными КЖ")
    files = {"kj": ToolFile(path, None)}
    tool = GksTool()
    prepared = tool.prepare(files)
    assert prepared.data is not None
    outputs = tool.produce(prepared.data, files, out_dir, {**FLAGS, **prepared.defaults})
    return [i.code for i in prepared.issues], outputs, [o.label for o in prepared.options["notes"]]


def test_boran_matches_specification(tmp_path: Path) -> None:
    codes, outputs, groups = run(BORAN, tmp_path)
    assert codes == []
    assert groups == [
        "Вновь прокладываемый кабель — 125",
        "Существующий кабель — 24",
        "Новый каб.по проекту реконструкции КРУ-10кВ — 20",
    ]
    assert {i.code for i in outputs.issues} == {"gks.other_project"}
    assert [p.name for p in outputs] == [f"{BORAN.stem} ГКС.dxf", f"{BORAN.stem} ГКС.xlsx"]
    assert outputs.notes == ["Строк на листе А3: 31 из 31."]

    doc = readfile(outputs[0])
    model = doc.modelspace()
    assert (doc.dxfversion, doc.header["$INSUNITS"]) == ("AC1024", 4)
    assert {e.dxftype() for e in model} == {"LINE", "TEXT"}
    assert {e.dxf.layer for e in model} == {"GKS_TABLE"}
    points = [p for e in model.query("LINE") for p in (e.dxf.start, e.dxf.end)]
    assert (min(p.x for p in points), max(p.x for p in points)) == (0, 259)
    assert (min(p.y for p in points), max(p.y for p in points)) == (-217, 0)
    assert {e.dxf.height for e in model.query("TEXT")} == {3.2}

    table: dict[int, dict[float, str]] = {}
    for text in model.query("TEXT"):
        x, y, _ = text.dxf.align_point
        table.setdefault(int(-y // 7), {})[x] = text.dxf.text
    lines = ["|".join(cells[x] for x in sorted(cells)) for cells in (table.get(n, {}) for n in range(1, 31))]
    assert lines == [*EXPECTED.strip().split("\n"), ""]


def test_turkibas_counts(tmp_path: Path) -> None:
    """56 отрезков оптики (одноволоконные — вдвое)."""
    codes, outputs, _ = run(TURKIBAS, tmp_path)
    assert (codes, outputs.issues) == ([], [])
    rows = next(iter(read_workbook(outputs[-1]).values()))[1:]
    assert sum(int(float(str(r[5]))) for r in rows if r[5]) == 56
