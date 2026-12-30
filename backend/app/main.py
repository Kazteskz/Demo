"""Сборка FastAPI-приложения: роутеры, обработка AppError и раздача собранного фронтенда."""

import mimetypes
import os
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse

from app.api import agsk3, jobs, meta, tools
from app.core.config import get_settings
from app.core.errors import AppError, NotFoundError
from app.services.cleanup import cleanup_lifespan
from app.tools.catalog import register_all

# Типы файлов фронтенда — явно: в Windows они берутся из реестра, где у .js бывает text/plain, и тогда браузер
# не выполняет скрипты и показывает пустую страницу
_FRONTEND_TYPES = {
    ".js": "text/javascript",
    ".mjs": "text/javascript",
    ".css": "text/css",
    ".svg": "image/svg+xml",
}


def create_app() -> FastAPI:
    """Создаёт приложение; фронтенд раздаётся, только если frontend/dist уже собран."""
    settings = get_settings()
    register_all()
    for suffix, media_type in _FRONTEND_TYPES.items():
        mimetypes.add_type(media_type, suffix)
    app = FastAPI(title=settings.app_name, lifespan=cleanup_lifespan)
    app.include_router(meta.router)
    app.include_router(tools.router)
    app.include_router(jobs.router)
    app.include_router(agsk3.router)

    @app.exception_handler(AppError)
    async def handle_app_error(_: Request, exc: AppError) -> JSONResponse:
        """AppError → JSON {message, issues} с кодом ошибки из исключения."""
        return JSONResponse(
            status_code=exc.status_code,
            content={"message": exc.message, "issues": [i.model_dump() for i in exc.issues]},
        )

    dist = settings.frontend_dist
    if dist.is_dir():
        # Собранный фронтенд: файлы как есть, остальные пути — index.html (маршруты React Router)
        @app.get("/{path:path}", include_in_schema=False)
        async def spa(path: str) -> FileResponse:
            """Файл из dist или index.html; неизвестные /api/* и /assets/* — 404.

            Выход за пределы dist запрещён."""
            if path.startswith("api/"):
                raise NotFoundError("Адрес API не найден")
            # Граница проверяется до обращения к диску: в Windows «//сервер/…» — запрос к чужому серверу
            root = dist.resolve()
            file = Path(os.path.normpath(root / path))
            if path and file.is_relative_to(root) and file.is_file():
                return FileResponse(file)
            if path.startswith("assets/"):  # прежняя сборка: страница вместо скрипта дала бы пустой экран
                raise NotFoundError("Файл не найден: программа обновилась. Обновите страницу.")
            # Без no-cache браузер после обновления программы открывал бы прежнюю страницу из кэша
            return FileResponse(dist / "index.html", headers={"Cache-Control": "no-cache"})

    return app


app = create_app()
