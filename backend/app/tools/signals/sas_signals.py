"""Инструмент «Сигналы из SAS»: PDF старого проекта SICAM SAS → «ПС <Имя>. Сигналы из SAS.xlsx».

Логика — domain/tools/signals/sas_signals; здесь чтение PDF и запись книги.
"""

from pathlib import Path

from app.core.form_book import map_text
from app.core.issues import Issue, Severity
from app.domain.kj.text import upper_patch
from app.domain.tools.kj.dismantling.page import Line, Text, build_page
from app.domain.tools.signals.sas_signals import report
from app.domain.tools.signals.sas_signals.extract import SignalProject, extract, is_broken
from app.domain.tools.signals.sas_signals.model import SignalPage
from app.domain.tools.signals.sas_signals.transfer import (
    DEFAULT_CABINETS,
    DEFAULT_STOP_WORDS,
    mark_by_form,
    suggest_cabinets,
)
from app.domain.tools.signals.sas_signals.wires import Circle, Wire
from app.infra.excel import write_form_book
from app.infra.pdf import PdfReadError, PdfStringPage, read_pdf_strings
from app.tools.base import Outputs, Params, Prepared, PreparedTool, ToolFile, ToolInfo, ToolInput, ToolParam


def _error(code: str, message: str) -> Issue:
    """Ошибка уровня файла."""
    return Issue(severity=Severity.ERROR, code=code, message=message)


def signal_page(page: PdfStringPage) -> SignalPage:
    """Лист PDF в виде, который понимает разбор."""
    return SignalPage(
        build_page(
            page.number,
            page.width,
            page.height,
            [Text(s.text, s.x0, s.x1, s.top, s.bottom, s.vertical) for s in page.strings],
            [Line(n.x0, n.x1, n.top, n.bottom, bool(n.dash)) for n in page.lines],
        ),
        [Circle(c.x, c.y, c.radius) for c in page.circles],
        [Wire(s.a, s.b) for s in page.slants],
    )


class SasSignalsTool(PreparedTool[SignalProject]):
    """PDF SAS → таблица дискретных входов для проверки."""

    info = ToolInfo(
        id="sas-signals",
        section="signals",
        accent="yellow",
        chain="Перенос сигналов в EPLAN",
        editable=True,
        title="Сигналы из SAS",
        summary="Дискретные входы старого проекта в таблицу для проверки",
        icon="signals",
        description="Собирает дискретные входы старого проекта SICAM SAS: название сигнала, полевой шкаф, "
        "клемма, провод, реле и вход контроллера. Строки, которые нужно проверить по схеме, — жёлтые, "
        "с причиной. Проверенная таблица — вход для «Мастера сигналов»: туда идут строки с «ДА» в столбце "
        "«Переносить». Выходы и аналоговые сигналы не переносятся.",
        inputs=[
            ToolInput(
                key="pdf",
                title="Проект SICAM SAS",
                description="PDF старого проекта, выгруженный из EPLAN (не скан), целиком.",
                accept=[".pdf"],
            )
        ],
        params=[
            ToolParam(
                key="substation",
                title="Название ПС",
                description="Без «ПС»: «Боран». Подставляется из штампа PDF — проверьте написание.",
                type="text",
            ),
            ToolParam(
                key="stop_words",
                title="Стоп-слова",
                description="Внутренние сигналы старого SAS: если такое слово или фраза есть в названии, в "
                "столбце «Переносить» будет «НЕТ». Через запятую, регистр не важен. Номера приборов "
                "(A611, U101) — с ПС Боран: на другой ПС замените их. Поле можно очистить.",
                type="text",
                multiline=True,
                required=False,
                default=DEFAULT_STOP_WORDS,
            ),
            ToolParam(
                key="cabinets",
                title="Шкафы без переноса",
                description="Коды шкафов или их части через запятую: сигналы из них получат «НЕТ» в столбце "
                "«Переносить». Шкафы старых контроллеров («=D00+W1») подставляются из PDF: их сигналы "
                "внутренние. «+S0_VT» — шкафы ТН на ОРУ: ТН управляются из нового шкафа ТН, а не из "
                "центрального; «=D00+W3» демонтируется или на консервации. Поле можно очистить.",
                type="text",
                required=False,
                default=DEFAULT_CABINETS,
            ),
        ],
    )

    def prepare(self, files: dict[str, ToolFile]) -> Prepared[SignalProject]:
        """Разбор PDF; ошибка — если файл не PDF, скан или в нём нет ни одного листа дискретных входов."""
        path = files["pdf"].path
        if path.suffix.lower() != ".pdf":
            return Prepared([_error("file.format", f"Файл «{path.name}» не в формате PDF.")])
        try:
            pages = read_pdf_strings(path)
        except PdfReadError:
            message = (
                f"Не удалось открыть «{path.name}» как PDF. Проверьте, что файл не повреждён "
                "и не защищён паролем."
            )
            return Prepared([_error("file.unreadable", message)])
        if not any(p.strings for p in pages):
            message = f"В «{path.name}» нет текстового слоя (скан). Нужен PDF, выгруженный из EPLAN."
            return Prepared([_error("file.scan", message)])
        project = extract([signal_page(p) for p in pages])
        if not project.channels:
            message = (
                f"В «{path.name}» не найдено ни одного листа дискретных входов (контроллеры 6MD10xx или "
                "DI-xxxx). Проверьте, тот ли это проект и читается ли в PDF текст: его должно быть можно "
                "выделить и скопировать."
            )
            return Prepared([_error("sas_signals.no_inputs", message)])
        if is_broken(project):
            message = (
                f"В «{path.name}» не читаются русские надписи (испорчен шрифт), названий сигналов не "
                "узнать. Выгрузите PDF из EPLAN заново."
            )
            return Prepared([_error("sas_signals.broken_text", message)])
        defaults: Params = {"cabinets": suggest_cabinets(project.channels)}
        if project.substation:
            defaults["substation"] = project.substation
        return Prepared(report.issues(project), project, defaults)

    def produce(
        self, data: SignalProject, files: dict[str, ToolFile], out_dir: Path, params: Params
    ) -> list[Path]:
        """Книга «ПС <Имя>. Сигналы из SAS.xlsx»; отобранное по полям формы — в предупреждениях результата."""
        stop_words = str(params.get("stop_words", DEFAULT_STOP_WORDS))
        mark_by_form(data.channels, stop_words, str(params.get("cabinets", DEFAULT_CABINETS)))
        substation = str(params.get("substation") or data.substation or "").strip() or "Без названия"
        path = out_dir / report.output_name(substation)
        write_form_book(path, [map_text(sheet, upper_patch) for sheet in report.build_book(data)])
        return Outputs([path], report.form_issues(data))
