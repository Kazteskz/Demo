"""Отчёт проверки (ТЗ, п. 7.2): сводка с балансом, шкафы без описания, автоисправления, нераспределённые
внутришкафные и короткие кабели. Здесь — только содержимое листов; запись в xlsx — в инструменте."""

from collections.abc import Sequence
from dataclasses import dataclass

from app.domain.tools.kj.sks_scheme.links import Analysis, autofixes, natural_key

OUTPUT_NAME = "Отчет_проверки.xlsx"


@dataclass(frozen=True)
class ReportSheet:
    """Лист отчёта: имя, шапка, строки, ширины столбцов и строки жирным (итоги)."""

    sheet: str
    headers: Sequence[str]
    rows: Sequence[Sequence[str | int]]
    widths: Sequence[int]
    bold_rows: Sequence[int] = ()


def _summary(analysis: Analysis) -> ReportSheet:
    """Сводка: кабели КЖ → не на схемах → по схемам; последняя строка — сходится ли баланс."""
    rows: list[tuple[str, int | str]] = [
        ("Кабелей в КЖ", analysis.total),
        ("Из них вновь прокладываемых (со «*»)", analysis.total - analysis.existing),
        ("Из них существующих (без «*», на схемах — пунктиром)", analysis.existing),
        ("Демонтируемые, по примечанию (не выводятся)", len(analysis.dismantled)),
        ("Без шкафа в «Откуда» или «Куда» (не выводятся)", len(analysis.no_endpoint)),
        ("Внутри одного шкафа (не выводятся)", len(analysis.intra)),
        ("Короткие, между разными шкафами (не выводятся)", len(analysis.short)),
    ]
    rows += [
        (f"Схема «{s.name}»: кабелей / связей / шкафов", f"{sum(len(b.cables) for b in s.bundles)} / "
         f"{len(s.bundles)} / {len(s.nodes)}")
        for s in analysis.schemes
    ]  # fmt: skip
    hidden = (analysis.dismantled, analysis.no_endpoint, analysis.intra, analysis.short)
    counted = sum(len(cables) for cables in hidden) + analysis.on_schemes()
    balance = (
        "сходится" if counted == analysis.total else f"НЕ сходится: учтено {counted} из {analysis.total}"
    )
    rows += [
        ("Шкафов на схемах", len(analysis.nodes)),
        ("Из них нет в справочнике", sum(1 for n in analysis.nodes.values() if n.match is None)),
        ("Баланс кабелей", balance),
    ]
    return ReportSheet("Сводка", ("Показатель", "Значение"), rows, (60, 24), bold_rows=(len(rows) - 1,))


def _length(value: float | None) -> str:
    """Длина для отчёта: «1,5», «2»."""
    if value is None:
        return ""
    return (str(int(value)) if value.is_integer() else str(value)).replace(".", ",")


def build_report(analysis: Analysis) -> list[ReportSheet]:
    """Листы отчёта проверки."""
    nodes = analysis.nodes
    scheme_names = {k: [s.name for s in analysis.schemes if k in s.nodes] for k in nodes}
    unknown = sorted((n for n in nodes.values() if n.match is None), key=lambda n: natural_key(n.code))
    return [
        _summary(analysis),
        ReportSheet(
            "Шкафы без описания",
            ("Код шкафа", "Схемы"),
            [(n.code, ", ".join(scheme_names[n.key])) for n in unknown],
            (28, 50),
        ),
        ReportSheet(
            "Автоисправления",
            ("Код в КЖ", "Запись справочника", "Что сделано"),
            autofixes(analysis),
            (24, 44, 50),
        ),
        ReportSheet(
            "Нераспределенные",
            ("Номер кабеля", "Тип кабеля", "Жильность", "Откуда", "Куда"),
            [(c.number, c.brand, c.cores, c.source, c.target) for c in analysis.unassigned],
            (20, 28, 14, 24, 24),
        ),
        ReportSheet(
            "Внутри шкафа",
            ("Номер кабеля", "Шкаф", "Откуда", "Куда"),
            [(c.number, code, c.source, c.target) for c, code in analysis.intra],
            (20, 20, 26, 26),
        ),
        ReportSheet(
            "Короткие",
            ("Номер кабеля", "Длина (м)", "Откуда", "Куда"),
            [(c.number, _length(c.length), c.source, c.target) for c in analysis.short],
            (20, 12, 26, 26),
        ),
        ReportSheet(
            "Демонтируемые",
            ("Номер кабеля", "Откуда", "Куда", "Примечание"),
            [(c.number, c.source, c.target, c.note) for c in analysis.dismantled],
            (20, 26, 26, 40),
        ),
        ReportSheet(
            "Номер и примечание",
            ("Номер кабеля", "Примечание"),
            [(c.number, c.note) for c in analysis.status_mismatch],
            (20, 50),
        ),
    ]
