"""HTTP-адреса справочника АГСК-3: какой выпуск в программе, есть ли новее на сайте, обновление."""

from fastapi import APIRouter

from app.services import agsk3 as agsk3_service
from app.services.agsk3 import AgskStatus

router = APIRouter(prefix="/api/agsk3", tags=["АГСК-3"])


@router.get("", response_model=AgskStatus)
def get_status(refresh: bool = False) -> AgskStatus:
    """Выпуск в программе и на сайте; сайт спрашивается раз в сутки, refresh=true — сейчас."""
    return agsk3_service.get_status(refresh)


@router.post("/update", response_model=AgskStatus)
def update() -> AgskStatus:
    """Начинает загрузку нового выпуска; ход — в GET (updating). Сайт недоступен — 502."""
    return agsk3_service.start_update()
