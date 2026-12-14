"""Тесты «КС_материалы»: кабельная продукция по Словарю, расчёт материалов и проверки Словаря."""

from app.core.issues import Issue
from app.domain.tools.kj.gks import logic as gks
from app.domain.tools.kj.ks_materials import dictionary as dict_logic
from app.domain.tools.kj.ks_materials import logic
from app.domain.tools.kj.ks_materials.dictionary import Dictionary
from app.domain.tools.kj.ks_materials.logic import SpecLine

SHEET = logic.DEFAULT_SHEET
KJ_HEADER: list[list[object]] = [
    ["Монт. единица", "№  кабеля", "Марка кабеля", "Жильность x сечение", "Кол-во", "Направление", "",
     "Длина (м)", "", "Примечание"],
    ["", "", "", "", "", "Откуда", "Куда", "проект", "факт", ""],
]  # fmt: skip
CABLE_HEADER = ["Полная марка", "Внешний диаметр кабеля, мм", "Наконечник", "Трубка", "Термоусадочная трубка",
                "Наименование", "Марка", "Код", "Ед. изм."]  # fmt: skip
MATERIAL_HEADER = ["Наименование", "Марка", "Код", "Ед. изм."]

CABLES: list[list[object]] = [
    # пробел в конце «Полной марки» и «X» в марке — как в настоящем Словаре
    ["NYCY 3x1,5 ", 9.0, "E 1,5-08", "LM-TU 436L", "ТУТ 12/6", "Кабель NYCY 3x1,5", "NYCY 3X1,5", "243-1",
     "м"],
    ["LiYCY 2x0,34", 5.0, "E 05-08", "LM-TU 436L", "ТУТ 8/4", "Согласно КП", "LiYCY 2x0,34+SH", "552-1", "м"],
    ["STP Cord RJ45 8x0,14", None, None, None, None, "Кабель STP", "STP Cord RJ45 8x0,14", "243-3", "м"],
    ["ОВК-Б-нг(А)-HF-1Г LC-LC 2.0 м", None, None, None, None, "ОВК HF - 1Г - 0,5 кН LC-LC 2,0 м",
     "LC-LC 2,0 м", "243-9", "шт"],
    ["ОВК-Б-нг(А)-HF-2Г LC-LC 7.0 м", None, None, None, None, "ОВК HF - 2Г - 2,7 кН LC-LC 7,0 м",
     "LC-LC 7,0 м", "243-9", "шт"],
    ["509427 8x0.25", None, None, None, None, "509427", "509427", "удалить", "м"],
]  # fmt: skip
MATERIALS: list[list[object]] = [
    ["Наконечник Е 1,5-08", "E 1,5-08", "243-902-0413", "шт"],
    ["Наконечник Е 05-08", "E 05-08", "243-902-0412", "шт"],
    ["ПВХ трубка", "LM-TU 436L", "541-504-0102", "м"],
    ["Трубка ТУТ 12/6", "ТУТ 12/6", "261-301-0122", "м"],
    ["Трубка ТУТ 8/4", "ТУТ 8/4", "261-301-0122", "м"],
]


def kj(*cables: tuple[str, str, object, str]) -> list[list[object]]:
    """Лист КЖ с кабелями (марка, жильность, длина проект, примечание)."""
    data: list[list[object]] = [
        ["", f"=K{i}", brand, cores, 2, "=D01+U1", "=X00+W1", length, "", note]
        for i, (brand, cores, length, note) in enumerate(cables, start=1)
    ]
    return KJ_HEADER + data


def dictionary(cables: list[list[object]] = CABLES, materials: list[list[object]] = MATERIALS) -> Dictionary:
    """Словарь из строк листов «Кабель» и «Словарь» без ошибок."""
    result, issues = dict_logic.read_dictionary(
        {"Кабель": [CABLE_HEADER, *cables], "Словарь": [MATERIAL_HEADER, *materials]}
    )
    assert [i for i in issues if i.severity == "error"] == []
    assert result is not None
    return result


def build(rows: list[list[object]], book: Dictionary) -> list[SpecLine]:
    """Таблица результата после проверки КЖ без ошибок."""
    layout, issues = gks.validate(rows, SHEET)
    assert [i for i in issues if i.severity == "error"] == []
    assert layout is not None
    return logic.build(rows, layout, book)


def check(rows: list[list[object]], book: Dictionary) -> list[Issue]:
    """Проблемы сопоставления кабелей КЖ со Словарём."""
    layout, _ = gks.validate(rows, SHEET)
    assert layout is not None
    return logic.check_cables(rows, layout, SHEET, book)


def table(lines: list[SpecLine]) -> list[tuple[str, str, str, str, float | None]]:
    """Строки результата как кортежи (наименование, марка, код, ед. изм., количество)."""
    return [(x.name, x.mark, x.code, x.unit, x.quantity) for x in lines]


def test_cable_products_and_materials() -> None:
    rows = kj(
        ("NYCY", "3x1.5", 30, ""),
        ("NYCY", "3x1,5", "20", ""),
        ("LiYCY", "2x0.34+SH", 10, ""),
        ("STP Cord RJ45", "8x0.14", 5, ""),
        ("6XV8100 LC-LC", "2xFO", 7, ""),
        ("NYCY", "3x1.5", 100, "Существующий кабель"),
    )
    lines = build(rows, dictionary())
    assert table(lines) == [
        ("Кабельная продукция", "", "", "", None),
        ("6XV8100 LC-LC 7.0 м", "", "", "", 1),
        ("Согласно КП", "LiYCY 2x0,34+SH", "552-1", "м", 10.0),
        ("Кабель NYCY 3x1,5", "NYCY 3x1,5", "243-1", "м", 50.0),
        ("Кабель STP", "STP Cord RJ45 8x0,14", "243-3", "м", 5.0),
        ("Монтажные изделия и материалы", "", "", "", None),
        # наконечники: жилы × 2 конца × 1,2, вверх до сотни (2 кабеля × 3 жилы = 6 → 100; 2 жилы → 100)
        ("Наконечник Е 05-08", "E 05-08", "243-902-0412", "шт", 100),
        ("Наконечник Е 1,5-08", "E 1,5-08", "243-902-0413", "шт", 100),
        # термоусадка: 0,3 м на кабель
        ("Трубка ТУТ 12/6", "ТУТ 12/6", "261-301-0122", "м", 0.6),
        ("Трубка ТУТ 8/4", "ТУТ 8/4", "261-301-0122", "м", 0.3),
        # маркировочная трубка: жилы × 2 конца × 0,05 м = (6 + 2) × 0,1
        ("ПВХ трубка", "LM-TU 436L", "541-504-0102", "м", 0.8),
        # бирки: (5 кабелей × 5 + 72 м / 50) × 1,1 = 29,08 → 30
        ("Бирки маркировочные (Маркировка кабеля (21,5х43,5) 9,8 мм", "", "261-107-0961", "шт", 30),
        ("Разъем RJ45 категория 6 экранированный (FTP) (для корпусов DTG-2RM и DTS-2RM)", "RJ45",
         "274-702-1505 -0104", "шт", 2),
        ("Стяжка кабельная из синтетического материала", "9х180", "252-207-0101", "шт", 1000),
        ("Стяжка кабельная из синтетического материала", "9х265", "252-207-0102", "шт", 1000),
        ("Изолента", "ПВХ", "247-216-1102", "кг", 1),
        ("Труба из полипропилена гибкая со структурированной стенкой диаметром 32 мм", "", "241-207-0104",
         "м", None),
    ]  # fmt: skip
    assert [x.name for x in lines if x.missing] == ["6XV8100 LC-LC 7.0 м"]
    assert [x.name for x in lines if x.section] == ["Кабельная продукция", "Монтажные изделия и материалы"]


def test_patch_cords_by_length_and_single_fiber_doubled() -> None:
    brand = "ОВК-Б-нг(А)-HF-1Г LC-LC"
    rows = kj((brand, "1xFO", 2, ""), (brand, "1xFO", "2,0", ""), ("ОВК-Б-нг(А)-HF-2Г LC-LC", "2xFO", 7, ""))
    cables = [x for x in build(rows, dictionary()) if x.code == "243-9"]
    assert table(cables) == [
        ("ОВК HF - 1Г - 0,5 кН LC-LC 2,0 м", "LC-LC 2,0 м", "243-9", "шт", 4),
        ("ОВК HF - 2Г - 2,7 кН LC-LC 7,0 м", "LC-LC 7,0 м", "243-9", "шт", 1),
    ]


def test_single_copper_cable_is_kept() -> None:
    # Старая программа теряла медный кабель, если в КЖ он единственного типа
    names = [x.name for x in build(kj(("NYCY", "3x1.5", 12, "")), dictionary())]
    assert "Кабель NYCY 3x1,5" in names


def test_cable_check_reports_missing_and_delete_marks() -> None:
    rows = kj(("NYCY", "4x2.5", 1, ""), ("NYCY", "4x2.5", 2, ""), ("509427", "8x.25", 1, ""))
    issues = check(rows, dictionary())
    assert [(i.severity, i.code, i.row, i.value) for i in issues] == [
        ("warning", "ks.cable_not_found", 3, "NYCY 4x2,5"),
        ("warning", "ks.cable_not_found", 4, "NYCY 4x2,5"),
        ("warning", "ks.cable_not_found", 5, "509427 8x,25"),
    ]
    rows = kj(("509427", "8x0.25", 1, ""))
    book = dictionary(
        [*CABLES[:-1], ["509427 8x0,25", None, None, None, None, "509427", "509427", "удалить", "м"]]
    )
    assert [(i.code, i.row) for i in check(rows, book)] == [("ks.cable_delete", 3)]
    assert "509427" not in [x.name for x in build(rows, book)]


def test_dictionary_conflict_is_error_only_when_used() -> None:
    conflict = [*CABLES, ["NYCY 3x1,5", 9.0, "E 1-08", "LM-TU 436L", "ТУТ 12/6", "Другое", "NYCY", "1", "м"]]
    book, issues = dict_logic.read_dictionary(
        {
            "Кабель": [CABLE_HEADER, *conflict],
            "Словарь": [MATERIAL_HEADER, *MATERIALS, ["Е 1-08", "E 1-08", "", "шт"]],
        }
    )
    assert issues == []
    assert book is not None
    assert [(i.severity, i.code, i.file, i.row) for i in logic.unused_conflicts(book, set())] == [
        ("warning", "ks.dict_conflict", "Словарь", 8)
    ]
    rows = kj(("NYCY", "3x1.5", 1, ""))
    assert [(i.severity, i.code, i.row) for i in check(rows, book)] == [("error", "ks.dict_conflict", 3)]
    layout, _ = gks.validate(rows, SHEET)
    assert layout is not None
    assert logic.unused_conflicts(book, logic.used_keys(rows, layout)) == []


def test_dictionary_sheets_columns_and_materials_are_checked() -> None:
    _, issues = dict_logic.read_dictionary({"Кабель": [CABLE_HEADER]})
    assert [(i.code, i.file) for i in issues] == [("ks.dict_sheet", "Словарь")]

    _, issues = dict_logic.read_dictionary({"Кабель": [CABLE_HEADER, *CABLES], "Словарь": [MATERIAL_HEADER]})
    assert {(i.code, i.value) for i in issues} == {
        ("ks.dict_material", "E 1,5-08"),
        ("ks.dict_material", "E 05-08"),
        ("ks.dict_material", "LM-TU 436L"),
        ("ks.dict_material", "ТУТ 12/6"),
        ("ks.dict_material", "ТУТ 8/4"),
    }
