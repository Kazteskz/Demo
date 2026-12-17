"""Сценарии работы со списком инструментов."""

from datetime import date

from app.tools.base import ToolInfo
from app.tools.registry import all_tools


def list_tools() -> list[ToolInfo]:
    """Описания всех зарегистрированных инструментов по порядку; умолчания «сегодня» — на текущую дату."""
    today = date.today()
    return [
        tool.info.model_copy(update={"params": [p.with_auto_default(today) for p in tool.info.params]})
        for tool in all_tools()
    ]
