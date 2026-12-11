"""Сценарий задания: загрузка файлов → проверка (validate) → [смена листа] → запуск (run) → скачивание."""

import logging
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path

from pydantic import BaseModel, ValidationError

from app.core.config import get_settings
from app.core.errors import AppError, NotFoundError
from app.core.issues import Issue, has_errors
from app.infra.excel import WorkbookReadError, sheet_names
from app.infra.storage.jobs import JobStorage, safe_filename
from app.tools.base import Tool, ToolFile, ToolInput
from app.tools.registry import get_tool

log = logging.getLogger(__name__)

MAX_UPLOAD_MB = 50
MAX_UPLOAD_BYTES = MAX_UPLOAD_MB * 1024 * 1024


class JobStatus(StrEnum):
    """invalid — есть ошибки, запуск запрещён; ready — можно запускать; done — готово; failed — сбой."""

    INVALID = "invalid"
    READY = "ready"
    DONE = "done"
    FAILED = "failed"


class JobInput(BaseModel):
    """Загруженный файл: имя, листы книги (если инструмент даёт выбрать лист) и выбранный лист."""

    filename: str
    sheets: list[str] = []
    sheet: str | None = None


class Job(BaseModel):
    """Состояние задания; хранится в data/jobs/<id>/job.json и отдаётся фронтенду."""

    id: str
    tool_id: str
    status: JobStatus
    created_at: datetime
    inputs: dict[str, JobInput]
    issues: list[Issue]
    outputs: list[str] = []


def _storage() -> JobStorage:
    """Хранилище заданий в папке из настроек."""
    return JobStorage(get_settings().jobs_dir)


def _save(storage: JobStorage, job: Job) -> Job:
    """Записывает состояние задания и возвращает его."""
    storage.write_state(job.id, job.model_dump(mode="json"))
    return job


def _tool_files(storage: JobStorage, job: Job) -> dict[str, ToolFile]:
    """Входные файлы задания для инструмента: путь и выбранный лист по ключам ToolInput.key."""
    return {
        key: ToolFile(path=storage.input_dir(job.id) / item.filename, sheet=item.sheet)
        for key, item in job.inputs.items()
    }


def _describe_input(path: Path, input_def: ToolInput) -> JobInput:
    """Для входа с выбором листа читает листы книги и сразу выбирает лист: по умолчанию, если он есть,
    иначе единственный лист книги."""
    if not input_def.sheet_select:
        return JobInput(filename=path.name)
    try:
        sheets = sheet_names(path)
    except WorkbookReadError:
        sheets = []  # саму ошибку чтения сообщит validate инструмента
    default = input_def.default_sheet if input_def.default_sheet in sheets else None
    if default is None and len(sheets) == 1:
        default = sheets[0]
    return JobInput(filename=path.name, sheets=sheets, sheet=default)


@contextmanager
def _failure_guard(storage: JobStorage, job: Job, stage: str) -> Iterator[None]:
    """Непредвиденный сбой инструмента: в лог с трассировкой, задание — failed, пользователю — номер задания.

    stage — что делали («проверке файла», «обработке»), для сообщения.
    """
    try:
        yield
    except Exception:
        log.exception("Сбой при %s, задание %s, инструмент %s", stage, job.id, job.tool_id)
        job.status = JobStatus.FAILED
        _save(storage, job)
        raise AppError(
            f"Внутренняя ошибка при {stage}. Передайте разработчику номер задания {job.id}."
        ) from None


def _validate(storage: JobStorage, tool: Tool, job: Job) -> Job:
    """Проверяет файлы задания и выставляет статус invalid/ready; сбой проверки — AppError."""
    with _failure_guard(storage, job, "проверке файла"):
        job.issues = tool.validate(_tool_files(storage, job))
    job.status = JobStatus.INVALID if has_errors(job.issues) else JobStatus.READY
    return _save(storage, job)


def create_job(tool_id: str, uploads: dict[str, tuple[str, bytes]]) -> Job:
    """Сохраняет загруженные файлы (ключ → (имя, содержимое)) и сразу проверяет их.

    Нет обязательного файла или файл слишком большой — AppError, задание не создаётся.
    """
    tool = get_tool(tool_id)
    missing = [i.title for i in tool.info.inputs if i.key not in uploads]
    if missing:
        raise AppError("Не загружены файлы: " + ", ".join(f"«{m}»" for m in missing))
    for filename, content in uploads.values():
        if len(content) > MAX_UPLOAD_BYTES:
            raise AppError(f"Файл «{filename}» больше {MAX_UPLOAD_MB} МБ.")

    storage = _storage()
    job_id = storage.create()
    inputs = {}
    for input_def in tool.info.inputs:
        filename, content = uploads[input_def.key]
        path = storage.save_input(job_id, filename, content)
        inputs[input_def.key] = _describe_input(path, input_def)

    job = Job(
        id=job_id,
        tool_id=tool_id,
        status=JobStatus.READY,
        created_at=datetime.now(UTC),
        inputs=inputs,
        issues=[],
    )
    return _validate(storage, tool, job)


def get_job(job_id: str) -> Job:
    """Задание по id или NotFoundError (в т.ч. для заданий старого формата)."""
    storage = _storage()
    if not storage.exists(job_id):
        raise NotFoundError("Задание не найдено. Загрузите файл заново.")
    try:
        return Job.model_validate(storage.read_state(job_id))
    except ValidationError:
        raise NotFoundError("Задание создано старой версией программы. Загрузите файл заново.") from None


def select_sheets(job_id: str, choice: dict[str, str]) -> Job:
    """Меняет выбранные листы (ключ входа → лист) и проверяет файлы заново; прежний результат сбрасывается."""
    job = get_job(job_id)
    for key, sheet in choice.items():
        item = job.inputs.get(key)
        if item is None or not item.sheets:
            raise AppError("Для этого файла выбор листа не предусмотрен.")
        if sheet not in item.sheets:
            raise AppError(f"В файле «{item.filename}» нет листа «{sheet}».")
        item.sheet = sheet
    job.outputs = []
    return _validate(_storage(), get_tool(job.tool_id), job)


def run_job(job_id: str) -> Job:
    """Запускает обработку задания в статусе ready; результат — в job.outputs (имена файлов).

    Повторный запуск выполненного задания просто возвращает его.
    """
    job = get_job(job_id)
    if job.status is JobStatus.DONE:
        return job
    if job.status is not JobStatus.READY:
        raise AppError("Запуск невозможен: сначала исправьте ошибки в файле и загрузите его заново.")

    storage = _storage()
    tool = get_tool(job.tool_id)
    with _failure_guard(storage, job, "обработке"):
        outputs = tool.run(_tool_files(storage, job), storage.output_dir(job.id))
    job.outputs = [path.name for path in outputs]
    job.status = JobStatus.DONE
    return _save(storage, job)


def output_path(job_id: str, filename: str) -> Path:
    """Путь к готовому файлу задания для скачивания или NotFoundError."""
    job = get_job(job_id)
    if safe_filename(filename) not in job.outputs:
        raise NotFoundError("Файл результата не найден.")
    path = _storage().output_file(job_id, filename)
    if path is None:
        raise NotFoundError("Файл результата не найден.")
    return path
