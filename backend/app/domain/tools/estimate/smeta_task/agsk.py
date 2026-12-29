"""АГСК-3: группы и коды каталога, сверка с ними кодов Словаря, ссылки на выпуски на странице сайта.

Выпуски бывают полные (07.09.2026: 5162 страницы, 74 тысячи кодов «243-121-0606») и краткие (29.10.2026:
273 страницы, у большинства изделий только группы «243-121» и подгруппы «243-121-06»). Группа сверяется по
самому новому выпуску, полный код — по последнему полному, дополненному кодами кратких после него.
Код из Словаря не заменяется и не стирается.
"""

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import date
from enum import StrEnum

_GROUP_RE = re.compile(r"Группа\s+(\d{3}-\d{3})\.\s*(.+)")
_EDITION_RE = re.compile(r"по состоянию на\s+(\d{1,2}\s+\w+\s+\d{4})", re.IGNORECASE)
_CODE_RE = re.compile(r"^(\d{3}-\d{3})-(\d{4}|\d{2})(?:\s*-\s*\d{4})?$")
# Строка таблицы: код с начала строки и название до кода ОКТРУ, следующего кода, группы или шапки таблицы
_ROW_RE = re.compile(
    r"^(\d{3}-\d{3}-(?:\d{4}|\d{2}))(?![\d-])(.*?)"
    r"(?=\d{4}-\d{4}-\d{4}-\d|^\d{3}-\d{3}-\d{2}(?:\d{2})?(?![\d-])|^(?:Группа|Подраздел|Раздел|Отдел)\s+\d|^Код$|\Z)",
    re.MULTILINE | re.DOTALL,
)
_SIZE_RE = re.compile(r"(?<![\d,])(\d+)[xх](\d+(?:,\d+)?)", re.IGNORECASE)
_SPACES_RE = re.compile(r"\s+")
_FULL_SHARE = 10  # в полном выпуске на группу приходятся десятки кодов, в кратком — меньше трёх
_LINK_RE = re.compile(
    r"""<a\b[^>]*href=["']https://drive\.google\.com/file/d/([\w-]+)[^>]*>(.*?)</a>""",
    re.IGNORECASE | re.DOTALL,
)
_TAG_RE = re.compile(r"<[^>]*>|&nbsp;")
_RELEASE_RE = re.compile(r"АГСК-3 на (\d{2})\.(\d{2})\.(\d{4})")


@dataclass(frozen=True, order=True)
class Release:
    """Выпуск на сайте: дата из текста ссылки и номер файла на Google Диске."""

    released: date
    file_id: str


def find_releases(html: str) -> list[Release]:
    """Выпуски по ссылкам «АГСК-3 на 29.10.2026», новые — первыми; пусто — таких ссылок на странице нет."""
    releases: set[Release] = set()
    for match in _LINK_RE.finditer(html):
        found = _RELEASE_RE.search(_SPACES_RE.sub(" ", _TAG_RE.sub(" ", match.group(2))))
        if not found:
            continue
        day, month, year = map(int, found.groups())
        try:
            releases.add(Release(date(year, month, day), match.group(1)))
        except ValueError:  # опечатка в дате на сайте
            continue
    return sorted(releases, reverse=True)


class Status(StrEnum):
    """Итог сверки кода с АГСК-3."""

    CODE = "Код есть в АГСК-3"
    NO_FULL_CODE = "Кода нет в АГСК-3 (группа есть)"
    NO_GROUP = "Группы нет в АГСК-3"
    NO_CODE = "Нет кода (осметить по КП)"


@dataclass(frozen=True)
class Match:
    """Код в каталоге: статус, название группы и самого изделия (пусто — нет в каталоге)."""

    status: Status
    group: str = ""
    name: str = ""


@dataclass(frozen=True)
class Catalogue:
    """АГСК-3. edition и groups {«243-121»: название} — самый новый выпуск, codes_edition и codes
    {«243-121-0606»: название} — последний полный. Даты — словами."""

    edition: str
    groups: Mapping[str, str]
    codes_edition: str = ""
    codes: Mapping[str, str] = field(default_factory=dict)

    @property
    def is_full(self) -> bool:
        """В выпуске есть полные коды, а не только группы."""
        return len(self.codes) >= len(self.groups) * _FULL_SHARE

    def check(self, code: str) -> Match:
        """Есть ли в каталоге код и его группа; добавка завода «-0015» после кода не сверяется."""
        if not code:
            return Match(Status.NO_CODE)
        match = _CODE_RE.match(code)
        group = self.groups.get(match.group(1), "") if match else ""
        if match is None or not group:
            return Match(Status.NO_GROUP)
        key = _full_code(f"{match.group(1)}-{match.group(2)}")
        if key not in self.codes:
            return Match(Status.NO_FULL_CODE, group)
        return Match(Status.CODE, group, self.codes[key])

    def with_codes(self, edition: str, codes: Mapping[str, str]) -> "Catalogue":
        """Краткий выпуск вместе с кодами последнего полного; свои коды у него новее."""
        return replace(self, codes_edition=edition, codes={**codes, **self.codes})


def _full_code(code: str) -> str:
    """Подгруппа краткого выпуска «541-504-02» — то же, что «541-504-0200» в полном."""
    return code + "00" if len(code) == len("541-504-02") else code


def other_size(mark: str, name: str) -> bool:
    """Код — другого кабеля: «7x2,5» в марке, а в названии каталога число жил и сечение другие.

    В каталоге размер берётся только после слова «марки»: без него это бывает число пар («4 пары (4x2)»).
    """
    ours = _SIZE_RE.search(mark.replace(".", ","))
    theirs = _SIZE_RE.search(name.partition(" марки ")[2].replace(".", ","))
    return bool(ours and theirs and _size(ours) != _size(theirs))


def _size(match: re.Match[str]) -> tuple[int, float]:
    """Число жил и сечение числами: «5x1,0» и «5x1» равны."""
    return int(match.group(1)), float(match.group(2).replace(",", "."))


def parse_catalogue(pages: Sequence[str]) -> Catalogue | None:
    """Группы, коды и дата из текста страниц выпуска; None — это не каталог АГСК-3."""
    groups: dict[str, str] = {}
    codes: dict[str, str] = {}
    edition = ""
    for text in pages:
        if not edition and (found := _EDITION_RE.search(_SPACES_RE.sub(" ", text))):
            edition = found.group(1)
        for match in _GROUP_RE.finditer(text):
            groups.setdefault(match.group(1), match.group(2).strip())
        for match in _ROW_RE.finditer(text):
            codes.setdefault(_full_code(match.group(1)), _SPACES_RE.sub(" ", match.group(2)).strip())
    edition = edition or "дата не найдена"
    return Catalogue(edition, groups, edition, codes) if groups else None
