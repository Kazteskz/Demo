"""Контракт инструмента: описание для фронтенда (ToolInfo) и методы validate/run."""

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from pydantic import BaseModel

from app.core.issues import Issue


class ToolInput(BaseModel):
    """Один входной файл инструмента.

    key — имя поля формы; accept — допустимые расширения; sheet_select — пользователь выбирает лист,
    default_sheet — лист, выбранный сразу после загрузки (если он есть в файле).
    """

    key: str
    title: str
    description: str = ""
    accept: list[str] = [".xlsx"]
    sheet_select: bool = False
    default_sheet: str | None = None


class ToolInfo(BaseModel):
    """Описание инструмента, по которому фронтенд строит его страницу."""

    id: str
    title: str
    description: str
    inputs: list[ToolInput]


@dataclass(frozen=True)
class ToolFile:
    """Входной файл задания: путь и выбранный лист (None — лист не выбран или выбор не нужен)."""

    path: Path
    sheet: str | None = None


class Tool(Protocol):
    """Инструмент: логика в domain/tools/<id>/, здесь — связка с файлами."""

    info: ToolInfo

    def validate(self, files: dict[str, ToolFile]) -> list[Issue]:
        """Проверяет входные файлы (ключи — ToolInput.key) до запуска; пустой список — всё в порядке."""
        ...

    def run(self, files: dict[str, ToolFile], out_dir: Path) -> list[Path]:
        """Обрабатывает файлы и сохраняет результаты в out_dir; возвращает пути готовых файлов."""
        ...
