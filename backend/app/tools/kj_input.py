"""Общая проверка входного файла КЖ для всех инструментов: формат, читаемость, имя, нужный лист."""

from dataclasses import dataclass
from pathlib import Path

from app.core.issues import Issue, Severity
from app.domain.kj.filename import KjFileName, parse_kj_filename
from app.domain.kj.table import Rows
from app.infra.excel import WorkbookReadError, read_workbook


@dataclass(frozen=True)
class KjInput:
    """Прочитанный КЖ: строки нужного листа и разобранное имя файла (None, если не по шаблону)."""

    rows: Rows
    name: KjFileName | None


def _error(code: str, message: str, sheet: str | None = None) -> Issue:
    """Ошибка уровня файла (без привязки к строке)."""
    return Issue(severity=Severity.ERROR, code=code, message=message, sheet=sheet)


def open_kj(path: Path, sheet: str | None) -> tuple[KjInput | None, list[Issue]]:
    """Открывает КЖ и достаёт выбранный пользователем лист sheet.

    Ошибки: не .xlsx (в т.ч. старый .xls), файл не читается, лист не выбран или его нет. Имя не по шаблону —
    только предупреждение: результат всё равно будет, но с именем по умолчанию.
    """
    if path.suffix.lower() != ".xlsx":
        return None, [
            _error(
                "file.format",
                f"Файл «{path.name}» не в формате .xlsx. Откройте его в Excel и сохраните как «Книга Excel» "
                "(не «Книга Excel 97-2003»).",
            )
        ]
    try:
        sheets = read_workbook(path)
    except WorkbookReadError:
        return None, [
            _error(
                "file.unreadable",
                f"Не удалось открыть «{path.name}» как книгу Excel. Проверьте, что файл не повреждён "
                "и не защищён паролем.",
            )
        ]
    if sheet is None or sheet not in sheets:
        found = ", ".join(f"«{name}»" for name in sheets)
        return None, [
            _error(
                "file.no_sheet",
                f"Выберите лист с кабелями в списке «Лист». В файле есть листы: {found}.",
                sheet=sheet,
            )
        ]

    issues: list[Issue] = []
    name = parse_kj_filename(path.name)
    if name is None:
        issues.append(
            Issue(
                severity=Severity.WARNING,
                code="file.name",
                message=f"Имя файла «{path.name}» не по шаблону «<ПС>. Кабельный журнал. Ред <N>», "
                "например «ПС Жетысу. Кабельный журнал. Ред 14». Результат получит имя по умолчанию.",
            )
        )
    return KjInput(rows=sheets[sheet], name=name), issues
