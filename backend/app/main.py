"""Сборка FastAPI-приложения: роутеры, обработка AppError и раздача собранного фронтенда."""

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse

from app.api import jobs, meta, tools
from app.core.config import get_settings
from app.core.errors import AppError, NotFoundError
from app.tools.catalog import register_all


def create_app() -> FastAPI:
    """Создаёт приложение; фронтенд раздаётся, только если frontend/dist уже собран."""
    settings = get_settings()
    register_all()
    app = FastAPI(title=settings.app_name)
    app.include_router(meta.router)
    app.include_router(tools.router)
    app.include_router(jobs.router)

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
            """Файл из dist или index.html; неизвестные /api/* — 404, выход за пределы dist запрещён."""
            if path.startswith("api/"):
                raise NotFoundError("Адрес API не найден")
            file = (dist / path).resolve()
            if path and file.is_file() and file.is_relative_to(dist.resolve()):
                return FileResponse(file)
            return FileResponse(dist / "index.html")

    return app


app = create_app()
