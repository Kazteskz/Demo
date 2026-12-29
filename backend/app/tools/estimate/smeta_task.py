"""Инструмент «Задание сметчику»: связка domain/tools/estimate/smeta_task с PDF проекта, Словарём и АГСК-3."""

import json
import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from app.core.filenames import safe_name
from app.core.form_book import map_text
from app.core.issues import Issue, Severity, has_errors, tag_file
from app.domain.kj.text import upper_patch
from app.domain.tools.estimate.smeta_task.agsk import Catalogue, parse_catalogue
from app.domain.tools.estimate.smeta_task.book import build_book, code_issues
from app.domain.tools.estimate.smeta_task.logic import KIND_CC, KIND_TN, Task, build_task, with_params
from app.domain.tools.estimate.smeta_task.rules import Rules, RulesError, parse_rules
from app.domain.tools.estimate.smeta_task.sheets import (
    WrongDocument,
    is_wanted,
    parse_project,
    wrong_document,
)
from app.domain.tools.kj.ks_materials.dictionary import DICT_LABEL, Dictionary, read_dictionary
from app.domain.tools.kj.sks_scheme.journal import PageTables, read_cables, without_wop
from app.infra.excel import write_form_book
from app.infra.pdf import PdfReadError, read_pdf_tables, read_pdf_text
from app.tools.base import Outputs, Params, Prepared, PreparedTool, ToolFile, ToolInfo, ToolInput, ToolParam
from app.tools.estimate.agsk3 import current_agsk, current_codes
from app.tools.kj.input import open_xlsx

RULES_PATH = Path(__file__).with_name("smeta_task_rules.json")
PROJECT_LABEL, AGSK_LABEL = "Проект", "АГСК-3"
_WRONG_DOCUMENT = {
    WrongDocument.SPECIFICATION: "Загружена готовая спецификация (СВС), а не проект: такой файл программа "
    "составляет сама.",
    WrongDocument.SCAN: "В PDF нет текста: это скан или картинки, прочитать его нельзя.",
    WrongDocument.OTHER: "В PDF не найден перечень кабелей со столбцами «Номер кабеля», «Откуда» и «Куда».",
}
# «… ПС 220кВ Никольская (ПС 220кВ Сатпаев) …» — действующее название подстанции в скобках
_IN_BRACKETS_RE = re.compile(r"\((ПС\s[^()]+)\)")
_SUBSTATION_RE = re.compile(r"ПС\s+[\d/]+\s*кВ\s+[«\"]?[\w-]+[»\"]?")


@dataclass(frozen=True)
class SmetaData:
    """Собранное задание и выпуск АГСК-3 для сверки кодов."""

    task: Task
    catalogue: Catalogue


def _error(code: str, message: str) -> Issue:
    """Ошибка уровня файла."""
    return Issue(severity=Severity.ERROR, code=code, message=message)


def _unreadable(path: Path) -> Issue:
    """PDF не открылся."""
    message = (
        f"Не удалось открыть «{path.name}» как PDF. Проверьте, что файл не повреждён и не защищён паролем."
    )
    return _error("file.unreadable", message)


def _no_journal(path: Path, texts: Sequence[str]) -> Issue:
    """Перечня кабелей нет: что за файл загружен вместо проекта (по тексту его страниц) и какой нужен."""
    kind = wrong_document(texts)
    needed = "Нужен PDF проекта целиком, выгруженный из EPLAN: в нём есть «Перечень кабелей» (=KAB)."
    return _error("smeta.no_journal", f"{_WRONG_DOCUMENT[kind]} {needed}").model_copy(
        update={"value": path.name}
    )


def load_rules(path: Path = RULES_PATH) -> tuple[Rules | None, list[Issue]]:
    """Правила соответствия из JSON; ошибка, если файл не читается или не по формату."""
    try:
        return parse_rules(json.loads(path.read_text(encoding="utf-8"))), []
    except (OSError, json.JSONDecodeError) as exc:
        return None, [_error("rules.unreadable", f"Не удалось прочитать файл правил «{path.name}»: {exc}.")]
    except RulesError as exc:
        return None, [_error("rules.format", str(exc))]


def load_catalogue(file: ToolFile | None) -> tuple[Catalogue | None, list[Issue]]:
    """АГСК-3 из загруженного PDF, без него — тот, что в программе. Загружен краткий выпуск — полные коды тоже
    из программы."""
    if file is None:
        return current_agsk(), []
    try:
        catalogue = parse_catalogue(read_pdf_text(file.path))
    except PdfReadError:
        return None, [_unreadable(file.path)]
    if catalogue is None:
        message = f"В «{file.path.name}» не найдены группы АГСК-3. Загрузите PDF выпуска каталога целиком."
        return None, [_error("smeta.agsk", message)]
    if not catalogue.is_full:
        edition, codes = current_codes()
        catalogue = catalogue.with_codes(edition.title, codes)
    return catalogue, []


def _read_dictionary(path: Path) -> tuple[Dictionary | None, list[Issue]]:
    """Словарь кабельных материалов."""
    book, issues = open_xlsx(path)
    if book is None:
        return None, tag_file(issues, DICT_LABEL)
    dictionary, read_issues = read_dictionary(book)
    return dictionary, tag_file(issues, DICT_LABEL) + read_issues


def _defaults(stamp: dict[str, str]) -> dict[str, float | str]:
    """Параметры формы из штампа проекта: шифр спецификации, объект, фамилии, вид проекта."""
    result: dict[str, float | str] = {
        key: stamp[key] for key in ("project", "developer", "checker", "approver") if stamp.get(key)
    }
    if code := stamp.get("code"):
        result["code"] = f"{code}.СО"
        result["kind"] = KIND_TN if code.endswith("-ТН") else KIND_CC
    text = stamp.get("project", "").replace("\n", " ")
    found = _IN_BRACKETS_RE.search(text) or _SUBSTATION_RE.search(text)
    if found:
        result["object"] = found.group(found.lastindex or 0)
    return result


def _text(key: str, title: str, default: str | None = None, **options: object) -> ToolParam:
    """Текстовое поле формы."""
    return ToolParam.model_validate(
        {"key": key, "title": title, "type": "text", "default": default} | options
    )


class SmetaTaskTool(PreparedTool[SmetaData]):
    """PDF проекта + Словарь → «<Объект>_COM.xlsx»: Listing, QA_Сверка, QA_Кабели, Stamp_Data."""

    info = ToolInfo(
        id="smeta-task",
        title="Задание сметчику",
        summary="Спецификация для сметы из PDF проекта",
        icon="list",
        chain="Спецификация для сметчика",
        section="estimate",
        description="Сводная спецификация для сметчика из PDF проекта СС или ТН: шкафы (в том числе ТН) и "
        "оборудование, наружная установка, кабели, монтажные материалы, демонтаж. Наименования и коды — из "
        "Словаря, коды сверяются с АГСК-3. Результат — таблица без оформления и листы сверки.",
        inputs=[
            ToolInput(
                key="project",
                title=PROJECT_LABEL,
                description="PDF проекта целиком (не скан): листы +COM, +EXT, =KAB и журнал демонтируемых "
                "кабелей программа найдёт сама.",
                accept=[".pdf"],
            ),
            ToolInput(
                key="dict",
                title="Словарь кабельных материалов",
                description="«Словарь. Кабельные материалы. Ред N.xlsx» с листами «Кабель» и «Словарь».",
            ),
            ToolInput(
                key="agsk",
                title="Выпуск АГСК-3",
                description="Обычно не нужен: выпуск обновляется кнопкой ниже. Загрузите PDF, если на "
                "сервере нет интернета или нужен другой выпуск.",
                accept=[".pdf"],
                optional=True,
                catalogue="agsk3",
            ),
        ],
        params=[
            ToolParam(
                key="kind",
                title="Проект",
                type="select",
                options=[KIND_CC, KIND_TN],
                default=KIND_CC,
                description="СС — все шкафы, включая ТН; ТН — из шкафов только ТН.",
            ),
            ToolParam(
                key="pipe",
                title="Гибкая труба",
                default=0,
                min=0,
                unit="м",
                description="Длина трубы ПП 32 мм: по проекту не считается. 0 — оставить пустой.",
            ),
            _text("code", "Шифр", description="Например, 1102796/2025/1-3-СС.СО"),
            _text("project", "Наименование объекта", multiline=True),
            _text("object", "Подстанция", description="Для штампа и имени файла: ПС 220кВ Сатпаев"),
            _text("volume", "Том и книга", "", required=False, description="Для заголовков: Том VI, Книга 1"),
            ToolParam(key="date", title="Дата", type="date", auto="today"),
            _text("stage", "Стадия", "РП"),
            _text("developer", "Разработал", "", required=False),
            _text("checker", "Проверил", "", required=False),
            _text("chief", "ГИП", "", required=False),
            _text("approver", "Утвердил", "", required=False),
            _text("organization", "Организация", 'ТОО "Construction Base"'),
            _text("city", "Город", "г. Караганда"),
        ],
    )

    def prepare(self, files: dict[str, ToolFile]) -> Prepared[SmetaData]:
        """Нужные листы проекта, Словарь, АГСК-3; разделы собираются сразу, чтобы показать все замечания."""
        rules, issues = load_rules()
        dictionary, dict_issues = _read_dictionary(files["dict"].path)
        catalogue, agsk_issues = load_catalogue(files.get("agsk"))
        issues += dict_issues + tag_file(agsk_issues, AGSK_LABEL)
        path = files["project"].path
        try:
            texts = read_pdf_text(path)
            # Нужных листов — десятки из сотен: найти их по быстрому тексту в десятки раз скорее
            numbers = {number for number, text in enumerate(texts, start=1) if is_wanted(text)}
            found = read_pdf_tables(path, numbers=numbers)
        except PdfReadError:
            return Prepared(issues + tag_file([_unreadable(path)], PROJECT_LABEL))
        pages = [PageTables(page.number, page.has_text, page.tables) for page in found]
        cables, cable_issues = read_cables(pages)
        errors = [issue for issue in cable_issues if issue.severity is Severity.ERROR]
        if errors:
            issues += tag_file([_no_journal(path, texts)], PROJECT_LABEL)
        if rules is None or dictionary is None or catalogue is None or has_errors(issues):
            return Prepared(issues)
        repeated = [issue for issue in cable_issues if issue.code == "kj.duplicate"]
        project = parse_project(pages)
        task, task_issues = build_task(project, cables, dictionary, rules)
        issues += tag_file(without_wop(repeated + task_issues + code_issues(task, catalogue)), PROJECT_LABEL)
        return Prepared(issues, SmetaData(task, catalogue), _defaults(project.stamp))

    def produce(
        self, data: SmetaData, files: dict[str, ToolFile], out_dir: Path, params: Params
    ) -> list[Path]:
        """Книга «<Подстанция>_COM.xlsx»; замечания, зависящие от формы, — рядом с результатом."""
        kind = str(params["kind"])
        task, issues = with_params(data.task, kind, float(params["pipe"]))
        name = re.sub(r"[«»\"]", "", str(params["object"]))
        path = out_dir / safe_name(f"{name}_COM.xlsx")
        write_form_book(
            path, [map_text(s, upper_patch) for s in build_book(task, kind, params, data.catalogue)]
        )
        return Outputs([path], issues)
