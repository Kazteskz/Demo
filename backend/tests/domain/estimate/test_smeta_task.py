"""«Задание сметчику» на листах, собранных вручную: разбор таблиц PDF, шкафы ТН, кабели, коды АГСК-3."""

import json

import pytest

from app.core.form_book import FormSheet
from app.domain.tools.estimate.smeta_task.agsk import Catalogue, Status, other_size, parse_catalogue
from app.domain.tools.estimate.smeta_task.book import build_book, code_issues
from app.domain.tools.estimate.smeta_task.logic import KIND_CC, KIND_TN, Task, build_task, with_params
from app.domain.tools.estimate.smeta_task.rules import RulesError, parse_rules
from app.domain.tools.estimate.smeta_task.sheets import WrongDocument, parse_project, wrong_document
from app.domain.tools.kj.ks_materials.dictionary import CableEntry, Dictionary, Material, match_key
from app.domain.tools.kj.sks_scheme.journal import JournalCable, PageTables
from app.tools.estimate.smeta_task import RULES_PATH

RULES = parse_rules(json.loads(RULES_PATH.read_text(encoding="utf-8")))
FORM_HEADER = ["Марка кабеля\nпо проекту", "Заводская марка", "", "", "Длина (м)", "Примечание\n(способ)"]
CATALOGUE = Catalogue(
    "29 октября 2026",
    {"243-121": "Кабель NYCY", "551-103": "Шкаф"},
    "7 сентября 2026",
    {"243-121-0408": "Кабель, марки NYCY CT AO 5x4 (ок)-0,66/1", "551-103-0100": "Шкаф напольный"},
)


def _dictionary() -> Dictionary:
    """Словарь с NYCY 5x4 (ветка ТН), двумя написаниями 509427 и материалами."""
    marks = ("E 4-09", "LM-TU464L", "ТУТ 16/8", "SICAM PAS", "SICAM SCC", "DLC-DLC-MM", "LOQ 15IRX9")
    materials = {match_key(m): Material(f"Изделие {m}", m, "551-103-0100", "шт") for m in marks}
    entries = [
        CableEntry(
            2, "NYCY 5x4", "E 4-09", "LM-TU464L", "ТУТ 16/8", "Кабель 5x4", "NYCY 5x4", "243-121-0408", "м"
        ),
        CableEntry(3, "509427 8x0.25", "", "", "", "509427", "509427", "удалить", "м"),
        CableEntry(4, "509427 8x0,25", "", "", "", "509427", "", "", "м"),
    ]
    return Dictionary({match_key(e.key): e for e in entries}, materials, {})


def _cable(number: str, brand: str, cores: str, length: float | None, note: str = "") -> JournalCable:
    return JournalCable(number, brand, cores, "", "=X00+W1", "=E40+U2", length, None, note)


def _equipment_page(*rows: list[str]) -> PageTables:
    """Лист +COM/200: шапка в рамке отдельно, пустые столбцы — от сетки штампа."""
    frame = [["", "Перечень аппаратуры\nобозначение по схеме марка изделия", "=X00\n+COM /200"]]
    return PageTables(1, True, [frame, [["", *row, ""] for row in rows]])


CABINETS = ["=E40+U2;=H40+U2;=X00+W2", "Шкаф 8MF", "SIEMENS 8MF", "8MF 2400", "", "3", "Siemens"]
ADAPTER = ["=X00+W1", "Соединитель", "Cabeus DLC-DLC-MM", "DLC", "", "34", "Cabeus"]
PANELS = PageTables(2, True, [[["Наименование панели"]], [["50", "=E40 +U2", "Шкаф управления ТН 110кВ"]]])


def _build(
    pages: list[PageTables], cables: list[JournalCable], kind: str = KIND_CC, pipe: float = 5
) -> tuple[Task, dict[str, list[str | None]]]:
    """Задание и {код предупреждения: значения}."""
    task, issues = build_task(parse_project(pages), cables, _dictionary(), RULES)
    task, more = with_params(task, kind, pipe)
    codes: dict[str, list[str | None]] = {}
    for issue in issues + more:
        codes.setdefault(issue.code, []).append(issue.value)
    return task, codes


def test_grouped_cabinets_are_split_and_tn_kept() -> None:
    task, codes = _build([_equipment_page(CABINETS, ADAPTER), PANELS], [])
    assert [(i.name, i.quantity) for i in task.equipment] == [
        ("Изделие SICAM SCC", 1),
        ("Шкаф управления ТН 110кВ", 1),
        ("Шкаф мониторинга, управления и оперативной блокировки ТН-35кВ I и II с.ш.", 1),
        ("Изделие DLC-DLC-MM", 34),
    ]
    assert codes["smeta.no_panel"] == ["=H40+U2"]
    assert task.com_sheet == "200"


def test_cabinet_count_mismatch_is_reported() -> None:
    row = [*CABINETS[:5], "4", "Siemens"]
    _, codes = _build([_equipment_page(row, ADAPTER), PANELS], [])
    assert codes["smeta.cabinet_count"] == ["=E40+U2; =H40+U2; =X00+W2: 4"]


def test_tn_project_keeps_only_tn_cabinets() -> None:
    task, codes = _build([_equipment_page(CABINETS, ADAPTER), PANELS], [], KIND_TN)
    assert sum(item.cabinet for item in task.equipment) == 2
    assert codes["smeta.not_tn"] == ["=X00+W2"]


def test_unknown_item_and_other_model_are_yellow() -> None:
    unknown = ["-A1", "Прибор", "XYZ", "XYZ", "", "1", "NN"]
    notebook = ["-A73", "Notebook", "Ноутбук Asus", "N", "", "1", "NN"]
    task, codes = _build([_equipment_page(unknown, notebook)], [])
    first, second = task.equipment
    assert (first.name, first.code, first.maker, first.attention) == ("Прибор", "", "", True)
    assert second.attention
    assert codes["smeta.unknown_item"] == ["Прибор"]
    assert codes["smeta.model"] == ["в проекте Ноутбук Asus, в Словаре LOQ 15IRX9"]


def _with_materials(*materials: Material) -> Dictionary:
    """Словарь только из этих материалов."""
    return Dictionary({}, {match_key(m.mark): m for m in materials}, {})


def test_item_is_found_by_mark_from_project() -> None:
    dictionary = _with_materials(
        Material("Доп. контакт", "5ST3 010", "247-217-3500", "шт"),
        Material("Ноутбук, Core i7", "Ноутбук Asus FX608JMI", "552-106-0800", "шт"),
    )
    contact = ["-F1", "Контакт", "5ST3010", "541-503-1103- 0072", "", "4", "Siemens"]
    notebook = ["-A73", "Notebook", "Ноутбук Asus FX608JMI", "", "", "1", "NN"]
    task, issues = build_task(parse_project([_equipment_page(contact, notebook)]), [], dictionary, RULES)
    assert [(i.name, i.mark, i.code, i.attention) for i in task.equipment] == [
        ("Доп. контакт", "5ST3 010", "247-217-3500", False),
        ("Ноутбук, Core i7", "Ноутбук Asus FX608JMI", "552-106-0800", False),
    ]
    assert not {"smeta.unknown_item", "smeta.model"} & {i.code for i in issues}


def test_ambiguous_mark_is_not_guessed() -> None:
    dictionary = _with_materials(Material("Один", "AB 1", "1", "шт"), Material("Другой", "A B1", "2", "шт"))
    page = _equipment_page(["-F1", "Прибор", "AB1", "", "", "1", "NN"], ADAPTER)
    task, _ = build_task(parse_project([page]), [], dictionary, RULES)
    assert (task.equipment[0].name, task.equipment[0].code) == ("Прибор", "")


@pytest.mark.parametrize(
    ("mark", "name", "project", "replaced"),
    [
        ("E530", "Удлинитель, 5 розеток", "Блок розеток с 7 гнездами", True),
        ("E530", "Удлинитель, 5 розеток", "Блок розеток с 5 гнездами", False),
        ("E530", "Удлинитель, 7 розеток", "Блок розеток с 7 гнездами", False),
        ("Клавиатура", "Клавиатура Delux, Wireless", "Клавиатура проводная USB", True),
        ("Клавиатура", "Клавиатура Delux, Wireless", "Клавиатура беспроводная", False),
        ("Клавиатура", "Клавиатура Delux, USB", "Клавиатура проводная USB", False),
        ("BExS120DFAC230AB1A1R", "Сирена взрывозащищенная", "Ревун IP66/67 BExS120D", True),
        ("BExS120DFAC230AB1A1R", "Сирена взрывозащищенная", "Сирена взрывозащищённая BExS120D", False),
    ],
)
def test_replaced_item_is_reported(mark: str, name: str, project: str, replaced: bool) -> None:
    dictionary = _with_materials(Material(name, mark, "541-801-4403", "шт"))
    page = _equipment_page(["-A1", project, "", "", "", "1", "NN"], ADAPTER)
    task, issues = build_task(parse_project([page]), [], dictionary, RULES)
    values = [i.value for i in issues if i.code == "smeta.model"]
    assert values == ([f"в проекте {project}, в Словаре {name}"] if replaced else [])
    assert task.equipment[0].attention == replaced
    assert task.equipment[0].code == "541-801-4403"


def test_row_without_quantity_is_reported() -> None:
    broken = ["-A9", "Прибор без количества", "Q", "Q", "", "?", "NN"]
    _, codes = _build([_equipment_page(CABINETS, ADAPTER, broken), PANELS], [])
    assert codes["smeta.unread"] == ["Прибор без количества (страница 1)"]


def test_tn_materials_and_deleted_cable() -> None:
    cables = [
        _cable("=D00-W1*", "NYCY", "5x4", 40),
        _cable("=HRS-03*", "509427", "8x0,25", 10),
        _cable("=D00-W2", "NYCY", "5x4", 99, "Существующий кабель"),
        _cable("=D00-W3", "NYCY", "5x4", 7),
        _cable("=D00-W4*", "NYCY", "5x4", None),
    ]
    task, codes = _build([], cables)
    assert [(i.mark, i.quantity) for i in task.cables] == [("NYCY 5x4", 40)]
    materials = {i.mark: i.quantity for i in task.materials}
    assert (materials["E 4-09"], materials["LM-TU464L"], materials["ТУТ 16/8"]) == (100, 1.0, 0.6)
    assert "RJ45" not in materials
    assert codes["smeta.deleted"] == ["=HRS-03* (509427 8x0,25)"]
    assert codes["smeta.unmarked"] == ["=D00-W3"]
    assert codes["smeta.no_length"] == ["=D00-W4*"]


def test_group_spec_difference() -> None:
    header = ["Тип кабеля", "Код заказа", "Завод-изготовитель", "Длина, м", "Кол-во, шт"]
    spec = [header, ["NYCY 5x4", "", "", "30", ""], ["509427 8x0.25", "", "", "10", ""]]
    cables = [_cable("=D00-W1*", "NYCY", "5x4", 40), _cable("=HRS-03*", "509427", "8x0,25", 10)]
    task, codes = _build([PageTables(1, True, [spec])], cables)
    assert [(r.title, r.journal, r.group_spec) for r in task.compared] == [("NYCY 5x4", 40, 30)]
    assert codes["smeta.group_spec"] == ["NYCY 5x4: =KAB — 40, +COM — 30"]


def test_dismantled_sum_and_missing_length() -> None:
    note = "Демонтируемый кабель"
    rows = [
        FORM_HEADER,
        ["Кольцо №1", "", "", "", "", ""],
        ["(=D00-W1)", "6XV8100", "2xFO", "2", "12,5", note],
        ["(=D00-W2)", "6XV8100", "2xFO", "2", "", note],
        ["(=D00-W3)", "NYCY", "5x4", "3", "?", note],
        ["(=D00-W4*)", "NYCY", "5x4", "3", "8", "Вновь прокладываемый"],
    ]
    task, codes = _build([PageTables(7, True, [rows])], [])
    assert [(i.name, i.quantity, i.attention) for i in task.dismantled] == [
        ("Оптический кабель", 12.5, True),
        ("Кабель 5x4", None, True),
    ]
    assert codes["smeta.dismantled_length"] == ["=D00-W2 (6XV8100 2xFO)", "=D00-W3 (NYCY 5x4)"]
    assert codes["smeta.not_in_kab"] == ["=D00-W4*"]


@pytest.mark.parametrize(
    ("code", "status"),
    [
        ("243-121-0408", Status.CODE),
        ("551-103-0100 -0015", Status.CODE),
        ("551-103-01", Status.CODE),
        ("243-121-9999", Status.NO_FULL_CODE),
        ("261-301-0122", Status.NO_GROUP),
        ("удалить", Status.NO_GROUP),
        ("", Status.NO_CODE),
    ],
)
def test_code_status(code: str, status: Status) -> None:
    assert CATALOGUE.check(code).status is status


def test_catalogue_from_text() -> None:
    header = "АГСК-3\nКод\nпродукции\nНаименование Стандарт Код по ОКТРУ\n"
    rows = (
        "Группа 243-121. Кабель NYCY\n" + header + "243-121-0601\nКабель, марки NYCY\nCT AO 10x1,5\n"
        "1095-0010-0001-100046766\n243-121-0700 Кабель без ОКТРУ\n243-121-08 Подгруппа 1095-0010-0001-1\n"
        "Группа 541-505. Системы\nКод\nпродукции\n541-505-0103 Шкаф"
    )
    found = parse_catalogue(["(по состоянию на 29\nоктября 2026 года)", rows])
    assert found is not None
    assert (found.edition, found.is_full) == ("29 октября 2026", False)
    assert found.groups == {"243-121": "Кабель NYCY", "541-505": "Системы"}
    assert found.codes == {
        "243-121-0601": "Кабель, марки NYCY CT AO 10x1,5",
        "243-121-0700": "Кабель без ОКТРУ",
        "243-121-0800": "Подгруппа",
        "541-505-0103": "Шкаф",
    }
    assert parse_catalogue(["другой документ"]) is None


def test_brief_issue_takes_codes_of_full_one() -> None:
    brief = Catalogue("новый", {"1": ""}, "новый", {"a": "новое", "b": "новое"})
    merged = brief.with_codes("полный", {"a": "старое", "c": "старое"})
    assert (merged.edition, merged.codes_edition) == ("новый", "полный")
    assert merged.codes == {"a": "новое", "b": "новое", "c": "старое"}


@pytest.mark.parametrize(
    ("mark", "name", "other"),
    [
        ("NYCY 7x2,5", "Кабель, марки NYCY CT AO 7x2,5 (мк)-0,66/1", False),
        ("NYCY 7x2,5", "Кабель, марки NYCY CT AO 7x1,5 (мк)-0,66/1", True),
        ("LiYCY 5x1,0", "Кабель, марки LiYCY 5х1", False),
        ("STP Cord RJ45 8x0,14", "Кабель категории 7, 4 пары (4x2)", False),
        ("RJ45", "Кабель, марки NYCY 7x1,5", False),
    ],
)
def test_code_of_other_cable(mark: str, name: str, other: bool) -> None:
    assert other_size(mark, name) is other


def test_code_issues() -> None:
    task, _ = _build([], [_cable("=D00-W1*", "NYCY", "5x4", 40)])
    assert "smeta.other_size" not in {issue.code for issue in code_issues(task, CATALOGUE)}
    wrong = Catalogue("", CATALOGUE.groups, "", {"243-121-0408": "Кабель, марки NYCY 5x6"})
    [issue] = [i for i in code_issues(task, wrong) if i.code == "smeta.other_size"]
    assert issue.value == "243-121-0408 (NYCY 5x4): Кабель, марки NYCY 5x6"


@pytest.mark.parametrize(
    ("pages", "kind"),
    [
        (["", " \n"], WrongDocument.SCAN),
        (["Позиция Наименование и техническая\nхарактеристика"], WrongDocument.SPECIFICATION),
        (["Пояснительная записка"], WrongDocument.OTHER),
    ],
)
def test_wrong_document(pages: list[str], kind: WrongDocument) -> None:
    assert wrong_document(pages) is kind


def test_listing_layout() -> None:
    task, _ = _build([], [_cable("=D00-W1*", "NYCY", "5x4", 40)], pipe=0)
    params = {
        "volume": "Том VI, Книга 1", "date": "2026-03-16", "organization": "ТОО", "city": "Караганда",
        "code": "1/2025/1-3-СС.СО",
    }  # fmt: skip
    listing, qa, stamp = build_book(task, KIND_CC, params, CATALOGUE)
    assert isinstance(listing, FormSheet)
    title = "Кабельная продукция (Том VI, Книга 1, Раздел =KAB)"
    assert [row[0] for row in listing.rows[:4]] == [None, title, None, None]
    assert listing.rows[3][1:7] == ["Кабель 5x4", "NYCY 5x4", "243-121-0408", None, "м", 40]
    assert listing.columns[3].text  # код — текстом, иначе «-0015» станет числом
    assert qa.rows[0][0] == 5  # строка кабеля в Listing
    assert listing.rows[-1][6] is None  # труба без длины
    assert ["I8", "Дата", "16.03.2026"] in stamp.rows


def test_bad_rules() -> None:
    with pytest.raises(RulesError):
        parse_rules({"cabinets": {}})
