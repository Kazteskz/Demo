"""Список всех инструментов приложения: регистрируются здесь, порядок — порядок карточек на главной."""

from app.tools.registry import all_tools, register
from app.tools.sks_cable import SksCableTool


def register_all() -> None:
    """Регистрирует все инструменты; повторный вызов ничего не делает."""
    if all_tools():
        return
    register(SksCableTool())
