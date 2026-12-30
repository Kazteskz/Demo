"""Сценарий задания: загрузка файлов → проверка (validate) → [смена листа] → запуск (run) с параметрами →
скачивание. Выполненное задание можно запустить снова с другими параметрами, таблицу результата — править."""

import logging
from collections.abc import Iterable, Iterator, Sequence
from contextlib import contextmanager
from datetime import UTC, date, datetime
from enum import StrEnum
from pathlib import Path
from threading import Lock

from pydantic import BaseModel, ValidationError

from app.core.config import get_settings
from app.core.errors import AppError, NotFoundError
from app.core.issues import Issue, has_errors
from app.core.sheet_preview import CellEdit, WorkbookPreview
from app.domain.kj.text import upper_patch
from app.infra.dxf import DxfReadError, dxf_to_svg
from app.infra.eplan import EmpReadError, emp_to_svg
from app.infra.excel import CellEditError, WorkbookReadError, edit_cells, read_preview, sheet_names
from app.infra.images import SignatureError, read_signature
from app.infra.storage.jobs import JobStorage, safe_filename
from app.tools.base import Outputs, ParamOption, ParamValue, Tool, ToolFile, ToolInput, ToolParam
from app.tools.registry import get_tool

log = logging.getLogger(__name__)

_edit_lock = Lock()  # правки сохраняются по одной: иначе одновременные затёрли бы друг друга

MAX_UPLOAD_MB = 50
MAX_UPLOAD_BYTES = MAX_UPLOAD_MB * 1024 * 1024
MAX_TOTAL_MB = 500  # на всё задание: файлы читаются в память, а сервер — обычный офисный ПК
MAX_TOTAL_BYTES = MAX_TOTAL_MB * 1024 * 1024
MAX_UPLOAD_FILES = 200  # файлов в одном задании (смет в раскладке бывает несколько десятков)

_LONG_NAME = 100  # знаков: более короткое имя файла в путь Windows (260) помещается всегда


class JobStatus(StrEnum):
    """invalid — есть ошибки, запуск запрещён; ready — можно запускать; done — готово; failed — сбой."""

    INVALID = "invalid"
    READY = "ready"
    DONE = "done"
    FAILED = "failed"


class JobInput(BaseModel):
    """Загруженный файл: имя, листы книги (если инструмент даёт выбрать лист) и выбранный лист.

    filenames — все файлы входа с несколькими файлами (filename — первый из них); у обычного входа пусто.
    """

    filename: str
    filenames: list[str] = []
    sheets: list[str] = []
    sheet: str | None = None


class Job(BaseModel):
    """Состояние задания; хранится в data/jobs/<id>/job.json и отдаётся фронтенду.

    issues — проблемы входных файлов, run_issues — предупреждения последнего запуска (о параметрах).
    edited — готовый файл → его копия с правками пользователя (она тоже в outputs); пересчёт её сбрасывает.
    stale — таблицу правили после построения остальных файлов: их нужно пересобрать (rebuild_job).
    notes — справка о результате (Outputs.notes); options — варианты параметров multi, подобранные по файлам.
    """

    id: str
    tool_id: str
    status: JobStatus
    created_at: datetime
    inputs: dict[str, JobInput]
    issues: list[Issue]
    run_issues: list[Issue] = []
    outputs: list[str] = []
    edited: dict[str, str] = {}
    stale: bool = False
    notes: list[str] = []
    params: dict[str, ParamValue] = {}
    defaults: dict[str, ParamValue] = {}  # параметры, подобранные по файлам при проверке
    options: dict[str, list[ParamOption]] = {}


def _storage() -> JobStorage:
    """Хранилище заданий в папке из настроек."""
    return JobStorage(get_settings().jobs_dir)


def _save(storage: JobStorage, job: Job) -> Job:
    """Записывает состояние задания и возвращает его."""
    storage.write_state(job.id, job.model_dump(mode="json"))
    return job


def _tool_files(storage: JobStorage, job: Job) -> dict[str, ToolFile]:
    """Входные файлы задания для инструмента: путь и выбранный лист по ключам ToolInput.key."""
    files: dict[str, ToolFile] = {}
    for key, item in job.inputs.items():
        folder = storage.input_dir(job.id, key)
        files[key] = ToolFile(
            path=folder / item.filename,
            sheet=item.sheet,
            paths=tuple(folder / name for name in item.filenames or [item.filename]),
        )
    return files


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
def _failure_guard(storage: JobStorage, job: Job, stage: str, keep_status: bool = False) -> Iterator[None]:
    """Непредвиденный сбой инструмента: в лог с трассировкой, задание — failed, пользователю — номер задания.

    stage — что делали («проверке файла», «обработке»), для сообщения; keep_status — задание остаётся как
    было: готовый результат от этого сбоя не пострадал.
    """
    try:
        yield
    except AppError:  # понятная пользователю причина: задание остаётся как было
        raise
    except Exception:
        log.exception("Сбой при %s, задание %s, инструмент %s", stage, job.id, job.tool_id)
        if not keep_status:
            job.status = JobStatus.FAILED
            _save(storage, job)
        raise AppError(
            f"Внутренняя ошибка при {stage}. Передайте разработчику номер задания {job.id}."
        ) from None


def _validate(storage: JobStorage, tool: Tool, job: Job) -> Job:
    """Проверяет файлы задания и выставляет статус invalid/ready; сбой проверки — AppError."""
    with _failure_guard(storage, job, "проверке файла"):
        checked = tool.check(_tool_files(storage, job))
    job.issues, job.defaults, job.options = checked.issues, dict(checked.defaults), dict(checked.options)
    job.status = JobStatus.INVALID if has_errors(job.issues) else JobStatus.READY
    return _save(storage, job)


def check_sizes(sizes: Iterable[tuple[str, int]]) -> None:
    """Размеры файлов (имя, байт): каждый и все вместе — в лимите; иначе AppError."""
    total = 0
    for filename, size in sizes:
        if size > MAX_UPLOAD_BYTES:
            raise AppError(f"Файл «{filename}» больше {MAX_UPLOAD_MB} МБ.")
        total += size
    if total > MAX_TOTAL_BYTES:
        raise AppError(
            f"Файлы вместе больше {MAX_TOTAL_MB} МБ. Уберите лишние или обработайте их несколькими заданиями."
        )


def _check_uploads(tool: Tool, uploads: dict[str, list[tuple[str, bytes]]]) -> None:
    """Все обязательные входы загружены, в обычном входе один файл, имена в одном входе не повторяются,
    размер в лимите.

    Нарушение — AppError, задание не создаётся.
    """
    missing = [i.title for i in tool.info.inputs if not i.optional and not uploads.get(i.key)]
    if missing:
        raise AppError("Не загружены файлы: " + ", ".join(f"«{m}»" for m in missing))
    for input_def in tool.info.inputs:
        files = uploads.get(input_def.key, [])
        if not input_def.multiple and len(files) > 1:
            raise AppError(f"В поле «{input_def.title}» нужен один файл.")
        names = [safe_filename(name) for name, _ in files]
        # Без учёта регистра: в Windows и macOS «A.xlsx» и «a.xlsx» — один файл
        folded = [name.casefold() for name in names]
        repeated = sorted({name for name in names if folded.count(name.casefold()) > 1})
        if repeated:
            raise AppError(
                f"В поле «{input_def.title}» несколько файлов с одинаковым именем: "
                + ", ".join(f"«{name}»" for name in repeated)
                + ". Переименуйте их или оставьте один."
            )
    check_sizes((name, len(content)) for files in uploads.values() for name, content in files)


def _save_upload(storage: JobStorage, job_id: str, key: str, name: str, content: bytes) -> Path:
    """Сохраняет загруженный файл; имя не помещается в предел длины пути Windows — AppError."""
    try:
        return storage.save_input(job_id, key, name, content)
    except OSError:
        if len(name) <= _LONG_NAME:
            raise  # дело не в имени: нет места или прав
        log.exception("Не сохранён файл с длинным именем, задание %s", job_id)
        raise AppError(f"Слишком длинное имя файла «{name}». Сократите его и загрузите файл снова.") from None


def create_job(tool_id: str, uploads: dict[str, list[tuple[str, bytes]]]) -> Job:
    """Сохраняет загруженные файлы (ключ входа → [(имя, содержимое)]) и сразу проверяет их.

    Нет обязательного файла, лишний файл в обычном входе или файл слишком большой — AppError, задание
    не создаётся; необязательный вход без файла в задание не попадает. У каждого входа
    своя папка: файлы разных входов могут называться одинаково.
    """
    tool = get_tool(tool_id)
    _check_uploads(tool, uploads)

    storage = _storage()
    job_id = storage.create()
    inputs = {}
    for input_def in tool.info.inputs:
        if not uploads.get(input_def.key):  # необязательный вход без файла
            continue
        key = input_def.key
        paths = [_save_upload(storage, job_id, key, name, content) for name, content in uploads[key]]
        item = _describe_input(paths[0], input_def)
        if input_def.multiple:
            item.filenames = [path.name for path in paths]
        inputs[key] = item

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
        raise NotFoundError("Задание не найдено: задания хранятся две недели. Загрузите файл заново.")
    try:
        return Job.model_validate(storage.read_state(job_id))
    except ValidationError:
        raise NotFoundError("Задание создано старой версией программы. Загрузите файл заново.") from None
    except ValueError:
        log.exception("Не читается состояние задания %s", job_id)
        raise NotFoundError("Данные задания повреждены. Загрузите файл заново.") from None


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
    job.outputs, job.edited, job.run_issues = [], {}, []
    job.stale, job.notes = False, []
    return _validate(_storage(), get_tool(job.tool_id), job)


def _check_number(definition: ToolParam, value: ParamValue) -> float:
    """Число в границах min/max; иначе — AppError."""
    if isinstance(value, str):
        raise AppError(f"«{definition.title}»: введите число.")
    low, high = definition.min, definition.max
    if (low is not None and value < low) or (high is not None and value > high):
        bounds = " ".join(
            part
            for part in (
                f"не меньше {low:g}" if low is not None else "",
                f"не больше {high:g}" if high is not None else "",
            )
            if part
        )
        raise AppError(f"«{definition.title}»: значение должно быть {bounds}.")
    if definition.type == "flag" and value not in (0, 1):
        raise AppError(f"«{definition.title}»: поставьте или снимите галочку.")
    return value


def _check_multi(definition: ToolParam, value: ParamValue, options: Sequence[ParamOption]) -> str:
    """Отмеченные варианты по одному в строке; ничего не отмечено или нет такого — AppError."""
    chosen = {line for line in str(value).split("\n") if line}
    known = [option.value for option in options]
    if chosen - set(known):
        raise AppError(f"«{definition.title}»: отметьте варианты из списка.")
    if not chosen and definition.required:
        raise AppError(f"«{definition.title}»: отметьте хотя бы один вариант.")
    return "\n".join(name for name in known if name in chosen)


def _check_text(definition: ToolParam, value: ParamValue) -> str:
    """Текст без пробелов по краям, дата «ГГГГ-ММ-ДД», картинка росписи (data URL) или вариант из списка.

    Пустое обязательное поле, не дата, непригодная картинка, не из списка — AppError.
    """
    text = str(value).strip()
    if not text and definition.required:
        raise AppError(f"Укажите «{definition.title}».")
    if definition.type == "date" and text:
        try:
            return date.fromisoformat(text).isoformat()
        except ValueError:
            raise AppError(f"«{definition.title}»: укажите дату.") from None
    if definition.type == "select" and text and text not in definition.options:
        raise AppError(f"«{definition.title}»: выберите значение из списка.")
    if definition.type == "image" and text:
        try:
            read_signature(text)
        except SignatureError as exc:
            raise AppError(f"«{definition.title}»: {exc}") from None
    return text


def _resolve_params(
    definitions: list[ToolParam],
    given: dict[str, ParamValue],
    suggested: dict[str, ParamValue],
    options: dict[str, list[ParamOption]],
) -> dict[str, ParamValue]:
    """Параметры запуска; не присланные — подобранные по файлам (suggested), затем умолчания;
    нет обязательного или значение не подходит — AppError.

    Неизвестные параметры отбрасываются (в лог): их присылает вкладка, открытая до обновления программы.
    """
    unknown = sorted(set(given) - {d.key for d in definitions})
    if unknown:
        log.warning("Пропущены неизвестные параметры запуска: %s", ", ".join(unknown))
    result: dict[str, ParamValue] = {}
    for definition in definitions:
        d = definition.with_auto_default(date.today())
        value = given.get(d.key, suggested.get(d.key, d.default))
        if value is None:
            raise AppError(f"Укажите «{d.title}».")
        if d.type in ("number", "flag"):
            result[d.key] = _check_number(d, value)
        elif d.type == "multi":
            result[d.key] = _check_multi(d, value, options.get(d.key, []))
        else:
            result[d.key] = _check_text(d, value)
    return result


def run_job(job_id: str, params: dict[str, ParamValue] | None = None) -> Job:
    """Запускает обработку задания в статусе ready с параметрами; результат — в job.outputs (имена файлов).

    Выполненное задание с теми же параметрами просто возвращается, с другими — считается заново.
    """
    job = get_job(job_id)
    tool = get_tool(job.tool_id)
    resolved = _resolve_params(tool.info.params, params or {}, job.defaults, job.options)
    if job.status is JobStatus.DONE and resolved == job.params:
        return _save(_storage(), job)  # заданием пользуются: срок хранения отсчитывается заново
    if job.status not in (JobStatus.READY, JobStatus.DONE):
        raise AppError("Запуск невозможен: сначала исправьте ошибки в файле и загрузите его заново.")

    storage = _storage()
    with _failure_guard(storage, job, "обработке"):
        outputs = tool.run(_tool_files(storage, job), storage.output_dir(job.id), resolved)
        job.run_issues, job.notes = tool.param_issues(resolved), []
        if isinstance(outputs, Outputs):
            job.run_issues += outputs.issues
            job.notes = outputs.notes
    job.outputs, job.edited, job.stale = [path.name for path in outputs], {}, False
    job.params = resolved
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


_TABLE_SUFFIXES = (".xlsx", ".csv")


def output_preview(job_id: str, filename: str) -> WorkbookPreview:
    """Листы готового файла Excel или CSV для просмотра; другой тип или не читается — AppError."""
    path = output_path(job_id, filename)
    if path.suffix.lower() not in _TABLE_SUFFIXES:
        raise AppError("Файл нельзя показать таблицей. Скачайте его.")
    try:
        return read_preview(path)
    except WorkbookReadError:
        log.exception("Не открылся для просмотра файл задания %s", job_id)
        raise AppError("Не удалось показать файл. Скачайте его и откройте в Excel.") from None


def edit_output(job_id: str, filename: str, edits: Sequence[CellEdit]) -> Job:
    """Записывает правки ячеек в копию «<имя> (правка).xlsx»; сам результат остаётся как был.

    filename — результат или уже его копия: копия у результата одна, правки в ней накапливаются.
    Инструмент без правки, не таблица или правку записать нельзя — AppError, файл не меняется.
    """
    with _edit_lock:
        path = output_path(job_id, filename)
        job = get_job(job_id)
        if not get_tool(job.tool_id).info.editable or path.suffix.lower() != ".xlsx":
            raise AppError("Этот файл в приложении не правится. Скачайте его и откройте в Excel.")
        original = next((name for name, copy in job.edited.items() if copy == path.name), path.name)
        copy = job.edited.get(original, f"{Path(original).stem} (правка){path.suffix}")
        source = path.with_name(copy if original in job.edited else original)
        cleaned = [edit.model_copy(update={"text": upper_patch(edit.text)}) for edit in edits]
        try:
            edit_cells(source, path.with_name(copy), cleaned)
        except CellEditError as exc:
            raise AppError(str(exc)) from None
        except WorkbookReadError:
            log.exception("Не открылся для правки файл задания %s", job_id)
            raise AppError("Не удалось открыть файл. Скачайте его и поправьте в Excel.") from None
        if original not in job.edited:
            job.edited[original] = copy
            job.outputs.insert(job.outputs.index(original) + 1, copy)
        job.stale = get_tool(job.tool_id).info.rebuild is not None
        return _save(_storage(), job)


def rebuild_job(job_id: str) -> Job:
    """Строит остальные файлы результата заново по правленой таблице; таблицы и предупреждения не меняются.

    Новые файлы заменяют прежние того же типа. Инструмент этого не умеет или правок нет — AppError.
    """
    with _edit_lock:
        job = get_job(job_id)
        tool = get_tool(job.tool_id)
        if tool.info.rebuild is None or not job.edited:
            raise AppError("Пересобирать нечего: сначала внесите правки в таблицу результата.")
        storage = _storage()
        folder = storage.output_dir(job.id)
        with _failure_guard(storage, job, "пересборке", keep_status=True):
            try:
                outputs = tool.rebuild(folder / next(iter(job.edited.values())), folder, job.params)
            except PermissionError:
                raise AppError("Файл сейчас занят: его скачивают. Повторите ещё раз.") from None
        replaced = {path.suffix for path in outputs}
        job.outputs = [name for name in job.outputs if Path(name).suffix not in replaced]
        job.outputs += [path.name for path in outputs]
        job.notes, job.stale = outputs.notes, False
        return _save(storage, job)


def output_drawing(job_id: str, filename: str) -> str:
    """Готовый чертёж DXF или листы EPLAN (.emp) как SVG; другой тип или не читается — AppError."""
    path = output_path(job_id, filename)
    suffix = path.suffix.lower()
    if suffix not in (".dxf", ".emp"):
        raise AppError("Файл нельзя показать чертежом. Скачайте его.")
    try:
        return dxf_to_svg(path) if suffix == ".dxf" else emp_to_svg(path)
    except (DxfReadError, EmpReadError):
        log.exception("Не открылся для просмотра чертёж задания %s", job_id)
        program = "AutoCAD" if suffix == ".dxf" else "EPLAN"
        raise AppError(f"Не удалось показать чертёж. Скачайте его и откройте в {program}.") from None
