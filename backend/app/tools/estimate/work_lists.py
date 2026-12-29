"""Инструмент «Ведомости работ»: СВС проекта СС и проектов ТН → книги ВР и ВДР без оформления."""

import json
import re
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path

from app.core.filenames import safe_name
from app.core.form_book import map_text
from app.core.issues import Issue, Severity, has_errors, tag_file
from app.domain.kj.text import upper_patch
from app.domain.tools.estimate.smeta_sheets.listing import Entry, read_listing, read_stamp
from app.domain.tools.estimate.smeta_task.book import LISTING
from app.domain.tools.estimate.work_lists.book import build_book
from app.domain.tools.estimate.work_lists.logic import (
    Source,
    WorkSection,
    build,
    calculate,
    input_values,
    source_issues,
)
from app.domain.tools.estimate.work_lists.rules import Rules, RulesError, parse_rules
from app.domain.tools.estimate.work_lists.svs import Row, Svs, main_svs, tn_svs
from app.infra.excel import write_form_book
from app.tools.base import Outputs, Params, Prepared, PreparedTool, ToolFile, ToolInfo, ToolInput, ToolParam
from app.tools.kj.input import open_xlsx

RULES_PATH = Path(__file__).with_name("work_lists_rules.json")
MAIN_LABEL = "СВС проекта СС"
WORKS_TITLE, DISMANTLING_TITLE = "Ведомость объема работ", "Ведомость демонтажных работ"
_BOOKS = [".xlsx", ".xlsm"]
_CODE_TAIL_RE = re.compile(r"\.СО$", re.IGNORECASE)
_VOLUME_RE = re.compile(r"-СС$", re.IGNORECASE)
_QUOTES_RE = re.compile(r"[«»\"]")


@dataclass(frozen=True)
class WorkData:
    """Прочитанные СВС, правила и реквизиты штампа из СВС проекта СС (ключи — поля «Оформления СВС»)."""

    source: Source
    rules: Rules
    stamp: Mapping[str, float | str]


def load_rules(path: Path = RULES_PATH) -> tuple[Rules | None, list[Issue]]:
    """Правила из JSON; ошибка, если файл не читается или не по формату."""
    try:
        return parse_rules(json.loads(path.read_text(encoding="utf-8"))), []
    except (OSError, json.JSONDecodeError) as exc:
        message = f"Не удалось прочитать файл правил «{path.name}»: {exc}."
        return None, [Issue(severity=Severity.ERROR, code="rules.unreadable", message=message)]
    except RulesError as exc:
        return None, [Issue(severity=Severity.ERROR, code="rules.format", message=str(exc))]


def _read_svs(path: Path, label: str) -> tuple[list[Entry], dict[str, float | str], list[Issue]]:
    """Позиции листа Listing и реквизиты штампа одной СВС."""
    book, issues = open_xlsx(path, macros=True)
    if book is None:
        return [], {}, tag_file(issues, label)
    if LISTING not in book:
        message = f"В книге нет листа «{LISTING}». Загрузите СВС — результат «Задания сметчику»."
        issues.append(Issue(severity=Severity.ERROR, code="svs.no_sheet", message=message))
        return [], {}, tag_file(issues, label)
    entries, found = read_listing(book[LISTING])
    # О пустых реквизитах предупредит «Оформление ВР и ВДР»: там их и вписывают
    return entries, read_stamp(book)[0], tag_file(issues + found, label)


def _defaults(stamp: Mapping[str, float | str]) -> dict[str, float | str]:
    """Шифры ведомостей и подстанция — из штампа СВС: «…/1-3-СС.СО» → «…/1-3-ВР» и «…/1-3-СС.ВДР»."""
    result: dict[str, float | str] = {}
    if code := _CODE_TAIL_RE.sub("", str(stamp.get("code", ""))):
        result["code_works"] = f"{_VOLUME_RE.sub('', code)}-ВР"
        result["code_dismantling"] = f"{code}.ВДР"
    if stamp.get("system"):
        result["object"] = stamp["system"]
    return result


def _number(key: str, title: str, unit: str, description: str) -> ToolParam:
    """Числовое поле; расчётное значение подставляется после проверки файлов."""
    return ToolParam(key=key, title=title, default=0, min=0, unit=unit, description=description)


class WorkListsTool(PreparedTool[WorkData]):
    """СВС СС + СВС ТН → «<Подстанция>_ВР_COM.xlsx» и «<Подстанция>_ВДР_COM.xlsx»."""

    info = ToolInfo(
        id="work-lists",
        title="Ведомости работ",
        summary="Объёмы работ (ВР) и демонтаж (ВДР) из СВС",
        icon="list",
        chain="Ведомости работ",
        section="estimate",
        description="Ведомость объёмов работ и ведомость демонтажных работ из спецификаций (СВС): "
        "одной от СС и любого числа от ТН. Монтажные работы считаются по спецификациям, плиты "
        "каналов и крышку лотка нужно указать. Результат — две таблицы без оформления с листом сверки.",
        inputs=[
            ToolInput(
                key="main",
                title=MAIN_LABEL,
                description="Проверенный «…_COM.xlsx» из «Задания сметчику» или книга Specificator (.xlsm).",
                accept=_BOOKS,
            ),
            ToolInput(
                key="tn",
                title="СВС проектов ТН",
                description="По файлу на каждый проект ТН: 220, 110, 35 кВ. Напряжение — из названия шкафа.",
                accept=_BOOKS,
                multiple=True,
                optional=True,
            ),
        ],
        params=[
            _number("slabs_oru", "Плиты канала ОРУ", "шт.", "Монтаж и демонтаж. 0 — строк не будет."),
            _number("slabs_opu", "Плиты канала ОПУ", "шт.", "Монтаж и демонтаж. 0 — строк не будет."),
            _number("cover", "Крышка лотка ПХВ", "м", "Демонтаж и монтаж. 0 — строк не будет."),
            _number("desks", "Настольные аппараты", "шт.", "Посчитано: мониторы, принтеры, клавиатуры."),
            _number("tray", "Кабель по лоткам, PAS", "м", "Посчитано: кабели в метрах без гибкой трубы."),
            _number("cores", "Разводка жил, PAS", "жил", "Посчитано по трубке LM-TU: оба конца каждой жилы."),
            _number("patch", "Присоединение патч-кордов", "шт.", "Посчитано: патч-корды в СВС."),
            _number("tn_tray", "Кабель по лоткам, ТН", "м", "Посчитано: кабели всех СВС ТН."),
            _number("tn_cores", "Разводка жил, ТН", "жил", "Посчитано по трубке LM-TU всех СВС ТН."),
            ToolParam(
                key="tn_summary",
                title="Работы по ТН в разделе PAS",
                type="select",
                options=["Да", "Нет"],
                default="Да",
                description="Монтаж шкафов, прокладка и разводка кабелей ТН в «Монтажных работах PAS».",
            ),
            ToolParam(key="code_works", title="Шифр ВР", type="text", description="1102796/2025/1-3-ВР"),
            ToolParam(
                key="code_dismantling", title="Шифр ВДР", type="text", description="1102796/2025/1-3-СС.ВДР"
            ),
            ToolParam(key="object", title="Подстанция", type="text", description="Для штампа и имён файлов"),
            ToolParam(key="date", title="Дата", type="date", auto="today"),
        ],
    )

    def prepare(self, files: dict[str, ToolFile]) -> Prepared[WorkData]:
        """Все СВС, расчёт количеств для формы."""
        rules, issues = load_rules()
        entries, stamp, main_issues = _read_svs(files["main"].path, MAIN_LABEL)
        issues += main_issues
        tn_file = files.get("tn")
        paths = (tn_file.paths or (tn_file.path,)) if tn_file else ()
        read = [(path, *_read_svs(path, path.name)) for path in paths]
        for _, _, _, found in read:
            issues += found
        if rules is None or has_errors(issues):
            return Prepared(issues)

        main, found = main_svs(entries, rules)
        issues += tag_file(found, MAIN_LABEL)
        tn: list[Svs] = []
        for path, tn_entries, _, _ in read:
            svs, found = tn_svs(tn_entries, path.name, rules)
            tn.append(svs)
            issues += tag_file(found, path.name)
        source = Source(main, tuple(sorted(tn, key=lambda svs: -svs.voltage)))
        calculated, found = calculate(source, rules)
        issues += source_issues(source) + found
        defaults = _defaults(stamp) | asdict(calculated)
        return Prepared(issues, WorkData(source, rules, stamp), defaults)

    def produce(
        self, data: WorkData, files: dict[str, ToolFile], out_dir: Path, params: Params
    ) -> list[Path]:
        """ВР и ВДР; демонтажа в СВС нет — только ВР, с предупреждением."""
        lists, issues = build(data.source, input_values(params), data.rules)
        name = " ".join(_QUOTES_RE.sub("", str(params["object"])).split())

        def write(
            kind: str, sections: Sequence[WorkSection], skipped: Sequence[Row], code: str, title: str
        ) -> Path:
            stamp = _stamp_values(data.stamp, params, str(params[code]))
            path = out_dir / safe_name(f"{name}_{kind}_COM.xlsx")
            write_form_book(
                path, [map_text(s, upper_patch) for s in build_book(sections, skipped, stamp, title)]
            )
            return path

        paths = [write("ВР", lists.works, lists.skipped, "code_works", WORKS_TITLE)]
        if lists.dismantling:
            paths.append(write("ВДР", lists.dismantling, [], "code_dismantling", DISMANTLING_TITLE))
        else:
            message = "В СВС нет раздела демонтажа: ведомость демонтажных работ не составлена."
            issues.append(Issue(severity=Severity.WARNING, code="wl.no_dismantling", message=message))
        return Outputs(paths, issues)


def _stamp_values(stamp: Mapping[str, float | str], params: Params, code: str) -> dict[str, object]:
    """Реквизиты для листа Stamp_Data: шифр, подстанция и дата — из формы, остальное — из СВС."""
    same = ("project", "developer", "checker", "approver", "stage", "organization", "city")
    values: dict[str, object] = {key: stamp.get(key, "") for key in same}
    return values | {
        "code": code,
        "object": params["object"],
        "date": params["date"],
        "chief": stamp.get("gip", ""),
    }
