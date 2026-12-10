"""Реестр инструментов: регистрация при запуске и поиск по id."""

from app.core.errors import NotFoundError
from app.tools.base import Tool

_TOOLS: dict[str, Tool] = {}


def register(tool: Tool) -> Tool:
    """Добавляет инструмент в реестр; повторный id — ошибка программиста."""
    if tool.info.id in _TOOLS:
        raise ValueError(f"Инструмент {tool.info.id!r} уже зарегистрирован")
    _TOOLS[tool.info.id] = tool
    return tool


def all_tools() -> list[Tool]:
    """Все инструменты в порядке регистрации."""
    return list(_TOOLS.values())


def get_tool(tool_id: str) -> Tool:
    """Инструмент по id или NotFoundError (HTTP 404)."""
    try:
        return _TOOLS[tool_id]
    except KeyError:
        raise NotFoundError(f"Инструмент «{tool_id}» не найден") from None
