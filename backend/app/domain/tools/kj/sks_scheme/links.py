"""Этап 2, данные схем: шкафы кабелей, кабели внутри шкафа, деление на схемы и пучки между парами шкафов.

Связь кабеля — пара шкафов из «Откуда» и «Куда» его первой строки. Шкаф — адрес до первого «-» после «+»
(«=H02A+U1-F601-CH1» → «=H02A+U1»). Связи A → B и B → A одной схемы — один пучок.
"""

import re
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, field

from app.core.issues import Issue, Severity
from app.domain.kj.text import upper_patch
from app.domain.tools.kj.sks_scheme.directory import Directory, Match, MatchKind, code_key
from app.domain.tools.kj.sks_scheme.schemes import UNASSIGNED_FILE, UNASSIGNED_NAME, SchemeRules

_NODE_RE = re.compile(r"^([^+]*\+[^-]*)")
_EXISTING_RE = re.compile(r"существующ", re.IGNORECASE)
_NEW_RE = re.compile(r"\bвновь\b", re.IGNORECASE)
_DISMANTLED_RE = re.compile(r"демонт", re.IGNORECASE)
_DIGITS_RE = re.compile(r"(\d+)")
# Названия, к которым в КЖ не добавляется «Шкаф»: уже шкаф или панель, либо вовсе не шкаф
_NO_PREFIX_WORDS = (
    "шкаф",
    "панель",
    "щит",
    "коробка",
    "бокс",
    "комната",
    "место",
    "метеостанция",
    "охлаждение",
)


@dataclass(frozen=True)
class Cable:
    """Кабель КЖ, новый (номер со «*») или существующий: номер, марка, жильность, адреса
    «Откуда»/«Куда» и примечание."""

    number: str
    brand: str
    cores: str
    source: str
    target: str
    note: str


def node_code(address: str) -> str:
    """Код шкафа из адреса: последняя строка ячейки (над ней бывает название шкафа), с первого «=» или «+»,
    до первого «-» после «+». Без «+» — до первого «-». Пустой адрес — «»."""
    lines = [line.strip() for line in address.splitlines() if line.strip()]
    if not lines:
        return ""
    text = lines[-1]
    starts = [i for i in (text.find("="), text.find("+")) if i >= 0]
    text = text[min(starts) :] if starts else text
    match = _NODE_RE.match(text)
    return (match.group(1) if match else text.split("-", 1)[0]).strip()


def cabinet_keys(source: str, target: str) -> tuple[str, ...]:
    """Коды шкафов на концах кабеля для правил: латиницей, в верхнем регистре; пустые адреса пропущены."""
    return tuple(key for key in (code_key(node_code(source)), code_key(node_code(target))) if key)


def same_cabinet(source: str, target: str) -> bool:
    """Оба конца кабеля в одном шкафу (=X00+W1-B4-P1 → =X00+W1-B41); без адреса — нет."""
    a, b = code_key(node_code(source)), code_key(node_code(target))
    return bool(a) and a == b


def is_existing(cable: "Cable") -> bool:
    """Существующий кабель: номер без «*»; на схеме — пунктиром."""
    return not cable.number.endswith("*")


def is_dismantled(note: str) -> bool:
    """Демонтируемый кабель по примечанию: после работ его не будет, на схемы он не идёт."""
    return bool(_DISMANTLED_RE.search(note))


def _contradicts(cable: "Cable") -> bool:
    """Номер и примечание расходятся: «*» у существующего или нет «*» у вновь прокладываемого."""
    if is_existing(cable):
        return bool(_NEW_RE.search(cable.note)) and not _EXISTING_RE.search(cable.note)
    return bool(_EXISTING_RE.search(cable.note))


def cabinet_title(match: Match) -> str:
    """Название шкафа для КЖ: «Л-Кулан» → «Шкаф Л-Кулан». Без изменений — если слово «шкаф» или «панель» уже
    есть (в том числе с латинскими двойниками букв), это не шкаф (_NO_PREFIX_WORDS)
    или запись листа «Помещения»."""
    name = match.entry.name
    key = code_key(name.upper())
    if not name or match.kind is MatchKind.ROOMS or any(code_key(w.upper()) in key for w in _NO_PREFIX_WORDS):
        return name
    return f"Шкаф {name}"


def with_name(address: str, directory: Directory) -> str:
    """Адрес для «Откуда»/«Куда» КЖ: сверху «Помещение: Название» шкафа из справочника (со словом
    «Шкаф», см. cabinet_title), снизу адрес
    («ОПУ.ГЩУ: Шкаф СМиУ SICAM PAS\n=X00+W1-X110»). Шкафа нет в справочнике или адрес пустой — адрес как есть,
    но над голым адресом ячейки =K или =L — её помещение (Directory.room_of).
    Прежнее название над адресом заменяется, Patch — заглавными."""
    lines = [line.strip() for line in address.splitlines() if line.strip()]
    code = node_code(address)
    match = directory.find(code) if code else None
    if not lines or (match is None and len(lines) > 1):
        return upper_patch(address)
    title = ": ".join(
        part for part in (directory.room_of(code), cabinet_title(match) if match else "") if part
    )
    return upper_patch(f"{title}\n{lines[-1]}" if title else lines[-1])


def natural_key(text: str) -> tuple[object, ...]:
    """Ключ естественной сортировки: «=D00-WE2*» раньше «=D00-WE10*»."""
    return tuple(int(part) if part.isdecimal() else part.lower() for part in _DIGITS_RE.split(text))


@dataclass(frozen=True)
class Node:
    """Шкаф на схемах: код как в КЖ (первое написание), ключ сравнения, запись справочника (None — нет) и
    помещение (у ячеек =K и =L есть и без записи)."""

    key: str
    code: str
    match: Match | None
    room: str


@dataclass(frozen=True)
class Bundle:
    """Связь пары шкафов в одной схеме: ключи шкафов и кабели в естественном порядке номеров."""

    a: str
    b: str
    cables: tuple[Cable, ...]


@dataclass(frozen=True)
class Scheme:
    """Схема: название, имя файла, шкафы (ключи, по алфавиту кодов) и пучки."""

    name: str
    file: str
    nodes: tuple[str, ...]
    bundles: tuple[Bundle, ...]


@dataclass
class Analysis:
    """Всё для схем и отчёта: шкафы, схемы и кабели, не попавшие на схемы."""

    total: int = 0
    existing: int = 0  # из total — с номером без «*»
    nodes: dict[str, Node] = field(default_factory=dict)
    schemes: list[Scheme] = field(default_factory=list)
    intra: list[tuple[Cable, str]] = field(default_factory=list)  # (кабель, код шкафа)
    dismantled: list[Cable] = field(default_factory=list)
    no_endpoint: list[Cable] = field(default_factory=list)
    unassigned: list[Cable] = field(default_factory=list)
    status_mismatch: list[Cable] = field(default_factory=list)

    def on_schemes(self) -> int:
        """Сколько кабелей выведено на все схемы."""
        return sum(len(b.cables) for s in self.schemes for b in s.bundles)


def _node(analysis: Analysis, code: str, directory: Directory) -> str:
    """Ключ шкафа; шкаф запоминается при первой встрече (с поиском в справочнике)."""
    key = code_key(code)
    if key not in analysis.nodes:
        analysis.nodes[key] = Node(key, code, directory.find(code), directory.room_of(code))
    return key


def _scheme(
    name: str, file: str, pairs: dict[tuple[str, str], list[Cable]], nodes: dict[str, Node]
) -> Scheme:
    """Схема из пучков по парам шкафов; на схеме только шкафы, у которых есть связи."""
    bundles = tuple(
        Bundle(a, b, tuple(sorted(cables, key=lambda c: natural_key(c.number))))
        for (a, b), cables in sorted(
            pairs.items(), key=lambda item: (nodes[item[0][0]].code, nodes[item[0][1]].code)
        )
    )
    keys = sorted({k for b in bundles for k in (b.a, b.b)}, key=lambda k: natural_key(nodes[k].code))
    return Scheme(name, file, tuple(keys), bundles)


def analyze(cables: Sequence[Cable], directory: Directory, rules: SchemeRules) -> Analysis:
    """Раскладывает новые и существующие кабели: демонтируемые, без шкафа «Откуда»/«Куда»,
    внутри шкафа (=X00+W1-B4-P2 → =X00+W1-B41), остальные — по схемам (иначе — «Нераспределенные»).

    Кабель между разными шкафами на схеме есть всегда, при любой длине (решение пользователя).
    Сумма всех разделов равна числу кабелей (проверка баланса в отчёте).
    """
    analysis = Analysis(total=len(cables), existing=sum(is_existing(c) for c in cables))
    by_scheme: list[dict[tuple[str, str], list[Cable]]] = [
        defaultdict(list) for _ in range(len(rules.rules) + 1)
    ]
    for cable in cables:
        if is_dismantled(cable.note):
            analysis.dismantled.append(cable)
            continue
        if _contradicts(cable):
            analysis.status_mismatch.append(cable)
        source, target = node_code(cable.source), node_code(cable.target)
        if not source or not target:
            analysis.no_endpoint.append(cable)
            continue
        a, b = _node(analysis, source, directory), _node(analysis, target, directory)
        if a == b:
            analysis.intra.append((cable, analysis.nodes[a].code))
            continue
        index = rules.classify(cable.brand, cable.cores, cable.number, (a, b))
        if index is None:
            analysis.unassigned.append(cable)
            index = len(rules.rules)
        pair = (
            (a, b) if natural_key(analysis.nodes[a].code) <= natural_key(analysis.nodes[b].code) else (b, a)
        )
        by_scheme[index][pair].append(cable)

    for rule, pairs in zip(rules.rules, by_scheme, strict=False):
        if pairs:
            analysis.schemes.append(_scheme(rule.name, rule.file, pairs, analysis.nodes))
    if by_scheme[-1]:
        analysis.schemes.append(_scheme(UNASSIGNED_NAME, UNASSIGNED_FILE, by_scheme[-1], analysis.nodes))
    # Шкафы внутришкафных кабелей на схемы не попадают — в списке шкафов они не нужны
    used = {k for s in analysis.schemes for k in s.nodes}
    analysis.nodes = {k: n for k, n in analysis.nodes.items() if k in used}
    return analysis


def _address(end: str) -> str:
    """Последняя строка ячейки «Откуда»/«Куда» для сообщения; пусто — «?»."""
    return (end.splitlines() or ["?"])[-1] or "?"


def issues(analysis: Analysis) -> list[Issue]:
    """Предупреждения для страницы инструмента: шкафы без описания, кабели без шкафа, нераспознанные
    марки, «*» и примечание."""
    result: list[Issue] = []
    for node in analysis.nodes.values():
        if node.match is None:
            result.append(
                Issue(
                    severity=Severity.WARNING,
                    code="sks.unknown_node",
                    message="Шкафа нет в справочнике: на схеме он будет без названия (слой NODES_UNKNOWN). "
                    "Добавьте его на лист «Шкафы», чтобы появились помещение и наименование.",
                    column="Шкаф",
                    value=node.code,
                )
            )
        elif not node.match.entry.name:
            result.append(
                Issue(
                    severity=Severity.WARNING,
                    code="sks.no_name",
                    message="Шкаф есть в справочнике, но без названия: в КЖ и на схеме будут только "
                    "помещение и код. Допишите название в столбце «Полное наименование в проекте PAS».",
                    column="Шкаф",
                    value=node.code,
                )
            )
    for cable in analysis.no_endpoint:
        result.append(
            Issue(
                severity=Severity.WARNING,
                code="sks.no_endpoint",
                message="В «Откуда» или «Куда» нет кода шкафа: на схему кабель не попадёт. Впишите в КЖ "
                "адрес вида =D00+W1.",
                column="Номер кабеля",
                value=f"{cable.number} ({_address(cable.source)} → {_address(cable.target)})",
            )
        )
    for cable in analysis.unassigned:
        result.append(
            Issue(
                severity=Severity.WARNING,
                code="sks.unassigned",
                message="Марка кабеля не подходит ни под одну схему: кабель попадёт на схему "
                "«Нераспределенные». "
                "Если это постоянная марка, добавьте её в правила схем.",
                column="Тип кабеля",
                value=f"{cable.number}: {cable.brand}",
            )
        )
    for cable in analysis.status_mismatch:
        result.append(
            Issue(
                severity=Severity.WARNING,
                code="sks.status",
                message="Номер и «Примечание» расходятся: «*» в конце номера — только у вновь прокладываемых "
                "кабелей. На схеме кабель показан по номеру. Исправьте номер или примечание в КЖ.",
                column="Номер кабеля",
                value=cable.number,
            )
        )
    return result


def autofixes(analysis: Analysis) -> list[tuple[str, str, str]]:
    """Сработавшие нормализации: (код в КЖ, запись справочника, что сделано) — для отчёта."""
    result: list[tuple[str, str, str]] = []
    for node in sorted(analysis.nodes.values(), key=lambda n: natural_key(n.code)):
        match = node.match
        if match is None:
            continue
        notes: list[str] = []
        if match.kind is MatchKind.SUFFIX:
            notes.append("найден по части после «+»")
        if code_key(match.entry.code) != match.entry.code.upper() or code_key(node.code) != node.code.upper():
            notes.append("код записан иначе: буквы кириллицы, пробелы или «-» вместо «_»")
        elif match.kind is not MatchKind.SUFFIX and match.entry.code != node.code:
            notes.append("код записан в другом регистре")
        if notes:
            result.append(
                (
                    node.code,
                    f"{match.entry.code} ({match.entry.sheet}, строка {match.entry.row})",
                    "; ".join(notes),
                )
            )
    return result
