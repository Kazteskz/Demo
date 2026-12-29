"""Инструмент «Оформление СВС»: «…_COM.xlsx» → листы А3 со штампом в Excel и PDF."""

from pathlib import Path

from app.core.form_book import Fill
from app.core.issues import Issue, Severity, has_errors
from app.domain.tools.estimate.smeta_sheets.listing import NAME, Entry, read_listing, read_stamp
from app.domain.tools.estimate.smeta_sheets.pages import GRID, build
from app.domain.tools.estimate.smeta_task.book import LISTING
from app.infra.excel import COLORS, filled_rows
from app.infra.pdf import text_width
from app.tools.base import Params, Prepared, PreparedTool, ToolFile, ToolInfo, ToolInput, ToolParam
from app.tools.kj.a3_format import STAMP_PARAMS, file_name_issues, write_a3
from app.tools.kj.input import open_xlsx

_TITLE = "Сводная спецификация оборудования"


def stamp_params(title: str) -> list[ToolParam]:
    """Поля штампа «Оформления А3»; в графе системы здесь — подстанция. title — название документа."""
    substation = {"title": "Подстанция", "default": None, "description": "Например, ПС 220кВ Сатпаев"}
    fields = [p.model_copy(update=substation) if p.key == "system" else p for p in STAMP_PARAMS]
    return [ToolParam(key="title", title="Название документа", type="text", default=title), *fields]


def marked_rows(path: Path) -> list[Issue]:
    """Строки, которые так и остались жёлтыми: их просили проверить, когда книга составлялась."""
    message = (
        "Строка выделена жёлтым: её нужно было проверить. Если всё верно, предупреждение можно пропустить "
        "или снять заливку."
    )
    return [
        Issue(severity=Severity.WARNING, code="svs.marked", message=message, sheet=LISTING, row=row)
        for row in filled_rows(path, LISTING, COLORS[Fill.MANUAL], NAME + 1)
    ]


class SmetaSheetsTool(PreparedTool[list[Entry]]):
    """Проверенная таблица «Задания сметчику» + данные штампа → «<шифр>.xlsx» и такой же PDF."""

    info = ToolInfo(
        id="smeta-sheets",
        title="Оформление СВС",
        summary="Спецификация на листах А3 со штампом",
        icon="sheet",
        accent="teal",
        chain="Спецификация для сметчика",
        section="estimate",
        description="Раскладывает проверенную таблицу «Задания сметчику» по листам А3 с рамкой и штампом: "
        "на первом листе большой, дальше малые. Данные штампа берутся из книги, их можно изменить. "
        "Результат — Excel и PDF.",
        inputs=[
            ToolInput(
                key="listing",
                title="Задание сметчику",
                description="Проверенный «…_COM.xlsx»: лист «Listing», данные штампа — с листа «Stamp_Data».",
            )
        ],
        params=stamp_params(_TITLE),
    )

    def prepare(self, files: dict[str, ToolFile]) -> Prepared[list[Entry]]:
        """Позиции с листа Listing и поля штампа с листа Stamp_Data."""
        path = files["listing"].path
        book, issues = open_xlsx(path)
        if book is None:
            return Prepared(issues)
        if LISTING not in book:
            message = f"В книге нет листа «{LISTING}». Загрузите результат «Задания сметчику»."
            return Prepared([*issues, Issue(severity=Severity.ERROR, code="svs.no_sheet", message=message)])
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
