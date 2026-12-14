"""Прогон «КС_материалы» на реальном КЖ из docs/04 со Словарём Ред 6.5 (локально; без docs/ — пропуск).

Эталона нет: ожидаемые значения получены прогоном старой программы (docs/KS_materials.py) на тех же файлах.
Совпадать должно всё, кроме оптики: патч-кордов 6XV8100 LC-LC/ST-ST в Словаре 6.5 нет, старая программа
выводила их пустыми строками, у нас они с ключом вместо наименования и выделены жёлтым.
Ошибки проверки КЖ не учитываются: у существующих кабелей в образце длина «-».
"""

from pathlib import Path

import pytest

from app.domain.tools.kj.gks import logic as gks
from app.domain.tools.kj.ks_materials import dictionary as dict_logic
from app.domain.tools.kj.ks_materials import logic
from app.infra.excel import read_workbook

DOCS = Path(__file__).resolve().parents[4] / "docs"
KJ = DOCS / "04_ВПО. ГКС" / "PAS_SS_Satpaev_Cable_List_C1 кабельный журнал.xlsx"
DICT = DOCS / "05_ВПО. КС_материалы" / "Словарь. Кабельные материалы. Ред 6.5.xlsx"

NYCY = (
    "Кабель силовой с изоляцией и оболочкой из поливинилхлоридного пластиката, с концентрическим проводником"
)
# (начало наименования, марка, код, ед. изм., количество) — как у старой программы
EXPECTED_CABLES = [
    ("509427 8x0,25", "", "", "м", 100),
    ("Согласно КП", "LiYCY 2x0,34+SH", "552-103-0100", "м", 98),
    ("Согласно КП", "LiYCY 5x1,5+SH", "552-103-0100", "м", 28),
    (NYCY, "NYCY 10x1,5", "243-121-0606", "м", 72),
    (NYCY, "NYCY 14x1,5", "243-121-0806", "м", 18),
    (NYCY, "NYCY 19x1,5", "243-121-0907", "м", 31),
    (NYCY, "NYCY 3x1,5", "243-121-0201", "м", 100),
    (NYCY, "NYCY 3x2,5", "243-121-0202", "м", 133),
    (NYCY, "NYCY 5x1,5", "243-121-0406", "м", 43),
    (NYCY, "NYCY 7x1,5", "243-121-0506", "м", 175),
    ("Кабель для структурированных кабельных систем", "STP Cord RJ45 8x0,14", "243-304-0118", "м", 245.5),
]
EXPECTED_MATERIALS = [
    ("E 05-08", 100), ("E 1,5-08", 400), ("E 2,5-08", 100),
    ("ТУТ 12/6", 0.6), ("ТУТ 16/8", 0.6), ("ТУТ 20/10", 5.4), ("ТУТ 30/15", 2.1), ("ТУТ 8/4", 3.0),
    ("LM-TU 436L", 20.2),
    ("", 911), ("RJ45", 42), ("9х180", 1000), ("9х265", 1000), ("ПВХ", 1), ("", None),
]  # fmt: skip


@pytest.mark.skipif(not (KJ.exists() and DICT.exists()), reason="нет docs/ с реальными файлами")
def test_matches_old_program() -> None:
    sheet = logic.DEFAULT_SHEET
    rows = read_workbook(KJ)[sheet]
    layout, _ = gks.validate(rows, sheet)
    dictionary, issues = dict_logic.read_dictionary(read_workbook(DICT))
    assert layout is not None
    assert dictionary is not None
    assert [i for i in issues if i.severity == "error"] == []

    lines = logic.build(rows, layout, dictionary)
    sections = [i for i, line in enumerate(lines) if line.section]
    assert len(sections) == 2
    products, materials = lines[sections[0] + 1 : sections[1]], lines[sections[1] + 1 :]

    missing = [line for line in products if line.missing]
    assert {line.name.rsplit(" ", 2)[0] for line in missing} == {"6XV8100 LC-LC", "6XV8100 ST-ST"}
    # как у старой программы: LC-LC по длинам 1,5 / 7 / 10 / 15 / 17 / 20 / 22 / 27 м, затем ST-ST
    assert [line.quantity for line in missing] == [28, 25, 7, 2, 1, 1, 1, 2, 5, 1, 5, 4, 1, 1]

    found = [line for line in products if not line.missing]
    assert [(x.mark, x.code, x.unit, x.quantity) for x in found] == [e[1:] for e in EXPECTED_CABLES]
    assert all(x.name.startswith(e[0]) for x, e in zip(found, EXPECTED_CABLES, strict=True))
    assert [(x.mark, x.quantity) for x in materials] == EXPECTED_MATERIALS

    kj_issues = logic.check_cables(rows, layout, sheet, dictionary)
    assert {i.code for i in kj_issues} == {"ks.cable_not_found", "ks.no_code"}
