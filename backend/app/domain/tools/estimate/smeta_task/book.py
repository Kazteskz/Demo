"""Книга «<Объект>_COM.xlsx»: Listing (столбцы как в Specificator 005), сверка и реквизиты штампа.

Listing без рамок и штампа: его проверяет и дополняет сметчик. «№ строки» в
QA_Сверке — строка листа Listing.
"""

from collections.abc import Mapping, Sequence
from datetime import date

from app.core.form_book import FIRST_ROW, Fill, FormCell, FormColumn, FormSheet
from app.core.issues import Issue
from app.domain.tools.estimate.smeta_task.agsk import Catalogue, Status, other_size
from app.domain.tools.estimate.smeta_task.cables import Item, warning
from app.domain.tools.estimate.smeta_task.logic import KIND_TN, Task

LISTING, QA, QA_CABLES, STAMP = "Listing", "QA_Сверка", "QA_Кабели", "Stamp_Data"

_LISTING_COLUMNS = (
    ("Позиция", 12, True),
    ("Наименование и техническая характеристика", 95, True),
    ("Тип, марка, обозначение документа, опросного листа", 30, True),
    ("Код оборудования, изделия, материала", 22, True),
    ("Завод-изготовитель", 18, True),
    ("Единица измерения", 11, True),
    ("Количество", 12, False),
    ("Масса единицы, кг.", 12, False),
    ("Примечание", 24, True),
)
_QA_COLUMNS = (
    ("№ строки", 9),
    ("Раздел", 28),
    ("Позиция", 60),
    ("Код", 20),
    ("Статус АГСК-3", 32),
    ("Название кода в АГСК-3", 70),
    ("Группа АГСК-3", 45),
    ("Редакция АГСК-3", 38),
    ("Источник в PDF", 36),
    ("В проекте", 60),
    ("Комментарий", 30),
)
# Ячейка листа Stamp шаблона Specificator 005 → (подпись, ключ значения)
STAMP_CELLS = (
    ("J3", "Шифр", "code"),
    ("J5", "Наименование объекта", "project"),
    ("J8", "Подстанция", "object"),
    ("J11", "Название документа", "title"),
    ("D8", "Разраб.", "developer"),
    ("D9", "Пров.", "checker"),
    ("D10", "ГИП", "chief"),
    ("D13", "Утв.", "approver"),
    ("I8", "Дата", "date"),
    ("O9", "Стадия", "stage"),
    ("O11", "Организация", "organization"),
)


def sections(task: Task, kind: str, volume: str) -> list[tuple[str, str, list[Item]]]:
    """Непустые разделы: краткое имя, заголовок для Listing, строки. volume — «Том VI, Книга 1» или пусто."""

    def place(*parts: str) -> str:
        """« (Том VI, Книга 1, Раздел =X00+COM, Лист 200)»."""
        return f" ({', '.join(part for part in (volume, *parts) if part)})"

    com = place("Раздел =X00+COM", f"Лист {task.com_sheet}" if task.com_sheet else "")
    first = "Шкафы ТН и оборудование" if kind == KIND_TN else "Коммуникационная сеть"
    result = [
        ("Оборудование и шкафы", first + com, task.equipment),
        ("Наружная установка", "Аппаратура наружной установки" + place("Раздел =X00+EXT"), task.outdoor),
        ("Кабельная продукция", "Кабельная продукция" + place("Раздел =KAB"), task.cables),
        ("Монтажные материалы", "Монтажные изделия и материалы" + place("Раздел =KAB"), task.materials),
        ("Демонтаж", "Демонтаж оборудования и кабельной продукции", task.dismantled),
    ]
    return [section for section in result if section[2]]


def quantity_cell(value: float | None) -> FormCell:
    """Количество: целое без «.0»."""
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return value


def _qa_row(row: int, section: str, item: Item, catalogue: Catalogue) -> list[FormCell]:
    """Строка сверки: где позиция в Listing, что с кодом, откуда взята."""
    found = catalogue.check(item.code)
    edition = f"коды — {catalogue.codes_edition}, группы — {catalogue.edition}"
    source = (item.source, item.origin, item.comment)
    return [row, section, item.name, item.code, found.status.value, found.name, found.group, edition, *source]


def _is_confirmed(item: Item, catalogue: Catalogue) -> bool:
    """Код есть в каталоге и не принадлежит кабелю другого сечения."""
    found = catalogue.check(item.code)
    return found.status is Status.CODE and not other_size(item.mark, found.name)


def _listing(
    parts: Sequence[tuple[str, str, list[Item]]], catalogue: Catalogue
) -> tuple[FormSheet, FormSheet]:
    """Listing и QA_Сверка. Заголовок раздела — в столбце A, пустая строка до и после него."""
    rows: list[list[FormCell]] = []
    fills: list[Fill | None] = []
    qa: list[list[FormCell]] = []
    qa_fills: list[Fill | None] = []
    blank: list[FormCell] = [None] * len(_LISTING_COLUMNS)

    def add(row: list[FormCell], fill: Fill | None = None) -> None:
        rows.append(row)
        fills.append(fill)

    for short, title, items in parts:
        add(blank)
        add([title, *blank[1:]], Fill.AUTO)
        add(blank)
        for item in items:
            row = FIRST_ROW + len(rows)
            texts = (item.name, item.mark, item.code, item.maker, item.unit)
            fill = Fill.MANUAL if item.attention else None
            add([None, *(text or None for text in texts), quantity_cell(item.quantity), None, None], fill)
            qa.append(_qa_row(row, short, item, catalogue))
            suspicious = item.attention or not _is_confirmed(item, catalogue)
            qa_fills.append(Fill.MANUAL if suspicious else None)
    columns = [FormColumn(title, width, Fill.AUTO, text=text) for title, width, text in _LISTING_COLUMNS]
    listing = FormSheet(LISTING, columns, rows, reserve=0, row_fills=fills, colored=False)
    qa_columns = [
        FormColumn(title, width, Fill.AUTO, text=i > 0) for i, (title, width) in enumerate(_QA_COLUMNS)
    ]
    return listing, FormSheet(QA, qa_columns, qa, reserve=0, row_fills=qa_fills, colored=False)


def _cables_sheet(task: Task) -> FormSheet:
    """Сверка =KAB с групповой спецификацией: расхождения жёлтым."""
    titles = (("Кабель", 50), ("=KAB", 12), ("+COM", 12), ("Разница", 12))
    rows: list[list[FormCell]] = []
    fills: list[Fill | None] = []
    for item in task.compared:
        difference = round((item.journal or 0) - (item.group_spec or 0), 3)
        rows.append(
            [
                item.title,
                quantity_cell(item.journal),
                quantity_cell(item.group_spec),
                quantity_cell(difference),
            ]
        )
        fills.append(Fill.MANUAL if difference else None)
    columns = [FormColumn(title, width, Fill.AUTO, text=i == 0) for i, (title, width) in enumerate(titles)]
    return FormSheet(QA_CABLES, columns, rows, reserve=0, row_fills=fills, colored=False)


def stamp_sheet(params: Mapping[str, object], title: str) -> FormSheet:
    """Реквизиты для штампа: ячейка листа Stamp, подпись, значение. title — название документа."""
    values = {key: str(value) for key, value in params.items()}
    values["title"] = title
    values["date"] = date.fromisoformat(values["date"]).strftime("%d.%m.%Y")
    values["organization"] = "\n".join(p for p in (values["organization"], values["city"]) if p)
    columns = [
        FormColumn(title, width, Fill.AUTO, text=True)
        for title, width in (("Ячейка", 10), ("Реквизит", 26), ("Значение", 90))
    ]
    rows = [[cell, title, values.get(key) or None] for cell, title, key in STAMP_CELLS]
    return FormSheet(STAMP, columns, rows, reserve=0, colored=False)


def build_book(task: Task, kind: str, params: Mapping[str, object], catalogue: Catalogue) -> list[FormSheet]:
    """Листы книги; QA_Кабели — если есть с чем сверять."""
    title = "Сводная спецификация оборудования" + (" (ТН)" if kind == KIND_TN else "")
    listing, qa = _listing(sections(task, kind, str(params["volume"])), catalogue)
    compared = [_cables_sheet(task)] if task.compared else []
    return [listing, qa, *compared, stamp_sheet(params, title)]


def code_issues(task: Task, catalogue: Catalogue) -> list[Issue]:
    """Предупреждения о кодах: кода нет, его или его группы нет в АГСК-3, код другого кабеля."""
    items = [*task.equipment, *task.outdoor, *task.cables, *task.materials, *task.dismantled]
    kept = "Код оставлен из Словаря: проверьте его."
    texts = {
        Status.NO_CODE: ("smeta.no_code", "У позиции нет кода АГСК-3: в задании он пустой. Осметить по КП."),
        Status.NO_GROUP: (
            "smeta.no_group",
            f"Группы этого кода нет в АГСК-3 (выпуск: {catalogue.edition}). {kept}",
        ),
        Status.NO_FULL_CODE: (
            "smeta.no_full_code",
            f"Кода нет в АГСК-3 (последний полный выпуск: {catalogue.codes_edition}), "
            f"есть только его группа. {kept}",
        ),
    }
    issues: list[Issue] = []
    for item in items:
        found = catalogue.check(item.code)
        name = item.mark or item.name
        if found.status in texts:
            value = f"{item.code} ({name})" if item.code else name
            issues.append(warning(*texts[found.status], value))
        elif other_size(item.mark, found.name):
            message = f"В АГСК-3 под этим кодом кабель с другим числом жил или сечением. {kept}"
            issues.append(warning("smeta.other_size", message, f"{item.code} ({name}): {found.name}"))
    return issues
