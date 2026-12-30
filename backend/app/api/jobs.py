"""HTTP-адреса заданий: загрузка и проверка файлов, запуск, скачивание, просмотр и правка результата."""

from fastapi import APIRouter, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from pydantic import BaseModel
from starlette.datastructures import UploadFile as StarletteUploadFile

from app.core.errors import AppError
from app.core.sheet_preview import CellEdit, WorkbookPreview
from app.services import jobs as jobs_service
from app.services.jobs import Job

router = APIRouter(prefix="/api", tags=["Задания"])


# Тело запроса — multipart, поле формы на каждый вход инструмента (имя поля = ToolInput.key); у входа
# с несколькими файлами поле повторяется. Набор полей зависит от инструмента, поэтому схема описана вручную.
_UPLOAD_SCHEMA = {
    "requestBody": {
        "required": True,
        "content": {
            "multipart/form-data": {
                "schema": {
                    "type": "object",
                    "additionalProperties": {"type": "string", "format": "binary"},
                }
            }
        },
    }
}


@router.post("/tools/{tool_id}/jobs", response_model=Job, openapi_extra=_UPLOAD_SCHEMA)
async def create_job(tool_id: str, request: Request) -> Job:
    """Создаёт задание из загруженных файлов и сразу проверяет их; ошибки — в job.issues.

    Обработчик async только ради чтения формы; файл больше лимита отклоняется до чтения в память.
    """
    form = await request.form(max_files=jobs_service.MAX_UPLOAD_FILES)
    uploads: dict[str, list[tuple[str, bytes]]] = {}
    for key, value in form.multi_items():
        if isinstance(value, StarletteUploadFile):
            if value.size is not None and value.size > jobs_service.MAX_UPLOAD_BYTES:
                raise AppError(f"Файл «{value.filename}» больше {jobs_service.MAX_UPLOAD_MB} МБ.")
            uploads.setdefault(key, []).append((value.filename or key, await value.read()))
    # Проверка Excel — долгая синхронная работа: в пуле потоков, чтобы не блокировать сервер для других
    return await run_in_threadpool(jobs_service.create_job, tool_id, uploads)


@router.get("/jobs/{job_id}", response_model=Job)
def get_job(job_id: str) -> Job:
    """Текущее состояние задания."""
    return jobs_service.get_job(job_id)


class SheetChoice(BaseModel):
    """Выбор листов: ключ входа (ToolInput.key) → имя листа."""

    sheets: dict[str, str]


@router.post("/jobs/{job_id}/sheets", response_model=Job)
def select_sheets(job_id: str, choice: SheetChoice) -> Job:
    """Меняет лист и проверяет файл заново."""
    return jobs_service.select_sheets(job_id, choice.sheets)


class RunRequest(BaseModel):
    """Параметры запуска: ToolParam.key → значение; не указанные берутся по умолчанию."""

    params: dict[str, float | str] = {}


@router.post("/jobs/{job_id}/run", response_model=Job)
def run_job(job_id: str, body: RunRequest | None = None) -> Job:
    """Запускает обработку проверенного задания (или пересчитывает выполненное с другими параметрами)."""
    return jobs_service.run_job(job_id, body.params if body else None)


@router.get("/jobs/{job_id}/files/{filename}", response_class=FileResponse)
def download(job_id: str, filename: str, inline: bool = False) -> FileResponse:
    """Готовый файл с исходным (русским) именем; inline — показать в браузере (PDF), а не скачать.

    Без кэша: пересчёт перезаписывает файл.
    """
    return FileResponse(
        jobs_service.output_path(job_id, filename),
        filename=filename,
        content_disposition_type="inline" if inline else "attachment",
        headers={"Cache-Control": "no-store"},
    )


@router.get("/jobs/{job_id}/files/{filename}/preview", response_model=WorkbookPreview)
def preview(job_id: str, filename: str) -> WorkbookPreview:
    """Листы готового файла Excel или CSV для просмотра без скачивания."""
    return jobs_service.output_preview(job_id, filename)


class CellEdits(BaseModel):
    """Правки ячеек, которые сохраняются вместе: все или ни одной."""

    edits: list[CellEdit]


@router.post("/jobs/{job_id}/files/{filename}/cells", response_model=Job)
def edit_cells(job_id: str, filename: str, body: CellEdits) -> Job:
    """Сохраняет правки таблицы в копию результата; её имя — в job.edited."""
    return jobs_service.edit_output(job_id, filename, body.edits)


@router.post("/jobs/{job_id}/rebuild", response_model=Job)
def rebuild_job(job_id: str) -> Job:
    """Строит остальные файлы результата заново по таблице с правками."""
    return jobs_service.rebuild_job(job_id)


@router.get("/jobs/{job_id}/files/{filename}/drawing", response_class=Response)
def drawing(job_id: str, filename: str) -> Response:
    """Готовый чертёж DXF или листы EPLAN (.emp) картинкой SVG; без кэша — пересчёт перезаписывает файл."""
    return Response(
        jobs_service.output_drawing(job_id, filename),
        media_type="image/svg+xml",
        headers={"Cache-Control": "no-store"},
    )
