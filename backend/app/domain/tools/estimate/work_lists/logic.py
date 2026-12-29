"""Сборка ведомости объёмов работ (ВР) и ведомости демонтажных работ (ВДР).

Из СВС проекта СС переносятся шкафы, наружная аппаратура, модули, кабели и труба, из СВС проектов ТН — всё.
Монтажные работы считаются по тем же СВС: calculate даёт числа для формы, инженер может их исправить.
"""

import re
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace

from app.core.issues import Issue
from app.domain.tools.estimate.work_lists.rules import Rules, Transfer
from app.domain.tools.estimate.work_lists.svs import Part, Row, Svs, warning
from app.domain.tools.kj.sks_scheme.journal import parse_length

PAS, DISMANTLING = "Монтажные работы PAS", "Демонтажные работы"
_LENGTH_RE = re.compile(r"(\d+(?:[.,]\d+)?)\s*м\b", re.IGNORECASE)  # «LMR-400-FR 7,62 м (25 ft)»
_BY_FORM = "Форма запуска"

type Quantity = float | str | None


@dataclass(frozen=True)
class Work:
    """Строка ведомости. source и comment — для листа сверки, attention — выделить жёлтым."""

    name: str
    unit: str
    quantity: Quantity
    source: str
    mark: str = ""
    note: str = ""
    comment: str = ""
    attention: bool = False


@dataclass(frozen=True)
class WorkSection:
    """Раздел ведомости: нумерация строк своя, с 1."""

    title: str
    works: list[Work]


@dataclass(frozen=True)
class Calculated:
    """Числа, посчитанные по СВС: ими заполняется форма."""

    desks: float
    tray: float
    cores: float
    patch: float
    tn_tray: float
    tn_cores: float


@dataclass(frozen=True)
class Inputs:
    """Значения формы: строительные числа, расчётные (после правки) и нужны ли сводные строки по ТН в PAS."""

    slabs_oru: float
    slabs_opu: float
    cover: float
    values: Calculated
    tn_summary: bool


@dataclass(frozen=True)
class Source:
    """СВС проекта СС и проектов ТН (от большего напряжения к меньшему)."""

    main: Svs
    tn: tuple[Svs, ...]


@dataclass(frozen=True)
class WorkLists:
    """Обе ведомости и строки СВС СС, которые в них не переносятся."""

    works: list[WorkSection]
    dismantling: list[WorkSection]
    skipped: list[Row]


def _total(rows: Sequence[Row], fits: Callable[[Row], bool]) -> float:
    """Сумма количеств подходящих строк."""
    return round(sum(row.amount for row in rows if fits(row)), 2)


def _in_pieces(row: Row) -> bool:
    """Патч-корд считается в штуках, остальные кабели — в метрах."""
    return row.unit.lower().startswith("шт")


def _core_ends(svs: Svs, rules: Rules) -> float:
    """Концы жил — по расходу маркировочной трубки: на каждый конец идёт одинаковая длина."""
    tube = _total(svs.part(Part.MATERIALS), lambda row: row.fits(rules.tube))
    return float(round(tube / rules.tube_per_core_end))


def _pipe(svs: Svs, rules: Rules) -> float:
    """Метры гибкой трубы."""
    return _total(svs.part(Part.MATERIALS), lambda row: row.fits(rules.pipe))


def calculate(source: Source, rules: Rules) -> tuple[Calculated, list[Issue]]:
    """Расчётные количества. По лоткам PAS — метры кабелей без тех, что затягиваются в трубу."""
    main, issues = source.main, []
    cables = main.part(Part.CABLES)
    metres = _total(cables, lambda row: not _in_pieces(row))
    pipe = _pipe(main, rules)
    if not pipe:
        message = (
            "В СВС проекта СС нет длины гибкой трубы: нет работы «Затягивание провода в трубу», а в кабель "
            "по лоткам вошли все метры."
        )
        issues.append(warning("wl.no_pipe", message))
    elif pipe > metres:
        message = "Гибкой трубы в СВС больше, чем кабеля: кабель по лоткам не посчитан, укажите его в форме."
        issues.append(warning("wl.long_pipe", message, f"труба {pipe:g} м, кабель {metres:g} м"))
    for svs in (main, *source.tn):
        if not _core_ends(svs, rules) and svs.part(Part.CABLES):
            message = "В СВС нет трубки LM-TU, по ней считаются жилы: укажите число жил в форме."
            issues.append(warning("wl.no_tube", message, svs.label))
    tn_cables = [row for svs in source.tn for row in svs.part(Part.CABLES)]
    return Calculated(
        desks=_total(main.part(Part.EQUIPMENT), lambda row: row.fits(rules.desks)),
        tray=round(max(metres - pipe, 0), 2),
        cores=_core_ends(main, rules),
        patch=_total(cables, _in_pieces),
        tn_tray=_total(tn_cables, lambda row: not _in_pieces(row)),
        tn_cores=sum(_core_ends(svs, rules) for svs in source.tn),
    ), issues


def _copied(row: Row, label: str) -> Work:
    """Строка СВС как есть; без количества или с текстом вместо него — жёлтая."""
    return Work(
        name=row.name,
        unit=row.unit,
        quantity=row.quantity,
        source=f"{label}, «{row.part.value}»",
        mark=row.mark,
        attention=not isinstance(row.quantity, float),
    )


def _rule_for(row: Row, rules: Rules) -> Transfer | None:
    """Правило переноса изделия; None — такого изделия в правилах нет."""
    return next((rule for rule in rules.transfer if row.fits(rule.match)), None)


def _equipment(source: Source, rules: Rules) -> tuple[list[Work], list[Work], list[Row], list[Issue]]:
    """Изделия СВС СС: до кабелей, после кабелей, не перенесённые. Незнакомое изделие переносится жёлтым."""
    before: list[Work] = []
    after: list[Work] = []
    skipped: list[Row] = []
    issues: list[Issue] = []
    for row in source.main.part(Part.EQUIPMENT, Part.OUTDOOR):
        work = _copied(row, source.main.label)
        if rules.cabinet.search(row.name):
            if source.tn and row.fits(rules.tn):
                skipped.append(row)
                message = "Шкаф ТН есть и в СВС проекта СС: в раздел PAS не вошёл, взят из СВС проекта ТН."
                issues.append(warning("wl.tn_cabinet", message, row.name))
            else:
                before.append(work)
            continue
        if any(row.fits(pattern) for pattern in rules.skip):
            skipped.append(row)
            continue
        rule = _rule_for(row, rules)
        if rule is None:
            message = (
                "Изделия нет в правилах: неизвестно, нужно ли оно в ведомости работ. Строка перенесена и "
                "выделена жёлтым, лишнюю удалите."
            )
            issues.append(warning("wl.unknown", message, row.name))
            before.append(replace(work, attention=True, comment="Нет в правилах"))
            continue
        if rule.with_mark and row.mark and row.mark not in row.name:
            work = replace(work, name=f"{row.name} {row.mark}")
        (after if rule.after_cables else before).append(work)
    return before, after, skipped, issues


def _coaxial(source: Source, rules: Rules) -> tuple[float, list[Issue]]:
    """Метры коаксиальных кабелей: длина — в наименовании, количество — в штуках."""
    total, issues = 0.0, []
    for row in source.main.part(Part.OUTDOOR):
        if not row.fits(rules.coaxial):
            continue
        found = _LENGTH_RE.search(row.name)
        length = parse_length(found[1]) if found else None
        if isinstance(length, int | float):
            total += length * row.amount
        else:
            message = "В наименовании коаксиального кабеля нет длины: в прокладку в трубе он не вошёл."
            issues.append(warning("wl.coaxial", message, row.name))
    return round(total, 2), issues


def _tn_cabinets(source: Source, rules: Rules) -> float:
    """Шкафы ТН: из СВС проектов ТН, а если их не загрузили — из СВС СС."""
    if source.tn:
        rows = [row for svs in source.tn for row in svs.part(Part.EQUIPMENT)]
        return _total(rows, lambda row: bool(rules.cabinet.search(row.name)))
    rows = source.main.part(Part.EQUIPMENT)
    return _total(rows, lambda row: bool(rules.cabinet.search(row.name)) and row.fits(rules.tn))


def _mounting(
    source: Source, inputs: Inputs, calculated: Calculated, rules: Rules
) -> tuple[list[Work], list[Issue]]:
    """Монтажные работы раздела PAS в порядке образца; работы с нулём не выводятся, о них предупреждение."""
    main, values = source.main, inputs.values
    coaxial, issues = _coaxial(source, rules)
    outdoor = main.part(Part.OUTDOOR)
    tn_cabinets = _tn_cabinets(source, rules)
    tn_from = "СВС ТН" if source.tn else main.label
    tube = "трубка LM-TU / 0,05 м на конец жилы"
    # Ключ работы, количество, посчитанное программой (None — не правится в форме), откуда
    lines: list[tuple[str, float, float | None, str]] = [
        ("slabs_oru", inputs.slabs_oru, None, _BY_FORM),
        ("desks", values.desks, calculated.desks, "СВС СС: мониторы + принтеры + клавиатуры"),
        ("tray", values.tray, calculated.tray, "СВС СС: кабели в метрах − гибкая труба"),
        ("pull", _pipe(main, rules), None, "СВС СС: длина гибкой трубы"),
        ("cores", values.cores, calculated.cores, f"СВС СС: {tube}"),
        ("patch", values.patch, calculated.patch, "СВС СС: патч-корды"),
        ("slabs_opu", inputs.slabs_opu, None, _BY_FORM),
        ("tn_cabinets", tn_cabinets, None, f"{tn_from}: шкафы ТН"),
        ("tn_tray", values.tn_tray, calculated.tn_tray, "СВС ТН: кабели в метрах"),
        ("tn_cores", values.tn_cores, calculated.tn_cores, f"СВС ТН: {tube}"),
        ("siren_mount", _total(outdoor, lambda r: r.fits(rules.siren_mount)), None, "СВС СС: набор сирены"),
        ("coaxial", coaxial, None, "СВС СС: длины коаксиальных кабелей из наименований"),
        ("other_mounts", _total(outdoor, lambda r: r.fits(rules.other_mounts)), None, "СВС СС: крепления"),
    ]
    works: list[Work] = []
    for key, quantity, counted, origin in lines:
        if key.startswith("tn_") and not (inputs.tn_summary and tn_cabinets + values.tn_tray):
            continue
        name = rules.works[key]
        if not quantity:
            if key not in ("slabs_oru", "slabs_opu", "pull"):  # о них — свои предупреждения
                title = f"{name.name} ({name.note})" if name.note else name.name
                message = "Количество работы — 0: в ведомость она не вошла."
                issues.append(warning("wl.zero", message, title))
            continue
        changed = counted is not None and quantity != counted
        comment = f"Изменено в форме, по расчёту {counted:g}" if changed else ""
        works.append(Work(name.name, name.unit, quantity, origin, note=name.note, comment=comment))
    return works, issues


def _civil_dismantling(inputs: Inputs, rules: Rules) -> list[Work]:
    """Строительные работы раздела «Демонтажные работы»: крышка лотка и плиты каналов."""
    lines = (
        ("cover_off", inputs.cover),
        ("cover_on", inputs.cover),
        ("slabs_oru_off", inputs.slabs_oru),
        ("slabs_opu_off", inputs.slabs_opu),
    )
    return [
        Work(rules.works[key].name, rules.works[key].unit, value, _BY_FORM, note=rules.works[key].note)
        for key, value in lines
        if value
    ]


def _civil_issues(inputs: Inputs) -> list[Issue]:
    """Строительные числа, которые не указаны: их работ в ведомости нет."""
    titles = (
        ("Плиты канала ОРУ", inputs.slabs_oru),
        ("Плиты канала ОПУ", inputs.slabs_opu),
        ("Крышка лотка ПХВ", inputs.cover),
    )
    message = "Количество не указано в форме: монтажа и демонтажа в ведомости нет."
    return [warning("wl.no_civil", message, title) for title, value in titles if not value]


def _tn_sections(svs: Svs) -> list[WorkSection]:
    """Разделы одного проекта ТН: оборудование с кабелями и расходные материалы — без отбора."""
    parts = (
        (
            f"Монтажные работы {svs.label} (оборудование и кабели)",
            (Part.EQUIPMENT, Part.OUTDOOR, Part.CABLES),
        ),
        (f"Расходные материалы {svs.label}", (Part.MATERIALS,)),
    )
    sections = [
        WorkSection(title, [_copied(r, svs.label) for r in svs.part(*kinds)]) for title, kinds in parts
    ]
    return [section for section in sections if section.works]


def _dismantled(svs: Svs) -> list[Work]:
    """Демонтаж одного проекта."""
    return [_copied(row, svs.label) for row in svs.part(Part.DISMANTLED)]


def source_issues(source: Source) -> list[Issue]:
    """Предупреждения о составе файлов ТН: их нет или два — об одном напряжении."""
    if not source.tn:
        message = "СВС проектов ТН не загружены: разделов ТН в ведомости не будет."
        return [warning("wl.no_tn", message)]
    message = "Несколько СВС ТН одного напряжения: проверьте, не загружен ли один проект дважды."
    counts = Counter(svs.label for svs in source.tn)
    return [warning("wl.same_tn", message, label) for label, count in counts.items() if count > 1]


def build(source: Source, inputs: Inputs, rules: Rules) -> tuple[WorkLists, list[Issue]]:
    """Обе ведомости. В ВДР — только демонтаж из СВС, без плит и крышек."""
    main = source.main
    calculated, _ = calculate(source, rules)
    before, after, skipped, issues = _equipment(source, rules)
    cables = [_copied(row, main.label) for row in main.part(Part.CABLES)]
    materials = main.part(Part.MATERIALS)
    pipes = [_copied(row, main.label) for row in materials if row.fits(rules.pipe)]
    skipped += [row for row in materials if not row.fits(rules.pipe)]
    mounting, mounting_issues = _mounting(source, inputs, calculated, rules)
    issues += mounting_issues + _civil_issues(inputs)

    dismantled = [work for svs in (main, *source.tn) for work in _dismantled(svs)]
    works = [
        WorkSection(PAS, [*before, *cables, *pipes, *after, *mounting]),
        *(section for svs in source.tn for section in _tn_sections(svs)),
        WorkSection(DISMANTLING, [*dismantled, *_civil_dismantling(inputs, rules)]),
    ]
    dismantling = [
        WorkSection(f"{DISMANTLING} {'PAS' if svs is main else svs.label}", _dismantled(svs))
        for svs in (main, *source.tn)
    ]
    if skipped:
        message = (
            "Позиции СВС проекта СС в ведомость работ не переносятся (мелкая периферия, крепления, "
            "расходные материалы). Полный список — на листе «QA_Сверка»."
        )
        issues += [warning("wl.skipped", message, row.mark or row.name) for row in skipped]
    return WorkLists(
        [section for section in works if section.works],
        [section for section in dismantling if section.works],
        skipped,
    ), issues


def input_values(params: Mapping[str, object]) -> Inputs:
    """Значения формы → Inputs."""

    def number(key: str) -> float:
        return round(float(str(params[key])), 2)

    values = Calculated(**{key: number(key) for key in Calculated.__dataclass_fields__})
    return Inputs(
        number("slabs_oru"), number("slabs_opu"), number("cover"), values, params["tn_summary"] == "Да"
    )
