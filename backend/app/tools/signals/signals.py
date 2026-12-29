"""Инструмент «Перевод сигналов»: связка domain/tools/signals/signals с чтением книги и записью таблицы."""

from dataclasses import dataclass
from pathlib import Path

from app.core.issues import Issue, Severity
from app.domain.tools.signals.signals import logic
from app.infra.excel import write_table
from app.tools.base import Params, Prepared, PreparedTool, ToolFile, ToolInfo, ToolInput
from app.tools.kj.input import open_xlsx


@dataclass(frozen=True)
class _Data:
    """Готовые строки результата и лист, по которому назван файл."""

    rows: list[logic.SignalRow]
    sheet: str


class SignalsTool(PreparedTool[_Data]):
    """Список сигналов (первый столбец листа) → «<лист>. Перевод сигналов.xlsx»: Signal, Eng, Ru."""

    info = ToolInfo(
        id="signals",
        section="signals",
        title="Перевод сигналов",
        summary="Английские и русские наименования сигналов ЩПТ",
        icon="translate",
        description="Иерархические английские и русские наименования сигналов ЩПТ: «\\» между уровнями, "
        "перевод групп, панелей, устройств и типов сигналов. Служебные строки переносятся как есть.",
        inputs=[
            ToolInput(
                key="signals",
                title="Список сигналов",
                description="Книга Excel: имена сигналов в первом столбце, во втором и третьем можно "
                "оставить прежние Eng и Ru (они сохранятся у служебных строк). "
                "Лист выбирается после загрузки.",
                sheet_select=True,
            )
        ],
    )

    def prepare(self, files: dict[str, ToolFile]) -> Prepared[_Data]:
        """Книга читается, выбранный лист разбирается; сигналы не по правилам — предупреждения."""
        source = files["signals"]
        book, issues = open_xlsx(source.path)
        if book is None:
            return Prepared(issues)
        if source.sheet is None or source.sheet not in book:
            found = ", ".join(f"«{name}»" for name in book)
            message = f"Выберите лист со списком сигналов. В файле есть листы: {found}."
            return Prepared([Issue(severity=Severity.ERROR, code="file.no_sheet", message=message)])
        rows, sheet_issues = logic.build(book[source.sheet], source.sheet)
        return Prepared(issues + sheet_issues, _Data(rows, source.sheet))

    def produce(self, data: _Data, files: dict[str, ToolFile], out_dir: Path, params: Params) -> list[Path]:
        """Таблица Signal / Eng / Ru; строки, не подошедшие под правила, — жёлтым."""
        path = out_dir / logic.output_name(data.sheet)
        write_table(
            path,
            sheet=data.sheet,
            headers=logic.OUTPUT_HEADERS,
            rows=[(r.signal, r.eng, r.ru) for r in data.rows],
            widths=(48, 44, 70),
            highlight_rows={i for i, r in enumerate(data.rows) if not r.known},
        )
        return [path]
