"""«Ведомости работ» и «Оформление ВР и ВДР» целиком; сверка с эталоном ПС Сатпаев из docs/.

Своих СВС проектов ТН в docs нет: для сверки они собираются из строк ТН эталонной ведомости.
"""

from collections.abc import Sequence
from datetime import date
from pathlib import Path

import pdfplumber
import pytest
from openpyxl import load_workbook

from app.core.form_book import Fill, FormCell, FormColumn, FormSheet
from app.domain.tools.estimate.smeta_sheets.listing import COLUMNS
from app.infra.excel import read_workbook, write_form_book
from app.tools.base import Outputs, Params, PreparedTool, ToolFile
from app.tools.estimate.work_lists import WorkListsTool
from app.tools.estimate.work_sheets import WorkSheetsTool

DOCS = Path(__file__).resolve().parents[4] / "docs"
MAIN = DOCS / "генератор свс сметчику" / "СМиУ. ПС Сатпаева. СВС. V4 COM.xlsm"
REFERENCE = (
    DOCS
    / "генерация ведомости объемов работ, ведомомсти демонтажных работ"
    / "Ведомость работ Сатпаев. Ред 2.xlsm"
)
CIVIL = {"slabs_oru": 640.0, "slabs_opu": 50.0, "cover": 115.0}

type Line = tuple[str, str, float]


def _svs(path: Path, sections: Sequence[tuple[str, Sequence[Line]]]) -> Path:
    """СВС такого же вида, как результат «Задания сметчику»: (наименование, единица, количество)."""
    columns = [
        FormColumn(title, 12, Fill.AUTO, text=title not in ("Количество", "Масса")) for title in COLUMNS
    ]
    rows: list[list[FormCell]] = []
    for title, lines in sections:
        rows.append([title, *[None] * 8])
        rows += [[None, name, None, None, None, unit, value, None, None] for name, unit, value in lines]
    write_form_book(path, [FormSheet("Listing", columns, rows, reserve=0, colored=False)])
    return path


def _params(tool: PreparedTool, defaults: Params, **changes: float | str) -> dict[str, float | str]:
    """Форма, как её увидит инженер: подобранное по файлам, затем умолчания, затем правки."""
    values = {
        p.key: defaults.get(p.key, p.with_auto_default(date(2026, 3, 16)).default) for p in tool.info.params
    }
    return {key: "" if value is None else value for key, value in values.items()} | changes


def _listing(path: Path, first_row: int) -> list[list[str]]:
    """Строки листа Listing под шапкой: тексты без лишних пробелов, числа — кратко."""

    def text(value: object) -> str:
        return f"{value:g}" if isinstance(value, float) else " ".join(str(value or "").split())

    return [[text(v) for v in row[:5]] for row in read_workbook(path)["Listing"][first_row:]]


def _groups(rows: Sequence[Sequence[str]]) -> list[tuple[str, list[Line]]]:
    """Разделы ведомости: заголовок и строки (наименование, единица, количество)."""
    result: list[tuple[str, list[Line]]] = []
    for row in rows:
        if row[1]:
            result[-1][1].append((row[1], row[2], float(row[3])))
        elif row[0]:
            result.append((row[0], []))
    return result


@pytest.mark.skipif(not (REFERENCE.exists() and MAIN.exists()), reason="нет docs/ с эталоном")
def test_satpaev_matches_reference(tmp_path: Path) -> None:
    pas, tn110, tn110_more, tn35, tn35_more, dismantled = (g for _, g in _groups(_listing(REFERENCE, 6)))
    tn_paths = tuple(
        _svs(
            tmp_path / f"{name}.xlsx",
            [("Шкафы ТН", works[:1]), ("Кабельная продукция", works[1:]), ("Монтажные материалы", more)],
        )
        for name, works, more in (("b", tn35, tn35_more), ("a", tn110, tn110_more))
    )
    files = {"main": ToolFile(MAIN), "tn": ToolFile(tn_paths[0], paths=tn_paths)}
    tool = WorkListsTool()
    prepared = tool.prepare(files)
    assert prepared.issues == []
    params = _params(tool, prepared.defaults, **CIVIL)
    assert (params["code_works"], params["code_dismantling"]) == (
        "1102796/2025/1-3-ВР",
        "1102796/2025/1-3-СС.ВДР",
    )
    works_path, dismantling_path = tool.run(files, tmp_path, params)
    assert works_path.name == "ПС 220кВ Сатпаев_ВР_COM.xlsx"

    rows = _listing(works_path, 1)
    ours = _groups(rows)
    assert [title for title, _ in ours] == [
        "Монтажные работы PAS",
        "Монтажные работы ТН 110кВ (оборудование и кабели)",
        "Расходные материалы ТН 110кВ",
        "Монтажные работы ТН 35кВ (оборудование и кабели)",
        "Расходные материалы ТН 35кВ",
        "Демонтажные работы",
    ]
    assert [len(lines) for _, lines in ours] == [46, 7, 14, 7, 14, 15]
    # Нумерация без пропусков и без «5.600000000000001»
    numbers = [int(row[0]) for row in rows if row[1]]
    assert numbers == [n for _, lines in ours for n in range(1, len(lines) + 1)]

    def plain(lines: Sequence[Line]) -> list[Line]:
        # В эталоне «м?» вместо «м2», «кВ,прокладываемый» без пробела; у модулей «шт», а в СВС — «шт.»
        return [(n.replace("1 м?", "1 м2").replace("кВ,п", "кВ, п"), u, round(q, 2)) for n, u, q in lines]

    assert [lines for _, lines in ours[1:5]] == [plain(x) for x in (tn110, tn110_more, tn35, tn35_more)]
    assert ours[5][1] == plain(dismantled)
    # Пять чисел эталона из СВС не выводятся: номер строки → (у нас, в эталоне)
    assert [(n, u.rstrip(".")) for n, u, _ in ours[0][1]] == [(n, u.rstrip(".")) for n, u, _ in plain(pas)]
    differ = {
        i: (a[2], b[2]) for i, (a, b) in enumerate(zip(ours[0][1], pas, strict=True), start=1) if a != b
    }
    amounts = {i: pair for i, pair in differ.items() if pair[0] != pair[1]}
    assert amounts == {
        36: (794, 694),
        38: (420, 1491),
        39: (119, 117),
        42: (2655, 2764),
        43: (280, 220),
    }

    [(title, lines)] = _groups(_listing(dismantling_path, 1))
    assert title == "Демонтажные работы PAS"
    assert lines == plain(dismantled[:11])


def _small_svs(path: Path) -> Path:
    """Маленькая СВС проекта СС."""
    return _svs(
        path,
        [
            ("Коммуникационная сеть", [("Шкаф СМиУ", "шт.", 1), ("Монитор 24", "шт.", 2)]),
            ("Аппаратура наружной установки", [("Сирена", "шт.", 1)]),
            ("Кабельная продукция", [("NYCY 2x6", "м", 100), ("ОВК LC-LC", "шт.", 4)]),
            ("Монтажные материалы", [("ПВХ трубка LM-TU 436L", "м", 1.4), ("Труба гибкая", "м", 30)]),
            ("Демонтаж", [("Кабель медный", "м", 12.5)]),
        ],
    )


def test_form_values_win_and_sheets_are_printed(tmp_path: Path) -> None:
    tool, files = WorkListsTool(), {"main": ToolFile(_small_svs(tmp_path / "svs.xlsx"))}
    prepared = tool.prepare(files)
    assert [i.code for i in prepared.issues] == ["wl.no_tn"]
    counted = {key: prepared.defaults[key] for key in ("desks", "tray", "cores", "patch", "tn_tray")}
    assert counted == {"desks": 2, "tray": 70, "cores": 28, "patch": 4, "tn_tray": 0}

    changes = CIVIL | {"cores": 56.0, "code_works": "1/2-ВР", "code_dismantling": "1/2-ВДР", "object": "ПС"}
    outputs = tool.run(files, tmp_path, _params(tool, prepared.defaults, **changes))
    assert [path.name for path in outputs] == ["ПС_ВР_COM.xlsx", "ПС_ВДР_COM.xlsx"]
    assert isinstance(outputs, Outputs)
    skipped = [i.value for i in outputs.issues if i.code == "wl.skipped"]
    assert skipped == ["Монитор 24", "ПВХ трубка LM-TU 436L"]
    qa = read_workbook(outputs[0])["QA_Сверка"]
    assert [row[7] for row in qa[1:] if row[7]] == ["Изменено в форме, по расчёту 28"]

    setup = load_workbook(outputs[0])["Listing"].page_setup
    assert (setup.paperSize, setup.orientation) == (8, "landscape")
    sheets = WorkSheetsTool()
    listing = {"listing": ToolFile(outputs[0])}
    checked = sheets.prepare(listing)
    assert {i.code for i in checked.issues} == {"svs.stamp_field"}
    stamp = {"project": "Модернизация"}
    xlsx, pdf = sheets.run(listing, tmp_path, _params(sheets, checked.defaults, **stamp))
    assert (xlsx.name, pdf.name) == ("1-2-ВР.xlsx", "1-2-ВР.pdf")
    with pdfplumber.open(pdf) as document:
        assert {(round(p.width), round(p.height)) for p in document.pages} == {(1191, 842)}
        words = {w["text"] for p in document.pages for w in p.extract_words()}
    assert {"1/2-ВР", "640", "12,5", "Модернизация"} <= words


def test_svs_is_not_accepted_as_work_list(tmp_path: Path) -> None:
    [issue] = WorkSheetsTool().prepare({"listing": ToolFile(_small_svs(tmp_path / "svs.xlsx"))}).issues
    assert issue.code == "ws.header"
