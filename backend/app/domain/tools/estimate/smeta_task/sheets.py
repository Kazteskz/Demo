"""Листы проекта в PDF (выгрузка EPLAN и журналы по ГОСТ) → данные для задания сметчику.

Листы узнаются по содержимому таблиц, номера страниц не используются:
- «Перечень аппаратуры» (+COM) — оборудование; шапка на листе вне таблицы, столбцы — по порядку;
- «Ведомость оборудования» с «+EXT» в штампе — наружная установка;
- «Групповая спецификация … кабельной продукции» (+COM) — для сверки;
- «Перечень панелей» — названия шкафов;
- журналы по форме ГОСТ («Марка кабеля по проекту»): демонтируемые кабели и КЖ новых (для сверки).
Покабельный перечень =KAB читает sks_scheme.journal.
"""

import re
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from enum import Enum, auto
from itertools import pairwise

from app.domain.tools.kj.dismantling.pas import is_cable_page
from app.domain.tools.kj.sks_scheme.journal import (
    PageTables,
    cable_number,
    clean_text,
    header_text,
    parse_length,
)
from app.domain.tools.kj.sks_scheme.links import is_dismantled

_CABINET_RE = re.compile(r"^=\w+\+\w+$")
_CIPHER_RE = re.compile(r"^\d+/\d{4}/[\w-]+-[А-ЯA-Z]{2,}$")
_SHEET_RE = re.compile(r"\+COM\s*/\s*([\d.]+)")
_REF_RE = re.compile(r"^\s*[=+-][\w=]")  # позиционное обозначение: «=X00+W1», «-A51»


@dataclass(frozen=True)
class RawItem:
    """Строка спецификации проекта как в PDF. refs — позиционные обозначения."""

    refs: tuple[str, ...]
    name: str
    type: str
    order: str
    maker: str
    quantity: float
    page: int


@dataclass(frozen=True)
class FormCable:
    """Кабель журнала по форме ГОСТ (демонтаж, КЖ новых); длина — число, None или текст."""

    number: str
    brand: str
    cores: str
    length: float | str | None
    page: int


@dataclass
class Project:
    """Всё, что прочитано из проекта, кроме покабельного перечня =KAB. unread — строки без количества."""

    equipment: list[RawItem] = field(default_factory=list)
    outdoor: list[RawItem] = field(default_factory=list)
    group_spec: dict[str, float] = field(default_factory=dict)
    panels: dict[str, str] = field(default_factory=dict)
    dismantled: list[FormCable] = field(default_factory=list)
    form_cables: list[FormCable] = field(default_factory=list)
    unread: list[str] = field(default_factory=list)
    stamp: dict[str, str] = field(default_factory=dict)
    com_sheet: str = ""


def _plain(value: str | None) -> str:
    """Текст для узнавания: латинские двойники — буквами кириллицы, без регистра и пробелов."""
    return header_text(value or "").replace(" ", "")


def is_wanted(text: str) -> bool:
    """Нужна ли страница (по её тексту): поиск таблиц долгий, а нужных листов — десятки из сотен."""
    plain = _plain(text)
    return (
        is_cable_page(text)
        or any(mark in plain for mark in ("групповаяспецификацияизделий", "переченьпанелей"))
        or ("маркакабеля" in plain and "откуда" in plain)
        or ("ведомостьоборудования" in plain and "+ехт" in plain)
    )


class WrongDocument(Enum):
    """Что загружено вместо проекта."""

    SPECIFICATION = auto()  # готовая спецификация (СВС): результат работы, а не вход
    SCAN = auto()
    OTHER = auto()


def wrong_document(pages: Sequence[str]) -> WrongDocument:
    """Вид документа без перечня кабелей по тексту страниц: спецификация узнаётся по шапке её таблицы."""
    if not any(page.strip() for page in pages):
        return WrongDocument.SCAN
    if any("наименованиеитехническаяхарактеристика" in _plain(page) for page in pages):
        return WrongDocument.SPECIFICATION
    return WrongDocument.OTHER


def _number(value: str) -> float | None:
    """Количество числом; None — не число."""
    number = parse_length(value)
    return number if isinstance(number, int | float) else None


def _split_refs(value: str) -> tuple[str, ...]:
    """«=E40+U2;=H40+U2» → два обозначения; перенос строки тоже разделяет."""
    return tuple(part.replace(" ", "") for part in re.split(r"[;\n]", value) if part.strip())


def is_cabinet(item: RawItem) -> bool:
    """Строка о шкафах: «Шкаф …» и все обозначения — коды шкафов «=X00+W1»."""
    return (
        _plain(item.name).startswith("шкаф")
        and bool(item.refs)
        and all(_CABINET_RE.match(ref) for ref in item.refs)
    )


def _equipment_columns(table: Sequence[Sequence[str]]) -> list[int] | None:
    """Столбцы «обозначение, наименование, тип, заказ, количество, завод»; None — таблица другая.

    Шапка на листе вне таблицы, а сетка штампа добавляет пустые столбцы, поэтому столбцы — по содержимому:
    обозначения начинаются с «=», «+» или «-», количество — самый правый столбец из чисел.
    """
    if not table:
        return None
    width = min(len(row) for row in table)
    marked = [sum(bool(_REF_RE.match(row[col])) for row in table) for col in range(width)]
    if not width or not max(marked):
        return None
    ref = marked.index(max(marked))
    data = [row for row in table if _REF_RE.match(row[ref])]
    filled = [col for col in range(ref + 1, width) if any(row[col].strip() for row in data)]
    counts = [col for col in filled if sum(_number(row[col]) is not None for row in data) * 2 > len(data)]
    if not counts or filled.index(counts[-1]) < 3:
        return None
    count = counts[-1]
    maker = next((col for col in filled if col > count), count)
    return [ref, *filled[:3], count, maker]


def _equipment(page: PageTables, project: Project) -> None:
    """Строки «Перечня аппаратуры»; строка без количества — в unread."""
    for table in page.tables:
        columns = _equipment_columns(table)
        if columns is None:
            continue
        ref, name, kind, order, count, maker = columns
        for row in table:
            title, quantity = clean_text(row[name]), _number(row[count])
            if not title or not (_REF_RE.match(row[ref]) or quantity is not None):
                continue
            if quantity is None:
                project.unread.append(f"{title} (страница {page.number})")
                continue
            maker_name = clean_text(row[maker]) if maker != count else ""
            texts = (title, clean_text(row[kind]), clean_text(row[order]), maker_name)
            project.equipment.append(RawItem(_split_refs(row[ref]), *texts, quantity, page.number))


def _find_header(table: Sequence[Sequence[str]], marks: Sequence[str]) -> dict[str, int] | None:
    """Столбцы по началам заголовков первой строки таблицы; None — это другая таблица."""
    if not table:
        return None
    header = [_plain(cell) for cell in table[0]]
    columns = {m: next((i for i, h in enumerate(header) if h.startswith(m)), None) for m in marks}
    found = {mark: index for mark, index in columns.items() if index is not None}
    return found if len(found) == len(marks) else None


_OUTDOOR = ("наименование", "номерзаказа", "завод", "обозначение", "к-во")
_GROUP_SPEC = ("типкабеля", "кодзаказа", "длина", "кол-во")
_FORM = ("маркакабеля", "заводскаямарка", "длина", "примечание")


def _outdoor(page: PageTables, project: Project) -> None:
    """Строки «Ведомости оборудования» наружной установки."""
    for table in page.tables:
        columns = _find_header(table, _OUTDOOR)
        if columns is None:
            continue
        name, order, maker, ref, count = (columns[mark] for mark in _OUTDOOR)
        for row in table[1:]:
            text = clean_text(row[name] or "")
            if not text:
                continue
            quantity = _number(row[count] or "")
            if quantity is None:
                project.unread.append(f"{text} (страница {page.number})")
                continue
            code = clean_text(row[order] or "")
            refs = tuple(clean_text(row[ref] or "").split(" ")[:1])
            project.outdoor.append(
                RawItem(refs, text, code, code, clean_text(row[maker] or ""), quantity, page.number)
            )


def _group_spec(page: PageTables, project: Project) -> None:
    """Групповая спецификация кабелей: {тип: штук или метров}."""
    for table in page.tables:
        columns = _find_header(table, _GROUP_SPEC)
        if columns is None:
            continue
        for row in table[1:]:
            title = clean_text(row[columns["типкабеля"]] or "")
            pieces, length = (_number(row[columns[key]] or "") for key in ("кол-во", "длина"))
            value = pieces if pieces is not None else length
            if title and value is not None:
                project.group_spec[title] = project.group_spec.get(title, 0) + value
            elif title:
                project.unread.append(f"{title} (страница {page.number})")


def _panels(page: PageTables, project: Project) -> None:
    """Перечень панелей: код и название в соседних ячейках, в одной ячейке бывает несколько панелей."""
    for table in page.tables:
        for row in table:
            for left, right in pairwise(row):
                codes = [line.replace(" ", "") for line in (left or "").splitlines()]
                if not codes or not all(_CABINET_RE.match(code) for code in codes):
                    continue
                names = (right or "").splitlines()
                if len(codes) != len(names):
                    names = [clean_text(right or "")] * len(codes) if len(codes) == 1 else []
                for code, name in zip(codes, names, strict=False):
                    project.panels.setdefault(code, clean_text(name))


def _form_cables(page: PageTables, project: Project) -> None:
    """Журнал по форме ГОСТ: демонтируемые кабели — отдельно (по примечанию). Марка — в «Типе» под
    «Заводской маркой», жильность — в следующем столбце."""
    for table in page.tables:
        columns = _find_header(table, _FORM)
        if columns is None:
            continue
        number, brand, length, note = (columns[mark] for mark in _FORM)
        for row in table[1:]:
            value = clean_text(row[number] or "")
            if not value.startswith("("):  # заголовок группы, вторая строка шапки, пустая строка
                continue
            cable = FormCable(
                cable_number(value),
                clean_text(row[brand] or ""),
                clean_text(row[brand + 1] or ""),
                parse_length(row[length] or ""),
                page.number,
            )
            target = project.dismantled if is_dismantled(row[note] or "") else project.form_cables
            target.append(cable)


def _cells(page: PageTables) -> Iterator[str]:
    """Все непустые ячейки страницы."""
    return (cell for table in page.tables for row in table for cell in row if cell)


def _stamp(page: PageTables) -> dict[str, str]:
    """Большой штамп листа EPLAN: шифр, объект (ячейка под шифром), «Разработал», «Проверил», «Утвердил»."""
    result: dict[str, str] = {}
    people = {"разработал": "developer", "проверил": "checker", "утвердил": "approver"}
    for table in page.tables:
        cipher_column: int | None = None
        for row in table:
            for index, cell in enumerate(row):
                text = (cell or "").strip()
                if _CIPHER_RE.match(text) and "code" not in result:
                    result["code"], cipher_column = text, index
                elif index == cipher_column and text and "project" not in result:
                    result["project"] = text
                elif (key := people.get(_plain(text))) and key not in result:
                    result[key] = next((clean_text(c) for c in row[index + 1 :] if c and c.strip()), "")
    return result if "developer" in result else {}


def parse_project(pages: Sequence[PageTables]) -> Project:
    """Данные всех листов; штамп — первого листа с большим штампом."""
    project = Project()
    for page in pages:
        text = "".join(_plain(cell) for cell in _cells(page))
        if "переченьаппаратуры" in text and "обозначениепосхеме" in text:
            _equipment(page, project)
            found = _SHEET_RE.search(" ".join(_cells(page)))
            project.com_sheet = project.com_sheet or (found.group(1) if found else "")
        if "ведомостьоборудования" in text and "+ехт" in text:
            _outdoor(page, project)
        if "наименованиепанели" in text:
            _panels(page, project)
        _group_spec(page, project)
        _form_cables(page, project)
        project.stamp = project.stamp or _stamp(page)
    return project
