"""Сценарии работы со списком инструментов."""

from app.tools.base import ToolInfo
from app.tools.registry import all_tools


def list_tools() -> list[ToolInfo]:
    """Описания всех зарегистрированных инструментов в порядке регистрации."""
    return [tool.info for tool in all_tools()]
