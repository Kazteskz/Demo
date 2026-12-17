"""Список всех инструментов приложения: регистрируются здесь, порядок — порядок карточек на главной."""

from app.tools.estimate.cost_breakdown import CostBreakdownTool
from app.tools.kj.a3_format import A3FormatTool
from app.tools.kj.gks import GksTool
from app.tools.kj.kj_cabinets import KjCabinetsTool
from app.tools.kj.kj_compare import KjCompareTool
from app.tools.kj.ks_materials import KsMaterialsTool
from app.tools.kj.signals import SignalsTool
from app.tools.kj.sks_cable import SksCableTool
from app.tools.kj.sks_scheme import SksSchemeTool
from app.tools.registry import all_tools, register


def register_all() -> None:
    """Регистрирует все инструменты; повторный вызов ничего не делает."""
    if all_tools():
        return
    register(SksSchemeTool())
    register(A3FormatTool())
    register(SksCableTool())
    register(KjCompareTool())
    register(KjCabinetsTool())
    register(GksTool())
    register(KsMaterialsTool())
    register(SignalsTool())
    register(CostBreakdownTool())
