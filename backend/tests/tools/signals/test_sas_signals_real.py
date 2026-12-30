"""«Сигналы из SAS» на проекте ПС Боран: ожидания сняты со схем глазами; без файлов в docs/ — пропуск."""

from pathlib import Path

import pytest
from openpyxl import load_workbook

from app.domain.tools.signals.sas_signals.extract import SignalProject
from app.domain.tools.signals.sas_signals.model import Doubt
from app.tools.base import Outputs, Prepared, ToolFile
from app.tools.signals.sas_signals import SasSignalsTool

DOCS = Path(__file__).resolve().parents[4] / "docs"
SAS = DOCS / "сигналы еплан" / "Старый проект Боран SAS.pdf"

pytestmark = pytest.mark.skipif(not SAS.exists(), reason="нет docs/ с проектом ПС Боран")

# контроллер, вход → сигнал, шкаф, ряд, клемма, провод
EXPECTED = {
    ("A404", "E0.0"): ("Потеря опер тока ШС 1сш", "=W00+N1", "-X1", "23", "101"),
    ("A404", "E0.1"): ("ОТКЛ F1", "=W00+N1", "-X1", "2", "103"),
    ("A404", "E0.2"): ("Земля в сети пост. тока 1 ст.", "=W00+N2", "-P101", "14", "105"),
    ("A404", "E0.6"): ("ОТКЛ АВ Q2 Выход ПТ-220В", "=W00+N1", "-X41", "?", "113"),
    ("A404", "E1.4"): ("ОТКЛ К1", "=W00+N2", "-X", "12", "125"),
    ("A404", "E2.6"): ("ОТКЛ 1SF11 Кольцо №1 ОРУ-220 яч. №2", "=W00+N2", "-X9", "20", "145"),
    ("A404", "E3.4"): ("ОТКЛ 2SF3 ШУ2 SAS п. №3", "=W00+N2", "-X10", "8", "157"),
    ("A404", "E3.5"): ("ОТКЛ 1SF2 ШУ1 РЗА 220 п. №18Р", "=W00+N2", "-X9", "5", "159"),
    ("A405", "E0.2"): ("Откл 2SF11 Кольцо №1 ОРУ-220 п. №3", "=W00+N2", "-X10", "20", "169"),
    ("A405", "E1.0"): ("QS1 ОТКЛ", "=D40+S0_VT1", "-X4", "18", "P11-QS1"),
    ("A405", "E3.3"): ("Вызов в КРУН", "=K104+U1", "-X1", "141", "121"),
    ("A405", "E3.4"): ("ТСН-1 Q ОТКЛ", "=K104+U1", "-X2", "10", "115"),
    # провод уходит на листы 33 и 34 (стр. 107, 108)
    ("A405", "E3.2"): ("ТН 220кВ 1-СШ Потеря опер. тока управ.", "=D40+S0_VT1", "-X02", "5", "3601"),
    ("A405", "E3.7"): ("ТН 220кВ 2-СШ Потеря опер. тока управ.", "=D40+S0_VT2", "-X02", "5", "4601"),
    ("A407", "E0.1"): ("Потеря опер. тока управ.", "=E40+S0_VT1", "-X2", "5", "1601"),
    ("A407", "E0.3"): ("Потеря опер. тока управ.", "=E40+S0_VT2", "-X2", "6", "2601"),
    ("A415", "E0.2"): ("W1 готов", "=D00+W2", "-X6", "16", "READY1"),
    ("A406", "E0.0"): ("Неисправность OLM -A611", "=D00+W1", "-X998", "10", "601"),
    ("A406", "E0.4"): ("Неиспр конверт. -A700", "=K01+Q1", "-X104", "3", "303"),
    ("A406", "E1.7"): ("Неисправность -A634", "=D00+RR", "-A634", "F1", "627"),
    ("A407", "E3.4"): ("ОТКЛ АВ изм. преобр. ТН", "=E40+U1", "-X4", "15", "509"),
    ("A407", "E3.6"): ("Потеря опер тока A8000", "=D00+W12", "-X200", "2", "40510"),
    ("A102", "IN D00"): ("0,4кВ\\Ввод ТСН-1\\QF1 ОТКЛ", "=W00+NIII", "-X10", "3", "10200"),
    ("A102", "IN D10"): ("0,4кВ\\Ввод ТСН-1\\QF1 ВЫКАЧЕН", "=W00+NIII", "-X10", "23", "10210"),
    ("A102", "IN D17"): ("0,4кВ\\Ввод ТСН-2 QF2 ЭЛ ПОВРЕЖДЕНИЕ", "=W00+NIII", "-X10", "34", "10217"),
}


@pytest.fixture(scope="module")
def prepared() -> Prepared[SignalProject]:
    """Разобранный проект: один на все тесты, чтение PDF занимает секунды."""
    return SasSignalsTool().prepare({"pdf": ToolFile(SAS)})


@pytest.fixture(scope="module")
def book(
    prepared: Prepared[SignalProject], tmp_path_factory: pytest.TempPathFactory
) -> dict[str, list[dict[str, object]]]:
    """Листы готовой книги строками по заголовкам."""
    tool, files = SasSignalsTool(), {"pdf": ToolFile(SAS)}
    assert prepared.data is not None
    assert prepared.defaults == {
        "substation": "Буран",  # так написано в штампе
        "cabinets": "=D00+W1, =D00+W2, +S0_VT, =D00+W3",
    }
    out_dir = tmp_path_factory.mktemp("signals")
    (path,) = tool.produce(prepared.data, files, out_dir, {"substation": "Боран"})
    assert path.name == "ПС Боран. Сигналы из SAS.xlsx"
    result: dict[str, list[dict[str, object]]] = {}
    for sheet in load_workbook(path):
        header, *rows = sheet.iter_rows(values_only=True)
        result[sheet.title] = [dict(zip(map(str, header), row, strict=True)) for row in rows]
    return result


def test_signals_match_drawings(book: dict[str, list[dict[str, object]]]) -> None:
    found = {(str(r["Контроллер"]).split("-")[1], r["Вход"]): r for r in book["Сигналы"]}
    fields = ("Сигнал", "Полевой шкаф", "Ряд зажимов", "Клемма", "Провод")
    assert {key: tuple(found[key][f] for f in fields) for key in EXPECTED} == EXPECTED
    assert found["A405", "E3.2"]["Продолжение цепи"] == "34.3/3601"
    assert found["A404", "E0.0"]["Второй контроллер"] == "=D00+W1-A204"
    assert found["A404", "E1.6"]["Реле"] == "-K21.15"  # на схеме «K21.15» без «-»
    assert found["A404", "E2.0"]["Клемма питания"] == "-X9:1"


def test_doubtful_rows_are_marked(book: dict[str, list[dict[str, object]]]) -> None:
    rows = {(str(r["Контроллер"]).split("-")[1], r["Вход"]): r for r in book["Сигналы"]}
    for key, reason in {
        ("A404", "E1.4"): "ряд зажимов",
        ("A404", "E0.2"): "на прибор",
        ("A406", "E0.7"): "на другой лист",
        ("A407", "E3.4"): "размыкающего контакта 12",
    }.items():
        assert rows[key]["Проверить"] == "ДА" and reason in str(rows[key]["Что проверить"])
    assert rows["A404", "E3.4"]["Проверить"] == "НЕТ"
    # питание управления ТН остаётся в центральном шкафу, хотя остальное из шкафов ТН не переносится
    supply = [r for r in book["Сигналы"] if "Потеря опер. тока управ." in str(r["Сигнал"])]
    assert [r["Переносить"] for r in supply] == ["ДА"] * 4
    assert rows["A415", "E0.2"]["Переносить"] == "НЕТ"
    assert (rows["A404", "E0.6"]["Клемма"], rows["A404", "E0.6"]["Проверить"]) == ("?", "НЕТ")


def test_stop_words_come_from_form(prepared: Prepared[SignalProject], tmp_path: Path) -> None:
    tool, files = SasSignalsTool(), {"pdf": ToolFile(SAS)}
    assert prepared.data is not None
    for words, count in (("OLM, OSM, ЦК1, ЦК2, W1, A634", 2), ("", 0)):
        params = {"substation": "Боран", "stop_words": words, "cabinets": ""}
        outputs = tool.produce(prepared.data, files, tmp_path, params)
        assert isinstance(outputs, Outputs) and len(outputs.issues) == count


def test_cabinet_is_found_by_supply(prepared: Prepared[SignalProject]) -> None:
    # лист =D00+COM/4: «шкаф управления N3» — это =D00+W3, а не щит постоянного тока =W00+N3
    assert prepared.data is not None
    found = [c for c in prepared.data.channels if Doubt.BY_SUPPLY in c.doubts]
    assert ("Шкаф упр. N3/ Контроль опер тока SF1", "=D00+W3") in [(c.text, c.cabinet) for c in found]
    assert {c.cabinet for c in found} <= {"=D00+W1", "=D00+W2", "=D00+W3"}


def test_unused_cabinets_stay(prepared: Prepared[SignalProject], tmp_path: Path) -> None:
    assert prepared.data is not None
    params = {"substation": "Боран", "stop_words": ""}
    outputs = SasSignalsTool().produce(prepared.data, {"pdf": ToolFile(SAS)}, tmp_path, params)
    assert isinstance(outputs, Outputs)
    # 32 из шкафов ТН и 4 из =D00+W3
    assert [i.code for i in outputs.issues] == ["sas_signals.stay_cabinet"] * 36
    # Шкафы старых контроллеров из PDF только показаны в форме: их сигналы уже отмечены по схеме
    before = [c.stay for c in prepared.data.channels]
    same = SasSignalsTool().produce(
        prepared.data, {"pdf": ToolFile(SAS)}, tmp_path, {**params, "cabinets": prepared.defaults["cabinets"]}
    )
    assert isinstance(same, Outputs) and len(same.issues) == 36
    assert [c.stay for c in prepared.data.channels] == before


def test_every_input_is_accounted(book: dict[str, list[dict[str, object]]]) -> None:
    total = book["Сводка"][-1]
    assert (total["Всего входов"], total["Сигналы"], total["Резерв"], total["Дубли"]) == (256, 188, 68, 0)
    assert len(book["Сигналы"]) == 188 and len(book["Исключённые входы"]) == 68
    # 4 листа выходов подписаны «Цифровой вход», 8 листов выходов и аналоговых; надписи все на месте
    assert len(book["Замечания"]) == 12
