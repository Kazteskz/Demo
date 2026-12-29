"""Страницы и файлы по HTTPS. На urllib: он берёт прокси и сертификаты из настроек Windows, как браузер."""

import time
import urllib.request
from collections.abc import Iterator
from http.client import HTTPException
from pathlib import Path

_PAGE_TIMEOUT = 20  # секунд ждать страницу
_FILE_TIMEOUT = 90  # Google Диск перед отдачей файла проверяет его на вирусы: бывает и полминуты
_DEADLINE = 900  # секунд на всю загрузку
_CHUNK = 64 * 1024
_PAGE_LIMIT = 5 * 1024 * 1024
# Без названия программы и данных пользователя; «Python-urllib» многие сайты не пускают
_HEADERS = {"User-Agent": "Mozilla/5.0"}


class WebError(Exception):
    """Сайт недоступен, ответил ошибкой или прислал слишком много."""


def _read(url: str, limit: int, timeout: int) -> Iterator[bytes]:
    """Содержимое адреса частями; WebError — не HTTPS (и после переадресации), больше limit байт или долго."""
    if not url.startswith("https://"):
        raise WebError(f"Адрес не HTTPS: {url}")
    started, size = time.monotonic(), 0
    try:
        request = urllib.request.Request(url, headers=_HEADERS)
        with urllib.request.urlopen(request, timeout=timeout) as response:
            if not response.url.startswith("https://"):
                raise WebError(f"Переадресация не на HTTPS: {response.url}")
            while chunk := response.read(_CHUNK):
                size += len(chunk)
                if size > limit:
                    raise WebError(f"Ответ больше {limit} байт: {url}")
                if time.monotonic() - started > _DEADLINE:
                    raise WebError(f"Загрузка дольше {_DEADLINE} с: {url}")
                yield chunk
    except (OSError, HTTPException, ValueError) as exc:  # URLError и таймаут — тоже OSError
        raise WebError(f"{url}: {exc}") from exc


def fetch_text(url: str) -> str:
    """Текст страницы в UTF-8."""
    return b"".join(_read(url, _PAGE_LIMIT, _PAGE_TIMEOUT)).decode("utf-8", errors="replace")


def download(url: str, path: Path, limit: int) -> None:
    """Сохраняет файл в path; при ошибке там может остаться часть файла."""
    with path.open("wb") as file:
        for chunk in _read(url, limit, _FILE_TIMEOUT):
            file.write(chunk)
