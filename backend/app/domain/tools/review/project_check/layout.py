"""Вёрстка листов: пустые таблицы, наложенные надписи, листы без текста."""

from collections.abc import Sequence
from itertools import pairwise

from app.domain.tools.review.project_check.letters import compare_key
from app.domain.tools.review.project_check.model import Box, Finding, Level
from app.domain.tools.review.project_check.page import Page, Text
from app.domain.tools.review.project_check.tables import grids, verticals

_MIN_ROWS = 4  # строк под шапкой, чтобы сетка считалась таблицей
_OVERLAP = 0.15  # доля меньшей надписи, закрытая другой
_FORM_WORDS = frozenset(
    {"лист", "листов", "стадия", "дата", "подпись", "изм", "формат"}
)  # подписи граф штампа
_OVERLAP_WIDTH = 5.0  # касание кодов концами наложением не считается, пт


def check_empty_tables(pages: Sequence[Page]) -> list[Finding]:
    """Таблицы, у которых заполнена только шапка."""
    result = []
    for page in pages:
        for x0, x1, tops in grids(page):
            if len(tops) < _MIN_ROWS + 2 or len(verticals(page.lines, x0, x1, tops[0], tops[-1])) < 2:
                continue
            inside = [
                t
                for t in page.texts
                if x0 <= t.cx <= x1 and tops[0] <= t.cy <= tops[-1] and not page.in_stamp(t)
            ]
            filled = [any(a <= t.cy < b for t in inside) for a, b in pairwise(tops)]
            if filled[0] and not any(filled[1:]):
                box: Box = (x0, tops[1], x1, tops[-1])
                result.append(
                    Finding(
                        "Вёрстка/пустая таблица",
                        Level.CRITICAL,
                        "В таблице заполнена только шапка",
                        page.ref or f"стр. {page.number}",
                        "Заполните таблицу или уберите лист из тома",
                        page.ref,
                        page.number,
                        (box,),
                    )
                )
    return result


def _covers(a: Text, b: Text) -> bool:
    """Закрывают ли надписи друг друга; одинаковые (рисунок прибора напечатан дважды) и подписи граф
    штампа — нет."""
    width = min(a.x1, b.x1) - max(a.x0, b.x0)
    height = min(a.bottom, b.bottom) - max(a.top, b.top)
    if width < _OVERLAP_WIDTH or height <= 0:
        return False
    one, two = compare_key(a.text), compare_key(b.text)
    if min(len(one), len(two)) < 2 or one in two or two in one or {one, two} & _FORM_WORDS:
        return False
    smaller = min((t.x1 - t.x0) * (t.bottom - t.top) for t in (a, b))
    return width * height > smaller * _OVERLAP


def check_overlaps(pages: Sequence[Page]) -> list[Finding]:
    """Надписи, напечатанные друг на друге."""
    result = []
    for page in pages:
        texts = sorted(page.texts, key=lambda t: t.top)
        for index, one in enumerate(texts):
            for two in texts[index + 1 :]:
                if two.top >= one.bottom:
                    break
                if one.vertical == two.vertical and _covers(one, two):
                    result.append(
                        Finding(
                            "Вёрстка/наложение",
                            Level.MINOR,
                            "Надписи напечатаны друг на друге",
                            " и ".join(sorted((one.text, two.text))),
                            "Раздвиньте надписи",
                            page.ref,
                            page.number,
                            (one.box, two.box),
                        )
                    )
    return result


def check_readable(pages: Sequence[Page]) -> list[Finding]:
    """Листы, которые программа не смогла прочитать: без текста (картинка) или с испорченным шрифтом."""
    result = []
    for page in pages:
        if page.broken or not page.texts:
            why = "испорчен шрифт" if page.texts else "на листе нет текста, это картинка"
            result.append(
                Finding(
                    "Чтение/лист",
                    Level.INFO,
                    f"Лист не проверен: {why}",
                    page.ref or f"стр. {page.number}",
                    "Проверьте его сами",
                    page.ref,
                    page.number,
                )
            )
    return result
