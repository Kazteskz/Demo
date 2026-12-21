"""Инструмент «Нарезка книги обследования»: заполненная книга → 6 файлов и «Соответствие шкафов».

Логика — domain/tools/survey/survey_split; здесь чтение книги и запись файлов.
"""

from dataclasses import dataclass
from pathlib import Path

from app.domain.tools.survey.survey_book.rules import SurveyRules
from app.domain.tools.survey.survey_split.split import SurveyBook, read_book, split_book
from app.infra.excel import write_form_book
from app.tools.base import Params, Prepared, PreparedTool, ToolFile, ToolInfo, ToolInput
from app.tools.kj.input import open_xlsx
from app.tools.survey.survey_book import load_rules


@dataclass(frozen=True)
class SplitData:
    """Прочитанная книга и правила (лимиты сетей для сводок)."""

    survey: SurveyBook
    rules: SurveyRules


class SurveySplitTool(PreparedTool[SplitData]):
    """Книга обследования → «Помещения и шкафы», «Наименование шкафов», COM, EN-100, SIMIAS T, REG-DA."""

    info = ToolInfo(
        id="survey-split",
        section="survey",
        title="Нарезка книги обследования",
        description="После обследования: заполненная «Книга обследования» → 6 файлов заказного вида "
        "(«Помещения и шкафы», «Наименование шкафов», COM, EN-100, SIMIAS T, REG-DA) и «Соответствие "
        "шкафов» для EPLAN и «Плана системы». «Наименование шкафов» подходит для «Создание КЖ и СКС схем».",
        inputs=[
            ToolInput(
                key="book",
                title="Книга обследования",
                description="«ПС <Имя>. Обследование.xlsx» из инструмента «Книга обследования», сохранённая "
                "в Excel после заполнения (листы и заголовки не переименовывать).",
            )
        ],
    )

    def prepare(self, files: dict[str, ToolFile]) -> Prepared[SplitData]:
        """Правила и книга: все листы и столбцы на месте; шкафы листов сетей сверены со «Шкафами»."""
        rules, issues = load_rules()
        if rules is None:
            return Prepared(issues)
        sheets, file_issues = open_xlsx(files["book"].path)
        if sheets is None:
            return Prepared(issues + file_issues)
        survey, book_issues = read_book(sheets)
        return Prepared(issues + book_issues, SplitData(survey, rules) if survey else None)

    def produce(
        self, data: SplitData, files: dict[str, ToolFile], out_dir: Path, params: Params
    ) -> list[Path]:
        """Семь книг Excel."""
        paths: list[Path] = []
        for output in split_book(data.survey, data.rules.limits):
            path = out_dir / output.name
            write_form_book(path, output.sheets)
            paths.append(path)
        return paths
