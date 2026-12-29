"""Инструмент «Раскладка затрат»: связка логики domain/tools/estimate/cost_breakdown с чтением смет и отчётом.

Лист повторяет раскладку заказчика (Жезказган, лист «Общ»): те же столбцы и подписи, «Наименование работ»
в объединённых B:D, формулы Excel в каждой расчётной ячейке. Строка — локальная смета. ПНР — как у сметчиков
Кызылорды: столбец на каждый расчёт ПНР («ПНР РЗА, тенге») и «ИТОГО СМР+ПНР, тенге» справа от «Итого СМР».
"""

from pathlib import Path

from app.core.issues import Issue, Severity
from app.domain.tools.estimate.cost_breakdown import logic
from app.domain.tools.estimate.cost_breakdown.estimate import Workbook
from app.domain.tools.estimate.cost_breakdown.logic import LineKind
from app.infra.excel import Formula, ReportCell, WorkbookReadError, read_workbook, write_report
from app.tools.base import Params, Prepared, PreparedTool, ToolFile, ToolInfo, ToolInput, ToolParam

_FORMATS = (".xls", ".xlsx")
_FIRST_ROW = 3  # строка Excel первой сметы: 1 — наименование стройки, 2 — шапка
_LABEL = (1, 3)  # «Наименование работ» — B:D
_MONEY_START = 4  # E
_WIDTHS = {
    logic.CUSTOMER: 17,
    logic.EQUIPMENT: 13.3,
    logic.MATERIALS: 12.6,
    logic.LABOR: 13.1,
    logic.WAGES: 17.6,
    logic.MACHINIST: 13.1,
    logic.MACHINES: 13.6,
    logic.TRANSPORT: 12.7,
}
_TOTAL_WIDTH = 17.9
_PNR_WIDTH = 15
_EQUIPMENT_COLUMNS = (logic.CUSTOMER, logic.EQUIPMENT)


def _read(path: Path) -> tuple[Workbook | None, list[Issue]]:
    """Все листы файла смет; не Excel или не читается — ошибка с именем файла."""

    def error(code: str, message: str) -> list[Issue]:
        return [Issue(severity=Severity.ERROR, code=code, message=message, file=path.name)]

    if path.suffix.lower() not in _FORMATS:
        return None, error(
            "file.format", f"Файл «{path.name}» не книга Excel. Загрузите сметы в формате .xls или .xlsx."
        )
    try:
        return Workbook(path.name, read_workbook(path)), []
    except WorkbookReadError:
        return None, error(
            "file.unreadable",
            f"Не удалось открыть «{path.name}» как книгу Excel. Проверьте, что файл не повреждён "
            "и не защищён паролем.",
        )


def _letter(col: int) -> str:
    """Буква столбца Excel по индексу с 0 (столбцов в раскладке меньше 26)."""
    return chr(ord("A") + col)


def _percent(rate: float) -> str:
    """Множитель как процент для формулы: 0.05 → «5%», 0.084 → «8.4%»."""
    return f"{rate * 100:.10g}%"


def _factor(rate: float) -> str:
    """Множитель для формулы с точкой: 1.052706199."""
    return f"{rate:.10g}"


class _Sheet:
    """Строки листа раскладки с формулами: строки смет, затем итоговый расчёт.

    Столбцы: №, наименование (B:D), затраты, «Итого СМР», затем (если есть расчёты ПНР) столбец на каждый
    расчёт и «ИТОГО СМР+ПНР». Помнит номера строк Excel итогов, на которые ссылаются следующие строки.
    """

    def __init__(self, breakdown: logic.Breakdown, columns: list[str]) -> None:
        """columns — столбцы затрат, которые выводятся (без пустых «оборудование Заказчика»)."""
        self.breakdown = breakdown
        self.columns = columns
        self.col = {key: _letter(_MONEY_START + n) for n, key in enumerate(columns)}
        self.first, self.last = self.col[columns[0]], self.col[columns[-1]]
        self.total_col = _letter(_MONEY_START + len(columns))
        pnr = breakdown.commissioning
        self.pnr_cols = [_letter(_MONEY_START + len(columns) + 1 + n) for n in range(len(pnr))]
        self.rows: list[list[ReportCell]] = []
        self.marks: dict[LineKind, int] = {}

    @property
    def width(self) -> int:
        """Число столбцов листа."""
        return _MONEY_START + len(self.columns) + 1 + (len(self.pnr_cols) + 1 if self.pnr_cols else 0)

    @property
    def row(self) -> int:
        """Номер строки Excel, которая добавится следующей."""
        return _FIRST_ROW + len(self.rows)

    def _add(self, number: int | None, label: str, cells: dict[str, ReportCell], total: float) -> None:
        """Строка: № п/п, наименование (B:D), затраты по столбцам и «Итого СМР» = сумма строки."""
        r = self.row
        row: list[ReportCell] = [number, label, None, None]
        row += [cells.get(key) for key in self.columns]
        row.append(Formula(f"=SUM({self.first}{r}:{self.last}{r})", total))
        row += [None] * (self.width - len(row))
        self.rows.append(row)

    def _set_pnr(self, r: int, values: list[ReportCell], smr_total: float, pnr_total: float) -> None:
        """Ячейки ПНР строки r и «ИТОГО СМР+ПНР» = «Итого СМР» + все ПНР."""
        row = self.rows[r - _FIRST_ROW]
        start = _MONEY_START + len(self.columns) + 1
        row[start : start + len(values)] = values
        parts = "+".join(f"{c}{r}" for c in (self.total_col, *self.pnr_cols))
        row[-1] = Formula(f"={parts}", smr_total + pnr_total)

    def estimates(self) -> None:
        """Строки смет: числа из сметы; «Затраты на труд» — формулой «ЗТР − оплата труда», как у заказчика."""
        for n, item in enumerate(self.breakdown.rows, start=1):
            costs, labor = item.costs, item.estimate.labor
            cells: dict[str, ReportCell] = {key: costs[key] or None for key in self.columns}
            if labor:
                cells[logic.LABOR] = Formula(
                    f"={labor:.10g}-{self.col[logic.WAGES]}{self.row}", costs[logic.LABOR]
                )
            self._add(n, item.estimate.name, cells, logic.total(costs))

    def summary(self) -> None:
        """Итоговый расчёт: каждая ячейка — формула от строк выше. ПНР (в текущих ценах, без НДС) ставятся
        в последний итог перед НДС, затем НДС и «ВСЕГО с НДС» считаются и по ним."""
        last_estimate = self.row - 1
        current = 0  # строка последнего итога, к которому применяется НДС
        amounts = [calc.amount for calc in self.breakdown.commissioning]
        vat_rate = 0.0
        for line in self.breakdown.lines:
            r, kind, values = self.row, line.kind, line.costs
            cells: dict[str, ReportCell] = {}
            for key, c in self.col.items():
                smr, equipment = key in logic.SMR, key in _EQUIPMENT_COLUMNS
                mark = self.marks.get
                expr: str | None = None
                match kind:
                    case LineKind.SUM_ROWS:
                        expr = f"=SUM({c}{_FIRST_ROW}:{c}{last_estimate})"
                    case LineKind.OVERHEAD:
                        base = f"{c}{mark(LineKind.SUM_ROWS)}"
                        expr = f"={base}*{_factor(line.rate)}" if smr else f"={base}"
                    case LineKind.PROFIT if smr:
                        expr = f"={c}{mark(LineKind.OVERHEAD)}*{_percent(line.rate)}"
                    case LineKind.CONTINGENCY if smr or equipment:
                        expr = f"={c}{mark(LineKind.OVERHEAD)}*{_percent(line.rate)}"
                    case LineKind.SUM_CHARGES:
                        expr = f"=SUM({c}{mark(LineKind.OVERHEAD)}:{c}{r - 1})"
                    case LineKind.INDEX:
                        expr = f"={c}{mark(LineKind.SUM_CHARGES)}*{_factor(line.rate)}"
                    case LineKind.REFUND if key == logic.CUSTOMER:
                        expr = f"=-{c}{mark(LineKind.SUM_ROWS)}"
                    case LineKind.SUM_REFUND:
                        expr = f"={c}{mark(LineKind.INDEX)}+{c}{mark(LineKind.REFUND)}"
                    case LineKind.VAT:
                        expr = f"={c}{current}*{_percent(line.rate)}"
                    case LineKind.GRAND:
                        expr = f"=SUM({c}{current}:{c}{r - 1})"
                if expr is not None:
                    cells[key] = Formula(expr, values[key])
            self._add(None, line.title, cells, logic.total(values))
            self.marks[kind] = r
            if kind in (LineKind.INDEX, LineKind.SUM_REFUND):
                current = r
            if not self.pnr_cols:
                continue
            if kind is LineKind.VAT:
                vat_rate = line.rate
                smr_current = logic.total(self.breakdown.lines[current - last_estimate - 1].costs)
                self._set_pnr(current, list(amounts), smr_current, sum(amounts))
                vat = [
                    Formula(f"={c}{current}*{_percent(vat_rate)}", a * vat_rate)
                    for c, a in zip(self.pnr_cols, amounts, strict=True)
                ]
                self._set_pnr(r, list(vat), logic.total(values), sum(amounts) * vat_rate)
            elif kind is LineKind.GRAND:
                grand = [
                    Formula(f"=SUM({c}{current}:{c}{r - 1})", a * (1 + vat_rate))
                    for c, a in zip(self.pnr_cols, amounts, strict=True)
                ]
                self._set_pnr(r, list(grand), logic.total(values), sum(amounts) * (1 + vat_rate))


class CostBreakdownTool(PreparedTool[logic.Collected]):
    """Локальные сметы (Форма 4) и расчёты ПНР (Форма 1ПН) → «ПС <объект>. Раскладка затрат.xlsx»
    в оформлении заказчика."""

    info = ToolInfo(
        id="cost-breakdown",
        title="Раскладка затрат",
        summary="Затраты по локальным сметам и итоговый расчёт с НДС",
        icon="calculator",
        description="Затраты по локальным сметам: оборудование, материалы, труд, машины, транспорт; "
        "затем общеплощадочные, сметная прибыль, непредвиденные, индекс, ПНР из сметного расчёта и НДС.",
        section="estimate",
        inputs=[
            ToolInput(
                key="estimates",
                title="Локальные сметы",
                description="Выгрузка из АВС по Форме 4: файлы смет или один общий файл со всеми "
                "сметами (ведомости ресурсов в них нужны для оборудования Заказчика), и сметные "
                "расчёты стоимости ПНР по Форме 1ПН.",
                accept=list(_FORMATS),
                multiple=True,
            )
        ],
        params=[
            ToolParam(
                key="site_overhead",
                title="Общеплощадочные затраты",
                description="Только на СМР, на оборудование не начисляются. Норма из ССР (глава 8).",
                min=0,
                max=100,
                step=0.1,
                unit="%",
            ),
            ToolParam(key="profit", title="Сметная прибыль", default=5, min=0, max=100, step=0.1, unit="%"),
            ToolParam(
                key="contingency",
                title="Непредвиденные затраты",
                default=3,
                min=0,
                max=100,
                step=0.1,
                unit="%",
            ),
            ToolParam(
                key="index",
                title="Индекс пересчёта в текущие цены",
                description="Ко всей сумме, например 1,052706199.",
                default=1,
                min=0.01,
                step=0.001,
            ),
            ToolParam(key="vat", title="НДС", default=16, min=0, max=100, step=1, unit="%"),
        ],
    )

    def prepare(self, files: dict[str, ToolFile]) -> Prepared[logic.Collected]:
        """Читает все загруженные файлы и собирает из них локальные сметы и расчёты ПНР."""
        books: list[Workbook] = []
        issues: list[Issue] = []
        for path in files["estimates"].paths:
            book, read_issues = _read(path)
            issues.extend(read_issues)
            if book is not None:
                books.append(book)
        collected, collect_issues = logic.collect(books)
        issues.extend(collect_issues)
        return Prepared(issues, collected if collected.estimates else None)

    def produce(
        self, data: logic.Collected, files: dict[str, ToolFile], out_dir: Path, params: Params
    ) -> list[Path]:
        """Один xlsx: строка на смету, ниже итоговый расчёт формулами. Столбец «Стоимость оборудования
        Заказчика» выводится, только если такое оборудование есть."""
        breakdown = logic.build(
            data,
            logic.BreakdownParams(
                site_overhead=float(params["site_overhead"]),
                profit=float(params["profit"]),
                contingency=float(params["contingency"]),
                index=float(params["index"]),
                vat=float(params["vat"]),
            ),
        )
        columns = [
            key
            for key in logic.COLUMNS
            if key != logic.CUSTOMER or any(line.costs[key] for line in breakdown.lines)
        ]
        sheet = _Sheet(breakdown, columns)
        sheet.estimates()
        sheet.summary()

        path = out_dir / logic.output_name(breakdown.construction)
        write_report(
            path,
            sheet="Общ",
            title=breakdown.construction,
            headers=[
                logic.NUMBER_TITLE,
                logic.NAME_TITLE,
                "",
                "",
                *(logic.COLUMN_TITLES[key] for key in columns),
                logic.TOTAL_TITLE,
                *(calc.title for calc in breakdown.commissioning),
                *([logic.GRAND_TOTAL_TITLE] if breakdown.commissioning else []),
            ],
            rows=sheet.rows,
            widths=[
                8.43,
                8.43,
                8.43,
                25.9,
                *(_WIDTHS[key] for key in columns),
                _TOTAL_WIDTH,
                *([_PNR_WIDTH] * len(breakdown.commissioning)),
                *([_TOTAL_WIDTH] if breakdown.commissioning else []),
            ],
            label_columns=_LABEL,
        )
        return [path]
