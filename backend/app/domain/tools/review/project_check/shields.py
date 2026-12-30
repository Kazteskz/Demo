"""Экраны кабелей: на листах «Информация о кабеле» видно, куда подключена каждая жила и экран SH."""

import re
from collections.abc import Sequence

from app.domain.kj.text import strip_brackets
from app.domain.tools.kj.sks_scheme.journal import JournalCable
from app.domain.tools.review.project_check.letters import compare_key, to_latin
from app.domain.tools.review.project_check.model import Finding, Level
from app.domain.tools.review.project_check.page import Page, Text

_NUMBER_RE = re.compile(r"\(=[^)\s]+\)")
_SHIELD = "SH"
_COLUMN = 8.0  # надписи одной жилы стоят в столбце, пт
_SCHEME_RE = re.compile(r"(=\w+\+\w+/\d+)(?:\.\d+)?")


def _shielded(cable: JournalCable) -> bool:
    """Есть ли у кабеля экран: «3x0,14+SH»."""
    return _SHIELD in to_latin(cable.cores).upper()


def _sheet(page: Page) -> tuple[Text, list[Text]] | None:
    """Номер кабеля и надписи «SH» в строке «Жила кабеля»; None — это не лист «Информация о кабеле».
    Лист EPLAN повёрнут целиком: строки таблицы идут по вертикали."""
    heads = {compare_key(t.text): t for t in page.texts if t.vertical}
    wire = heads.get("жила")
    if wire is None or compare_key("Информация о кабеле") not in heads:
        return None
    numbers = [t for t in page.texts if t.vertical and _NUMBER_RE.fullmatch(t.text) and t.x1 < wire.x0]
    if not numbers:
        return None
    shields = [
        t
        for t in page.texts
        if t.vertical and to_latin(t.text).upper() == _SHIELD and wire.top - 15 < t.cy < wire.bottom + 15
    ]
    return max(numbers, key=lambda t: t.x1 - t.x0), shields


def _connected(page: Page, shield: Text) -> bool:
    """Подписано ли в столбце экрана хоть что-то ещё: клемма, прибор, «PE-bar»."""
    return any(t.vertical and t is not shield and abs(t.cx - shield.cx) < _COLUMN for t in page.texts)


def _schemes(page: Page) -> str:
    """Листы схем, на которых нарисован кабель: строка «Страница», «=X00+W1/24.7» → «=X00+W1/24»."""
    found = (_SCHEME_RE.fullmatch(t.text) for t in page.texts if t.vertical)
    return ", ".join(dict.fromkeys(match[1] for match in found if match))


def check_shields(pages: Sequence[Page], cables: Sequence[JournalCable]) -> list[Finding]:
    """Кабели с экраном, у которого на листе «Информация о кабеле» нет ни одного подключения. К сведению:
    экран бывает нарисован на схеме, но не заведён в EPLAN соединением («=D00-W199*» Борана).
    У кабеля бывает несколько столбцов «SH»: достаточно одного подключённого."""
    shielded = {to_latin(c.number): c for c in cables if _shielded(c) and not c.second}
    result, seen = [], set()
    for page in pages if shielded else ():
        sheet = _sheet(page)
        cable = sheet and shielded.get(to_latin(strip_brackets(sheet[0].text)))
        if not sheet or not cable:
            continue
        seen.add(to_latin(cable.number))
        number, shields = sheet
        if any(_connected(page, shield) for shield in shields):
            continue
        result.append(
            Finding(
                "Экраны/нет подключения",
                Level.INFO,
                "На листе «Информация о кабеле» не указано, куда подключён экран",
                f"{cable.number}: {cable.brand} {cable.cores}",
                f"Проверьте заземление экрана на схеме: {_schemes(page) or 'лист не указан'}",
                page.ref,
                page.number,
                tuple(shield.box for shield in shields) or (number.box,),
            )
        )
    missing = [cable.number for key, cable in shielded.items() if key not in seen]
    if missing:
        message = "Нет листа «Информация о кабеле»: подключение экрана не проверено"
        shown = missing[0] if len(missing) == 1 else f"{missing[0]} и ещё {len(missing) - 1}"
        result.append(Finding("Экраны/нет листа", Level.INFO, message, shown))
    return result
