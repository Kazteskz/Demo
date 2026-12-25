"""Демонтаж кабелей: правила сверки, номера, перечень PAS и книга проверки — на небольших данных."""

import json

import pytest

from app.core.form_book import FormSheet, Formula
from app.core.issues import Severity
from app.domain.kj.table import Rows
from app.domain.tools.kj.a3_format.journal import CableRow, UnitRow
from app.domain.tools.kj.dismantling import diff, pas, report, review
from app.domain.tools.kj.dismantling.address import cabinet_key, cable_key, cable_tail, split_ends
from app.domain.tools.kj.dismantling.diff import Status
from app.domain.tools.kj.dismantling.found import Event
from app.domain.tools.kj.dismantling.merge import SasCable, SasProject, build_project
from app.domain.tools.kj.dismantling.page import Kind
from app.domain.tools.kj.dismantling.rules import Rules, RulesError, parse_rules
from app.tools.kj.dismantling import RULES_PATH

RULES = parse_rules(json.loads(RULES_PATH.read_text(encoding="utf-8")))
CABINETS = ["=D00+W1", "=D00+W2", "=D00+W3"]


def _cable(number: str, source: str, target: str, brand: str = "NYCY", uncertain: bool = False) -> SasCable:
    keys = tuple(cabinet_key(a) for a in (source, target) if a)
    return SasCable(number, brand, "7x2,5", 5, source, target, cabinets=keys, uncertain=uncertain)


def _project(*cables: SasCable, mothballed: set[str] | None = None) -> SasProject:
    return SasProject(list(cables), {}, mothballed or set(), [], {})


def _pas(*rows: tuple[str, str]) -> pas.PasList:
    header = ["Номер кабеля", "Тип", "Сечение", "Откуда", "Куда", "Примечание"]
    result, _ = pas.from_sheets(
        {"КЖ": [header, *([n, "NYCY", "7x2,5", "=A+B-1", "=A+C-1", t] for n, t in rows)]}
    )
    assert result is not None
    return result


KEEPING = ("=D00-WBT101", "Существующий кабель")


def _status(project: SasProject, new: pas.PasList, rules: Rules = RULES) -> dict[str, diff.Decision]:
    result = diff.compare(project, new, CABINETS, rules)
    return {d.cable.number: d for d in (*result.removed, *result.kept)}


def test_number_keys() -> None:
    assert cable_key("(=D00-W270*)") == cable_key("=D00-W270")
    assert cable_tail("=D00-W1R04") == "W1R04"
    assert cable_tail("=WOP100**") == "WOP100"


def test_ends_are_joined_with_rows_first() -> None:
    source, target = split_ends(["=D00+W2-K24.10", "=D00+W2-X13"], ["=E40+S0_VT1-X4", "=E40+S0_VT1-X5"])
    assert source == "=D00+W2-X13; -K24.10"
    assert target.startswith("=E40+S0_VT1-X4")


def test_rules_in_order() -> None:
    project = _project(
        _cable("=D00-WBT101", "=D00+W1-X1", "=E40+U1"),
        _cable("=E40+VT1-W1185", "=E40+S0_VT1-X4", "=E40+S1-XT1"),
        _cable("=D00-W270", "=D00+W2-X1", "=W00+N1-X1"),
        _cable("=D00-W1R04", "=D02+U1-F620", "=D03+U1-F603"),
        _cable("=D00-WS1", "=E01+U1", "=E02+U1"),
        _cable("=D00-W281", "=D00+W2-X7", "=D00+FirePanel-X?"),
        _cable("=D00-W260", "=D00+W2-X7", "=K01+Q1", uncertain=True),
    )
    found = _status(project, _pas(KEEPING, ("=D00-W1R01*", "")))
    assert {n: (d.status, d.included) for n, d in found.items()} == {
        "=D00-WBT101": (Status.KEEP, False),  # существующий в PAS важнее сносимого шкафа
        "=E40+VT1-W1185": (Status.KEEP, False),  # местный кабель ОРУ
        "=D00-W270": (Status.REMOVE, True),
        "=D00-W1R04": (Status.REMOVE, True),  # кольцо заменено, хотя шкафы не сносятся
        "=D00-WS1": (Status.KEEP, False),  # линии WS в новом проекте нет
        "=D00-W281": (Status.REVIEW, True),
        "=D00-W260": (Status.REVIEW, True),
    }


def test_replacement_line_works_without_station_prefix() -> None:
    project = _project(_cable("=D00-WOP", "=D00+A_PATCH", "=D00+D_PATCH"), mothballed={"=D00+D_PATCH"})
    decision = _status(project, _pas(KEEPING, ("=WOP100**", "")))["=D00-WOP"]
    assert (decision.status, decision.included, decision.pas) == (Status.REVIEW, True, "=WOP100**")
    assert "консервации" in decision.reason


def test_disputed_number_needs_its_twin() -> None:
    old, twin = _cable("=D00-W140", "=D00+W2-X13", "=E40+S0"), _cable("=D00-W1140", "=D00+W2-X13", "=E40+S0")
    both = _status(_project(old, twin), _pas(KEEPING))
    assert both["=D00-W140"].disputed and not both["=D00-W140"].included
    assert both["=D00-W140"].group == 13
    assert both["=D00-W1140"].included
    alone = _status(_project(old), _pas(KEEPING))["=D00-W140"]
    assert alone.included and alone.unknown_group and alone.status is Status.REVIEW
    assert alone.group == RULES.other


def test_cabinets_from_form() -> None:
    assert diff.parse_cabinets(" =D00+W1, =D00+W2;\n=D00+W1 ") == ["=D00+W1", "=D00+W2"]
    result = diff.compare(_project(_cable("=D00-W270", "=D00+W2", "=A+B")), _pas(KEEPING), ["=D00+W9"], RULES)
    assert result.missing_cabinets == ["=D00+W9"]
    assert result.removed == []


@pytest.mark.parametrize(
    ("number", "group"),
    [
        ("=DC-W300", 1),
        ("=D00-W329", 12),
        ("=B00-W1R04", 2),
        ("=D00-WER1", 4),
        ("=D00-WE1", 9),
        ("=D00-WEE", 10),
    ],
)
def test_groups_by_number(number: str, group: int) -> None:
    assert RULES.group_of(number) == group


def test_broken_rules_are_reported() -> None:
    with pytest.raises(RulesError):
        parse_rules({"groups": [{"number": 1, "priority": 1, "title": "Т", "pattern": "("}]})


def test_pas_marks_and_problems() -> None:
    header = ["Номер кабеля", "Откуда", "Куда", "Примечание"]
    rows: Rows = [
        header,
        ["=D00-W1*", "=A+B", "=A+C", ""],
        ["=D00-W2", "=A+B", "=A+C", "Вновь прокладываемый"],
        ["=D00-W3", "=A+B", "=A+C", ""],
        ["=D00-W4", "=A+B", "=A+C", "Демонтируемый кабель"],
        ["=D00-W3*", "=A+B", "=A+C", ""],
    ]
    result, issues = pas.from_sheets({"Титул": [["что-то"]], "KAB": rows})
    assert result is not None
    assert set(result.new) == {cable_key(n) for n in ("=D00-W1", "=D00-W2", "=D00-W3")}
    assert set(result.keep) == {cable_key("=D00-W3")}
    assert {i.code for i in issues} == {"pas.dismantled", "pas.both"}


def test_pas_without_table_is_error() -> None:
    result, issues = pas.from_sheets({"Лист1": [["что-то"]]})
    assert result is None
    assert any(i.severity is Severity.ERROR for i in issues)


def test_empty_sas_is_error() -> None:
    project = build_project([])
    assert [i.code for i in report.sas_issues(project)] == ["kjd.no_cables"]
    project = SasProject([_cable("=D00-W1", "=A+B", "=A+C")], {}, set(), [], {Kind.JOURNAL: 1})
    assert "Ряды зажимов" in {i.value for i in report.sas_issues(project)}


def test_events_of_kept_cables_are_only_info() -> None:
    project = _project(
        _cable("=E40+VT1-W1", "=E40+A", "=E40+B"), _cable("=D00-W270", "=D00+W2-X1", "=W00+N1-X1")
    )
    project.events = [Event("=E40+VT1-W1", "", "Нет типа."), Event("=D00-W270", "", "Нет типа.")]
    result = diff.compare(project, _pas(KEEPING), CABINETS, RULES)
    values = [i.value for i in report.event_issues(report.build_events(project, result, lambda _: False))]
    assert "=D00-W270" in values and "=E40+VT1-W1" not in values
    assert "=W00+N1" in values  # шкафа нет в справочнике
    assert "=D00+W1" in values  # сносимый шкаф без кабелей


def _book() -> dict[str, list[list[object]]]:
    """Книга проверки как её вернёт чтение Excel."""
    project = _project(
        _cable("=D00-W270", "=D00+W2-X1", "=W00+N1-X1"),
        _cable("=DC-W300", "=D00+COM", "=D00+W3-X100"),
        _cable("=E40+VT1-W1185", "=E40+S0", "=E40+S1"),
    )
    result = diff.compare(project, _pas(KEEPING), CABINETS, RULES)
    sheets = review.build_book(
        result,
        [],
        RULES.titles(),
        lambda ends: f"Шкаф {ends[:4]}",
        lambda n: RULES.group_of(n) or RULES.other,
    )

    def rows(sheet: FormSheet) -> list[list[object]]:
        cells: list[list[object]] = [
            [v.value if isinstance(v, Formula) else v for v in row] for row in sheet.rows
        ]
        return [[c.title for c in sheet.columns], *cells]

    return {sheet.name: rows(sheet) for sheet in sheets}


def test_book_becomes_journal_by_groups() -> None:
    rows, issues = review.read_book(_book(), RULES.titles())
    assert issues == []
    assert rows is not None
    titles = [r.name for r in rows if isinstance(r, UnitRow)]
    assert titles == [RULES.titles()[1], RULES.titles()[11]]
    cables = [r for r in rows if isinstance(r, CableRow)]
    assert [c.number for c in cables] == ["(=DC-W300)", "(=D00-W270)"]
    assert cables[1].source == "Шкаф =D00\n=D00+W2-X1"
    assert cables[1].note == "Демонтируемый кабель"


def test_answers_of_engineer_are_used() -> None:
    book = _book()
    book[review.REMOVED_SHEET][1][0] = "НЕТ"
    kept = book[review.KEPT_SHEET]
    back = next(r for r in kept if r[0] == "=E40+VT1-W1185")
    back[7] = "да"
    rows, issues = review.read_book(book, RULES.titles())
    assert rows is not None
    assert [r.number for r in rows if isinstance(r, CableRow)] == ["(=D00-W270)", "(=E40+VT1-W1185)"]
    assert [r.name for r in rows if isinstance(r, UnitRow)][-1] == "Прочие кабели"
    assert issues == []


def test_uncertain_mark_stays_out_of_journal() -> None:
    book = _book()
    sheet = book[review.REMOVED_SHEET]
    brand, cores = sheet[0].index("Тип"), sheet[0].index("Сечение")
    sheet[1][brand], sheet[1][cores] = "NYCY (уточн.)", "4x2,5 (уточн.)"
    sheet[2][brand], sheet[2][cores] = "(Уточн)", ""
    rows, issues = review.read_book(book, RULES.titles())
    assert rows is not None
    cables = [r for r in rows if isinstance(r, CableRow)]
    assert sorted((c.brand, c.cores) for c in cables) == [("", ""), ("NYCY", "4x2,5")]
    assert [i.code for i in issues] == ["kjd.uncertain"] * 2
    assert "без пометки" in issues[0].message and "пустой" in issues[1].message


def test_missing_answer_and_foreign_book_are_errors() -> None:
    book = _book()
    book[review.REMOVED_SHEET][1][0] = ""
    rows, issues = review.read_book(book, RULES.titles())
    assert rows is None and [i.code for i in issues] == ["kjd.answer"]
    rows, issues = review.read_book({"Лист1": []}, RULES.titles())
    assert rows is None and [i.code for i in issues] == ["kjd.no_sheet"]
