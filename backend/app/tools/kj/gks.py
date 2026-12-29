"""Инструмент «ГКС»: связка логики domain/tools/kj/gks с чтением КЖ (PDF или Excel) и записью спецификации."""

from dataclasses import dataclass
from pathlib import Path

from app.core.issues import Issue, Severity, has_errors
from app.domain.tools.kj.gks import logic
from app.domain.tools.kj.gks.pdf import read_pdf
from app.domain.tools.kj.sks_scheme.journal import without_wop
from app.infra.excel import write_table
from app.tools.base import Params, Prepared, PreparedTool, ToolFile, ToolInfo, ToolInput
from app.tools.kj.input import open_kj, open_kj_pdf


@dataclass(frozen=True)
class _Data:
    """Кабели журнала и источник для имени результата: лист Excel или имя PDF."""

    source: str
    cables: list[logic.SpecCable]


def _read_pdf(path: Path) -> tuple[_Data | None, list[Issue]]:
    """Кабели из PDF."""
    pages, issues = open_kj_pdf(path)
    if pages is None:
        return None, issues
    cables, issues = read_pdf(pages)
    if cables is None or has_errors(issues):
        return None, issues
    return _Data(path.stem, cables), issues + logic.check_cables(cables)


def _read_xlsx(file: ToolFile) -> tuple[_Data | None, list[Issue]]:
    """Кабели с выбранного листа Excel. Имя файла не проверяется: результат назван по листу."""
    kj, issues = open_kj(file.path, file.sheet, name_note=None)
    if kj is None:
        return None, issues
    layout, sheet_issues = logic.validate(kj.rows, kj.sheet)
    issues += sheet_issues
    if layout is None or has_errors(issues):
        return None, issues
    cables = logic.read_cables(kj.rows, layout)
    return _Data(kj.sheet, cables), issues + logic.check_cables(cables, kj.sheet)


class GksTool(PreparedTool[_Data]):
    """КЖ (PDF или лист Excel) → «<файл или лист> ГСИКБ.xlsx»: тип кабеля, код, завод, длина, количество."""

    info = ToolInfo(
        id="gks",
        title="ГКС",
        summary="Кабели по типам с общей длиной и количеством",
        icon="list",
        description="Групповая кабельная спецификация по КЖ: кабели по типам с общей длиной, "
        "оптические патч-корды — поштучно по длинам, одноволоконные (1Г) — вдвое. "
        "Существующие кабели и кабели других проектов не учитываются.",
        inputs=[
            ToolInput(
                key="kj",
                title="Кабельный журнал",
                description="PDF из EPLAN (не скан) — тот же, что для «Создания КЖ и СКС схем», — или Excel. "
                "У Excel выберите лист с кабелями.",
                accept=[".pdf", ".xlsx"],
                sheet_select=True,
                default_sheet=logic.DEFAULT_SHEET,
            )
        ],
    )

    def prepare(self, files: dict[str, ToolFile]) -> Prepared[_Data]:
        """Кабели, их марки и длины; о кабелях WOP не предупреждаем, как и в «Создании КЖ и СКС схем»."""
        file = files["kj"]
        suffix = file.path.suffix.lower()
        if suffix not in (".pdf", ".xlsx"):
            message = f"Файл «{file.path.name}» не в формате PDF или .xlsx."
            return Prepared([Issue(severity=Severity.ERROR, code="file.format", message=message)])
        data, issues = _read_pdf(file.path) if suffix == ".pdf" else _read_xlsx(file)
        return Prepared(without_wop(issues), data)

    def produce(self, data: _Data, files: dict[str, ToolFile], out_dir: Path, params: Params) -> list[Path]:
        """Спецификация одним xlsx «<файл или лист> ГСИКБ»."""
        path = out_dir / logic.output_name(data.source)
        write_table(
            path,
            sheet="ГСИКБ",
            headers=logic.OUTPUT_HEADERS,
            rows=[
                (n, r.cable_type, r.order_code, r.manufacturer, r.length, r.quantity)
                for n, r in enumerate(logic.build(data.cables), start=1)
            ],
            widths=(5, 30, 20, 20, 12, 12),
        )
        return [path]
