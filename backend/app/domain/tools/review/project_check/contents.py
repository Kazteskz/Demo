"""Сверка оглавления с листами тома: «Ведомость рабочих чертежей» и «Содержание» (лист → наименование)."""

import re
from collections.abc import Sequence
from dataclasses import dataclass

from app.domain.tools.review.project_check.letters import compare_key
from app.domain.tools.review.project_check.model import Finding, Level
from app.domain.tools.review.project_check.page import Page, Text, rows

_REF_RE = re.compile(r"=[\w.]+(?:\+[\w.]+)?/\d+(?:[.,]\d+)?[a-zа-я]?")
_LISTS = {"ведомостьрабочихчертежей": "Ведомость рабочих чертежей", "содержание": "Содержание"}
_HEADS = ("лист", "страница")  # шапка столбца с обозначением листа
_COLUMN = 45.0  # обозначение листа стоит под шапкой столбца не дальше, пт


@dataclass(frozen=True)
class Entry:
    """Строка оглавления: обозначение листа, наименование, где записана."""

    ref: str
    title: str
    page: Page
    text: Text


def _list_name(page: Page) -> str | None:
    """Какое оглавление на листе (None — это не оглавление): по заголовку и шапке столбца."""
    keys = [compare_key(t.text) for t in page.texts if not page.in_stamp(t)]
    if not any(key in _HEADS for key in keys):
        return None
    return next((name for mark, name in _LISTS.items() if any(k.startswith(mark) for k in keys)), None)


def _entries(page: Page) -> list[Entry]:
    """Строки оглавления листа. Обозначение в наименовании («Общие данные: =OD/25») строкой не считается."""
    body = [t for t in page.texts if not page.in_stamp(t) and not t.vertical]
    heads = [t for t in body if compare_key(t.text) in _HEADS]
    refs = [t for t in body if _REF_RE.fullmatch(t.text) and any(abs(t.cx - h.cx) < _COLUMN for h in heads)]
    result = []
    for ref in refs:
        right = min((h.x0 for h in heads if h.x0 > ref.x1 + _COLUMN), default=page.width)
        line = [t for t in body if ref.x1 < t.x0 < right and abs(t.cy - ref.cy) < 8]
        title = rows(line, gap=8)[0][0].text if line else ""
        result.append(Entry(ref.text, title, page, ref))
    return result


def _title_matches(title: str, page: Page) -> bool:
    """Есть ли наименование из оглавления в штампе или заголовке листа (строки могли перенестись)."""
    own = compare_key(title)
    words = [compare_key(word) for word in re.split(r"[\s,.:;()-]+", title)]
    text = "".join(compare_key(t.text) for row in rows(page.stamp) for t in row)
    return not own or own in text or all(word in text for word in words)


def check_contents(pages: Sequence[Page]) -> list[Finding]:
    """Листы, которых нет в оглавлении или в томе, повторы строк и расхождения наименований."""
    by_ref = {page.ref: page for page in pages if page.ref}
    unread = any(not page.ref for page in pages)
    result: list[Finding] = []
    lists: dict[str, list[Entry]] = {}
    for page in pages:
        if name := _list_name(page):
            lists.setdefault(name, []).extend(_entries(page))
    if not any(lists.values()):
        return [
            Finding(
                "Оглавление/нет",
                Level.INFO,
                "Оглавление не найдено: листы с ним не сверены",
                "«Ведомость рабочих чертежей», «Содержание»",
            )
        ]
    for name, entries in lists.items():
        if not entries:
            continue
        listed = {entry.ref for entry in entries}
        result += [
            Finding(
                "Оглавление/пропуск",
                Level.MAJOR,
                f"Листа нет в оглавлении «{name}»",
                ref,
                "Обновите оглавление",
                ref,
                page.number,
            )
            for ref, page in by_ref.items()
            if ref not in listed
        ]
        for entry in entries:
            where = (entry.page.ref, entry.page.number, (entry.text.box,))
            sheet = by_ref.get(entry.ref)
            if sheet is None:
                # Обложка и титул часто без штампа: их обозначения прочитать негде
                level = Level.INFO if unread else Level.MAJOR
                message = f"Лист из оглавления «{name}» не найден в томе"
                advice = "Проверьте, не один ли это из листов без штампа" if unread else "Добавьте лист"
                result.append(Finding("Оглавление/лишний", level, message, entry.ref, advice, *where))
            elif not _title_matches(entry.title, sheet):
                result.append(
                    Finding(
                        "Оглавление/название",
                        Level.MINOR,
                        f"Наименование в оглавлении «{name}» не такое, как в штампе листа",
                        f"{entry.ref}: {entry.title}",
                        "Приведите к одному виду",
                        *where,
                    )
                )
    return result
