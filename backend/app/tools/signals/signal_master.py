"""Инструмент «Мастер сигналов»: проверенные «Сигналы из SAS» → «ПС <Имя>. Мастер сигналов.xlsx» и, если
загружен образец листов, «ПС <Имя>. Листы EPLAN.emp».

Логика — domain/tools/signals/signal_master; здесь чтение книг и параметры формы.
"""

import re
from dataclasses import dataclass
from pathlib import Path

from app.core.errors import AppError
from app.core.filenames import safe_name
from app.core.form_book import map_text
from app.core.issues import Issue, Severity, tag_file
from app.domain.kj.text import upper_patch
from app.domain.tools.signals.signal_master import report
from app.domain.tools.signals.signal_master.cabinets import CabinetMap, cabinet_issues, read_cabinets
from app.domain.tools.signals.signal_master.cables import SECTIONS, lay_cables
from app.domain.tools.signals.signal_master.macro import Sample, SampleError, build_macro, read_sample
from app.domain.tools.signals.signal_master.plan import (
    Settings,
    SettingsError,
    build_plan,
    parse_modules,
    parse_page,
)
from app.domain.tools.signals.signal_master.source import Source, read_source
from app.infra.excel import write_form_book
from app.tools.base import Outputs, Params, Prepared, PreparedTool, ToolFile, ToolInfo, ToolInput, ToolParam
from app.tools.kj.input import open_xlsx

SIGNALS_LABEL, CABINETS_LABEL, SAMPLE_LABEL = "Сигналы из SAS", "Соответствие шкафов", "Образец листов EPLAN"
DENSE, WHOLE = "Подряд, без пропусков", "Не разрывать шкаф между листами"
_NAME_RE = re.compile(r"^ПС (.+?)\. Сигналы из SAS")


@dataclass(frozen=True)
class MasterData:
    """Проверенные сигналы, соответствие шкафов и образец листов EPLAN (None — листы не нужны)."""

    source: Source
    cabinets: CabinetMap
    sample: Sample | None = None


def _read_sample(path: Path) -> tuple[Sample | None, list[Issue]]:
    """Образец листов; не подходит — ошибка для пользователя."""
    try:
        return read_sample(path.read_bytes()), []
    except SampleError as exc:
        return None, [Issue(severity=Severity.ERROR, code="signal_master.emp_sample", message=str(exc))]


class SignalMasterTool(PreparedTool[MasterData]):
    """Проверенная таблица сигналов → раскладка по модулям DI-8113."""

    info = ToolInfo(
        id="signal-master",
        section="signals",
        accent="yellow",
        chain="Перенос сигналов в EPLAN",
        title="Мастер сигналов",
        summary="Раскладка проверенных сигналов по модулям DI-8113",
        icon="modules",
        description="Раскладывает проверенные сигналы старого проекта по модулям DI-8113 нового: 8 входов на "
        "лист, сигналы одного шкафа подряд, клеммы -X300, отводы питания -X1, кабели, резервы. Результат — "
        "таблица, а с образцом листов — ещё и готовые листы схем для вставки в EPLAN.",
        inputs=[
            ToolInput(
                key="signals",
                title=SIGNALS_LABEL,
                description="Книга из инструмента «Сигналы из SAS», проверенная вами: в раскладку идут "
                "строки с «ДА» в столбце «Переносить».",
                from_chain=True,
            ),
            ToolInput(
                key="cabinets",
                title=CABINETS_LABEL,
                description="Новые коды и названия полевых шкафов: «<ПС>. Соответствие шкафов» из «Нарезки "
                "книги обследования» или по шаблону. Подойдёт и «Наименование шкафов»: тогда меняются только "
                "названия. Без файла коды и названия — как в старом проекте.",
                optional=True,
                template="Соответствие шкафов. Шаблон.xlsx",
            ),
            ToolInput(
                key="sample",
                title=SAMPLE_LABEL,
                description="Макрос страниц .emp с готовыми листами дискретных входов DI-8113: первый лист с "
                "вводом питания и листы обоих байтов. В EPLAN: выделите листы, «Страница» → создать макрос "
                "страницы. По ним собираются новые листы; без файла результат — только таблица.",
                accept=[".emp"],
                optional=True,
            ),
        ],
        params=[
            ToolParam(key="substation", title="Название ПС", description="Без «ПС»: «Боран».", type="text"),
            ToolParam(
                key="page",
                title="Первый лист",
                description="Лист нового проекта, с которого начинаются дискретные входы; дальше — подряд.",
                type="text",
                default="=X00+W1/33",
            ),
            ToolParam(
                key="modules",
                title="Модули DI-8113",
                description="Свободные модули по порядку, через запятую. Клеммы -X300 считаются от 1.01 для "
                "стойки -A301, от 2.01 для -A302; другую первую клемму укажите после модуля: «-A302.7 2.17».",
                type="text",
                multiline=True,
                default="-A301.9, -A301.10, -A301.11",
            ),
            ToolParam(
                key="cable",
                title="Первый кабель",
                description="Номер первого нового кабеля, дальше по возрастанию, по кабелю на шкаф. "
                "Возьмите номер больше всех занятых в новом проекте.",
                type="text",
                default="=D00-W212",
            ),
            ToolParam(
                key="section",
                title="Сечение жил",
                description="Число жил подбирается само: занятые и 10 % запаса.",
                type="select",
                options=list(SECTIONS),
                default=SECTIONS[0],
                unit="мм²",
            ),
            ToolParam(
                key="power",
                title="Первая клемма -X1",
                description="С неё начинаются отводы питания W1.3+ к полевым шкафам.",
                default=1,
                min=1,
                max=999,
            ),
            ToolParam(
                key="layout",
                title="Раскладка",
                description="Второй вариант начинает шкаф с нового листа, если на текущем он не помещается; "
                "свободные места становятся резервом.",
                type="select",
                options=[DENSE, WHOLE],
                default=DENSE,
            ),
        ],
    )

    def prepare(self, files: dict[str, ToolFile]) -> Prepared[MasterData]:
        """Читает обе книги; ошибка — если это не «Сигналы из SAS» или нет ответа «ДА»/«НЕТ»."""
        path = files["signals"].path
        sheets, issues = open_xlsx(path)
        source = None
        if sheets is not None:
            source, source_issues = read_source(sheets)
            issues = issues + source_issues
        issues = tag_file(issues, SIGNALS_LABEL)
        cabinets: CabinetMap | None = CabinetMap()
        if mapping := files.get("cabinets"):
            sheets, mapping_issues = open_xlsx(mapping.path)
            cabinets = None
            if sheets is not None:
                cabinets, sheet_issues = read_cabinets(sheets)
                mapping_issues = mapping_issues + sheet_issues
            issues += tag_file(mapping_issues, CABINETS_LABEL)
        sample: Sample | None = None
        if sheets_file := files.get("sample"):
            sample, sample_issues = _read_sample(sheets_file.path)
            issues += tag_file(sample_issues, SAMPLE_LABEL)
        if source is None or cabinets is None:
            return Prepared(issues)
        issues += cabinet_issues(source.signals, cabinets)
        name = _NAME_RE.match(path.name)
        return Prepared(issues, MasterData(source, cabinets, sample), {"substation": name[1]} if name else {})

    def produce(
        self, data: MasterData, files: dict[str, ToolFile], out_dir: Path, params: Params
    ) -> list[Path]:
        """Книга «ПС <Имя>. Мастер сигналов.xlsx» и листы .emp, если есть образец; параметр не по формату или
        в образце не хватает листов — AppError."""
        try:
            cabinet, page = parse_page(str(params["page"]))
            modules = parse_modules(str(params["modules"]))
            settings = Settings(cabinet, page, modules, int(params["power"]), params["layout"] == WHOLE)
            plan = build_plan(data.source.signals, data.cabinets, settings)
            plan.slots = lay_cables(plan.slots, str(params["cable"]), str(params["section"]))
        except SettingsError as exc:
            raise AppError(str(exc)) from exc
        substation = str(params["substation"]).strip()
        path = out_dir / report.output_name(substation)
        book = report.build_book(data.source, data.cabinets, plan)
        write_form_book(path, [map_text(sheet, upper_patch) for sheet in book])
        if data.sample is None or not plan.slots:
            return Outputs([path], plan.issues)
        sheets = out_dir / safe_name(f"ПС {substation}. Листы EPLAN.emp")
        try:
            content, issues = build_macro(data.sample, plan.slots, sheets.stem)
        except SampleError as exc:
            raise AppError(str(exc)) from exc
        sheets.write_bytes(content)
        return Outputs([path, sheets], plan.issues + issues)
