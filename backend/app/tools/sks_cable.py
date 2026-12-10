"""Инструмент «Кабель СКС»: связка логики domain/tools/sks_cable с чтением КЖ и записью отчёта."""

from pathlib import Path

from app.core.issues import Issue
from app.domain.tools.sks_cable import logic
from app.infra.excel import write_table
from app.tools.base import ToolFile, ToolInfo, ToolInput
from app.tools.kj_input import open_kj


class SksCableTool:
    """КЖ (выбранный лист) → «<ПС>. Кабель для СКС. Ред <N>.xlsx» (№ кабеля, Откуда, Куда)."""

    info = ToolInfo(
        id="sks-cable",
        title="Кабель СКС",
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

    def validate(self, files: dict[str, ToolFile]) -> list[Issue]:
        """Проверяет файл, шапку и номера шкафов во всех кабелях выбранного листа."""
        kj_file = files["kj"]
        kj, issues = open_kj(kj_file.path, kj_file.sheet)
        if kj is None or kj_file.sheet is None:
            return issues
        _, sheet_issues = logic.validate(kj.rows, kj_file.sheet)
        return issues + sheet_issues

    def run(self, files: dict[str, ToolFile], out_dir: Path) -> list[Path]:
        """Строит таблицу и сохраняет один xlsx; вызывается только после validate без ошибок."""
        kj_file = files["kj"]
        kj, _ = open_kj(kj_file.path, kj_file.sheet)
        if kj is None or kj_file.sheet is None:
            raise ValueError("run вызван для непрошедшего проверку файла")
        layout, _ = logic.validate(kj.rows, kj_file.sheet)
        if layout is None:
            raise ValueError("run вызван для непрошедшего проверку файла")

        cables = logic.build(kj.rows, layout)
        title = logic.output_title(kj_file.sheet)
        path = out_dir / (kj.name.derived(title) if kj.name else f"{title}.xlsx")
        write_table(
            path,
            sheet=logic.OUTPUT_TITLE,
            headers=logic.OUTPUT_HEADERS,
            rows=[(c.number, c.from_cabinet, c.to_cabinet) for c in cables],
            widths=(22, 18, 18),
        )
        return [path]
