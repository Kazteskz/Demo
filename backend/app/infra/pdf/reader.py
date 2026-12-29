"""Чтение таблиц из PDF через pdfplumber: ячейки как текст, без толкования содержимого."""

from collections.abc import Callable, Collection
from dataclasses import dataclass
from pathlib import Path

import pdfplumber
from pdfminer.pdfparser import PDFSyntaxError
from pdfplumber.utils.exceptions import MalformedPDFException, PdfminerException

# Таблицы ищутся по линиям сетки: выгрузки из САПР всегда разлинованы
_TABLE_SETTINGS = {"vertical_strategy": "lines", "horizontal_strategy": "lines"}

type Table = list[list[str]]


class PdfReadError(Exception):
    """Файл не удалось открыть как PDF (повреждён, не PDF, защищён паролем)."""


@dataclass(frozen=True)
class PdfPage:
    """Страница PDF: номер (с 1), есть ли текстовый слой и найденные таблицы.

    Ячейки таблиц — строки как в PDF, с переносами «\\n»; пустая или объединённая ячейка — «».
    """

    number: int
    has_text: bool
    tables: list[Table]


def read_pdf_tables(
    path: Path, wanted: Callable[[str], bool] | None = None, numbers: Collection[int] | None = None
) -> list[PdfPage]:
    """Все страницы PDF с таблицами. Скан без текстового слоя даёт has_text=False и пустой список таблиц.

    wanted — отбор страниц по их тексту (символы подряд, без переносов): остальные пропускаются. Поиск таблиц
    намного дольше чтения текста, а в проекте на сотни листов журнал занимает несколько.
    numbers — номера нужных страниц (с 1), если они уже известны: остальные даже не читаются.

    Страница закрывается сразу после разбора, чтобы pdfplumber не держал в памяти объекты всех страниц.
    """
    try:
        with pdfplumber.open(path) as pdf:
            result: list[PdfPage] = []
            for index, page in enumerate(pdf.pages, start=1):
                if numbers is not None and index not in numbers:
                    continue
                if wanted is not None and not wanted("".join(char["text"] for char in page.chars)):
                    page.close()
                    continue
                tables = [
                    [[cell or "" for cell in row] for row in table]
                    for table in page.extract_tables(_TABLE_SETTINGS)
                ]
                result.append(PdfPage(number=index, has_text=bool(page.chars), tables=tables))
                page.close()
            return result
    except (PdfminerException, MalformedPDFException, PDFSyntaxError, OSError, ValueError) as exc:
        raise PdfReadError(str(exc)) from exc
