"""Инструмент «Оформление ВР и ВДР»: книга «Ведомостей работ» → листы А4 со штампом в Excel и PDF."""

from pathlib import Path

from app.core.issues import Issue, Severity, has_errors
from app.domain.tools.estimate.smeta_sheets.listing import Entry, read_stamp
from app.domain.tools.estimate.smeta_task.book import LISTING
from app.domain.tools.estimate.work_sheets.listing import read_listing
from app.domain.tools.estimate.work_sheets.pages import GRID, build
from app.infra.pdf import text_width
from app.tools.base import Params, Prepared, PreparedTool, ToolFile, ToolInfo, ToolInput
from app.tools.estimate.smeta_sheets import marked_rows, stamp_params
from app.tools.estimate.work_lists import WORKS_TITLE
from app.tools.kj.a3_format import file_name_issues, write_a3
from app.tools.kj.input import open_xlsx


class WorkSheetsTool(PreparedTool[list[Entry]]):
    """Проверенная ВР или ВДР + данные штампа → «<шифр>.xlsx» и такой же PDF."""

    info = ToolInfo(
        id="work-sheets",
        title="Оформление ВР и ВДР",
        summary="Ведомость на листах А4 со штампом",
        icon="sheet",
        accent="teal",
        chain="Ведомости работ",
        section="estimate",
        description="Раскладывает проверенную ведомость (ВР или ВДР) по листам А4 с рамкой и штампом: на "
        "первом листе большой, дальше малые. Каждая ведомость оформляется отдельно. Данные штампа берутся "
        "из книги, их можно изменить. Результат — Excel и PDF.",
        inputs=[
            ToolInput(
                key="listing",
                title="Ведомость работ",
                description="Проверенный «…_ВР_COM.xlsx» или «…_ВДР_COM.xlsx»; подходит и .xlsm шаблона.",
                accept=[".xlsx", ".xlsm"],
            )
        ],
        params=stamp_params(WORKS_TITLE),
    )

    def prepare(self, files: dict[str, ToolFile]) -> Prepared[list[Entry]]:
        """Позиции с листа Listing и поля штампа."""
        path = files["listing"].path
        book, issues = open_xlsx(path, macros=True)
        if book is None:
            return Prepared(issues)
        if LISTING not in book:
            message = f"В книге нет листа «{LISTING}». Загрузите результат «Ведомостей работ»."
            return Prepared([*issues, Issue(severity=Severity.ERROR, code="ws.no_sheet", message=message)])
        entries, listing_issues = read_listing(book[LISTING])
        issues += listing_issues
        if has_errors(issues):
            return Prepared(issues)
        defaults, stamp_issues = read_stamp(book)
        return Prepared(issues + marked_rows(path) + stamp_issues, entries, defaults)

    def param_issues(self, params: Params) -> list[Issue]:
        """Предупреждение, если имя файлов не совпало с шифром."""
        return file_name_issues(params)

    def produce(
        self, data: list[Entry], files: dict[str, ToolFile], out_dir: Path, params: Params
    ) -> list[Path]:
        """Excel и PDF с одинаковыми листами."""
        title = str(params["title"])
        return write_a3(GRID, lambda stamp: build(data, stamp, text_width), title, params, out_dir)
