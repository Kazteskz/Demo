"""Инструмент «Кабель СКС»: связка логики domain/tools/kj/sks_cable с чтением КЖ и записью отчёта."""

from pathlib import Path

from app.domain.kj.table import TableLayout
from app.domain.tools.kj.sks_cable import logic
from app.infra.excel import write_table
from app.tools.base import Params, Prepared, PreparedTool, ToolFile, ToolInfo, ToolInput
from app.tools.kj.input import KjInput, open_kj

type _Data = tuple[KjInput, TableLayout]


class SksCableTool(PreparedTool[_Data]):
    """КЖ (выбранный лист) → «<ПС>. Кабель для СКС. Ред <N>.xlsx» (№ кабеля, Откуда, Куда)."""

    info = ToolInfo(
        id="sks-cable",
        title="Кабель СКС",
        summary="Кабели между шкафами для схемы кабельных связей",
        icon="cable",
        section="archive",
        description="Кабели между шкафами для схемы кабельных связей: без кабелей внутри шкафа, "
        "шкафы =X00+W1, W2, W3 — всегда в «Откуда», сортировка по номеру кабеля.",
        inputs=[
            ToolInput(
                key="kj",
                title="Кабельный журнал",
                description="«<ПС>. Кабельный журнал. Ред <N>.xlsx». Лист можно выбрать после загрузки.",
                sheet_select=True,
                default_sheet=logic.DEFAULT_SHEET,
            )
        ],
    )

    def prepare(self, files: dict[str, ToolFile]) -> Prepared[_Data]:
        """Файл, шапка и номера шкафов во всех кабелях выбранного листа."""
        kj, issues = open_kj(files["kj"].path, files["kj"].sheet)
        if kj is None:
            return Prepared(issues)
        layout, sheet_issues = logic.validate(kj.rows, kj.sheet)
        return Prepared(issues + sheet_issues, (kj, layout) if layout else None)

    def produce(self, data: _Data, files: dict[str, ToolFile], out_dir: Path, params: Params) -> list[Path]:
        """Один xlsx: кабели между разными шкафами, по номеру кабеля."""
        kj, layout = data
        title = logic.output_title(kj.sheet)
        path = out_dir / (kj.name.derived(title) if kj.name else f"{title}.xlsx")
        write_table(
            path,
            sheet=logic.OUTPUT_TITLE,
            headers=logic.OUTPUT_HEADERS,
            rows=[(c.number, c.from_cabinet, c.to_cabinet) for c in logic.build(kj.rows, layout)],
            widths=(22, 18, 18),
        )
        return [path]
