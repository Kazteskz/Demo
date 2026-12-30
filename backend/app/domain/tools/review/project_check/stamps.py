"""Проверка штампов: чужие шифры, повторы листов, графы, которые отличаются от остального тома."""

import re
from collections import Counter, defaultdict
from collections.abc import Sequence

from app.domain.tools.review.project_check.letters import compare_key, to_cyrillic
from app.domain.tools.review.project_check.model import Finding, Level
from app.domain.tools.review.project_check.page import Page

# «1199489/2026/1-1-СС»; продолжение («.КЖ.2») — часть комплекта того же проекта
CIPHER_RE = re.compile(r"\d{6,7}[/-]20\d\d[/-]\d+-\d+-[A-ZА-Я]{2,3}")
_DATE_RE = re.compile(r"\d{2}\.\d{2}\.(\d{4})")
_ROLES = ("Разработал", "Проверил", "Утвердил", "ГИП", "Н. контр.", "Н.контр.")


def cipher_key(cipher: str) -> str:
    """Ключ сравнения шифров: разделители и латинские двойники не важны."""
    return compare_key(cipher)


def _project(key: str) -> str:
    """Проект без марки раздела: «1199489/2026/1-1-СС» и «…-РЗ1» — разделы одного проекта."""
    return key.rstrip("абвгдеёжзийклмнопрстуфхцчшщъыьэюяabcdefghijklmnopqrstuvwxyz")


def common_cipher(pages: Sequence[str]) -> str:
    """Самый частый шифр в тексте страниц — шифр проекта; пусто — шифров нет."""
    found = Counter(match for page in pages for match in CIPHER_RE.findall(page))
    return to_cyrillic(found.most_common(1)[0][0]) if found else ""


def check_ciphers(pages: Sequence[Page], cipher: str) -> list[Finding]:
    """Шифры других проектов в любом месте листа, ссылки на другие разделы своего и листы без шифра."""
    own, result = cipher_key(cipher), []
    for page in pages:
        for text in page.texts:
            for match in CIPHER_RE.finditer(text.text):
                key = cipher_key(match[0])
                if key != own:
                    section = _project(key) == _project(own)
                    result.append(
                        Finding(
                            "Шифр/другой раздел" if section else "Шифр/чужой",
                            Level.INFO if section else Level.CRITICAL,
                            "На листе шифр другого раздела этого же проекта"
                            if section
                            else "На листе шифр другого проекта",
                            text.text,
                            "Проверьте, что ссылка на этот раздел нужна"
                            if section
                            else f"Замените на шифр этого проекта: {cipher}",
                            page.ref,
                            page.number,
                            (text.box,),
                        )
                    )
        if page.ref and not any(own in cipher_key(t.text) for t in page.stamp):
            result.append(
                Finding(
                    "Шифр/нет",
                    Level.MAJOR,
                    "В штампе листа нет шифра проекта",
                    page.ref,
                    f"Впишите шифр {cipher}",
                    page.ref,
                    page.number,
                )
            )
    return result


def _roles(page: Page) -> dict[str, tuple[str, tuple[float, float, float, float]]]:
    """Графы большого штампа: должность → (фамилия, рамка); фамилия — справа на той же строке."""
    found = {}
    for head in page.stamp:
        if head.text in _ROLES:
            right = [
                t
                for t in page.stamp
                if 0 < t.x0 - head.x0 < page.width * 0.1
                and abs(t.cy - head.cy) < page.height * 0.006
                and not _DATE_RE.fullmatch(t.text)
            ]
            if right:
                name = min(right, key=lambda t: t.x0)
                found[head.text] = (name.text, name.box)
    return found


def _odd_values(pages: Sequence[Page]) -> list[Finding]:
    """Фамилии и число листов, которые отличаются от принятых в большинстве штампов."""
    values: dict[str, list[tuple[Page, str, tuple]]] = defaultdict(list)
    for page in pages:
        for role, (name, box) in _roles(page).items():
            values[role].append((page, name, box))
        if page.total and page.ref:  # у приложений без обозначения листа свой счёт листов
            box = next(t.box for t in page.stamp if t.text == page.total)
            values["Листов"].append((page, page.total, box))
    result = []
    for title, items in values.items():
        usual = Counter(value for _, value, _ in items).most_common(1)[0][0]
        for page, value, box in items:
            if value != usual:
                result.append(
                    Finding(
                        "Штамп/графа",
                        Level.MAJOR,
                        f"Графа «{title}» в штампе не такая, как на других листах",
                        value,
                        f"На большинстве листов: {usual}",
                        page.ref,
                        page.number,
                        (box,),
                    )
                )
    return result


def _years(pages: Sequence[Page]) -> list[Finding]:
    """Даты штампа с годом, который не встречается в большинстве дат."""
    dates = [(p, t, m[1]) for p in pages for t in p.stamp if (m := _DATE_RE.search(t.text))]
    if not dates:
        return []
    usual = Counter(year for _, _, year in dates).most_common(1)[0][0]
    return [
        Finding(
            "Штамп/год",
            Level.MINOR,
            "Год в дате штампа отличается от остальных листов",
            text.text,
            f"На большинстве листов год {usual}",
            page.ref,
            page.number,
            (text.box,),
        )
        for page, text, year in dates
        if year != usual
    ]


def other_stamps(pages: Sequence[Page]) -> bool:
    """Штамп не читается у большинства листов: это том другого вида, а не ошибки отдельных листов."""
    return sum(not page.ref for page in pages) > len(pages) / 2


def check_stamps(pages: Sequence[Page]) -> list[Finding]:
    """Повторы обозначений листов, «Листов» против числа страниц PDF, графы и даты, страницы без штампа."""
    result = _odd_values(pages) + _years(pages)
    refs = defaultdict(list)
    for page in pages:
        if page.ref:
            refs[page.ref].append(page.number)
    blank = [page.number for page in pages if not page.ref]
    if other_stamps(pages):
        result.append(
            Finding(
                "Штамп/другой вид",
                Level.INFO,
                "У большинства листов штамп не прочитан: обозначения листов и оглавление не сверены",
                f"листов: {len(blank)} из {len(pages)}",
                "Проверка рассчитана на новые тома СС; в старых проектах SICAM SAS штамп другой",
            )
        )
        blank = []
    result += [
        Finding(
            "Штамп/нет",
            Level.INFO,
            "Обозначение листа в штампе не прочитано: лист не сверен с оглавлением",
            f"стр. {number}",
            "Для обложки и титульного листа это нормально",
            "",
            number,
        )
        for number in blank
    ]
    result += [
        Finding(
            "Штамп/повтор",
            Level.CRITICAL,
            "Одно обозначение листа на нескольких страницах",
            f"{ref}: стр. {', '.join(map(str, numbers))}",
            "Исправьте номер листа",
            ref,
            numbers[1],
        )
        for ref, numbers in refs.items()
        if len(numbers) > 1
    ]
    totals = Counter(page.total for page in pages if page.total and page.ref)
    if totals and (total := totals.most_common(1)[0][0]) != str(len(pages)):
        # Приложения со своим штампом в «Листов» могут не входить
        attached = (
            sum(1 for page in pages if page.ref) <= int(total) <= len(pages) if total.isdecimal() else False
        )
        advice = "Обновите графу «Листов» или проверьте, все ли листы выгружены"
        result.append(
            Finding(
                "Штамп/листов",
                Level.INFO if attached else Level.MAJOR,
                "Число листов в штампе не равно числу страниц PDF",
                f"в штампе {total}, в PDF {len(pages)}",
                "Проверьте, что разница — это приложения со своим штампом" if attached else advice,
            )
        )
    return result
