"""Автоочистка: задания, к которым две недели не возвращались, удаляются с диска вместе с файлами."""

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from datetime import UTC, datetime, timedelta

from fastapi import FastAPI

from app.core.config import get_settings
from app.infra.storage.jobs import JobStorage

log = logging.getLogger(__name__)

KEEP_JOBS = timedelta(days=14)  # столько же — KEEP_DAYS во фронтенде (features/jobs/recentStore.ts)
_CHECK_EVERY = timedelta(hours=1)


def remove_old_jobs() -> int:
    """Удаляет задания, не менявшиеся дольше KEEP_JOBS; возвращает, сколько удалено."""
    removed = JobStorage(get_settings().jobs_dir).remove_older_than(datetime.now(UTC) - KEEP_JOBS)
    if removed:
        log.info("Автоочистка: удалено старых заданий: %d", removed)
    return removed


async def _clean_forever() -> None:
    """Очистка сразу после запуска и затем раз в час; сбой — в лог, следующая попытка — через час."""
    while True:
        try:
            await asyncio.to_thread(remove_old_jobs)
        except Exception:
            log.exception("Автоочистка заданий прервалась")
        await asyncio.sleep(_CHECK_EVERY.total_seconds())


@asynccontextmanager
async def cleanup_lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Держит автоочистку в фоне, пока работает сервер."""
    task = asyncio.create_task(_clean_forever())
    try:
        yield
    finally:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task
