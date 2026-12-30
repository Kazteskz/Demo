"""Тесты проверок ячеек КЖ: номера шкафов, кириллица, PATCH, длины."""

import pytest

from app.domain.kj.checks import CellRef, check_endpoint, check_length
from app.domain.tools.kj.sks_scheme.journal import parse_length as journal_length

REF = CellRef(sheet="Вновь прокладываемый кабель", row=5, column="Откуда")


def codes(issues: list) -> list[str]:
    """Коды проблем — для короткого сравнения в assert."""
    return [i.code for i in issues]


def test_valid_endpoint() -> None:
    assert check_endpoint("ОПУ: Шкаф AT-1\n=D03+U1-F602-CH1", REF) == []


def test_cyrillic_lookalike_in_designation() -> None:
    [issue] = check_endpoint("=Е10+U1", REF)  # русская «Е»
    assert issue.code == "endpoint.cyrillic"
    assert "буквы кириллицы «Е»" in issue.message
    assert (issue.sheet, issue.row, issue.column) == (REF.sheet, 5, "Откуда")


def test_cyrillic_in_name_is_allowed() -> None:
    assert check_endpoint("Шкаф АТ-2\n=D01+U1", REF) == []


def test_abbreviated_cabinet() -> None:
    [issue] = check_endpoint("+A_PATCH", REF)
    assert issue.code == "endpoint.no_function"
    assert "=D00+A_PATCH" in issue.message


def test_patch_must_be_uppercase() -> None:
    assert codes(check_endpoint("=D00+A_Patch", REF)) == ["endpoint.patch_case"]


def test_missing_designation() -> None:
    assert codes(check_endpoint("Метеостанция", REF)) == ["endpoint.no_designation"]


@pytest.mark.parametrize("value", [None, "", 15, 1.5, "1,5", "12"])
def test_valid_length(value: object) -> None:
    assert check_length(value, REF) == []


@pytest.mark.parametrize("value", ["-", "—", "нет"])
def test_text_length(value: str) -> None:
    assert codes(check_length(value, REF)) == ["length.not_number"]


@pytest.mark.parametrize("text", ["nan", "inf", "1e999", "-"])
def test_length_must_be_a_real_number(text: str) -> None:
    assert [i.code for i in check_length(text, CellRef("Лист", 1, "Длина"))] == ["length.not_number"]
    assert journal_length(text) == text
