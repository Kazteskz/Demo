"""Этап 1 по docs/ТЗ_Автогенерация_СКС_из_КЖ.docx: таблицы кабельного журнала из PDF → строки КЖ.

Берутся все кабели входного файла — новые, существующие, внутри шкафа, короткие, — каждый по первой строке.
Строки-продолжения (пустой номер, «x» в жильности) — дополнительные клеммы и порты — пропускаются, кроме тех,
что соединяют другую пару шкафов (Continuations). Кабели раскладываются по монтажным единицам
(groups.MountGroups). Что из них идёт на схемы, решает links.analyze.
"""

import math
import re
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace

from app.core.issues import Issue, Severity
from app.domain.kj.text import INVISIBLE_RE, add_brackets, strip_brackets
from app.domain.tools.kj.sks_scheme.directory import Directory
from app.domain.tools.kj.sks_scheme.groups import OTHER_GROUP, GroupMatch, MountGroups
from app.domain.tools.kj.sks_scheme.links import cabinet_keys, natural_key, same_cabinet

OUTPUT_SHEET = "Вновь прокладываемый кабель"
# Шапка в две строки, как в шаблонном КЖ: «Длина (м)» делится на «проект» и «факт»
OUTPUT_HEADER = (
    (
        "Монт. единица",
        "Номер кабеля",
        "Тип кабеля",
        "Жильность X Сечение",
        "Кол-во исп. жил",
        "Откуда",
        "Куда",
        "Длина (м)",
        "",
        "Примечание",
    ),
    ("", "", "", "", "", "", "", "проект", "факт", ""),
)
# Объединения шапки (строка1, столбец1, строка2, столбец2), с 0
OUTPUT_HEADER_MERGES = (*((0, col, 1, col) for col in (0, 1, 2, 3, 4, 5, 6, 9)), (0, 7, 0, 8))
OUTPUT_WIDTHS = (24, 22, 26, 12, 9, 36, 36, 9, 9, 38)

# Латинские буквы, которые в шапке PDF стоят вместо букв кириллицы («Hoмep кaбeля»)
_HOMOGLYPHS = str.maketrans("ABCEHKMOPTXaceopxyk", "АВСЕНКМОРТХасеорхук")
_SPACES_RE = re.compile(r"\s+")
# Перенос после «-», «(» или «/» — разрыв внутри марки («ОВК-Б-\nнг(А)»): склеивается без пробела
_WORD_BREAK_RE = re.compile(r"([-(/])\s*\n\s*")
# Оптические магистрали «WOP100**», «=WOP101*», «=D00-WOP1»
_WOP_RE = re.compile(r"^(=|=[^\s-]*-)?WOP\d", re.IGNORECASE)
_PLACEHOLDER = {"x", "х"}  # «x» латинская и русская в пустой жильности строк-продолжений

# Ключ столбца → допустимые заголовки (после header_text); «*» в конце — заголовок начинается так
_COLUMNS: dict[str, tuple[str, ...]] = {
    "number": ("номер кабеля", "№ кабеля"),
    "brand": ("тип кабеля", "марка кабеля"),
    "cores": ("жильность*",),
    "used": ("кол-во*",),
    "from": ("откуда",),
    "to": ("куда",),
    "length": ("длина*",),
    "note": ("примечание",),
}


@dataclass(frozen=True)
class PageTables:
    """Страница PDF: номер (с 1), есть ли текстовый слой, таблицы (строки ячеек-строк)."""

    number: int
    has_text: bool
    tables: Sequence[Sequence[Sequence[str]]]


@dataclass(frozen=True)
class JournalCable:
    """Кабель из PDF или Excel. Длина — число, None (пусто) или текст, если не число.

    second — не отдельный кабель, а второе соединение под тем же номером (Continuations).
    """

    number: str
    brand: str
    cores: str
    used: str
    source: str
    target: str
    length: float | str | None
    fact: float | str | None
    note: str
    second: bool = False


@dataclass(frozen=True)
class Journal:
    """Разобранный журнал: все кабели по монтажным единицам."""

    groups: list[tuple[str, list[JournalCable]]]


def header_text(value: str) -> str:
    """Заголовок для сравнения: буквы кириллицы вместо латинских двойников, без регистра и лишних пробелов."""
    return _SPACES_RE.sub(" ", value.translate(_HOMOGLYPHS)).strip().lower()


def _matches(header: str, variants: tuple[str, ...]) -> bool:
    """Подходит ли заголовок под один из вариантов («жильность*» — начинается с «жильность»)."""
    return any(header.startswith(v[:-1]) if v.endswith("*") else header == v for v in variants)


def clean_text(value: str) -> str:
    """Текст ячейки PDF одной строкой: без невидимых символов и сдвоенных пробелов.

    Перенос после «-», «(» или «/» убирается без пробела (разорванная марка), остальные — пробелом.
    """
    text = INVISIBLE_RE.sub("", value).replace("\xa0", " ")
    return _SPACES_RE.sub(" ", _WORD_BREAK_RE.sub(r"\1", text)).strip()


def cable_number(value: str) -> str:
    """Номер кабеля без внешних скобок и пробелов: «(=D00-W1R01*)» → «=D00-W1R01*»."""
    return strip_brackets(clean_text(value)).replace(" ", "")


def parse_length(value: str) -> float | str | None:
    """Длина числом («1,5» → 1.5, «100» → 100); пусто — None; не число — текст как есть."""
    text = clean_text(value)
    if not text:
        return None
    try:
        number = float(text.replace(",", "."))
    except ValueError:
        return text
    if not math.isfinite(number):  # «nan», «inf» — для float это числа
        return text
    return int(number) if number.is_integer() else number


def _layout(table: Sequence[Sequence[str]]) -> tuple[dict[str, int], int] | None:
    """Столбцы таблицы КЖ по первой строке шапки и индекс первой строки данных; None — это не таблица КЖ.

    Данные начинаются после строки с «Проектная» (вторая строка шапки), без неё — со второй строки. Строка с
    номером кабеля — уже данные, даже если её примечание начинается с «Проект».
    """
    if not table:
        return None
    columns: dict[str, int] = {}
    for index, value in enumerate(table[0]):
        header = header_text(value)
        for key, variants in _COLUMNS.items():
            if key not in columns and _matches(header, variants):
                columns[key] = index
    if not {"number", "from", "to"} <= columns.keys():
        return None
    start = 1
    for index, row in enumerate(table[:3]):
        if index and re.search(r"\d", _cell(row, columns, "number")):
            break
        if any(header_text(cell).startswith("проект") for cell in row):
            start = index + 1
    return columns, start


def clean_cores(value: str) -> str:
    """Жильность; «x» вместо неё («нет данных» у EPLAN) — пусто."""
    text = clean_text(value)
    return "" if text.lower() in _PLACEHOLDER else text


def _cell(row: Sequence[str], columns: dict[str, int], key: str, shift: int = 0) -> str:
    """Ячейка столбца key (shift — соседний справа, «факт» после «проект»); нет столбца — «»."""
    index = columns.get(key)
    if index is None or index + shift >= len(row):
        return ""
    return row[index + shift]


def _issue(severity: Severity, code: str, message: str, value: str | None = None) -> Issue:
    """Проблема PDF; привязки к листу и строке нет — номер кабеля в value."""
    return Issue(severity=severity, code=code, message=message, column="Номер кабеля", value=value)


def without_wop(issues: Sequence[Issue]) -> list[Issue]:
    """Проблемы без предупреждений о кабелях WOP (номер — в начале value); ошибки остаются."""
    return [i for i in issues if i.severity is Severity.ERROR or not _WOP_RE.match(i.value or "")]


def duplicate_issues(cables: Sequence[JournalCable]) -> list[Issue]:
    """Предупреждение на каждый номер, который встречается в журнале несколько раз."""
    return [
        _issue(
            Severity.WARNING,
            "kj.duplicate",
            "Номер кабеля встречается в журнале несколько раз: в Excel попадут все строки, проверьте их.",
            number,
        )
        for number, count in Counter(c.number for c in cables).items()
        if count > 1
    ]


def unnumbered_issue(
    brand: str, length: str, source: str, target: str, *, row: int | None = None
) -> list[Issue]:
    """Предупреждение о строке без номера, в которой есть марка или длина: похоже на кабель, у которого забыли
    номер. У обычной строки-продолжения их нет — тогда список пуст."""
    if clean_cores(brand) == "" and clean_cores(length) == "":
        return []
    message = (
        "В строке нет номера кабеля, но указаны марка или длина: она считается продолжением предыдущего "
        "кабеля и отдельным кабелем в результат не попадёт. Если это кабель, впишите его номер в КЖ."
    )
    value = f"{clean_text(brand) or '?'}: {clean_text(source) or '?'} → {clean_text(target) or '?'}"
    return [_issue(Severity.WARNING, "kj.no_number", message, value).model_copy(update={"row": row})]


class Continuations:
    """Строки-продолжения кабеля: ищет среди них соединения, которых нет в его первой строке.

    В EPLAN под одним номером бывает два соединения: «=X00+W1-B3 → =X00+W1-B31», а продолжением — «=X00+W4 →
    =D40+U1». Такое выводится отдельной строкой с тем же номером, иначе провод пропал бы со схемы.
    """

    def __init__(self, cable: JournalCable) -> None:
        self._cable = cable
        self._pairs = {frozenset(cabinet_keys(cable.source, cable.target))}

    def add(self, source: str, target: str) -> tuple[JournalCable | None, list[Issue]]:
        """Соединение другой пары шкафов и предупреждение о нём; те же шкафы — (None, []).

        Новый шкаф только на одном конце, второй пуст — лишь предупреждение: с чем он соединён, не понять.
        """
        keys = cabinet_keys(source, target)
        pair = frozenset(keys)
        if pair in self._pairs or (len(keys) < 2 and pair <= frozenset().union(*self._pairs)):
            return None, []
        self._pairs.add(pair)
        value = f"{self._cable.number} ({source or '?'} → {target or '?'})"
        if len(keys) < 2:
            message = (
                "В строке-продолжении кабеля указан ещё один шкаф, но только с одного конца: на схему это "
                "соединение не попадёт. Укажите в КЖ оба конца."
            )
            return None, [_issue(Severity.WARNING, "kj.branch", message, value)]
        message = (
            "Под одним номером в КЖ ещё одно соединение, между другими шкафами (в строке-продолжении): в "
            "Excel и на схему оно попадёт с тем же номером, без длины. Если это другой кабель, дайте ему "
            "свой номер."
        )
        link = replace(
            self._cable, source=source, target=target, used="", length=None, fact=None, second=True
        )
        return link, [_issue(Severity.WARNING, "kj.second_link", message, value)]


def read_cables(pages: Sequence[PageTables]) -> tuple[list[JournalCable], list[Issue]]:
    """Кабели всех страниц по порядку и проблемы.

    Ошибки: страницы без текстового слоя (скан), нет ни одной таблицы КЖ. Длина не числом — предупреждение.
    """
    blank = [str(page.number) for page in pages if not page.has_text]
    if blank:
        return (
            [],
            [
                _issue(
                    Severity.ERROR,
                    "pdf.no_text",
                    f"В PDF нет текстового слоя на страницах {', '.join(blank)} (это скан): таблицу с них "
                    "не прочитать. Сохраните кабельный журнал в PDF прямо из САПР, а не сканом.",
                )
            ],
        )

    cables: list[JournalCable] = []
    issues: list[Issue] = []
    found_table = False
    numbered: list[JournalCable] = []
    rest: Continuations | None = None  # продолжение бывает и на следующей странице
    for page in pages:
        for table in page.tables:
            layout = _layout(table)
            if layout is None:
                continue
            found_table = True
            columns, start = layout
            for row in table[start:]:
                number = cable_number(_cell(row, columns, "number"))
                if not number:  # строка-продолжение или пустая разлинованная строка
                    if rest:
                        ends = (clean_text(_cell(row, columns, key)) for key in ("from", "to"))
                        link, link_issues = rest.add(*ends)
                        cables += [link] if link else []
                        issues += link_issues
                    issues += unnumbered_issue(
                        *(_cell(row, columns, key) for key in ("brand", "length", "from", "to"))
                    )
                    continue
                cable = JournalCable(
                    number=number,
                    brand=clean_text(_cell(row, columns, "brand")),
                    cores=clean_cores(_cell(row, columns, "cores")),
                    used=clean_text(_cell(row, columns, "used")),
                    source=clean_text(_cell(row, columns, "from")),
                    target=clean_text(_cell(row, columns, "to")),
                    length=parse_length(_cell(row, columns, "length")),
                    fact=parse_length(_cell(row, columns, "length", shift=1)),
                    note=clean_text(_cell(row, columns, "note")),
                )
                for value in (cable.length, cable.fact):
                    if isinstance(value, str):
                        issues.append(
                            _issue(
                                Severity.WARNING,
                                "pdf.length",
                                f"Длина «{value}» — не число (страница {page.number}). В Excel она "
                                "попадёт текстом: исправьте её в КЖ.",
                                number,
                            )
                        )
                cables.append(cable)
                numbered.append(cable)
                rest = Continuations(cable)

    if not found_table:
        issues.append(
            _issue(
                Severity.ERROR,
                "pdf.no_table",
                "В PDF не найдена таблица кабельного журнала: нужна шапка со столбцами «Номер кабеля», "
                "«Откуда» и «Куда». Проверьте, что загружен кабельный журнал.",
            )
        )
    elif not cables:
        issues.append(
            _issue(
                Severity.ERROR,
                "pdf.no_cables",
                "В кабельном журнале нет ни одного кабеля: строить нечего.",
            )
        )
    issues += duplicate_issues(numbered)
    return cables, issues


def _route(cable: JournalCable) -> str:
    """«Откуда → Куда» кабеля для сообщений: адреса без названий шкафов над ними (пусто — «?»)."""
    source, target = ((end.splitlines() or ["?"])[-1] for end in (cable.source, cable.target))
    return f"{source} → {target}"


def group_cables(
    cables: Sequence[JournalCable], rules: MountGroups
) -> tuple[list[tuple[str, list[JournalCable]]], list[Issue]]:
    """Монтажные единицы в порядке правил (группы с номером — по номеру: кольцо №1, №2 … №10); внутри —
    в порядке шаблонов правила, затем как в PDF.

    Кабели без подходящего правила — в «Прочие кабели» в конце, по предупреждению на каждый (кроме
    кабелей внутри одного шкафа: они в «Прочих», но без предупреждения).
    """
    keyed: list[tuple[tuple[object, ...], str, JournalCable]] = []
    issues: list[Issue] = []
    for index, cable in enumerate(cables):
        match = rules.classify(cable.number, cabinet_keys(cable.source, cable.target))
        if match is None:
            if not same_cabinet(cable.source, cable.target):
                issues.append(
                    _issue(
                        Severity.WARNING,
                        "kj.group",
                        f"Номер кабеля не подходит ни под одно правило монтажных единиц: кабель попадёт в "
                        f"«{OTHER_GROUP}». Если это постоянный тип кабеля, добавьте шаблон в файл правил.",
                        f"{cable.number} ({_route(cable)})",
                    )
                )
            match = GroupMatch(len(rules.rules), 0, OTHER_GROUP)
        keyed.append(((match.index, natural_key(match.name), match.pattern, index), match.name, cable))
    keyed.sort(key=lambda item: item[0])

    groups: list[tuple[str, list[JournalCable]]] = []
    for _, name, cable in keyed:
        if not groups or groups[-1][0] != name:
            groups.append((name, []))
        groups[-1][1].append(cable)
    return groups, issues


def group_by_units(
    cables: Sequence[tuple[str, JournalCable]], rules: MountGroups
) -> tuple[list[tuple[str, list[JournalCable]]], list[Issue]]:
    """Группы для КЖ из Excel: (монтажная единица из файла, кабель). Указанная единица сохраняется (её могли
    поправить вручную), порядок — как в файле; пустая и «Прочие кабели» — по правилам, см. group_cables."""
    groups: dict[str, list[JournalCable]] = {}
    rest: list[JournalCable] = []
    for unit, cable in cables:
        if unit and unit != OTHER_GROUP:
            groups.setdefault(unit, []).append(cable)
        else:
            rest.append(cable)
    by_rules, issues = group_cables(rest, rules)
    for name, found in by_rules:
        groups.setdefault(name, []).extend(found)
    return list(groups.items()), issues


def name_by_room(journal: Journal, rules: MountGroups, directory: Directory) -> tuple[Journal, list[Issue]]:
    """Группы с правилом «cells» — по помещению ячеек из справочника: «КРУН-10кВ», «ЗРУ-10кВ».

    Помещение — у шкафов кабеля, а если его там нет — единственное помещение ячеек во всём справочнике. Не
    указано нигде — название из правил («КРУ»); подходит несколько — тоже оно, с предупреждением на кабель.
    """
    by_cells = {rule.name for rule in rules.rules if rule.cells}
    groups: list[tuple[str, list[JournalCable]]] = []
    issues: list[Issue] = []
    for name, cables in journal.groups:
        if name not in by_cells:
            groups.append((name, cables))
            continue
        found: dict[str, list[JournalCable]] = {}
        for cable in cables:
            rooms = directory.cell_rooms(cabinet_keys(cable.source, cable.target)) or directory.cell_rooms()
            if len(rooms) > 1:
                issues.append(
                    _issue(
                        Severity.WARNING,
                        "kj.room",
                        "В справочнике шкафов для ячеек этого кабеля подходит несколько помещений "
                        f"({', '.join(rooms)}): кабель попадёт в «{name}». Проверьте ячейки в справочнике.",
                        f"{cable.number} ({_route(cable)})",
                    )
                )
            found.setdefault(rooms[0] if len(rooms) == 1 else name, []).append(cable)
        groups += found.items()
    return Journal(groups=groups), issues


def build(pages: Sequence[PageTables], rules: MountGroups) -> tuple[Journal | None, list[Issue]]:
    """Журнал по страницам PDF; None — если есть ошибки (строить нечего)."""
    cables, issues = read_cables(pages)
    if any(i.severity is Severity.ERROR for i in issues):
        return None, issues
    groups, group_issues = group_cables(cables, rules)
    return Journal(groups=groups), issues + group_issues


def output_rows(cable: JournalCable, describe: Callable[[str], str] = str) -> tuple[str | float | None, ...]:
    """Строка Excel без «Монт. единицы» (она пишется объединённой ячейкой на группу).

    Номер кабеля — в скобках, как в исходном КЖ; describe — текст ячеек «Откуда»/«Куда» по адресу
    (название шкафа над адресом).
    """
    return (
        add_brackets(cable.number),
        cable.brand,
        cable.cores,
        cable.used,
        describe(cable.source),
        describe(cable.target),
        cable.length,
        cable.fact,
        cable.note,
    )
