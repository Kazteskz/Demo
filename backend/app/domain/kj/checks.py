"""Проверки ячеек кабельного журнала по общим требованиям из docs/*Описание*.docx."""

import re
from dataclasses import dataclass

from app.core.issues import Issue, Severity
from app.domain.kj.endpoint import parse_endpoint

_CYRILLIC_RE = re.compile(r"[А-Яа-яЁё]")
_PATCH_RE = re.compile(r"patch", re.IGNORECASE)


@dataclass(frozen=True)
class CellRef:
    """Где находится проверяемая ячейка: лист, строка как в Excel, заголовок столбца."""

    sheet: str
    row: int
    column: str


def _issue(code: str, message: str, ref: CellRef, value: str) -> Issue:
    """Ошибка (severity=error) с привязкой к ячейке."""
    return Issue(
        severity=Severity.ERROR,
        code=code,
        message=message,
        sheet=ref.sheet,
        row=ref.row,
        column=ref.column,
        value=value,
    )


def check_endpoint(value: object, ref: CellRef) -> list[Issue]:
    """Проверяет ячейку «Откуда» или «Куда»."""
    text = "" if value is None else str(value).strip()
    endpoint = parse_endpoint(text)
    if endpoint is None:
        return [
            _issue(
                "endpoint.no_designation",
                "Не найден номер шкафа. Номер должен начинаться со знака «=», например «=D00+W1».",
                ref,
                text,
            )
        ]

    issues: list[Issue] = []
    designation = endpoint.designation

    if not endpoint.function:
        issues.append(
            _issue(
                "endpoint.no_function",
                f"Сокращённый номер шкафа «{designation}». Укажите полностью: «=D00{designation}» "
                "(=D00 — существующие шкафы ПС, =X00 — шкафы проекта PAS).",
                ref,
                text,
            )
        )

    cyrillic = sorted(set(_CYRILLIC_RE.findall(designation)))
    if cyrillic:
        letters = ", ".join(f"«{ch}»" for ch in cyrillic)
        issues.append(
            _issue(
                "endpoint.cyrillic",
                f"В номере «{designation}» есть буквы кириллицы {letters}. "
                f"В номерах шкафов и приборов допустима только латиница.",
                ref,
                text,
            )
        )

    for match in _PATCH_RE.finditer(designation):
        if match.group(0) != "PATCH":
            issues.append(
                _issue(
                    "endpoint.patch_case",
                    f"Оптическая коробка «{designation}»: слово PATCH пишется заглавными буквами.",
                    ref,
                    text,
                )
            )
            break

    return issues


def parse_length(value: object) -> float | None:
    """Длина кабеля из ячейки. Пустая ячейка — None. Десятичная запятая допустима."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, int | float):
        return float(value)
    text = str(value).strip()
    if not text:
        return None
    return float(text.replace(",", ".").replace(" ", ""))


def check_length(value: object, ref: CellRef) -> list[Issue]:
    """Длина должна быть числом или пустой ячейкой; «-» и другой текст недопустимы."""
    try:
        parse_length(value)
    except ValueError:
        text = str(value).strip()
        return [
            _issue(
                "length.not_number",
                f"В длине кабеля указан текст «{text}». Оставьте ячейку пустой, если длина неизвестна.",
                ref,
                text,
            )
        ]
    return []
