"""Сборка задания сметчику: пять разделов спецификации из прочитанного проекта и Словаря.

Наименования, марки и коды — из Словаря; строка проекта, которой в нём нет, выводится как в проекте, без кода
и жёлтой. Коды не подбираются и не стираются, только сверяются с группами АГСК-3 (agsk.py).
"""

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, replace

from app.core.issues import Issue
from app.domain.tools.estimate.smeta_task.cables import (
    CompareRow,
    Item,
    compare,
    compare_form,
    dismantled_items,
    select_new,
    warning,
)
from app.domain.tools.estimate.smeta_task.rules import EquipmentRule, Rules
from app.domain.tools.estimate.smeta_task.sheets import Project, RawItem, is_cabinet
from app.domain.tools.kj.ks_materials import norms
from app.domain.tools.kj.ks_materials.dictionary import Dictionary, Material, match_key
from app.domain.tools.kj.ks_materials.logic import (
    SpecLine,
    check_cable_list,
    fixed_lines,
    make_cable,
    material_lines,
    product_lines,
)
from app.domain.tools.kj.sks_scheme.journal import JournalCable

KIND_CC, KIND_TN = "СС", "ТН"
_NO_MAKER = {"NN", "-"}
_BY_OFFER = "СОГЛАСНО КП"  # «Наименование» слаботочных кабелей в Словаре: для сметы бесполезно
_PIPE = norms.FIXED_LINES[-1][0]
_KAB = "Перечень кабелей =KAB"


@dataclass(frozen=True)
class Task:
    """Разделы задания (заголовки — section_titles) и сверка кабелей."""

    equipment: list[Item]
    outdoor: list[Item]
    cables: list[Item]
    materials: list[Item]
    dismantled: list[Item]
    compared: list[CompareRow]
    com_sheet: str
    project_stamp: dict[str, str]


def _raw_item(raw: RawItem, source: str) -> Item:
    """Строка проекта без записи в Словаре: как есть и с пометкой."""
    maker = "" if raw.maker in _NO_MAKER else raw.maker
    origin = " | ".join(dict.fromkeys(part for part in (raw.name, raw.type, raw.order) if part))
    return Item(
        raw.name,
        raw.type,
        "",
        maker,
        "шт.",
        raw.quantity,
        f"{source}, стр. {raw.page}",
        origin,
        attention=True,
    )


def _by_mark(raw: RawItem, dictionary: Dictionary) -> Material | None:
    """Материал, чья «Марка» — тип или номер заказа из проекта, без учёта пробелов («5ST3010» = «5ST3 010»).

    Подходит несколько — None: наугад не выбираем.
    """
    for text in (raw.type, raw.order):
        key = match_key(text).replace(" ", "")
        found = [m for mark, m in dictionary.materials.items() if key and mark.replace(" ", "") == key]
        if len(found) == 1:
            return found[0]
    return None


def _replaced(raw: RawItem, origin: str, rule: EquipmentRule, material: Material) -> str:
    """Значение предупреждения, если правило подставило из Словаря другое изделие; пусто — то же самое."""
    if rule.expect is None or rule.expect.search(origin):
        return ""
    if rule.given is None:
        return f"в проекте {raw.type}, в Словаре {material.mark}"
    return f"в проекте {raw.name}, в Словаре {material.name}" if rule.given.search(material.name) else ""


def _equipment_item(
    raw: RawItem, source: str, dictionary: Dictionary, rules: Rules
) -> tuple[Item, list[Issue]]:
    """Изделие проекта с наименованием и кодом из Словаря: сначала по марке из проекта, затем по правилам."""
    item = _raw_item(raw, source)
    if exact := _by_mark(raw, dictionary):
        return replace(item, name=exact.name, mark=exact.mark, code=exact.code, attention=False), []
    rule = next((r for r in rules.equipment if r.match.search(item.origin)), None)
    material = dictionary.materials.get(match_key(rule.mark)) if rule else None
    if rule is None or material is None:
        message = (
            "Изделия нет в Словаре (лист «Словарь»): в задании оно как в проекте, без кода АГСК-3, "
            "и выделено жёлтым. Осметить по КП или добавить в Словарь."
        )
        return item, [warning("smeta.unknown_item", message, raw.name)]
    issues: list[Issue] = []
    replaced = _replaced(raw, item.origin, rule, material)
    if replaced:
        message = (
            "Изделие в проекте отличается от изделия в Словаре. В задании наименование из Словаря: "
            "проверьте и исправьте."
        )
        issues.append(warning("smeta.model", message, replaced))
    return replace(
        item,
        name=material.name,
        mark="" if rule.hide_mark else material.mark,
        code=material.code,
        comment="Изделие в проекте другое" if replaced else "",
        attention=bool(replaced),
    ), issues


def _tn_cabinet(code: str, raw: RawItem, project: Project, rules: Rules) -> tuple[Item, list[Issue]]:
    """Шкаф ТН: название из «Перечня панелей», нет — типовое, с предупреждением."""
    name, issues = project.panels.get(code, ""), []
    if not name:
        name = rules.tn_name.format(voltage=rules.voltage.get(code[1], "?"))
        message = "Шкафа ТН нет в «Перечне панелей» проекта: название подставлено типовое, проверьте его."
        issues = [warning("smeta.no_panel", message, code)]
    item = _raw_item(raw, "Групповая спецификация +COM")
    return replace(
        item, name=name, mark=raw.order or raw.type, quantity=1, cabinet=True, tn=True, attention=bool(issues)
    ), issues


def _cabinets(
    raw: RawItem, project: Project, dictionary: Dictionary, rules: Rules
) -> tuple[list[tuple[str, Item]], list[Issue]]:
    """Строка о шкафах — по позиции на каждый код: «=E40+U2;=H40+U2;=X00+W2» — три шкафа."""
    result: list[tuple[str, Item]] = []
    issues: list[Issue] = []
    if raw.quantity != len(raw.refs):
        message = (
            "Количество шкафов в групповой спецификации не равно числу обозначений: в задание вошло по "
            "одному шкафу на обозначение."
        )
        issues.append(warning("smeta.cabinet_count", message, f"{'; '.join(raw.refs)}: {raw.quantity:g}"))
    for code in raw.refs:
        if rules.tn.match(code):
            item, found = _tn_cabinet(code, raw, project, rules)
        else:
            material = dictionary.materials.get(match_key(rules.cabinets.get(code, "")))
            item, found = _raw_item(raw, "Групповая спецификация +COM"), []
            if material:
                item = replace(item, name=material.name, mark="", code=material.code, attention=False)
            else:
                item = replace(item, name=project.panels.get(code) or raw.name, mark=raw.order or raw.type)
                message = "Для шкафа нет записи в Словаре: в задании он без кода АГСК-3."
                found = [warning("smeta.unknown_cabinet", message, code)]
            item = replace(item, quantity=1, cabinet=True)
        result.append((code, replace(item, origin=f"{code} | {item.origin}")))
        issues += found
    return result, issues


def _equipment(project: Project, dictionary: Dictionary, rules: Rules) -> tuple[list[Item], list[Issue]]:
    """Раздел 1: сначала шкафы (СМиУ, затем остальные по коду), потом изделия в порядке проекта."""
    cabinets: list[tuple[str, Item]] = []
    items: list[Item] = []
    issues: list[Issue] = []
    for raw in project.equipment:
        if is_cabinet(raw):
            found, found_issues = _cabinets(raw, project, dictionary, rules)
            cabinets += found
        else:
            item, found_issues = _equipment_item(raw, "Групповая спецификация +COM", dictionary, rules)
            items.append(item)
        issues += found_issues
    cabinets.sort(key=lambda pair: (not pair[0].startswith("=X00"), pair[0]))
    for code, count in Counter(code for code, _ in cabinets).items():
        if count > 1:
            message = "Шкаф встречается в групповой спецификации несколько раз: проверьте количество."
            issues.append(warning("smeta.cabinet_twice", message, code))
    return [item for _, item in cabinets] + items, issues


def _from_line(line: SpecLine, source: str) -> Item:
    """Строка расчёта материалов → строка задания; «Согласно КП» заменяется маркой."""
    pieces = line.unit.startswith("шт") or (line.missing and line.name.endswith(" м"))  # патч-корд
    by_offer = match_key(line.name) == _BY_OFFER
    return Item(
        name=f"Кабель UNITRONIC {line.mark.removesuffix('+SH')}" if by_offer else line.name,
        mark=line.mark,
        code=line.code,
        maker="",
        unit="шт." if pieces else line.unit or "м",
        quantity=line.quantity,
        source=source,
        comment="Нет в Словаре" if line.missing else "",
        attention=line.missing,
    )


def _missing_sections(project: Project) -> list[Issue]:
    """Предупреждения о листах, которых в проекте не нашлось: разделов по ним не будет."""
    absent = [
        (project.equipment, "smeta.no_equipment", "«Перечня аппаратуры» (+COM)", "оборудования"),
        (project.outdoor, "smeta.no_outdoor", "спецификации наружной установки (+EXT)", "наружной установки"),
        (project.dismantled, "smeta.no_dismantled", "журнала демонтируемых кабелей", "демонтажа"),
    ]
    issues = [
        warning(code, f"В проекте не найдено {what}: раздела {section} в задании не будет.")
        for rows, code, what, section in absent
        if not rows
    ]
    message = "Не удалось прочитать количество: строка в задание не вошла."
    return issues + [warning("smeta.unread", message, value) for value in project.unread]


def build_task(
    project: Project, journal: Sequence[JournalCable], dictionary: Dictionary, rules: Rules
) -> tuple[Task, list[Issue]]:
    """Все разделы и предупреждения о них."""
    equipment, issues = _equipment(project, dictionary, rules)
    outdoor: list[Item] = []
    for raw in project.outdoor:
        item, item_issues = _equipment_item(raw, "Спецификация +EXT", dictionary, rules)
        outdoor.append(item)
        issues += item_issues

    selected, cables, cable_issues = select_new(journal, dictionary)
    issues += cable_issues + check_cable_list(cables, None, dictionary)
    products = product_lines(cables, dictionary)
    kept = Counter(cable.key for cable in cables)
    all_labels = [make_cable(c.brand, c.cores, 0).label for c in selected]
    deleted = [label for label in dict.fromkeys(all_labels) if _is_dropped(label, kept)]
    compared, compare_issues = compare(
        [(_compare_title(line), line.quantity or 0) for line in products], deleted, project
    )
    dismantled, dismantled_issues = dismantled_items(project.dismantled, dictionary, rules)
    issues += (
        compare_issues + compare_form(selected, project) + dismantled_issues + _missing_sections(project)
    )
    materials = [
        _from_line(line, f"Расчёт по {_KAB}")
        for line in material_lines(cables, dictionary) + fixed_lines(cables)
        if line.quantity != 0  # нет STP — нет и разъёмов
    ]
    return Task(
        equipment=equipment,
        outdoor=outdoor,
        cables=[_from_line(line, _KAB) for line in products],
        materials=materials,
        dismantled=dismantled,
        compared=compared,
        com_sheet=project.com_sheet,
        project_stamp=project.stamp,
    ), issues


def _is_dropped(label: str, kept: Counter[str]) -> bool:
    """Кабель (не патч-корд) не вошёл в расчёт: исключён кодом «удалить»."""
    return not label.endswith(" м") and match_key(label) not in kept


def _compare_title(line: SpecLine) -> str:
    """Название кабеля как в групповой спецификации: патч-корд — наименованием, остальной — маркой."""
    pieces = line.missing or line.unit.startswith("шт")
    return line.name if pieces else line.mark


def with_params(task: Task, kind: str, pipe: float) -> tuple[Task, list[Issue]]:
    """Задание с параметрами запуска: в проекте ТН — только шкафы ТН; длина гибкой трубы — из формы."""
    issues: list[Issue] = []
    equipment = task.equipment
    if kind == KIND_TN:
        for item in equipment:
            if item.cabinet and not item.tn:
                message = "Выбран проект ТН: шкаф не относится к ТН и в задание не вошёл."
                issues.append(warning("smeta.not_tn", message, item.origin.split(" | ")[0]))
        equipment = [item for item in equipment if item.tn or not item.cabinet]
    if not pipe:
        message = (
            "Длина гибкой трубы не указана: количество в задании пустое. Впишите его или укажите в форме."
        )
        issues.append(warning("smeta.no_pipe", message))
    materials = [
        replace(item, quantity=pipe or None, source="Форма запуска", attention=not pipe)
        if item.name == _PIPE
        else item
        for item in task.materials
    ]
    return replace(task, equipment=equipment, materials=materials), issues
