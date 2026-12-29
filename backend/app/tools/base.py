"""Контракт инструмента: описание для фронтенда (ToolInfo) и методы check/run."""

from abc import ABC, abstractmethod
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import ClassVar, Literal, Protocol

from pydantic import BaseModel

from app.core.issues import Issue, has_errors


class ToolInput(BaseModel):
    """Один входной файл инструмента.

    key — имя поля формы; accept — допустимые расширения; sheet_select — пользователь выбирает лист,
    default_sheet — лист, выбранный сразу после загрузки (если он есть в файле);
    multiple — в поле можно загрузить несколько файлов (выбор листа для них не предусмотрен);
    optional — файл можно не загружать: тогда ключа нет в files у check/run;
    template — имя шаблона для скачивания (файл в tools/<раздел>/templates/), None — шаблона нет;
    from_chain — сюда идёт результат предыдущего инструмента цепочки: «Дальше» подставит файл сама;
    catalogue — справочник, который программа обновляет с сайта: под полем — его выпуск и кнопка обновления.
    """

    key: str
    title: str
    description: str = ""
    accept: list[str] = [".xlsx"]
    sheet_select: bool = False
    default_sheet: str | None = None
    multiple: bool = False
    optional: bool = False
    template: str | None = None
    catalogue: Literal["agsk3"] | None = None
    from_chain: bool = False


class ToolParam(BaseModel):
    """Параметр запуска, который пользователь вводит в форме перед расчётом.

    type — вид поля: число, текст, дата (значение — строка «ГГГГ-ММ-ДД») или картинка
    PNG/JPG (data URL, пустая строка — не загружена), выбор одного из options;
    multiline — текст в несколько строк; required=False — текст можно оставить пустым.
    default — None: значения по умолчанию нет. auto — умолчание на момент открытия формы: сегодняшняя дата
    или текущий год (см. with_auto_default).
    min/max — допустимые границы числа (включительно), step — шаг поля ввода, unit — единица измерения
    для подписи («%», «тенге»).
    """

    key: str
    title: str
    description: str = ""
    type: Literal["number", "text", "date", "image", "select"] = "number"
    options: list[str] = []
    multiline: bool = False
    required: bool = True
    default: float | str | None = None
    auto: Literal["today", "year"] | None = None
    min: float | None = None
    max: float | None = None
    step: float = 1
    unit: str = ""

    def with_auto_default(self, today: date) -> "ToolParam":
        """Копия с умолчанием, посчитанным по auto на дату today; без auto — сам параметр.

        Считается при каждом запросе: сервер работает месяцами, дата запуска устарела бы.
        """
        if self.auto is None:
            return self
        default = today.isoformat() if self.auto == "today" else float(today.year)
        return self.model_copy(update={"default": default})


# Значки карточек; картинка для каждого — на фронтенде (features/tools/ToolIcon)
type ToolIcon = Literal[
    "scheme",
    "sheet",
    "remove",
    "cable",
    "compare",
    "cabinet",
    "list",
    "materials",
    "calculator",
    "book",
    "split",
    "check",
    "translate",
    "signals",
    "modules",
]


class ToolInfo(BaseModel):
    """Описание инструмента, по которому фронтенд строит его страницу.

    section — раздел в шапке («kj» — КЖ, «estimate» — Смета, «survey» — Обследование,
    «signals» — Сигналы, «archive» — Архив: прежние инструменты, код — в папке kj);
    params — поля перед запуском; accent — цвет значка карточки (None — синий);
    summary — одна строка для карточки (полное description — на странице инструмента); icon — её значок;
    chain — название цепочки: результат одного инструмента идёт на вход следующего, на странице раздела у неё
    своя строка с этим заголовком (None — вне цепочек). Инструменты цепочки регистрируются подряд;
    editable — таблицу результата (.xlsx) инженер правит прямо в приложении.
    """

    id: str
    title: str
    summary: str
    icon: ToolIcon
    description: str
    section: Literal["kj", "estimate", "survey", "signals", "archive"] = "kj"
    inputs: list[ToolInput]
    params: list[ToolParam] = []
    accent: Literal["teal", "yellow"] | None = None
    chain: str | None = None
    editable: bool = False


type ParamValue = float | str
# Значения параметров запуска: ToolParam.key → значение (уже проверенные и с подставленными умолчаниями)
type Params = Mapping[str, ParamValue]


@dataclass(frozen=True)
class ToolFile:
    """Входной файл задания: путь и выбранный лист (None — лист не выбран или выбор не нужен).

    paths — все файлы входа с multiple=True в порядке загрузки (path — первый из них); иначе (path,).
    """

    path: Path
    sheet: str | None = None
    paths: tuple[Path, ...] = ()


class Tool(Protocol):
    """Инструмент: логика в domain/tools/<раздел>/<id>/, здесь — связка с файлами."""

    info: ToolInfo

    def check(self, files: dict[str, ToolFile]) -> tuple[list[Issue], Params]:
        """Проверяет входные файлы (ключи — ToolInput.key) до запуска: проблемы (пусто — всё в порядке) и
        значения параметров, подобранные по файлам, — ими заполняется форма."""
        ...

    def run(self, files: dict[str, ToolFile], out_dir: Path, params: Params) -> list[Path]:
        """Обрабатывает файлы с параметрами запуска, результаты — в out_dir; возвращает пути файлов
        (Outputs — вместе с предупреждениями о результате)."""
        ...

    def param_issues(self, params: Params) -> list[Issue]:
        """Предупреждения о параметрах запуска: показываются рядом с готовым результатом."""
        ...


@dataclass
class Prepared[T]:
    """Итог чтения и проверки файлов: проблемы и данные для run (None — файлы прочитать не удалось).

    defaults — параметры запуска, подобранные по файлам: пользователь видит их в форме и может изменить."""

    issues: list[Issue] = field(default_factory=list)
    data: T | None = None
    defaults: Params = field(default_factory=dict)


class Outputs(list[Path]):
    """Файлы результата вместе с предупреждениями, которые стали известны только при обработке
    (зависят и от файлов, и от параметров запуска): показываются рядом с готовым результатом."""

    def __init__(self, paths: Iterable[Path], issues: Iterable[Issue] = ()) -> None:
        super().__init__(paths)
        self.issues = list(issues)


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
    def produce(self, data: T, files: dict[str, ToolFile], out_dir: Path, params: Params) -> list[Path]:
        """Сохраняет результаты в out_dir по проверенным данным и параметрам; возвращает пути файлов."""

    def param_issues(self, params: Params) -> list[Issue]:
        """Предупреждения о параметрах запуска (Tool.param_issues); по умолчанию их нет."""
        return []

    def validate(self, files: dict[str, ToolFile]) -> list[Issue]:
        """Только проблемы во входных файлах."""
        return self.prepare(files).issues

    def check(self, files: dict[str, ToolFile]) -> tuple[list[Issue], Params]:
        """Проблемы и подобранные параметры (Tool.check)."""
        prepared = self.prepare(files)
        return prepared.issues, prepared.defaults

    def run(self, files: dict[str, ToolFile], out_dir: Path, params: Params) -> list[Path]:
        """Результаты (Tool.run); с ошибками во входных файлах — ValueError (сервис до этого не допускает)."""
        prepared = self.prepare(files)
        if prepared.data is None or has_errors(prepared.issues):
            raise ValueError(f"{self.info.id}: run вызван для непрошедших проверку файлов")
        return self.produce(prepared.data, files, out_dir, params)
