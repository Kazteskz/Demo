"""Issue — единый формат найденной проблемы во входных файлах; его возвращает каждая проверка."""

from enum import StrEnum

from pydantic import BaseModel


class Severity(StrEnum):
    """Серьёзность: error — запуск невозможен, warning — можно продолжить."""

    ERROR = "error"
    WARNING = "warning"


class Issue(BaseModel):
    """Одна найденная проблема во входных данных.

    `message` пишется для инженера: где ошибка и как её исправить.
    `row` — номер строки как в Excel (с 1), `column` — заголовок столбца или буква.
    """

    severity: Severity
    code: str
    message: str
    sheet: str | None = None
    row: int | None = None
    column: str | None = None
    value: str | None = None


def has_errors(issues: list[Issue]) -> bool:
    """Есть ли среди проблем блокирующие запуск инструмента."""
    return any(i.severity is Severity.ERROR for i in issues)
