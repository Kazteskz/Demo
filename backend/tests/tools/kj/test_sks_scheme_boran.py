"""Справочник «Помещения и шкафы» нового формата (ПС Боран, Ред 6) из docs/; без файла тест пропускается."""

from pathlib import Path

import pytest

from app.domain.tools.kj.sks_scheme.directory import MatchKind
from app.tools.kj.sks_scheme import _read_directory  # pyright: ignore[reportPrivateUsage]

DIRECTORY = Path(__file__).resolve().parents[4] / "docs" / "ПС Боран. Помещения и шкафы. Ред 6.xlsx"


@pytest.mark.skipif(not DIRECTORY.exists(), reason="нет docs/ со справочником ПС Боран")
def test_boran_directory() -> None:
    directory, issues = _read_directory(DIRECTORY)
    assert issues == [] and directory is not None
    # 51 строка: 4 заглушки «-», по 2 одинаковых повтора =D04+U1 и =E13+U1
    assert len(directory.cabinets) == 43
    e13 = directory.find("=E13+U1")
    assert e13 is not None and (e13.entry.room, e13.entry.name) == ("ОПУ. РЩ", "АТ-2")
    patch = directory.find("=X00+A1_PATCH")
    assert patch is not None and patch.kind is MatchKind.SUFFIX and patch.entry.name == "Оптическая коробка"
    rr = directory.find("=D00+RR")
    assert rr is not None and rr.kind is MatchKind.ROOMS and rr.entry.name == "Кабинет РЗиЭ"
