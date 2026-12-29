"""Исключения, сообщение которых показывается пользователю как есть (обрабатываются в main.py)."""

from app.core.issues import Issue


class AppError(Exception):
    """Ошибка, которую можно показать пользователю как есть."""

    status_code = 400

    def __init__(self, message: str, issues: list[Issue] | None = None) -> None:
        """message — текст для пользователя, issues — найденные проблемы во входных файлах."""
        super().__init__(message)
        self.message = message
        self.issues = issues or []


class NotFoundError(AppError):
    """Запрошенный объект (инструмент, задание) не существует — HTTP 404."""

    status_code = 404


class ExternalError(AppError):
    """Внешний сайт недоступен или прислал не то — HTTP 502."""

    status_code = 502
