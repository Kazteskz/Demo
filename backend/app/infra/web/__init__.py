"""Загрузка из интернета. Только здесь сервер обращается к внешним сайтам."""

from app.infra.web.client import WebError, download, fetch_text

__all__ = ["WebError", "download", "fetch_text"]
