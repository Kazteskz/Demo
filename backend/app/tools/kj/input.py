"""Общая проверка входного файла КЖ (Excel или PDF) для всех инструментов: формат, читаемость, имя, лист."""

from dataclasses import dataclass
from pathlib import Path

from app.core.issues import Issue, Severity
from app.domain.kj.filename import KjFileName, parse_kj_filename
from app.domain.kj.table import Rows
from app.domain.tools.kj.sks_scheme.journal import PageTables
from app.infra.excel import WorkbookReadError, read_workbook
from app.infra.pdf import PdfReadError, read_pdf_tables


@dataclass(frozen=True)
class KjBook:
    """Прочитанный КЖ целиком: {лист: строки} и разобранное имя файла (None, если не по шаблону)."""

    sheets: dict[str, Rows]
    name: KjFileName | None


@dataclass(frozen=True)
class KjInput:
    """Прочитанный КЖ: выбранный лист (имя и строки) и разобранное имя файла (None, если не по шаблону)."""

    rows: Rows
    sheet: str
    name: KjFileName | None


def _error(code: str, message: str, sheet: str | None = None) -> Issue:
    """Ошибка уровня файла (без привязки к строке)."""
    return Issue(severity=Severity.ERROR, code=code, message=message, sheet=sheet)


def open_xlsx(path: Path, macros: bool = False) -> tuple[dict[str, Rows] | None, list[Issue]]:
    """Читает все листы книги. Ошибки: не .xlsx (в т.ч. старый .xls), файл не читается.

    macros — подходит и книга с макросами .xlsm (сами макросы не выполняются).
    """
    if path.suffix.lower() not in ((".xlsx", ".xlsm") if macros else (".xlsx",)):
        return None, [
            _error(
                "file.format",
                f"Файл «{path.name}» не в формате .xlsx. Откройте его в Excel и сохраните как «Книга Excel» "
                "(не «Книга Excel 97-2003»).",
            )
        ]
    try:
        return read_workbook(path), []
    except WorkbookReadError:
        return None, [
            _error(
                "file.unreadable",
                f"Не удалось открыть «{path.name}» как книгу Excel. Проверьте, что файл не повреждён "
                "и не защищён паролем.",
            )
        ]


def open_kj_pdf(path: Path) -> tuple[list[PageTables] | None, list[Issue]]:
    """Таблицы страниц КЖ в PDF из EPLAN; ошибка, если файл не читается."""
    try:
        pages = read_pdf_tables(path)
    except PdfReadError:
        return None, [
            _error(
                "file.unreadable",
                f"Не удалось открыть «{path.name}» как PDF. Проверьте, что файл не повреждён "
                "и не защищён паролем.",
            )
        ]
    return [PageTables(p.number, p.has_text, p.tables) for p in pages], []


DEFAULT_NAME_NOTE = "Результат получит имя по умолчанию."


def open_kj_book(path: Path, name_note: str | None = DEFAULT_NAME_NOTE) -> tuple[KjBook | None, list[Issue]]:
    """Открывает КЖ целиком (все листы): как open_xlsx, плюс проверка имени файла.

    Имя не по шаблону — предупреждение; name_note объясняет инженеру, чем это грозит («» — ничем).
    None — имя не проверяется (инструменту оно не нужно).
    """
    sheets, issues = open_xlsx(path)
    if sheets is None:
        return None, issues

    name = parse_kj_filename(path.name)
    if name is None and name_note is not None:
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
    path: Path, sheet: str | None, name_note: str | None = DEFAULT_NAME_NOTE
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
    return KjInput(rows=book.sheets[sheet], sheet=sheet, name=book.name), issues


def next_kj_name(path: Path, name: KjFileName | None, fallback: str) -> str:
    """Имя КЖ следующей редакции «<ПС>. Кабельный журнал. Ред <N+1>.xlsx».

    Если имя не по шаблону или редакция не целое число — «<имя исходного файла> (<fallback>).xlsx».
    """
    revision = name.revision_number if name else None
    if name is None or revision is None:
        return f"{path.stem} ({fallback}).xlsx"
    return f"{name.substation}. Кабельный журнал. Ред {revision + 1}.xlsx"


def substation_file(name: KjFileName | None, title: str) -> str:
    """Имя результата «<ПС>. <title>.xlsx»; без разобранного имени КЖ — «<title>.xlsx»."""
    return f"{name.substation}. {title}.xlsx" if name else f"{title}.xlsx"
