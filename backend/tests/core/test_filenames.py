"""Имена файлов, допустимые в Windows: загруженные и собранные из названий листов и подстанций."""

import unicodedata

import pytest

from app.core.filenames import safe_name
from app.domain.tools.survey.survey_book.book import output_name
from app.infra.storage.jobs import safe_filename
from app.tools.kj.gks import source_name


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("ПС Боран. COM.xlsx", "ПС Боран. COM.xlsx"),
        ('КЖ "новый": 1/2?.xlsx', "КЖ -новый-- 1-2-.xlsx"),
        ("con.xlsx", "_con.xlsx"),
        ("COM.xlsx", "COM.xlsx"),
        ("COM1.xlsx", "_COM1.xlsx"),
        ("отчёт. . ", "отчёт"),
    ],
)
def test_safe_name(name: str, expected: str) -> None:
    assert safe_name(name) == expected
    assert safe_name(expected) == expected


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("C:\\КЖ\\ПС: Тест.xlsx", "ПС- Тест.xlsx"),
        ("../../КЖ.xlsx", "КЖ.xlsx"),
        ("a/..", "file"),
        ("", "file"),
    ],
)
def test_safe_filename(name: str, expected: str) -> None:
    assert safe_filename(name) == expected


def test_output_names_from_content() -> None:
    assert source_name("Лист <1>") == "Лист -1-"
    assert output_name("ПС-220/35 Тест") == "ПС ПС-220-35 Тест. Обследование.xlsx"


def test_names_are_nfc() -> None:
    assert safe_name(unicodedata.normalize("NFD", "Новый КЖ.xlsx")) == "Новый КЖ.xlsx"
