"""Демонтаж кабелей ПС Боран: сверка с готовым КЖ.1 заказчика; без файлов в docs/ тесты пропускаются."""

import re
from collections import Counter
from pathlib import Path

import pytest
from openpyxl import load_workbook

from app.domain.tools.kj.dismantling.address import cabinet_key, cable_key
from app.infra.excel import read_workbook
from app.tools.base import Outputs, ToolFile
from app.tools.kj.dismantling import DismantlingJournalTool, DismantlingTool, load_rules
from tests.conftest import wrong_patch

DOCS = Path(__file__).resolve().parents[4] / "docs"
FILES = DOCS / "Кж демонтаж"
SAS = FILES / "P0300_D000_SICAM_SAS_V1 Боран.pdf"
PAS = FILES / "1199489-2026-1-1-СС.pdf"
REFERENCE = FILES / "1199489-2026-1-1-СС-КЖ.1.xlsx"
DIRECTORY = DOCS / "генерация файлов обследования" / "ПС Боран. Наименование шкафов. Ред 5.xlsx"
DISPUTED = {f"=D00-W14{n}" for n in range(4)} | {"=D00-W272", "=D00-WBR11", "=D00-WBR12"}

pytestmark = pytest.mark.skipif(
    not all(p.exists() for p in (SAS, PAS, REFERENCE, DIRECTORY)), reason="нет docs/ с проектами ПС Боран"
)


@pytest.fixture(scope="module")
def review_book(tmp_path_factory: pytest.TempPathFactory) -> Outputs:
    """Книга проверки по настоящим проектам: одна на все тесты, чтение PDF занимает секунды."""
    files = {"sas": ToolFile(SAS), "pas": ToolFile(PAS), "directory": ToolFile(DIRECTORY)}
    params = {"cabinets": "=D00+W1, =D00+W2, =D00+W3"}
    outputs = DismantlingTool().run(files, tmp_path_factory.mktemp("review"), params)
    assert isinstance(outputs, Outputs)
    return outputs


def _rows(path: Path, sheet: str) -> list[dict[str, object]]:
    """Строки листа по заголовкам, без резервных пустых."""
    header, *rows = load_workbook(path)[sheet].iter_rows(values_only=True)
    result: list[dict[str, object]] = [dict(zip(map(str, header), row, strict=True)) for row in rows]
    return [r for r in result if r["Марка_кабеля"]]


def _reference() -> dict[str, int]:
    """Кабель готового КЖ.1 → номер его группы."""
    rules, _ = load_rules()
    assert rules is not None
    titles = {re.sub(r"\W", "", t).lower(): n for n, t in rules.titles().items()}
    result: dict[str, int] = {}
    group = 0
    for rows in read_workbook(REFERENCE).values():
        for value in (str(v or "").strip() for row in rows for v in row):
            group = titles.get(re.sub(r"\W", "", value).lower(), group)
            if re.fullmatch(r"\(=.*-.*\)", value):
                result.setdefault(cable_key(value), group)
    return result


def test_all_reference_cables_in_their_groups(review_book: Outputs) -> None:
    rows = _rows(review_book[0], "01_Демонтаж")
    included = {cable_key(str(r["Марка_кабеля"])): r["Группа_№"] for r in rows if r["В_КЖ1"] == "ДА"}
    assert len(included) == 109
    assert included == _reference()
    assert {r["Марка_кабеля"] for r in rows if r["В_КЖ1"] == "НЕТ"} == DISPUTED


def test_existing_cables_are_kept(review_book: Outputs) -> None:
    rows = _rows(review_book[0], "02_Исключенные")
    reasons = Counter(str(r["Причина_исключения"])[:9] for r in rows)
    assert reasons["Правило 1"] == 41
    assert sum(str(r["Марка_кабеля"]).startswith(("=D40+VT", "=E40+VT")) for r in rows) == 14


def test_fields_and_warnings(review_book: Outputs) -> None:
    rows = {str(r["Марка_кабеля"]): r for r in _rows(review_book[0], "01_Демонтаж")}
    ring, inner = rows["=D00-W1R00"], rows["=D00-WBC04"]
    assert (ring["Откуда_ОУ"], ring["Куда_ОУ"]) == ("=D00+W1-A611-CH3", "=D00+W2-A621-CH2")
    assert (inner["Откуда_ОУ"], inner["Куда_ОУ"]) == ("=D00+W2-A310", "=D00+W2-A622")
    assert rows["=D00-W1140"]["Кол_исп_жил"] == 8
    ends = {cabinet_key(str(rows["=D00-W270"][c])) for c in ("Откуда_ОУ", "Куда_ОУ")}
    assert ends == {"=D00+W2", "=D40+U1"}
    disputed = {str(i.value).split(":")[0] for i in review_book.issues if i.message.startswith("Спорный")}
    assert disputed == DISPUTED


def test_journal_sheets(review_book: Outputs, tmp_path: Path) -> None:
    tool = DismantlingJournalTool()
    params = {p.key: p.default or "" for p in tool.info.params}
    params |= {"code": "Тест-КЖ.1", "date": "2026-12-17", "year": 2026}
    outputs = tool.run({"review": ToolFile(review_book[0])}, tmp_path, params)
    assert [p.name for p in outputs] == ["Тест-КЖ.1.xlsx", "Тест-КЖ.1.pdf"]
    assert wrong_patch(review_book[0]) == wrong_patch(outputs[0]) == []
    book = load_workbook(outputs[0])
    assert len(book.sheetnames) == 6
    marked = [r for r in _rows(review_book[0], "01_Демонтаж") if "уточн" in f"{r['Тип']} {r['Сечение']}"]
    assert marked, "в таблице проверки пометка остаётся"
    assert not any("уточн" in str(v) for s in book for row in s.iter_rows(values_only=True) for v in row)
