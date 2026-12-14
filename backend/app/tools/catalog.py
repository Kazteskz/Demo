"""Список всех инструментов приложения: регистрируются здесь, порядок — порядок карточек на главной."""

from app.tools.cost_breakdown import CostBreakdownTool
from app.tools.gks import GksTool
from app.tools.kj_cabinets import KjCabinetsTool
from app.tools.kj_compare import KjCompareTool
from app.tools.ks_materials import KsMaterialsTool
from app.tools.registry import all_tools, register
from app.tools.signals import SignalsTool
from app.tools.sks_cable import SksCableTool


def register_all() -> None:
    """Регистрирует все инструменты; повторный вызов ничего не делает."""
    if all_tools():
        return
    register(SksCableTool())
    register(KjCompareTool())
    register(KjCabinetsTool())
    register(GksTool())
    register(KsMaterialsTool())
    register(SignalsTool())
    register(CostBreakdownTool())
