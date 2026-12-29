"""Инструменты «Демонтаж кабелей» и «Оформление А3 (демонтаж)»: связка domain/tools/kj/dismantling с файлами.

Первый строит таблицу проверки (старый SAS − новый PAS), второй оформляет проверенную таблицу журналом КЖ.1
на листах А3 — теми же, что в «Оформлении А3». Между ними инженер отвечает «ДА»/«НЕТ» по каждому кабелю.
"""

import json
from dataclasses import dataclass
from pathlib import Path

from app.core.errors import AppError
from app.core.form_book import map_text
from app.core.issues import Issue, Severity, has_errors, tag_file
from app.domain.kj.text import upper_patch
from app.domain.tools.kj.a3_format.journal import DISMANTLED_TITLE, JournalRow
from app.domain.tools.kj.dismantling import diff, pas, report, review
from app.domain.tools.kj.dismantling.address import cabinet_key
from app.domain.tools.kj.dismantling.merge import SasProject, build_project
from app.domain.tools.kj.dismantling.page import Line, Text, build_page
from app.domain.tools.kj.dismantling.rules import Rules, RulesError, parse_rules
from app.domain.tools.kj.sks_scheme.directory import Directory, parse_directory
from app.domain.tools.kj.sks_scheme.journal import PageTables, without_wop
from app.domain.tools.kj.sks_scheme.links import cabinet_title
from app.infra.excel import write_form_book
from app.infra.pdf import PdfReadError, PdfStringPage, read_pdf_strings, read_pdf_tables
from app.tools.base import Outputs, Params, Prepared, PreparedTool, ToolFile, ToolInfo, ToolInput, ToolParam
from app.tools.kj.a3_format import STAMP_PARAMS, file_name_issues, write_sheets
from app.tools.kj.input import open_xlsx
from app.tools.kj.sks_scheme import DIRECTORY_TEMPLATE

RULES_PATH = Path(__file__).with_name("dismantling_rules.json")
SAS_LABEL, PAS_LABEL, DIRECTORY_LABEL = "Старый проект SAS", "Новый проект PAS", "Справочник"


@dataclass(frozen=True)
class DismantlingData:
    """Прочитанные файлы: старый проект, перечень нового, справочник шкафов и правила."""

    project: SasProject
    pas: pas.PasList
    directory: Directory
    rules: Rules


def _error(code: str, message: str) -> Issue:
    """Ошибка уровня файла."""
    return Issue(severity=Severity.ERROR, code=code, message=message)


def _unreadable(path: Path) -> Issue:
    """PDF не открылся."""
    message = (
        f"Не удалось открыть «{path.name}» как PDF. Проверьте, что файл не повреждён и не защищён паролем."
    )
    return _error("file.unreadable", message)


def load_rules(path: Path = RULES_PATH) -> tuple[Rules | None, list[Issue]]:
    """Правила групп и сверки из JSON; ошибка, если файл не читается или не по формату."""
    try:
        return parse_rules(json.loads(path.read_text(encoding="utf-8"))), []
    except (OSError, json.JSONDecodeError) as exc:
        return None, [_error("rules.unreadable", f"Не удалось прочитать файл правил «{path.name}»: {exc}.")]
    except RulesError as exc:
        return None, [_error("rules.format", str(exc))]


def sas_project(pages: list[PdfStringPage]) -> SasProject:
    """Кабели старого проекта по прочитанным страницам PDF."""
    return build_project(
        [
            build_page(
                page.number,
                page.width,
                page.height,
                [Text(s.text, s.x0, s.x1, s.top, s.bottom, s.vertical) for s in page.strings],
                [Line(n.x0, n.x1, n.top, n.bottom, bool(n.dash)) for n in page.lines],
            )
            for page in pages
        ]
    )


def _read_sas(path: Path) -> tuple[SasProject | None, list[Issue]]:
    """Старый проект из PDF; без единого кабеля — ошибка."""
    try:
        project = sas_project(read_pdf_strings(path))
    except PdfReadError:
        return None, [_unreadable(path)]
    return project, report.sas_issues(project)


def _read_pas(path: Path) -> tuple[pas.PasList | None, list[Issue]]:
    """Перечень кабелей нового проекта из PDF или Excel."""
    suffix = path.suffix.lower()
    if suffix == ".xlsx":
        sheets, issues = open_xlsx(path)
        if sheets is None:
            return None, issues
        result, sheet_issues = pas.from_sheets(sheets)
        return result, issues + sheet_issues
    if suffix != ".pdf":
        return None, [_error("file.format", f"Файл «{path.name}» не в формате PDF или .xlsx.")]
    try:
        pages = read_pdf_tables(path, pas.is_cable_page)
    except PdfReadError:
        return None, [_unreadable(path)]
    return pas.from_pages([PageTables(p.number, p.has_text, p.tables) for p in pages])


def _read_directory(path: Path) -> tuple[Directory | None, list[Issue]]:
    """Справочник «Наименование шкафов»."""
    sheets, issues = open_xlsx(path)
    if sheets is None:
        return None, issues
    directory, directory_issues = parse_directory(sheets)
    return directory, issues + directory_issues


def _describe(ends: str, directory: Directory, captions: dict[str, str]) -> str:
    """Название шкафов конца кабеля: «Помещение: название» из справочника, иначе подпись со схем SAS."""
    names: list[str] = []
    for code in report.cabinets_of(ends):
        match = directory.find(code)
        if match is not None:
            names.append(": ".join(part for part in (match.entry.room, cabinet_title(match)) if part))
        else:
            names.append(captions.get(cabinet_key(code), ""))
    return "; ".join(dict.fromkeys(name for name in names if name))


class DismantlingTool(PreparedTool[DismantlingData]):
    """SAS (PDF) + PAS (PDF или Excel) + справочник → «Демонтаж_проверка.xlsx»."""

    info = ToolInfo(
        id="kj-dismantling",
        title="Демонтаж кабелей",
        summary="Какие кабели старого проекта SAS демонтируются",
        icon="remove",
        accent="yellow",
        chain="Демонтаж кабелей",
        editable=True,
        description="Какие кабели старого проекта SAS демонтируются: собирает их со всех листов старого "
        "проекта и вычитает те, что остаются в новом. Результат — таблица проверки: красные — демонтаж, "
        "жёлтые — решить вам. Проверенная таблица — вход для «Оформления А3 (демонтаж)».",
        inputs=[
            ToolInput(
                key="sas",
                title=SAS_LABEL,
                description="PDF из EPLAN целиком (не скан): кабели берутся из журнала, листов «Информация о "
                "кабеле», схем, рядов зажимов и ведомостей.",
                accept=[".pdf"],
            ),
            ToolInput(
                key="pas",
                title=PAS_LABEL,
                description="PDF проекта с листами «Перечень кабелей» (=KAB) или их выгрузка в Excel. "
                "Кабели со «*» — новые, остальные остаются в работе.",
                accept=[".pdf", ".xlsx"],
            ),
            ToolInput(
                key="directory",
                title="Справочник шкафов",
                description="«<ПС>. Наименование шкафов. Ред N.xlsx»: названия для «Откуда» и «Куда».",
                template=DIRECTORY_TEMPLATE,
            ),
        ],
        params=[
            ToolParam(
                key="cabinets",
                title="Сносимые шкафы",
                type="text",
                default="=D00+W1, =D00+W2, =D00+W3",
                description="Через запятую. Кабель, у которого хоть один конец в таком шкафу, демонтируется.",
            )
        ],
    )

    def prepare(self, files: dict[str, ToolFile]) -> Prepared[DismantlingData]:
        """Читает все три файла; данные — если ошибок нет."""
        rules, issues = load_rules()
        project, sas_issues = _read_sas(files["sas"].path)
        new, pas_issues = _read_pas(files["pas"].path)
        directory, directory_issues = _read_directory(files["directory"].path)
        issues += tag_file(sas_issues, SAS_LABEL) + tag_file(without_wop(pas_issues), PAS_LABEL)
        issues += tag_file(directory_issues, DIRECTORY_LABEL)
        if rules is None or project is None or new is None or directory is None or has_errors(issues):
            return Prepared(issues)
        return Prepared(issues, DismantlingData(project, new, directory, rules))

    def produce(
        self, data: DismantlingData, files: dict[str, ToolFile], out_dir: Path, params: Params
    ) -> list[Path]:
        """Сверка с учётом сносимых шкафов из формы; предупреждения — вместе с файлом."""
        cabinets = diff.parse_cabinets(str(params["cabinets"]))
        if not cabinets or any("+" not in code for code in cabinets):
            raise AppError("«Сносимые шкафы»: укажите коды через запятую, например «=D00+W1, =D00+W2».")
        result = diff.compare(data.project, data.pas, cabinets, data.rules)
        if not result.removed:
            raise AppError(
                "Ни один кабель старого проекта не демонтируется. Проверьте «Сносимые шкафы» и новый проект."
            )
        events = report.build_events(data.project, result, lambda code: data.directory.find(code) is not None)
        path = out_dir / review.OUTPUT_NAME
        write_form_book(
            path,
            [
                map_text(sheet, upper_patch)
                for sheet in review.build_book(
                    result,
                    events,
                    data.rules.titles(),
                    lambda ends: _describe(ends, data.directory, data.project.captions),
                    lambda number: data.rules.group_of(number) or data.rules.other,
                )
            ],
        )
        return Outputs([path], report.event_issues(events))


class DismantlingJournalTool(PreparedTool[list[JournalRow]]):
    """Проверенная «Демонтаж_проверка.xlsx» + данные штампа → КЖ.1 на листах А3 (Excel и PDF)."""

    info = ToolInfo(
        id="kj-dismantling-a3",
        title="Оформление А3 (демонтаж)",
        summary="Журнал демонтируемых кабелей на листах А3 по ГОСТ",
        icon="sheet",
        accent="yellow",
        chain="Демонтаж кабелей",
        description="Журнал демонтируемых кабелей по ГОСТ: листы А3 с рамкой и штампом, кабели по группам. "
        "В журнал идут строки с «ДА» из проверенной таблицы «Демонтаж кабелей». Результат — Excel и PDF.",
        inputs=[
            ToolInput(
                key="review",
                title="Проверенная таблица",
                description="«Демонтаж_проверка.xlsx» из «Демонтажа кабелей» с вашими «ДА» и «НЕТ».",
                from_chain=True,
            )
        ],
        params=STAMP_PARAMS,
    )

    def prepare(self, files: dict[str, ToolFile]) -> Prepared[list[JournalRow]]:
        """Строки журнала из книги проверки."""
        rules, issues = load_rules()
        sheets, file_issues = open_xlsx(files["review"].path)
        if rules is None or sheets is None:
            return Prepared(issues + file_issues)
        rows, book_issues = review.read_book(sheets, rules.titles())
        return Prepared(issues + file_issues + book_issues, rows)

    def param_issues(self, params: Params) -> list[Issue]:
        """Предупреждение, если имя файлов не совпало с шифром."""
        return file_name_issues(params)

    def produce(
        self, data: list[JournalRow], files: dict[str, ToolFile], out_dir: Path, params: Params
    ) -> list[Path]:
        """Листы А3 с названием документа о демонтируемых кабелях."""
        return write_sheets(data, DISMANTLED_TITLE, params, out_dir)
