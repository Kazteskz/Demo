"""Инструмент «ГКС»: связка логики domain/tools/kj/gks с чтением КЖ и записью спецификации."""

from pathlib import Path

from app.domain.tools.kj.gks import logic
from app.infra.excel import write_table
from app.tools.base import Params, Prepared, PreparedTool, ToolFile, ToolInfo, ToolInput
from app.tools.kj.input import KjInput, open_kj

type _Data = tuple[KjInput, logic.GksLayout]


class GksTool(PreparedTool[_Data]):
    """КЖ (выбранный лист) → «<лист> ГСИКБ.xlsx»: тип кабеля, код заказа, завод, длина, количество."""

    info = ToolInfo(
        id="gks",
        title="ГКС",
        description="Групповая кабельная спецификация по листу КЖ: кабели по типам с общей длиной, "
        "оптические патч-корды — поштучно по длинам. Существующие кабели не учитываются.",
        inputs=[
            ToolInput(
                key="kj",
                title="Кабельный журнал",
                description="Шаблонный КЖ: столбцы A–J, шапка в две строки. Лист выбирается после загрузки.",
                sheet_select=True,
                default_sheet=logic.DEFAULT_SHEET,
            )
        ],
    )

    def prepare(self, files: dict[str, ToolFile]) -> Prepared[_Data]:
        """Файл, шапка, длины и марки кабелей листа. Имя файла не проверяется: результат назван по листу."""
        kj, issues = open_kj(files["kj"].path, files["kj"].sheet, name_note=None)
        if kj is None:
            return Prepared(issues)
        layout, sheet_issues = logic.validate(kj.rows, kj.sheet)
        return Prepared(issues + sheet_issues, (kj, layout) if layout else None)

    def produce(self, data: _Data, files: dict[str, ToolFile], out_dir: Path, params: Params) -> list[Path]:
        """Спецификация одним xlsx «<лист> ГСИКБ»."""
        kj, layout = data
        path = out_dir / logic.output_name(kj.sheet)
        write_table(
            path,
            sheet="ГСИКБ",
            headers=logic.OUTPUT_HEADERS,
            rows=[
                (n, r.cable_type, r.order_code, r.manufacturer, r.length, r.quantity)
                for n, r in enumerate(logic.build(kj.rows, layout), start=1)
            ],
            widths=(5, 30, 20, 20, 12, 12),
        )
        return [path]
