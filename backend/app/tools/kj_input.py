"""Общая проверка входного файла КЖ для всех инструментов: формат, читаемость, имя, нужный лист."""

from dataclasses import dataclass
from pathlib import Path

from app.core.issues import Issue, Severity
from app.domain.kj.filename import KjFileName, parse_kj_filename
from app.domain.kj.table import Rows
from app.infra.excel import WorkbookReadError, read_workbook


@dataclass(frozen=True)
class KjBook:
    """Прочитанный КЖ целиком: {лист: строки} и разобранное имя файла (None, если не по шаблону)."""

    sheets: dict[str, Rows]
    name: KjFileName | None


@dataclass(frozen=True)
class KjInput:
    """Прочитанный КЖ: строки нужного листа и разобранное имя файла (None, если не по шаблону)."""

    rows: Rows
    name: KjFileName | None


def _error(code: str, message: str, sheet: str | None = None) -> Issue:
    """Ошибка уровня файла (без привязки к строке)."""
    return Issue(severity=Severity.ERROR, code=code, message=message, sheet=sheet)


def open_kj_book(
    path: Path, name_note: str = "Результат получит имя по умолчанию."
) -> tuple[KjBook | None, list[Issue]]:
    """Открывает КЖ целиком (все листы).

    Ошибки: не .xlsx (в т.ч. старый .xls), файл не читается. Имя не по шаблону — предупреждение,
    name_note объясняет инженеру, чем это грозит (пустая строка — ничем).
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

    issues: list[Issue] = []
    name = parse_kj_filename(path.name)
    if name is None:
        issues.append(
            Issue(
                severity=Severity.WARNING,
                code="file.name",
                message=f"Имя файла «{path.name}» не по шаблону «<ПС>. Кабельный журнал. Ред <N>», "
                f"например «ПС Жетысу. Кабельный журнал. Ред 14». {name_note}".strip(),
            )
        )
    return KjBook(sheets=sheets, name=name), issues


def open_kj(
    path: Path, sheet: str | None, name_note: str = "Результат получит имя по умолчанию."
) -> tuple[KjInput | None, list[Issue]]:
    """Открывает КЖ и достаёт выбранный пользователем лист sheet; ошибка, если лист не выбран или его нет.

    name_note — как в open_kj_book.
    """
    book, issues = open_kj_book(path, name_note)
    if book is None:
        return None, issues
    if sheet is None or sheet not in book.sheets:
        found = ", ".join(f"«{name}»" for name in book.sheets)
        return None, [
            _error(
                "file.no_sheet",
                f"Выберите лист с кабелями в списке «Лист». В файле есть листы: {found}.",
                sheet=sheet,
            )
        ]
    return KjInput(rows=book.sheets[sheet], name=book.name), issues
