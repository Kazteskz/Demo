"""Инструмент «Сверка файлов обследования»: файлы, заполненные на объекте разными людьми, → «Лог сверки».

Логика — domain/tools/survey/survey_merge; здесь чтение xlsx и CSV и запись отчёта.
"""

from dataclasses import dataclass
from pathlib import Path

from app.core.filenames import safe_name
from app.core.issues import Issue, Severity
from app.domain.kj.text import upper_patch
from app.domain.tools.survey.survey_merge.merge import (
    Table,
    check,
    read_tables,
    skipped_sheets,
    substation,
)
from app.infra.excel import WorkbookReadError, read_csv, read_workbook, write_table
from app.tools.base import Params, Prepared, PreparedTool, ToolFile, ToolInfo, ToolInput

_FORMATS = (".xlsx", ".csv")
_HEADERS = ["№", "Проблема", "Файл", "Лист", "Строка", "Столбец", "Значение"]
_WIDTHS = [5, 70, 34, 14, 8, 15, 60]


@dataclass(frozen=True)
class MergeData:
    """Найденные таблицы, итог сверки и название ПС для имени отчёта."""

    tables: list[Table]
    findings: list[Issue]
    substation: str | None


def _read(path: Path) -> tuple[dict[str, list[list[object]]] | None, list[Issue]]:
    """Листы файла. CSV — одна таблица EN-100 (так заказчик выгружает EN-100). Не читается — ошибка."""

    def error(code: str, message: str) -> list[Issue]:
        return [Issue(severity=Severity.ERROR, code=code, message=message, file=path.name)]

    if path.suffix.lower() not in _FORMATS:
        return None, error(
            "file.format",
            f"Файл «{path.name}» не книга Excel (.xlsx) и не таблица CSV: загрузите файлы "
            "обследования в этих форматах.",
        )
    try:
        if path.suffix.lower() == ".csv":
            return {"EN-100": [list(row) for row in read_csv(path)]}, []
        return {name: [list(row) for row in rows] for name, rows in read_workbook(path).items()}, []
    except WorkbookReadError:
        return None, error(
            "file.unreadable",
            f"Не удалось прочитать «{path.name}». Проверьте, что файл не повреждён и не защищён паролем.",
        )


class SurveyMergeTool(PreparedTool[MergeData]):
    """Файлы обследования → предупреждения о расхождениях и «ПС <Имя>. Лог сверки.xlsx»."""

    info = ToolInfo(
        id="survey-merge",
        section="survey",
        title="Сверка файлов обследования",
        summary="Расхождения в файлах, которые заполняли разные люди",
        icon="check",
        description="Если на объекте файлы заполняли разные люди: проверяет, что все коды из EN-100, DIGSI, "
        "103, SIMIAS T и REG-DA есть в «Шкафах», списки шкафов в «Помещениях и шкафах» и «Наименовании "
        "шкафов» совпадают, а линии везде названы одинаково. Результат — «Лог сверки».",
        inputs=[
            ToolInput(
                key="files",
                title="Файлы обследования",
                description="«Помещения и шкафы», «Наименование шкафов», COM, EN-100 (.xlsx или .csv), "
                "SIMIAS T, REG-DA — все или часть, но хотя бы один файл с листом «Шкафы».",
                accept=list(_FORMATS),
                multiple=True,
            )
        ],
    )

    def prepare(self, files: dict[str, ToolFile]) -> Prepared[MergeData]:
        """Таблицы всех файлов и сверка. Файл без таблиц обследования — предупреждение."""
        issues: list[Issue] = []
        tables: list[Table] = []
        names: list[str] = []
        for path in files["files"].paths or (files["files"].path,):
            sheets, read_issues = _read(path)
            issues += read_issues
            if sheets is None:
                continue
            found = read_tables(path.stem, sheets)
            if not found:
                issues.append(
                    Issue(
                        severity=Severity.WARNING,
                        code="merge.no_tables",
                        message="В файле нет листов обследования («Шкафы», «EN-100», «DIGSI», «103», "
                        "«SIMIAS T», «Оборудование») со столбцом «Присоединение»: файл не сверяется.",
                        file=path.name,
                    )
                )
            elif skipped := skipped_sheets(sheets):
                issues += [
                    Issue(
                        severity=Severity.WARNING,
                        code="merge.no_column",
                        message="В первых строках листа нет столбца «Присоединение»: лист не сверяется. "
                        "Верните заголовок.",
                        file=path.name,
                        sheet=sheet,
                    )
                    for sheet in skipped
                ]
            tables += found
            if name := substation(path.name, sheets):
                names.append(name)
        if any(i.severity is Severity.ERROR for i in issues):
            return Prepared(issues)
        findings = check(tables)
        data = MergeData(tables, findings, max(set(names), key=names.count) if names else None)
        return Prepared(issues + findings, data)

    def produce(
        self, data: MergeData, files: dict[str, ToolFile], out_dir: Path, params: Params
    ) -> list[Path]:
        """Лог сверки: строка на расхождение; нет расхождений — одна строка «Расхождений не найдено»."""
        rows: list[list[str | int | float]] = [
            [
                n,
                upper_patch(i.message),
                i.file or "",
                i.sheet or "",
                i.row or "",
                i.column or "",
                upper_patch(i.value or ""),
            ]
            for n, i in enumerate(data.findings, start=1)
        ]
        checked = ", ".join(sorted({f"{t.file} / {t.sheet}" for t in data.tables}))
        if not rows:
            rows = [["", f"Расхождений не найдено. Сверены: {checked}.", "", "", "", "", ""]]
        name = f"ПС {data.substation}. Лог сверки.xlsx" if data.substation else "Лог сверки.xlsx"
        path = out_dir / safe_name(name)
        write_table(path, "Лог сверки", _HEADERS, rows, _WIDTHS, wrap=True)
        return [path]
