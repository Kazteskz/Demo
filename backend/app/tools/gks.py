"""Инструмент «ГКС»: связка логики domain/tools/gks с чтением КЖ и записью спецификации."""

from pathlib import Path

from app.core.issues import Issue
from app.domain.tools.gks import logic
from app.infra.excel import write_table
from app.tools.base import ToolFile, ToolInfo, ToolInput
from app.tools.kj_input import open_kj


class GksTool:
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

    def validate(self, files: dict[str, ToolFile]) -> list[Issue]:
        """Проверяет файл, шапку, длины и марки кабелей выбранного листа."""
        kj_file = files["kj"]
        # Имя результата берётся из листа, поэтому имя файла КЖ ни на что не влияет
        kj, issues = open_kj(kj_file.path, kj_file.sheet, name_note="")
        if kj is None or kj_file.sheet is None:
            return issues
        _, sheet_issues = logic.validate(kj.rows, kj_file.sheet)
        return [i for i in issues if i.code != "file.name"] + sheet_issues

    def run(self, files: dict[str, ToolFile], out_dir: Path) -> list[Path]:
        """Строит и сохраняет спецификацию; вызывается только после validate без ошибок."""
        kj_file = files["kj"]
        kj, _ = open_kj(kj_file.path, kj_file.sheet)
        if kj is None or kj_file.sheet is None:
            raise ValueError("run вызван для непрошедшего проверку файла")
        layout, _ = logic.validate(kj.rows, kj_file.sheet)
        if layout is None:
            raise ValueError("run вызван для непрошедшего проверку файла")

        spec = logic.build(kj.rows, layout)
        path = out_dir / logic.output_name(kj_file.sheet)
        write_table(
            path,
            sheet="ГСИКБ",
            headers=logic.OUTPUT_HEADERS,
            rows=[
                (n, r.cable_type, r.order_code, r.manufacturer, r.length, r.quantity)
                for n, r in enumerate(spec, start=1)
            ],
            widths=(5, 30, 20, 20, 12, 12),
        )
        return [path]
