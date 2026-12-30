"""Список всех инструментов приложения: регистрируются здесь, порядок — порядок карточек на главной."""

from app.tools.estimate.cost_breakdown import CostBreakdownTool
from app.tools.estimate.smeta_sheets import SmetaSheetsTool
from app.tools.estimate.smeta_task import SmetaTaskTool
from app.tools.estimate.work_lists import WorkListsTool
from app.tools.estimate.work_sheets import WorkSheetsTool
from app.tools.kj.a3_format import A3FormatTool
from app.tools.kj.dismantling import DismantlingJournalTool, DismantlingTool
from app.tools.kj.gks import GksTool
from app.tools.kj.kj_cabinets import KjCabinetsTool
from app.tools.kj.kj_compare import KjCompareTool
from app.tools.kj.ks_materials import KsMaterialsTool
from app.tools.kj.sks_cable import SksCableTool
from app.tools.kj.sks_scheme import SksSchemeTool
from app.tools.registry import all_tools, register
from app.tools.review.project_check import ProjectCheckTool
from app.tools.signals.sas_signals import SasSignalsTool
from app.tools.signals.signal_master import SignalMasterTool
from app.tools.signals.signals import SignalsTool
from app.tools.survey.survey_book import SurveyBookTool
from app.tools.survey.survey_merge import SurveyMergeTool
from app.tools.survey.survey_split import SurveySplitTool


def register_all() -> None:
    """Регистрирует все инструменты; повторный вызов ничего не делает."""
    if all_tools():
        return
    register(SksSchemeTool())
    register(A3FormatTool())
    register(DismantlingTool())
    register(DismantlingJournalTool())
    register(SksCableTool())
    register(KjCompareTool())
    register(KjCabinetsTool())
    register(GksTool())
    register(KsMaterialsTool())
    register(SmetaTaskTool())
    register(SmetaSheetsTool())
    register(WorkListsTool())
    register(WorkSheetsTool())
    register(CostBreakdownTool())
    register(SurveyBookTool())
    register(SurveySplitTool())
    register(SurveyMergeTool())
    register(SignalsTool())
    register(SasSignalsTool())
    register(SignalMasterTool())
    register(ProjectCheckTool())
