"""Справочник основного формата («ПС Боран. Наименование шкафов. Ред 5»); без файла тест пропускается."""

from pathlib import Path

import pytest

from app.domain.tools.kj.sks_scheme.directory import MatchKind
from app.domain.tools.kj.sks_scheme.links import with_name
from app.tools.kj.sks_scheme import _read_directory  # pyright: ignore[reportPrivateUsage]

DOCS = Path(__file__).resolve().parents[4] / "docs" / "Создание кж и скс схем"
DIRECTORY = DOCS / "ПС Боран. Наименование шкафов. Ред 5.xlsx"


@pytest.mark.skipif(not DIRECTORY.exists(), reason="нет docs/ со справочником ПС Боран")
def test_boran_directory() -> None:
    directory, issues = _read_directory(DIRECTORY)
    assert directory is not None
    assert issues == []
    assert len(directory.cabinets) == 53
    assert all(entry.name and entry.room for entry in directory.cabinets.values())

    w1 = directory.find("=X00+W1")
    assert w1 is not None and w1.entry.room == "ОПУ. РЩ"
    assert w1.entry.name == "Шкаф СМиУ центрального координатора"
    # Помещение — из полного наименования, а не из столбца «Помещение» (там «ОПУ. РЩ» и «КРУ-10кВ»)
    w3, k101 = directory.find("=D00+W3"), directory.find("=K101+S1")
    assert w3 is not None and w3.entry.room == "ОПУ. ГЩУ"
    assert k101 is not None and k101.entry.room == "КРУ"
    patch = directory.find("=X00+A_PATCH")
    assert patch is not None and patch.kind is MatchKind.SUFFIX
    ler = directory.find("=D00+LER")  # есть на обоих листах: «Шкафы» важнее
    assert ler is not None and ler.kind is MatchKind.CABINETS and ler.entry.name == "Шкаф ЗССС"
    rr = directory.find("=D00+RR")
    assert rr is not None and rr.kind is MatchKind.ROOMS and rr.entry.name == "Кабинет РЗиЭ"

    assert with_name("=E13+U1-X1", directory) == "ОПУ. РЩ: Шкаф АТ-2\n=E13+U1-X1"
    assert with_name("=K101+S1-X1", directory) == "КРУ: Шкаф СВ-10\n=K101+S1-X1"
    assert with_name("=W00+N1-X1", directory) == "ОПУ. РЩ: Шкаф ЩПТ ЗУ-1\n=W00+N1-X1"
    assert with_name("=X00+A_PATCH-C1", directory) == "ОПУ: Оптический бокс +A_Patch\n=X00+A_PATCH-C1"
