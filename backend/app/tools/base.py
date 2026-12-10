"""Контракт инструмента: описание для фронтенда (ToolInfo) и методы validate/run."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import ClassVar, Protocol

from pydantic import BaseModel

from app.core.issues import Issue, has_errors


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


@dataclass
class Prepared[T]:
    """Итог чтения и проверки файлов: проблемы и данные для run (None — файлы прочитать не удалось)."""

    issues: list[Issue] = field(default_factory=list)
    data: T | None = None


class PreparedTool[T](ABC):
    """Основа инструмента: файлы читаются и проверяются в одном месте — prepare.

    validate отдаёт найденные проблемы, run строит результат только из проверенных данных: так проверка
    и обработка не расходятся, а запуск с ошибками невозможен в принципе.
    """

    info: ClassVar[ToolInfo]

    @abstractmethod
    def prepare(self, files: dict[str, ToolFile]) -> Prepared[T]:
        """Читает и проверяет входные файлы; data заполняется, если по ним можно строить результат."""

    @abstractmethod
    def produce(self, data: T, files: dict[str, ToolFile], out_dir: Path) -> list[Path]:
        """Сохраняет результаты в out_dir по проверенным данным; возвращает пути файлов."""

    def validate(self, files: dict[str, ToolFile]) -> list[Issue]:
        """Проблемы во входных файлах (Tool.validate)."""
        return self.prepare(files).issues

    def run(self, files: dict[str, ToolFile], out_dir: Path) -> list[Path]:
        """Результаты (Tool.run); с ошибками во входных файлах — ValueError (сервис до этого не допускает)."""
        prepared = self.prepare(files)
        if prepared.data is None or has_errors(prepared.issues):
            raise ValueError(f"{self.info.id}: run вызван для непрошедших проверку файлов")
        return self.produce(prepared.data, files, out_dir)
