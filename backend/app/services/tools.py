"""Сценарии работы со списком инструментов."""

from datetime import date
from pathlib import Path

from app.core.errors import NotFoundError
from app.tools.base import ToolInfo
from app.tools.registry import all_tools, get_tool

# Шаблоны входных файлов: tools/<раздел>/templates/<ToolInput.template>
_TOOLS_DIR = Path(__file__).resolve().parent.parent / "tools"


def list_tools() -> list[ToolInfo]:
    """Описания всех зарегистрированных инструментов по порядку; умолчания «сегодня» — на текущую дату."""
    today = date.today()
    return [
        tool.info.model_copy(update={"params": [p.with_auto_default(today) for p in tool.info.params]})
        for tool in all_tools()
    ]


def template_path(tool_id: str, key: str) -> Path:
    """Пустой шаблон входа key инструмента; NotFoundError, если у входа нет шаблона или файл пропал."""
    tool = get_tool(tool_id)
    template = next((i.template for i in tool.info.inputs if i.key == key), None)
    path = _TOOLS_DIR / tool.info.section / "templates" / template if template else None
    if path is None or not path.is_file():
        raise NotFoundError(f"У инструмента «{tool.info.title}» нет шаблона для поля «{key}».")
    return path
