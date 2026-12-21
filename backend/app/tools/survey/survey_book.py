"""Инструмент «Книга обследования»: старый PDF-проект SICAM SAS → «ПС <Имя>. Обследование.xlsx».

Логика — domain/tools/survey/survey_book; здесь чтение PDF, правил и запись книги.
"""

import json
from dataclasses import dataclass
from pathlib import Path

from app.core.issues import Issue, Severity
from app.domain.tools.survey.survey_book import book
from app.domain.tools.survey.survey_book.extract import Project, extract
from app.domain.tools.survey.survey_book.page import Kind, Page, Segment, Word, build_page
from app.domain.tools.survey.survey_book.rules import RulesError, SurveyRules, parse_rules
from app.infra.excel import write_form_book
from app.infra.pdf import PdfReadError, read_pdf_layout
from app.tools.base import Params, Prepared, PreparedTool, ToolFile, ToolInfo, ToolInput, ToolParam

# Помещения, служебные коды, справочник EN-100 и лимиты сетей; инженер правит файл без программиста
RULES_PATH = Path(__file__).with_name("survey_rules.json")
_NETWORK_KINDS = (Kind.RING, Kind.DIGSI, Kind.IEC103, Kind.SIMEAS)


@dataclass(frozen=True)
class SurveyData:
    """Проверенные данные: разобранный проект и правила."""

    project: Project
    rules: SurveyRules


def _error(code: str, message: str) -> Issue:
    """Ошибка уровня файла."""
    return Issue(severity=Severity.ERROR, code=code, message=message)


def load_rules(path: Path = RULES_PATH) -> tuple[SurveyRules | None, list[Issue]]:
    """Правила из JSON; ошибка, если файл не читается или не по формату."""
    try:
        return parse_rules(json.loads(path.read_text(encoding="utf-8"))), []
    except (OSError, json.JSONDecodeError) as exc:
        return None, [_error("rules.unreadable", f"Не удалось прочитать файл правил «{path.name}»: {exc}.")]
    except RulesError as exc:
        return None, [_error("rules.format", str(exc))]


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
    for event in project.log:
        if event.kind in {"Расхождение с ведомостью", "Дубль кода", "Не распознан", "Нет номера"}:
            issues.append(
                Issue(
                    severity=Severity.WARNING,
                    code="survey.log",
                    message=f"{event.kind}: {event.message}",
                    value=event.value,
                )
            )
    return issues


class SurveyBookTool(PreparedTool[SurveyData]):
    """PDF SAS → «Книга обследования» с формулами для заполнения на объекте."""

    info = ToolInfo(
        id="survey-book",
        section="survey",
        title="Книга обследования",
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
            )
        ],
        params=[
            ToolParam(
                key="substation",
                title="Название ПС",
                description="Без «ПС»: «Боран». Подставляется из штампа PDF — проверьте написание.",
                type="text",
            )
        ],
    )

    def prepare(self, files: dict[str, ToolFile]) -> Prepared[SurveyData]:
        """Правила и разбор PDF; ошибка — если файл не PDF, скан или в нём нет ни одного листа сетей SAS."""
        rules, issues = load_rules()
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
        """Одна книга «ПС <Имя>. Обследование.xlsx»."""
        substation = str(params.get("substation") or data.project.substation or "").strip() or "Без названия"
        path = out_dir / book.output_name(substation)
        write_form_book(path, book.build_book(data.project, data.rules, substation))
        return [path]
