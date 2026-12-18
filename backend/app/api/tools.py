"""HTTP-адреса инструментов: список для фронтенда, который строит по нему страницы, и шаблоны входов."""

from fastapi import APIRouter
from fastapi.responses import FileResponse

from app.services import tools as tools_service
from app.tools.base import ToolInfo

router = APIRouter(prefix="/api/tools", tags=["Инструменты"])


@router.get("", response_model=list[ToolInfo])
def list_tools() -> list[ToolInfo]:
    """Все зарегистрированные инструменты с описанием входных файлов."""
    return tools_service.list_tools()


@router.get("/{tool_id}/templates/{key}", response_class=FileResponse)
def download_template(tool_id: str, key: str) -> FileResponse:
    """Пустой шаблон входного файла (ToolInput.template) с его русским именем."""
    path = tools_service.template_path(tool_id, key)
    return FileResponse(path, filename=path.name)
