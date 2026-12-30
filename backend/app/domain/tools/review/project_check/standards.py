"""Ссылки на нормативы: отменённые, недостающие и те, которых нет в списке проекта.

Список ведёт инженер в project_check_rules.json: сама программа не узнает, что норматив отменён.
"""

import re
from collections.abc import Sequence

from app.domain.tools.review.project_check.letters import as_cyrillic, compare_key
from app.domain.tools.review.project_check.model import Finding, Level, Standards
from app.domain.tools.review.project_check.page import Page, Text

_LIST = "ссылочныедокументы"  # раздел «Ведомости ссылочных и прилагаемых документов»
_REFERENCE_RE = re.compile(
    r"\b(?:ГОСТ(?:\s+(?:Р|I[EЕ][CС]))*|СТ\s+РК|СН\s+РК|СП\s+РК|СНиП(?:\s+РК)?|РД|ВСН)\s*\d[\d.]*(?:[-–]\d+)*"
    r"|\bПУЭ(?:\s+РК)?\s+\d{4}"
)


def _mentions(text: str, name: str) -> bool:
    """Назван ли норматив: пробелы, дефисы и двойники букв не важны; «РД 34.35» — не часть «РД 34.351»."""
    return bool(re.search(re.escape(compare_key(name)) + r"(?!\d)", compare_key(text)))


def _references(pages: Sequence[Page]) -> list[tuple[str, Page, Text]]:
    """Все ссылки на нормативы с их местами."""
    return [
        (" ".join(match[0].split()), page, text)
        for page in pages
        for text in page.texts
        for match in _REFERENCE_RE.finditer(as_cyrillic(text.text))
    ]


def check_standards(pages: Sequence[Page], standards: Standards) -> list[Finding]:
    """Нормативы тома против списка: один норматив — одно замечание на первом месте, где он назван."""
    found: dict[str, tuple[str, Page, Text]] = {}
    for name, page, text in _references(pages):
        found.setdefault(compare_key(name), (name, page, text))
    result = []
    for name, page, text in found.values():
        place = (page.ref, page.number, (text.box,))
        if any(_mentions(name, old) for old in standards.deprecated):
            message = "Норматив в списке отменённых"
            advice = "Замените ссылку на действующий норматив"
            result.append(Finding("Нормативы/отменён", Level.MAJOR, message, name, advice, *place))
        elif not any(_mentions(name, known) for known in (*standards.required, *standards.known)):
            message = "Норматива нет в списке проверенных: действует ли он, программа не знает"
            advice = "Проверьте, что норматив действует"
            result.append(Finding("Нормативы/проверьте", Level.INFO, message, name, advice, *place))
    if not any(compare_key(t.text) == _LIST for page in pages for t in page.texts):
        message = "В PDF нет раздела «Ссылочные документы»: обязательные нормативы не проверены"
        return [*result, Finding("Нормативы/нет раздела", Level.INFO, message, "«Ссылочные документы»")]
    for name in standards.required:
        if not any(_mentions(other, name) for other, _, _ in found.values()):
            message = "В томе нет ссылки на обязательный норматив"
            advice = "Добавьте его в «Ведомость ссылочных документов»"
            result.append(Finding("Нормативы/нет ссылки", Level.MAJOR, message, name, advice))
    return result
