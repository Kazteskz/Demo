"""Тесты «Перевода сигналов»: правила primer.xlsx с решениями пользователя и разбор листа."""

import pytest

from app.domain.tools.signals.signals import logic


@pytest.mark.parametrize(
    ("signal", "eng", "ru"),
    [
        ("DC_BB1_1QF1", "DC\\BB1\\1QF1", "ЩПТ\\I Секция шин\\1QF1 отключение"),
        ("DC_BB2_3QF9_Trip", "DC\\BB2\\3QF9_Trip", "ЩПТ\\II Секция шин\\Аварийное отключение 3QF9"),
        ("DC_CB_2QS1", "DC\\CB\\2QS1", "ЩПТ\\СВ\\2QS1 отключение"),
        ("DC_CB_Trip_2AB1", "DC\\CB\\Trip_2AB1", "ЩПТ\\СВ\\Аварийное отключение автомата 2AB1"),
        (
            "DC_P1_Trip_1FA10_11_1FPA1_1FPV1",
            "DC\\P1\\Trip_1FA10_11_1FPA1_1FPV1",
            "ЩПТ\\Панель 1\\Аварийное отключение автоматов 1FA10_11, 1FPA1, 1FPV1",
        ),
        (
            "DC_P2_Trip_2FA120_125_2FA20_21_2DV1_2DV2",
            "DC\\P2\\Trip_2FA120_125_2FA20_21_2DV1_2DV2",
            "ЩПТ\\Панель 2\\Аварийное отключение автоматов 2FA120_125, 2FA20_21, 2DV1_2DV2",
        ),
        (
            "DC_P1_1A10_1_Alarm_Relay1",
            "DC\\P1\\1A10_1\\Alarm_Relay1",
            "ЩПТ\\Панель 1\\1A10.1 EDS460\\Авария 1",
        ),
        (
            "DC_P3_3A9_ISO685_Alarm_Relay2",
            "DC\\P3\\3A9_ISO685\\Alarm_Relay2",
            "ЩПТ\\Панель 3\\3A9 ISO685\\Авария 2",
        ),
        ("DC_IEDs_1A9_ComFault", "DC_IEDs\\1A9\\ComFault", "ЩПТ\\Панель 1\\1A9 ISO685\\Потеря связи"),
        (
            "DC_IEDs_1A9_Dev_Fail_D02",
            "DC_IEDs\\1A9\\Dev_Fail_D02",
            "ЩПТ\\Панель 1\\1A9 ISO685\\Неисправность устройства 1A10.2",
        ),
        (
            "DC_IEDs_3A9_Ins_Fail_D02_Ch12",
            "DC_IEDs\\3A9\\Ins_Fail_D02_Ch12",
            "ЩПТ\\Панель 3\\3A9 ISO685\\Снижение изоляции фидера 3QF24",
        ),
        ("DC_IEDs_2PV1_ComFault", "DC_IEDs\\2PV1\\ComFault", "ЩПТ\\Панель 2\\2PV1\\Потеря связи"),
        ("DC_IEDs_REC2_WAGO_Discharge", "DC_IEDs\\REC2_WAGO\\Discharge", "ЩПТ\\Выпрямитель 2\\2GR\\Разряд"),
    ],
)
def test_primer_rules(signal: str, eng: str, ru: str) -> None:
    assert logic.translate(signal) == (eng, ru)


@pytest.mark.parametrize(
    ("signal", "eng", "ru"),
    [
        # панель по первой цифре устройства, «1P» — то же, что «P1»
        ("DC_1A10_1_Alarm_Relay1", "DC\\P1\\1A10_1\\Alarm_Relay1", "ЩПТ\\Панель 1\\1A10.1 EDS460\\Авария 1"),
        ("DC_1A9_Alarm_Relay1", "DC\\P1\\1A9_ISO685\\Alarm_Relay1", "ЩПТ\\Панель 1\\1A9 ISO685\\Авария 1"),
        ("DC_1FA10_Trip", "DC\\P1\\1FA10_Trip", "ЩПТ\\Панель 1\\Аварийное отключение 1FA10"),
        ("DC_1P_1FA10_Trip", "DC\\P1\\1FA10_Trip", "ЩПТ\\Панель 1\\Аварийное отключение 1FA10"),
        # тип устройства и «_750» в исходнике — как в primer
        ("DC_IEDs_1A9_ISO685_ComFault", "DC_IEDs\\1A9\\ComFault", "ЩПТ\\Панель 1\\1A9 ISO685\\Потеря связи"),
        (
            "DC_IEDs_REC1_WAGO_750_ComFault",
            "DC_IEDs\\REC1_WAGO\\ComFault",
            "ЩПТ\\Выпрямитель 1\\1GR\\Потеря связи",
        ),
        # ОПУ, пускатели, ключи, АВР, группы автоматов
        ("DC_OPU_CB_KM1_3", "DC_OPU\\CB\\KM1_3", "ЩПТ ОПУ\\СВ\\KM1_3 отключение"),
        ("DC_OPU_3P_3SA1_6", "DC_OPU\\P3\\3SA1_6", "ЩПТ ОПУ\\Панель 3\\3SA1_6 отключение"),
        ("DC_OPU_3P_LOGO_Q3", "DC_OPU\\P3\\LOGO_Q3", "ЩПТ ОПУ\\Панель 3\\Работа АВР"),
        (
            "DC_OPU_BB1_Trip_1QF1_1QF15",
            "DC_OPU\\BB1\\Trip_1QF1_1QF15",
            "ЩПТ ОПУ\\I Секция шин\\Аварийное отключение автоматов 1QF1_1QF15",
        ),
        ("DC_OPU_IEDs_3PA1_ComFault", "DC_OPU_IEDs\\3PA1\\ComFault", "ЩПТ ОПУ\\Панель 3\\3PA1\\Потеря связи"),
    ],
)
def test_source_variants(signal: str, eng: str, ru: str) -> None:
    assert logic.translate(signal) == (eng, ru)


def test_unknown_signal_is_none() -> None:
    assert logic.translate("DC_IEDs_1A9_Something") is None
    assert logic.translate("DC_X_1QF1") is None


def test_sheet_rows_removed_service_and_unknown() -> None:
    rows: list[list[object]] = [
        ["Signal", "Eng", "Ru"],
        ["DC_BB1_1QF1", "", ""],
        ["DC_OPU_IEDs_3PA1_IBB1", "", ""],
        ["String1", "Alarm List", "Лист Аварий"],
        [None],
        ["DC_IEDs_1A9_Something", "старый eng", ""],
    ]
    result, issues = logic.build(rows, "Лист1")
    assert [(r.signal, r.eng, r.ru, r.known) for r in result] == [
        ("DC_BB1_1QF1", "DC\\BB1\\1QF1", "ЩПТ\\I Секция шин\\1QF1 отключение", True),
        ("String1", "Alarm List", "Лист Аварий", True),
        ("DC_IEDs_1A9_Something", "старый eng", "", False),
    ]
    assert [(i.severity, i.code, i.row) for i in issues] == [("warning", "signals.unknown", 6)]


def test_empty_sheet_is_error() -> None:
    _, issues = logic.build([["Signal", "Eng", "Ru"]], "Лист1")
    assert [(i.severity, i.code) for i in issues] == [("error", "signals.empty")]


def test_feeder_from_second_column_starts_a_run() -> None:
    ins = "DC_OPU_IEDs_3A9_ISO685_Ins_Fail"
    rows: list[list[object]] = [
        [f"{ins}_D01_Ch01", "1QF1"],
        [f"{ins}_D01_Ch02", ""],
        [f"{ins}_D02_Ch12", "1QF24"],  # конец диапазона: совпадает с досчитанным, отсчёт не ломает
        [f"{ins}_D03_Ch01", "2QF1"],
        [f"{ins}_D03_Ch02"],
        ["DC_OPU_IEDs_3A9_ISO685_Dev_Fail_D03"],  # значений нет — формула
        ["DC_OPU_IEDs_5A9_ISO685_Ins_Fail_D01_Ch02"],  # другое устройство — формула
    ]
    result, issues = logic.build(rows, "Лист3")
    assert issues == []
    assert [r.ru.split("\\", 1)[1] for r in result] == [
        "Панель 1\\3A9 ISO685\\Снижение изоляции фидера 1QF1",
        "Панель 1\\3A9 ISO685\\Снижение изоляции фидера 1QF2",
        "Панель 1\\3A9 ISO685\\Снижение изоляции фидера 1QF24",
        "Панель 2\\3A9 ISO685\\Снижение изоляции фидера 2QF1",
        "Панель 2\\3A9 ISO685\\Снижение изоляции фидера 2QF2",
        "Панель 3\\3A9 ISO685\\Неисправность устройства 3A10.3",
        "Панель 5\\5A9 ISO685\\Снижение изоляции фидера 5QF2",
    ]
    # Eng не меняется
    assert result[0].eng == "DC_OPU_IEDs\\3A9\\Ins_Fail_D01_Ch01"


def test_second_column_not_a_feeder_is_ignored() -> None:
    # в старых исходниках во втором столбце лежит прежний Eng
    rows: list[list[object]] = [
        ["DC_IEDs_1A9_ISO685_Ins_Fail_D01_Ch02", "DC_IEDs_1A9_ISO685_Ins_Fail_D01_Ch02"]
    ]
    result, _ = logic.build(rows, "Лист3")
    assert result[0].ru.endswith("Панель 1\\1A9 ISO685\\Снижение изоляции фидера 1QF2")
