"""Тесты разбора имени файла КЖ и имени выходного файла."""

import unicodedata

import pytest

from app.domain.kj.filename import parse_kj_filename


@pytest.mark.parametrize(
    ("name", "substation", "revision"),
    [
        ("ПС Жетысу. Кабельный журнал. Ред 14.xlsx", "ПС Жетысу", "14"),
        ("ПС Жетысу. Кабельный журнал. Ред 14", "ПС Жетысу", "14"),
        ("ПС Туркибас.Кабельный журнал.Ред. 6.5.xlsx", "ПС Туркибас", "6.5"),
    ],
)
def test_parse(name: str, substation: str, revision: str) -> None:
    parsed = parse_kj_filename(name)
    assert parsed is not None
    assert (parsed.substation, parsed.revision) == (substation, revision)


@pytest.mark.parametrize("name", ["PAS_TURKIBAS кабельный журнал. Ред 15.xlsx", "журнал.xlsx"])
def test_not_by_template(name: str) -> None:
    assert parse_kj_filename(name) is None


def test_derived_name() -> None:
    parsed = parse_kj_filename("ПС Жетысу. Кабельный журнал. Ред 14.xlsx")
    assert parsed is not None
    assert parsed.derived("Кабель для СКС") == "ПС Жетысу. Кабель для СКС. Ред 14.xlsx"


def test_nfd_name_from_macos() -> None:
    """Имя из Finder/браузера на macOS приходит в NFD — «й» из двух символов."""
    nfd = unicodedata.normalize("NFD", "ПС Жетысу. Кабельный журнал. Ред 14.xlsx")
    parsed = parse_kj_filename(nfd)
    assert parsed is not None
    assert parsed.derived("Кабель для СКС") == "ПС Жетысу. Кабель для СКС. Ред 14.xlsx"
