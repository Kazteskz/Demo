"""АГСК-3, с которым работает программа: два списка — группы самого нового выпуска и коды последнего полного.

Каждый — встроенный (рядом с этим файлом) или скачанный (data/catalogues/), какой новее. Коды — 74 тысячи
названий: в памяти между заданиями не держатся, сжаты, дата выпуска — отдельной первой строкой файла.
"""

import gzip
import json
import logging
import os
import zlib
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from app.core.config import get_settings
from app.domain.tools.estimate.smeta_task.agsk import Catalogue

log = logging.getLogger(__name__)

BUILTIN_DIR = Path(__file__).parent
GROUPS_FILE, CODES_FILE = "agsk3_groups.json", "agsk3_codes.json.gz"
_BROKEN = (OSError, EOFError, zlib.error, ValueError, KeyError, TypeError)


@dataclass(frozen=True)
class Edition:
    """Выпуск: дата словами из PDF и дата, как она указана на сайте (по ней ищется более новый)."""

    title: str
    released: date


@dataclass(frozen=True)
class GroupList:
    """Группы самого нового выпуска."""

    edition: Edition
    groups: Mapping[str, str]


def _edition(data: Mapping[str, str]) -> Edition:
    """Выпуск из записи файла."""
    return Edition(data["edition"], date.fromisoformat(data["released"]))


def _read_groups(path: Path) -> GroupList:
    """Группы из JSON; исключение из _BROKEN — файл не читается."""
    data = json.loads(path.read_text(encoding="utf-8"))
    return GroupList(_edition(data), dict(data["groups"]))


def _read_codes_edition(path: Path) -> Edition:
    """Выпуск кодов: только первая строка файла, без самих кодов."""
    with gzip.open(path, "rt", encoding="utf-8") as file:
        return _edition(json.loads(file.readline()))


def _newest[T](name: str, read: Callable[[Path], T], released: Callable[[T], date]) -> tuple[T, Path]:
    """Встроенный или скачанный список — новый (при равных датах скачанный: он дополнен краткими выпусками).

    Скачанный испорчен — берётся встроенный, причина — в логе.
    """
    builtin = BUILTIN_DIR / name
    updated = get_settings().catalogues_dir / name
    result = read(builtin)
    if updated.is_file():
        try:
            data = read(updated)
        except _BROKEN:
            log.exception("Не читается скачанный список АГСК-3 %s, взят встроенный", updated)
        else:
            if released(data) >= released(result):
                return data, updated
    return result, builtin


def current_groups() -> GroupList:
    """Группы самого нового выпуска."""
    return _newest(GROUPS_FILE, _read_groups, lambda found: found.edition.released)[0]


def current_codes_edition() -> Edition:
    """Последний полный выпуск — по нему сверяются коды."""
    return _newest(CODES_FILE, _read_codes_edition, lambda edition: edition.released)[0]


def current_codes() -> tuple[Edition, dict[str, str]]:
    """Коды последнего полного выпуска с дополнениями: {«243-121-0606»: название}."""
    edition, path = _newest(CODES_FILE, _read_codes_edition, lambda found: found.released)
    try:
        return edition, _read_codes(path)
    except _BROKEN:
        if path.parent == BUILTIN_DIR:
            raise
        log.exception("Не читаются скачанные коды АГСК-3 %s, взяты встроенные", path)
        builtin = BUILTIN_DIR / CODES_FILE
        return _read_codes_edition(builtin), _read_codes(builtin)


def _read_codes(path: Path) -> dict[str, str]:
    """Коды — вторая строка файла."""
    with gzip.open(path, "rt", encoding="utf-8") as file:
        file.readline()
        return dict(json.loads(file.readline()))


def current_agsk() -> Catalogue:
    """Каталог для сверки: группы и коды."""
    groups = current_groups()
    edition, codes = current_codes()
    return Catalogue(groups.edition.title, groups.groups, edition.title, codes)


def _replace(folder: Path, name: str, content: bytes) -> None:
    """Заменяет файл целиком: задание, которое идёт в это время, не прочитает половину."""
    folder.mkdir(parents=True, exist_ok=True)
    part = folder / f"{name}.part"
    part.write_bytes(content)
    os.replace(part, folder / name)


def _meta(edition: Edition, source: str) -> dict[str, object]:
    """Запись о выпуске для файла."""
    return {"source": source, "edition": edition.title, "released": edition.released.isoformat()}


def save_groups(stored: GroupList, source: str, folder: Path | None = None) -> None:
    """Сохраняет группы; folder — по умолчанию data/catalogues."""
    data = _meta(stored.edition, source) | {"groups": dict(stored.groups)}
    text = json.dumps(data, ensure_ascii=False, indent=1) + "\n"
    _replace(folder or get_settings().catalogues_dir, GROUPS_FILE, text.encode())


def save_codes(edition: Edition, codes: Mapping[str, str], source: str, folder: Path | None = None) -> None:
    """Сохраняет коды; folder — по умолчанию data/catalogues."""
    lines = (json.dumps(part, ensure_ascii=False) for part in (_meta(edition, source), dict(codes)))
    content = gzip.compress("\n".join(lines).encode(), mtime=0)
    _replace(folder or get_settings().catalogues_dir, CODES_FILE, content)
