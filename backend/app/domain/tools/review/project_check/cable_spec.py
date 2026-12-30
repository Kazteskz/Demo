"""«Групповая спецификация изделий кабельной продукции» против кабельного журнала, в том числе ×2 для 1Г."""

import re
from collections.abc import Sequence

from app.domain.tools.kj.gks.logic import SpecCable, default_groups, select
from app.domain.tools.kj.gks.spec import OPTIONAL_BRAND, build
from app.domain.tools.kj.sks_scheme.journal import JournalCable
from app.domain.tools.review.project_check.letters import compare_key, to_cyrillic
from app.domain.tools.review.project_check.model import Finding, Level
from app.domain.tools.review.project_check.page import Page, Text

_SINGLE_RE = re.compile(r"[-–—]\s*1Г\b")
_NOTE_RE = re.compile(r"коэффициент\w*\s+(?:х\s*)?2\b", re.IGNORECASE)

type _Row = tuple[str, float, Page, tuple[Text, ...]]  # название, штуки или метры, лист, надписи


def _title_key(title: str) -> str:
    """Название кабеля для сверки: тире, «+SH» и двойники не важны, «1.5» = «1,5», но не «15»."""
    plain = re.sub(r"\+\s*SH", "", title, flags=re.IGNORECASE)
    return compare_key(re.sub(r"(?<=\d)[.,](?=\d)", "p", plain))


def _number(texts: Sequence[Text]) -> float | None:
    """Число из надписей ячейки; None — пусто."""
    value = "".join(t.text for t in texts).replace(",", ".")
    return float(value) if re.fullmatch(r"\d+(?:\.\d+)?", value) else None


def read_cable_spec(pages: Sequence[Page]) -> list[_Row]:
    """Строки спецификации. Столбцы — по заголовкам: числа стоят под ними, тип начинается вровень со своим."""
    result: list[_Row] = []
    for page in pages:
        heads = {compare_key(t.text): t for t in page.texts}
        kind, length, count = (heads.get(compare_key(h)) for h in ("Тип кабеля", "Длина, м", "Кол-во, шт"))
        if not (kind and length and count) or compare_key("Код заказа") not in heads:
            continue
        for title in page.texts:
            if abs(title.x0 - kind.x0) > 5 or title.top < kind.bottom or page.in_stamp(title):
                continue
            line = [t for t in page.texts if abs(t.cy - title.cy) < 5]
            pieces = [t for t in line if abs(t.x0 - count.x0) < 40]
            meters = [t for t in line if abs(t.x0 - length.x0) < 40]
            value = _number(pieces) if pieces else _number(meters)
            if value is not None:
                result.append((title.text, value, page, (title, *(pieces or meters))))
    return result


def _expected(cables: Sequence[JournalCable]) -> dict[str, tuple[str, float]]:
    """Что должно быть в спецификации по журналу: ключ → (название, штуки или метры). Правила — «ГКС».
    Кабели без длины не сверяются: о них говорит check_cables."""
    items = [
        SpecCable(c.number, c.brand, c.cores, c.length, c.note)
        for c in cables
        if not c.second and isinstance(c.length, int | float)
    ]
    rows = build(select(items, default_groups(items)))
    result = {}
    for row in rows:
        value = row.length if row.quantity is None else row.quantity
        if row.cable_type and isinstance(value, int | float):
            result[_title_key(row.cable_type)] = (row.cable_type, float(value))
    return result


def check_cable_spec(pages: Sequence[Page], cables: Sequence[JournalCable]) -> list[Finding]:
    """Количество в спецификации и примечание о коэффициенте 2 для одноволоконного кабеля."""
    if not cables:
        return []
    result = []
    if any(_SINGLE_RE.search(c.brand) and "*" in c.number for c in cables) and not any(
        _NOTE_RE.search(to_cyrillic(t.text)) for page in pages for t in page.texts
    ):
        result.append(
            Finding(
                "Спецификация/примечание 1Г",
                Level.MAJOR,
                "Нет примечания: одноволоконный кабель закупается с коэффициентом 2",
                "ОВК … 1Г",
                "Добавьте примечание в общие указания и на листы журнала",
            )
        )
    rows = read_cable_spec(pages)
    if not rows:
        message = "Групповая спецификация кабелей не найдена или пуста: с журналом не сверена"
        value = "«Групповая спецификация изделий кабельной продукции»"
        return [*result, Finding("Спецификация/нет кабелей", Level.INFO, message, value)]
    expected = _expected(cables)
    rule, message = "Спецификация/кабели", "Количество кабеля в спецификации и в журнале разное"
    for title, value, page, texts in rows:
        name, right = expected.pop(_title_key(title), (title, 0.0))
        if abs(value - right) < 0.01:
            continue
        doubled = _SINGLE_RE.search(name) and abs(value * 2 - right) < 0.01
        advice = "Для 1Г нужен коэффициент 2" if doubled else "Пересчитайте спецификацию по журналу"
        boxes = tuple(t.box for t in texts)
        shown = f"{title}: в спецификации {value:g}, по журналу {right:g}"
        result.append(Finding(rule, Level.MAJOR, message, shown, advice, page.ref, page.number, boxes))
    first = rows[0][2]
    for name, right in expected.values():
        if name.startswith(OPTIONAL_BRAND):
            continue  # идёт в комплекте с оборудованием, в спецификацию его включают не всегда
        shown = f"{name}: в спецификации нет, по журналу {right:g}"
        advice = "Добавьте кабель в спецификацию"
        result.append(Finding(rule, Level.MAJOR, message, shown, advice, first.ref, first.number))
    return result
