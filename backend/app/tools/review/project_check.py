"""Инструмент «Проверка проекта»: PDF тома → отчёт с замечаниями и копия PDF с рамками.

Логика — domain/tools/review/project_check; здесь чтение PDF и прошлого отчёта, запись результатов.
"""

import json
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from app.core.filenames import safe_name
from app.core.form_book import map_text
from app.core.issues import Issue, Severity, has_errors, tag_file
from app.domain.kj.text import upper_patch
from app.domain.tools.kj.dismantling.pas import is_cable_page
from app.domain.tools.kj.sks_scheme.journal import JournalCable, PageTables, read_cables
from app.domain.tools.review.project_check import report
from app.domain.tools.review.project_check.check import check_project
from app.domain.tools.review.project_check.model import Box, CheckRules, Finding, Level, parse_rules
from app.domain.tools.review.project_check.page import Line, Page, Text
from app.domain.tools.review.project_check.stamps import common_cipher
from app.infra.excel import write_form_book
from app.infra.pdf import (
    PdfMark,
    PdfReadError,
    annotate_pdf,
    read_pdf_strings,
    read_pdf_tables,
    read_pdf_text,
)
from app.infra.spelling import is_russian_word
from app.tools.base import (
    Outputs,
    Params,
    Prepared,
    PreparedTool,
    ToolFile,
    ToolInfo,
    ToolInput,
    ToolParam,
)
from app.tools.kj.input import open_xlsx

# Известные опечатки и слова не из словаря; инженер правит файл без программиста
RULES_PATH = Path(__file__).with_name("project_check_rules.json")
_PREVIOUS = "Прошлый отчёт"
_GROUP = 3  # столько одинаковых по сути замечаний на листе сводятся в одну выноску
_EXPLAINED = 5  # замечание на большем числе листов объясняется только на первом
_LABELS = 2  # номеров на ярлыке рамки, дальше «+»
_COLORS = {
    Level.CRITICAL: (215, 25, 25),
    Level.MAJOR: (240, 115, 15),
    Level.MINOR: (240, 190, 15),
    Level.INFO: (75, 125, 205),
}


@dataclass(frozen=True)
class CheckData:
    """Правила проверки и замечания, принятые в прошлом отчёте (ID → комментарий)."""

    rules: CheckRules
    accepted: dict[str, str]


def _error(code: str, message: str) -> Issue:
    """Ошибка входного файла."""
    return Issue(severity=Severity.ERROR, code=code, message=message)


def read_pages(path: Path) -> list[Page]:
    """Листы тома с надписями и линиями (около 15 секунд на 350 страниц)."""
    return [
        Page(
            page.number,
            page.width,
            page.height,
            [Text(s.text, s.x0, s.x1, s.top, s.bottom, s.vertical) for s in page.strings],
            [Line(line.x0, line.x1, line.top, line.bottom) for line in page.lines],
        )
        for page in read_pdf_strings(path)
    ]


def read_journal(path: Path) -> tuple[list[JournalCable], list[Issue]]:
    """Кабельный журнал тома (листы =KAB); журнала нет — пусто, об этом скажет сама проверка."""
    numbers = [number for number, text in enumerate(read_pdf_text(path), start=1) if is_cable_page(text)]
    if not numbers:
        return [], []
    tables = read_pdf_tables(path, numbers=numbers)
    return read_cables([PageTables(page.number, page.has_text, page.tables) for page in tables])


def load_rules() -> CheckRules:
    """Правила из файла проекта; ValueError — файл испорчен."""
    return parse_rules(json.loads(RULES_PATH.read_text(encoding="utf-8")))


def _numbers(numbers: Sequence[int]) -> str:
    """Номера коротко: «21–28, 31»."""
    runs: list[list[int]] = []
    for number in sorted(numbers):
        if runs and number == runs[-1][-1] + 1:
            runs[-1].append(number)
        else:
            runs.append([number])
    return ", ".join(f"{run[0]}–{run[-1]}" if len(run) > 1 else str(run[0]) for run in runs)


def _notes(findings: Sequence[Finding]) -> dict[tuple[int, int], tuple[str, tuple[Box, ...]]]:
    """Выноски: (страница, индекс замечания) → текст (номер, что не так, как исправить) и все его места там.

    «К сведению» — без выноски. Замечание, которое повторяется на многих листах (штамп), объясняется на
    первом. Одинаковые по сути замечания листа — одной выноской: иначе лист зарастает текстом.
    """
    groups: dict[tuple[int, str, str], list[int]] = {}
    for index, item in enumerate(findings):
        pages = list(dict.fromkeys(page for page, _ in item.places))
        if item.level is not Level.INFO:
            for page in pages if len(pages) <= _EXPLAINED else pages[:1]:
                groups.setdefault((page, item.rule, item.message), []).append(index)
    result: dict[tuple[int, int], tuple[str, tuple[Box, ...]]] = {}

    def boxes(page: int, indexes: Sequence[int]) -> tuple[Box, ...]:
        """Места замечаний на листе."""
        return tuple(box for index in indexes for number, box in findings[index].places if number == page)

    for (page, _, message), indexes in groups.items():
        if len(indexes) >= _GROUP:
            advices = {findings[index].advice for index in indexes}
            parts = [
                f"{_numbers([i + 1 for i in indexes])}. {message}",
                *(advices if len(advices) == 1 else ()),
            ]
            result[page, indexes[0]] = (_sentences(parts), boxes(page, indexes))
            continue
        for index in indexes:
            item = findings[index]
            text = _sentences([f"{index + 1}. {message}: {item.value}", item.advice])
            result[page, index] = (text, boxes(page, [index]))
    return result


def _sentences(parts: Sequence[str]) -> str:
    """Предложения в одну строку, каждое с точкой."""
    return " ".join(part.rstrip(".") + "." for part in parts if part)


def _marks(findings: list[Finding]) -> list[PdfMark]:
    """Рамки для копии PDF, номер — как в отчёте. Несколько замечаний об одном месте — одна рамка цвета
    самого важного (замечания идут по уровню). Выноска — у первого места замечания на листе."""
    places: dict[tuple[int, tuple[int, ...]], tuple[Box, list[int]]] = {}
    for index, item in enumerate(findings):
        for page, box in item.places:
            _, numbers = places.setdefault((page, tuple(map(round, box))), (box, []))
            if index not in numbers:
                numbers.append(index)
    result = []
    notes = _notes(findings)
    for (page, _), (box, numbers) in places.items():
        items = [findings[index] for index in numbers]
        own = [notes.pop((page, index)) for index in numbers if (page, index) in notes]
        label = ",".join(str(index + 1) for index in numbers[:_LABELS])
        result.append(
            PdfMark(
                page,
                box,
                _COLORS[items[0].level],
                label + ("+" if len(numbers) > _LABELS else ""),
                f"{items[0].level.value}: {items[0].rule}",
                "\n\n".join(
                    f"№ {index + 1}. {item.message}: {item.value}\n{item.advice}".strip()
                    for index, item in zip(numbers, items, strict=True)
                ),
                " ".join(text for text, _ in own),
                own[0][1] if len(own) == 1 else (),
            )
        )
    return result


class ProjectCheckTool(PreparedTool[CheckData]):
    """PDF тома → «<шифр>. Замечания.xlsx» и «<шифр>. С пометками.pdf»."""

    info = ToolInfo(
        id="project-check",
        section="review",
        title="Проверка проекта",
        summary="Ошибки в готовом томе: спецификации, клеммы, кабели, штампы, опечатки",
        icon="check",
        editable=True,
        description="Проверяет готовый том из EPLAN: шифры и штампы, оглавление против листов, пустые "
        "таблицы, наложенные надписи, опечатки. Сверяет спецификации со схемами (тип прибора, "
        "характеристики, количество, ток блоков питания), ищет повторы клемм и кодов шкафов, проверяет "
        "кабельный журнал, оптические кольца, IP-адреса, спецификацию кабелей, экраны и ссылки на "
        "нормативы. Результат — таблица замечаний и копия PDF с рамками и выносками, номера у них общие. "
        "Логика схем и правила АО «KEGOC» не проверяются: отсутствие замечаний не значит, что в "
        "проекте нет ошибок.",
        inputs=[
            ToolInput(
                key="pdf",
                title="Том проекта",
                description="PDF, выгруженный из EPLAN (не скан), целиком.",
                accept=[".pdf"],
            ),
            ToolInput(
                key="previous",
                title=_PREVIOUS,
                description="Отчёт прошлой проверки: замечания с «ДА» в столбце «Игнор» перейдут на лист "
                "«Принятые» вместе с комментарием.",
                optional=True,
            ),
        ],
        params=[
            ToolParam(
                key="cipher",
                title="Шифр проекта",
                description="Подставляется самый частый шифр из PDF — проверьте. Все другие шифры попадут в "
                "замечания.",
                type="text",
            )
        ],
    )

    def prepare(self, files: dict[str, ToolFile]) -> Prepared[CheckData]:
        """Быстрая проверка файлов и шифр для формы; сами листы разбираются при запуске."""
        path = files["pdf"].path
        if path.suffix.lower() != ".pdf":
            return Prepared([_error("file.format", f"Файл «{path.name}» не в формате PDF.")])
        try:
            texts = read_pdf_text(path)
        except PdfReadError:
            message = (
                f"Не удалось открыть «{path.name}» как PDF. Проверьте, что файл не повреждён "
                "и не защищён паролем."
            )
            return Prepared([_error("file.unreadable", message)])
        if not any(text.strip() for text in texts):
            message = f"В «{path.name}» нет текста (скан). Нужен PDF, выгруженный из EPLAN."
            return Prepared([_error("file.scan", message)])
        try:
            rules = load_rules()
        except (OSError, ValueError) as exc:
            message = f"Не удалось прочитать файл правил «{RULES_PATH.name}»: {exc}."
            return Prepared([_error("rules.unreadable", message)])
        accepted, issues = self._accepted(files.get("previous"))
        cipher = common_cipher(texts)
        if not cipher:
            issues.append(
                Issue(
                    severity=Severity.WARNING,
                    code="review.no_cipher",
                    message="В PDF не найден шифр вида «1199489/2026/1-1-СС»: впишите его в форме.",
                )
            )
        if has_errors(issues):
            return Prepared(issues)
        return Prepared(issues, CheckData(rules, accepted), {"cipher": cipher} if cipher else {})

    @staticmethod
    def _accepted(file: ToolFile | None) -> tuple[dict[str, str], list[Issue]]:
        """Принятые замечания прошлого отчёта; файла нет — пусто."""
        if file is None:
            return {}, []
        sheets, issues = open_xlsx(file.path)
        if sheets is None:
            return {}, tag_file(issues, _PREVIOUS)
        accepted = report.read_accepted(sheets)
        if accepted is None:
            message = (
                "Это не отчёт о проверке проекта: нет листа «Замечания» со столбцами «ID», «Игнор» и "
                "«Комментарий». Загрузите таблицу, которую выдал этот инструмент."
            )
            return {}, tag_file([*issues, _error("review.previous", message)], _PREVIOUS)
        return accepted, tag_file(issues, _PREVIOUS)

    def produce(
        self, data: CheckData, files: dict[str, ToolFile], out_dir: Path, params: Params
    ) -> list[Path]:
        """Отчёт и копия PDF с рамками; принятые раньше замечания в PDF не отмечаются."""
        source = files["pdf"].path
        cipher = str(params["cipher"]).strip()
        cables, issues = read_journal(source)
        findings = check_project(read_pages(source), cables, cipher, data.rules, is_russian_word)
        checked = report.split_accepted(findings, data.accepted)
        name = cipher.replace("/", "-")
        table = out_dir / safe_name(f"{name}. Замечания.xlsx")
        marked = out_dir / safe_name(f"{name}. С пометками.pdf")
        write_form_book(table, [map_text(sheet, upper_patch) for sheet in report.build_book(checked)])
        missed = annotate_pdf(source, marked, _marks(checked.findings))
        notes = report.notes(checked)
        if missed:
            notes.append(f"Без выноски, только с номером: {missed} (на листе нет места), текст — в таблице")
        return Outputs([table, marked], [*issues, *report.issues(checked)], notes)
