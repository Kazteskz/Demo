"""Прогон «Перевода сигналов» на docs/primer.xlsx и исходнике docs/string.xlsx (без docs/ — пропуск).

Эталон primer совпадает построчно с поправками пользователя: «откл» → «отключение», «Авар откл» →
«Аварийное отключение», без двойных пробелов, «_» вместо «-» в группах автоматов.
"""

import re
from pathlib import Path

import pytest

from app.domain.tools.signals.signals import logic
from app.infra.excel import read_workbook

DOCS = Path(__file__).resolve().parents[4] / "docs"
PRIMER = DOCS / "primer.xlsx"
SOURCE = DOCS / "string.xlsx"


def _expected_ru(ru: str) -> str:
    """Русское наименование primer с решениями пользователя."""
    ru = re.sub(" +", " ", ru).replace("Авар откл", "Аварийное отключение")
    ru = re.sub(r" откл$", " отключение", ru)
    return re.sub(r"(\d[A-Z]+\d+)-(\d)", r"\1_\2", ru)


@pytest.mark.skipif(not PRIMER.exists(), reason="нет docs/primer.xlsx")
def test_matches_primer() -> None:
    rows = next(iter(read_workbook(PRIMER).values()))
    result, issues = logic.build(rows, "Лист1")
    assert issues == []
    expected = [(str(r[0]), str(r[1]), _expected_ru(str(r[2]))) for r in rows[1:]]
    assert [(r.signal, r.eng, r.ru) for r in result] == expected


@pytest.mark.skipif(not SOURCE.exists(), reason="нет docs/string.xlsx")
def test_source_sheet_fully_covered() -> None:
    rows = read_workbook(SOURCE)["Лист3"]
    result, issues = logic.build(rows, "Лист3")
    assert issues == []
    signals = [r for r in result if r.signal.startswith("DC_")]
    assert len(signals) == 348
    assert all("\\" in r.eng and r.ru.startswith("ЩПТ") and "  " not in r.ru for r in signals)


SOURCE_2 = DOCS / "string 2.xlsx"


@pytest.mark.skipif(not SOURCE_2.exists(), reason="нет docs/string 2.xlsx")
def test_feeders_from_second_column() -> None:
    rows = read_workbook(SOURCE_2)["Лист3"]
    result, issues = logic.build(rows, "Лист3")
    assert issues == []
    assert len(result) == 417  # 427 сигналов, 10 измерений удалены
    ru = {r.signal: r.ru for r in result}
    ins = "DC_OPU_IEDs_3A9_ISO685_Ins_Fail"
    assert ru[f"{ins}_D01_Ch02"].endswith("Панель 1\\3A9 ISO685\\Снижение изоляции фидера 1QF2")
    assert ru[f"{ins}_D02_Ch12"].endswith("Панель 1\\3A9 ISO685\\Снижение изоляции фидера 1QF24")
    assert ru[f"{ins}_D04_Ch05"].endswith("Панель 2\\3A9 ISO685\\Снижение изоляции фидера 2QF17")
    assert ru[f"{ins}_D05_Ch02"].endswith("Панель 2\\3A9 ISO685\\Снижение изоляции фидера 2QF25")
    assert ru["DC_OPU_IEDs_5A9_ISO685_Ins_Fail_D03_Ch03"].endswith(
        "Панель 7\\5A9 ISO685\\Снижение изоляции фидера 7QF3"
    )
