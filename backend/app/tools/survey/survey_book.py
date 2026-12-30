"""Инструмент «Книга обследования»: старый PDF-проект SICAM SAS → «ПС <Имя>. Обследование.xlsx».

Логика — domain/tools/survey/survey_book; здесь чтение PDF, правил и запись книги.
"""

from dataclasses import dataclass
from pathlib import Path

from app.core.issues import Issue, Severity
from app.domain.tools.survey.survey_book import book
from app.domain.tools.survey.survey_book.extract import Project, extract
from app.domain.tools.survey.survey_book.page import Kind, Page, Segment, Word, build_page
from app.domain.tools.survey.survey_book.rules import SurveyRules
from app.domain.tools.survey.survey_split.split import form_values, read_book
from app.infra.pdf import PdfReadError, read_pdf_layout
from app.tools.base import Params, Prepared, PreparedTool, ToolFile, ToolInfo, ToolInput, ToolParam
from app.tools.survey.common import load_rules, with_en100, write_book, write_split

EN100_TEMPLATE = "Справочник_EN100.xlsx"
BOOK_ONLY = "Только книга"
BOOK_AND_FILES = "Книга и 6 файлов"
_NETWORK_KINDS = (Kind.RING, Kind.DIGSI, Kind.IEC103, Kind.SIMEAS)


@dataclass(frozen=True)
class SurveyData:
    """Проверенные данные: разобранный проект и правила."""

    project: Project
    rules: SurveyRules


def _error(code: str, message: str) -> Issue:
    """Ошибка уровня файла."""
    return Issue(severity=Severity.ERROR, code=code, message=message)


def read_pages(path: Path) -> list[Page] | None:
    """Страницы PDF с рамками и видом листа; None — файл не открывается как PDF."""
    try:
        raw = read_pdf_layout(path)
    except PdfReadError:
        return None
    return [
        build_page(
            p.number,
            p.width,
            p.height,
            [Word(w.text, w.x0, w.x1, w.top, w.bottom, w.size) for w in p.words],
            [Segment(s.x0, s.x1, s.top, s.bottom, s.dash) for s in p.lines],
        )
        for p in raw
    ]


def _issues(project: Project, rules: SurveyRules) -> list[Issue]:
    """Предупреждения для страницы задания: то, что стоит проверить в логе книги до выезда."""
    issues: list[Issue] = []
    if project.broken_text:
        issues.append(
            Issue(
                severity=Severity.WARNING,
                code="survey.broken_text",
                message="Русский текст в PDF не читается (испорчен шрифт): часть листов, подписей и приборов "
                "в книгу не попадёт. Выгрузите PDF из EPLAN заново или сверьте книгу с проектом полностью.",
            )
        )
    missing = [
        name
        for kind, name in (
            (Kind.RING, "кольца PROFIBUS"),
            (Kind.DIGSI, "шины DIGSI"),
            (Kind.IEC103, "сеть МЭК 60870-5-103"),
            (Kind.SIMEAS, "датчики 7KG6000"),
        )
        if not project.kinds[kind]
    ]
    if missing:
        issues.append(
            Issue(
                severity=Severity.WARNING,
                code="survey.no_sheets",
                message="В PDF не найдены листы: " + ", ".join(missing) + ". Эти листы книги будут пустыми — "
                "заполните их на объекте.",
            )
        )
    for row in book.cabinet_rows(project, rules):
        if row.room == rules.unknown_room:
            issues.append(
                Issue(
                    severity=Severity.WARNING,
                    code="survey.room",
                    message=f"Помещение шкафа не определено по коду: в книге «{rules.unknown_room}», "
                    f"выберите помещение на листе «{book.CABINETS}».",
                    value=row.code,
                )
            )
        elif row.check_room:
            issues.append(
                Issue(
                    severity=Severity.WARNING,
                    code="survey.room_check",
                    message="Помещение поставлено предположительно: в проекте оно не указано. "
                    "Проверьте, где стоит шкаф, в ОПУ или в релейном щите, и при необходимости исправьте "
                    f"на листе «{book.CABINETS}».",
                    value=row.code,
                )
            )
        if row.name == book.NO_NAME:
            issues.append(
                Issue(
                    severity=Severity.WARNING,
                    code="survey.no_name",
                    message=f"Название шкафа в проекте не найдено: в книге «{book.NO_NAME}», впишите его "
                    f"на листе «{book.CABINETS}» в столбец «Объект».",
                    value=row.code,
                )
            )
    for event in project.log:
        if event.resolved:
            continue
        issues.append(
            Issue(
                severity=Severity.WARNING,
                code="survey.log",
                message=f"{event.kind}: {event.message}",
                value=f"{event.value}, {event.page}" if event.page else event.value,
            )
        )
    return issues


class SurveyBookTool(PreparedTool[SurveyData]):
    """PDF SAS → «Книга обследования» с формулами для заполнения на объекте."""

    info = ToolInfo(
        id="survey-book",
        section="survey",
        title="Книга обследования",
        summary="Книга Excel для выезда на ПС из старого проекта SAS",
        icon="book",
        chain="Обследование ПС",
        description="Перед выездом на ПС: из старого PDF-проекта SICAM SAS — шкафы, кольца PROFIBUS, шины "
        "DIGSI, сеть МЭК-103, датчики 7KG6000 и REG-DA в одной книге Excel. Серые столбцы — из PDF, жёлтые "
        "заполняются на объекте, зелёные — формулы. После обследования книгу режет "
        "«Нарезка книги обследования».",
        inputs=[
            ToolInput(
                key="pdf",
                title="Проект SICAM SAS",
                description="PDF старого проекта, выгруженный из EPLAN (не скан).",
                accept=[".pdf"],
            ),
            ToolInput(
                key="en100",
                title="Справочник EN-100",
                description="Необязательно: свой справочник совместимости EN-100 вместо встроенного "
                "(скачайте шаблон и пополните; подойдёт и прошлая книга обследования).",
                optional=True,
                template=EN100_TEMPLATE,
            ),
        ],
        params=[
            ToolParam(
                key="substation",
                title="Название ПС",
                description="Без «ПС»: «Боран». Подставляется из штампа PDF — проверьте написание.",
                type="text",
            ),
            ToolParam(
                key="output",
                title="Что получить",
                description="«Книга и 6 файлов» — сразу и нарезка незаполненной книги, если обследование "
                "не нужно или файлы раздают разным людям на объекте.",
                type="select",
                options=[BOOK_ONLY, BOOK_AND_FILES],
                default=BOOK_ONLY,
            ),
        ],
    )

    def prepare(self, files: dict[str, ToolFile]) -> Prepared[SurveyData]:
        """Правила (со справочником EN-100 инженера, если загружен) и разбор PDF; ошибка — если файл не PDF,
        скан или в нём нет ни одного листа сетей SAS."""
        rules, issues = load_rules()
        if rules is None:
            return Prepared(issues)
        rules, directory_issues = with_en100(rules, files.get("en100"))
        issues += directory_issues
        if rules is None:
            return Prepared(issues)
        path = files["pdf"].path
        if path.suffix.lower() != ".pdf":
            return Prepared([_error("file.format", f"Файл «{path.name}» не в формате PDF.")])
        pages = read_pages(path)
        if pages is None:
            return Prepared(
                [
                    _error(
                        "file.unreadable",
                        f"Не удалось открыть «{path.name}» как PDF. Проверьте, что файл не повреждён "
                        "и не защищён паролем.",
                    )
                ]
            )
        if not any(p.words for p in pages):
            return Prepared(
                [
                    _error(
                        "file.scan",
                        f"В «{path.name}» нет текстового слоя (скан). Нужен PDF, выгруженный из EPLAN.",
                    )
                ]
            )
        project = extract(pages)
        if project.broken_text and not any(project.kinds[kind] for kind in _NETWORK_KINDS):
            return Prepared(
                [
                    _error(
                        "survey.broken_text",
                        f"В «{path.name}» не читается текст (испорчен шрифт), листы сетей не узнать. "
                        "Выгрузите PDF из EPLAN заново.",
                    )
                ]
            )
        if not any(project.kinds[kind] for kind in _NETWORK_KINDS):
            return Prepared(
                [
                    _error(
                        "survey.not_sas",
                        f"В «{path.name}» не найдено ни одного листа коммуникационных сетей SICAM SAS "
                        "(кольца PROFIBUS, шины DIGSI, IEC 60870-5-103, 7KG6000): "
                        "проверьте, тот ли это проект.",
                    )
                ]
            )
        defaults: Params = {"substation": project.substation} if project.substation else {}
        return Prepared(issues + _issues(project, rules), SurveyData(project, rules), defaults)

    def produce(
        self, data: SurveyData, files: dict[str, ToolFile], out_dir: Path, params: Params
    ) -> list[Path]:
        """Книга «ПС <Имя>. Обследование.xlsx»; с выбором «Книга и 6 файлов» — ещё и её нарезка
        (то же, что «Нарезка книги обследования» на незаполненной книге)."""
        substation = str(params.get("substation") or data.project.substation or "").strip() or "Без названия"
        sheets = book.build_book(data.project, data.rules, substation)
        path = out_dir / book.output_name(substation)
        write_book(path, sheets)
        if params.get("output") != BOOK_AND_FILES:
            return [path]
        survey, _ = read_book(form_values(sheets))
        if survey is None:  # книга только что построена по тем же листам и столбцам, что читает нарезка
            raise ValueError("survey-book: построенная книга не читается нарезкой")
        return [path, *write_split(survey, data.rules, out_dir)]
