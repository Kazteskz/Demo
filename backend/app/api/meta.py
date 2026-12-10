"""Служебные адреса: название приложения и проверка, что сервер жив."""

from fastapi import APIRouter
from pydantic import BaseModel

from app.core.config import get_settings

router = APIRouter(prefix="/api", tags=["Служебное"])


class AppMeta(BaseModel):
    """Название приложения и статус сервера."""

    name: str
    status: str


@router.get("/meta", response_model=AppMeta)
def meta() -> AppMeta:
    """Название из настройки APP_NAME (показывается в шапке) и статус «ok»."""
    return AppMeta(name=get_settings().app_name, status="ok")
