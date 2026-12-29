"""Обновление АГСК-3 с сайта sana2015.kz: проверка нового выпуска и замена списка групп.

Наружу уходят только запросы страницы и файла (он лежит на Google Диске), данные заданий не передаются.
Состояние — в памяти: после перезапуска сервера сайт проверяется заново.
"""

import logging
import tempfile
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from threading import Lock, Thread

from pydantic import BaseModel

from app.core.errors import ExternalError
from app.domain.tools.estimate.smeta_task.agsk import Catalogue, Release, find_releases, parse_catalogue
from app.infra.pdf import PdfReadError, read_pdf_text
from app.infra.web import WebError, download, fetch_text
from app.tools.estimate.agsk3 import (
    Edition,
    GroupList,
    current_codes,
    current_codes_edition,
    current_groups,
    save_codes,
    save_groups,
)

log = logging.getLogger(__name__)

SOURCE_URL = "https://sana2015.kz/agsk3/"
# confirm=t — как кнопка «Скачать всё равно»: большой файл Google Диск не проверяет и вместо него шлёт вопрос
_FILE_URL = "https://drive.usercontent.google.com/download?id={file_id}&export=download&confirm=t"
_FILE_LIMIT = 200 * 1024 * 1024  # выпуски — от 2 до 53 МБ
_CHECK_EVERY = timedelta(days=1)
_RETRY_AFTER = timedelta(minutes=10)  # после неудачи
_MIN_SHARE = 0.5  # групп стало вдвое меньше — изменилась вёрстка PDF, а не каталог

_UNAVAILABLE = (
    "Не удалось связаться с сайтом sana2015.kz. Проверьте интернет на сервере "
    "или загрузите PDF выпуска вручную."
)
_CHANGED = (
    "На странице sana2015.kz не найдены ссылки на выпуски АГСК-3: похоже, сайт изменился. "
    "Скачайте PDF сами и загрузите его в поле."
)
_NOT_DOWNLOADED = "Не удалось скачать новый выпуск АГСК-3. Скачайте PDF с сайта сами и загрузите его в поле."
_NOT_CATALOGUE = (
    "Новый выпуск скачан, но группы АГСК-3 в нём не распознаны. Программа работает с прежним выпуском."
)


_SKIPPED = (
    "АГСК-3 обновлён, но выпуск на {released} скачать не удалось. Если он полный, загрузите его PDF в поле: "
    "иначе коды сверяются по более старому."
)


class AgskStatus(BaseModel):
    """Выпуск АГСК-3 в программе и на сайте.

    released — самый новый выпуск (группы), codes_released — последний полный (коды);
    latest — дата нового выпуска на сайте (None — сайт не проверен); updating — новый выпуск скачивается;
    error — почему не удалась последняя проверка или загрузка.
    """

    released: date
    codes_released: date
    groups: int
    latest: date | None
    update_available: bool
    updating: bool
    checked_at: datetime
    error: str | None
    source_url: str = SOURCE_URL


@dataclass(frozen=True)
class _Check:
    """Итог последнего обращения к сайту."""

    at: datetime
    releases: tuple[Release, ...] = ()  # новые — первыми
    error: str | None = None


@dataclass
class _State:
    """Общее для всех пользователей: последняя проверка, идёт ли загрузка, чем закончилась прошлая."""

    check: _Check | None = None
    updating: bool = False
    update_error: str | None = None


_state = _State()
_lock = Lock()  # защищает _state; проверка сайта — под ним: одновременные запросы ждут один её результат


def _check(force: bool) -> _Check:
    """Последняя проверка; к сайту — раз в сутки (после неудачи — через 10 минут) или по force."""
    now, last = datetime.now(UTC), _state.check
    if last and not force and now - last.at < (_RETRY_AFTER if last.error else _CHECK_EVERY):
        return last
    try:
        releases = tuple(find_releases(fetch_text(SOURCE_URL)))
        _state.check = _Check(now, releases, None if releases else _CHANGED)
    except WebError as exc:
        log.warning("АГСК-3: проверка не удалась: %s", exc)
        _state.check = _Check(now, error=_UNAVAILABLE)
    return _state.check


def _status(check: _Check) -> AgskStatus:
    """Состояние для страницы по итогу проверки."""
    current = current_groups()
    latest = check.releases[0].released if check.releases else None
    return AgskStatus(
        released=current.edition.released,
        codes_released=current_codes_edition().released,
        groups=len(current.groups),
        latest=latest,
        update_available=latest is not None and latest > current.edition.released,
        updating=_state.updating,
        checked_at=check.at,
        error=check.error or _state.update_error,
    )


def get_status(refresh: bool = False) -> AgskStatus:
    """Выпуск в программе и есть ли новее; refresh — спросить сайт сейчас. Сайт недоступен — поле error."""
    with _lock:
        if refresh:
            _state.update_error = None
        return _status(_check(refresh and not _state.updating))


def _download(release: Release) -> Catalogue:
    """Группы из PDF выпуска; ExternalError — не скачался или это не каталог."""
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp) / "agsk3.pdf"
        try:
            download(_FILE_URL.format(file_id=release.file_id), path, _FILE_LIMIT)
        except WebError as exc:
            log.warning("АГСК-3: выпуск не скачан: %s", exc)
            raise ExternalError(_NOT_DOWNLOADED) from exc
        try:
            catalogue = parse_catalogue(read_pdf_text(path))
        except PdfReadError as exc:  # вместо файла пришла страница
            log.warning("АГСК-3: скачан не PDF: %s", exc)
            raise ExternalError(_NOT_DOWNLOADED) from exc
    if catalogue is None:
        raise ExternalError(_NOT_CATALOGUE)
    return catalogue


def _install(fresh: list[Release]) -> str | None:
    """Ставит выпуски новее имеющегося (новые — первыми); ExternalError — остаются прежние списки.

    Группы — из самого нового. Он краткий — коды берутся из ближайшего полного среди fresh, а если такого нет,
    остаются прежние; в обоих случаях они дополняются кодами кратких. Возвращает предупреждение, если выпуск
    между ними скачать не удалось.
    """
    problem: str | None = None
    newest = _download(fresh[0])
    if len(newest.groups) < len(current_groups().groups) * _MIN_SHARE:
        log.warning("АГСК-3: в новом выпуске только %d групп", len(newest.groups))
        raise ExternalError(_NOT_CATALOGUE)
    full = Edition(newest.edition, fresh[0].released) if newest.is_full else None
    codes = dict(newest.codes)
    for release in fresh[1:]:
        if full:
            break
        try:
            older = _download(release)
        except ExternalError:
            problem = _SKIPPED.format(released=release.released.strftime("%d.%m.%Y"))
            continue
        codes = {**older.codes, **codes}
        if older.is_full:
            full = Edition(older.edition, release.released)
    if full is None:
        full, known = current_codes()
        codes = {**known, **codes}
    save_codes(full, codes, SOURCE_URL)  # сначала коды: по дате групп решается, нужно ли обновление
    save_groups(GroupList(Edition(newest.edition, fresh[0].released), newest.groups), SOURCE_URL)
    log.info("АГСК-3 обновлён: %s, коды: %s (%d)", fresh[0].released, full.released, len(codes))
    return problem


def _update_in_background(fresh: list[Release]) -> None:
    """Поток загрузки: чем бы она ни закончилась, updating снимается, а причина неудачи видна на странице."""
    error: str | None = None
    try:
        error = _install(fresh)
    except ExternalError as exc:
        error = exc.message
    except Exception:
        log.exception("АГСК-3: загрузка выпуска прервалась")
        error = _NOT_DOWNLOADED
    with _lock:
        _state.updating, _state.update_error = False, error


def start_update() -> AgskStatus:
    """Начинает загрузку нового выпуска (до нескольких минут) и сразу отвечает; ход — в updating.

    Загрузка уже идёт или нового выпуска нет — ничего не начинает. Сайт недоступен — ExternalError.
    """
    with _lock:
        if _state.updating:
            return _status(_check(force=False))
        check = _check(force=True)
        if not check.releases:
            raise ExternalError(check.error or _CHANGED)
        _state.update_error = None
        known = current_groups().edition.released
        if fresh := [release for release in check.releases if release.released > known]:
            _state.updating = True
            Thread(target=_update_in_background, args=(fresh,), daemon=True).start()
        return _status(check)
