"""Прогон «Задания сметчику» на ПС Сатпаев (локально; без папки docs пропускается).

Эталон — лист Listing «СМиУ. ПС Сатпаева. СВС. V4 COM.xlsm». Отличия от него известны и проверяются явно:
- шкафы ТН: в эталоне их нет, по ТЗ (ред. 2) они нужны;
- патч-корд =D00-W3R02* в =KAB одноволоконный, в эталоне — 2Г;
- ТУТ 20/10 и LM-TU 436L в эталоне меньше на один семижильный кабель;
- демонтаж: у 12 кабелей в журнале нет длины.
"""

from collections.abc import Iterator
from pathlib import Path

import pytest

from app.domain.tools.estimate.smeta_task.logic import with_params
from app.infra.excel import read_workbook
from app.tools.base import Prepared, ToolFile
from app.tools.estimate.smeta_task import SmetaData, SmetaTaskTool

DOCS = Path(__file__).resolve().parents[4] / "docs" / "генератор свс сметчику"
PROJECT = DOCS / "1102796-2025-1-3-СС.pdf"
REFERENCE = DOCS / "СМиУ. ПС Сатпаева. СВС. V4 COM.xlsm"
FILES = {
    "project": ToolFile(PROJECT),
    "dict": ToolFile(DOCS / "Словарь. Кабельные материалы. Ред 6.5.xlsx"),
}

pytestmark = pytest.mark.skipif(not PROJECT.exists(), reason="нет docs/ с проектом")


@pytest.fixture(scope="module")
def prepared() -> Iterator[Prepared[SmetaData]]:
    """Проект читается один раз на все тесты: это десятки секунд."""
    yield SmetaTaskTool().prepare(FILES)


def _reference() -> list[dict[str, float]]:
    """Разделы эталона: {ключ: количество}; ключ — марка, без неё — наименование."""
    result: list[dict[str, float]] = []
    for row in read_workbook(REFERENCE)["Listing"][3:]:
        if row[0]:
            result.append({})
        elif row[1]:
            key = str(row[2] or row[1]).removesuffix(".0")
            result[-1][_key(key)] = float(str(row[6]))
    return result


def _key(text: str) -> str:
    """Марка для сравнения: без пробелов и «+SH», запятая в числах."""
    return text.upper().replace(" ", "").replace(".", ",").replace("+SH", "").replace("\xa0", "")


def test_sections_match_reference(prepared: Prepared[SmetaData]) -> None:
    assert prepared.data is not None
    task, _ = with_params(prepared.data.task, "СС", 409)
    equipment, outdoor, cables, materials, _ = _reference()

    ours = [item for item in task.equipment if not item.tn]
    assert sorted(i.quantity or 0 for i in ours) == sorted(equipment.values())
    assert [i.name for i in task.equipment if i.tn] == [
        "Шкаф управления ТН 110кВ I и II с.ш.",
        "Шкаф управления ТН 35кВ I и II с.ш.",
    ]
    assert {_key(i.mark or i.name): i.quantity for i in task.outdoor} == outdoor

    got = {_key(i.mark or i.name): i.quantity for i in task.cables}
    different = {
        k: (got.get(k), cables.get(k)) for k in got.keys() | cables.keys() if got.get(k) != cables.get(k)
    }
    assert different == {"LC-LC7,0М": (25, 26), "ОВК-Б-НГ(А)-HF-1ГLC-LC7,0М": (2, None)}

    got = {_key(i.mark or i.name): i.quantity for i in task.materials}
    different = {k: (v, materials.get(k)) for k, v in got.items() if v != materials.get(k)}
    assert different == {"ТУТ20/10": (6.9, 6.6), "LM-TU436L": (20.9, 20.2)}
    assert got.keys() == materials.keys()


def test_dismantled(prepared: Prepared[SmetaData]) -> None:
    assert prepared.data is not None
    reference = _reference()[4]
    complete = {_key(i.mark): i.quantity for i in prepared.data.task.dismantled if not i.attention}
    same = {key for key, value in complete.items() if reference.get(key) == value}
    assert {"NYCY14X1,5", "NYCY19X1,5", "NYCY24X1,5", "NYCY7X1,5", "NYCY7X2,5"} <= same
    lacking = [i for i in prepared.issues if i.code == "smeta.dismantled_length"]
    assert len(lacking) == 12


def test_codes_missing_in_catalogue(prepared: Prepared[SmetaData]) -> None:
    values = [i.value or "" for i in prepared.issues if i.code == "smeta.no_full_code"]
    assert {value.split(" ")[0] for value in values} == {
        "541-802-0901", "541-801-4403", "248-304-0300", "252-207-0101", "252-207-0102",
    }  # fmt: skip
    assert not [i for i in prepared.issues if i.code == "smeta.other_size"]


def test_ready_specification_instead_of_project() -> None:
    path = DOCS / "СМиУ. ПС Сатпаева. СВС. V4 COM.pdf"
    [issue] = SmetaTaskTool().prepare({**FILES, "project": ToolFile(path)}).issues
    assert "готовая спецификация" in issue.message


def test_form_defaults_and_file(prepared: Prepared[SmetaData], tmp_path: Path) -> None:
    assert prepared.data is not None
    assert prepared.defaults["code"] == "1102796/2025/1-3-СС.СО"
    assert prepared.defaults["object"] == "ПС 220кВ Сатпаев"
    tool = SmetaTaskTool()
    params = {p.key: prepared.defaults.get(p.key, p.default) or "" for p in tool.info.params}
    params |= {"date": "2026-03-16", "pipe": 409.0}
    [path] = tool.produce(prepared.data, FILES, tmp_path, params)
    assert path.name == "ПС 220кВ Сатпаев_COM.xlsx"
    book = read_workbook(path)
    assert list(book) == ["Listing", "QA_Сверка", "QA_Кабели", "Stamp_Data"]
    assert any(str(row[3]) == "521-101-0401 -0015" for row in book["Listing"])
