"""Пометки «Проверки проекта»: у каких рамок есть выноска и что в ней написано."""

from app.domain.tools.review.project_check.model import Box, Finding, Level
from app.tools.review.project_check import _marks, _numbers


def finding(
    value: str, boxes: list[Box], level: Level = Level.MINOR, others: tuple[tuple[int, Box], ...] = ()
) -> Finding:
    return Finding(
        "Текст/слово",
        level,
        "Похоже на опечатку",
        value,
        f"Возможно: {value}!",
        "",
        1,
        tuple(boxes),
        others,
    )


def test_note_only_at_first_place() -> None:
    marks = _marks(
        [finding("адатер", [(0, 0, 9, 9), (0, 20, 9, 29)]), finding("шкав", [(0, 40, 9, 49)], Level.INFO)]
    )
    assert [(m.label, m.note) for m in marks] == [
        ("1", "1. Похоже на опечатку: адатер. Возможно: адатер!."),
        ("1", ""),
        ("2", ""),
    ]


def test_same_findings_share_note() -> None:
    marks = _marks([finding(str(n), [(0, n * 20, 9, n * 20 + 9)]) for n in range(4)])
    assert [m.note for m in marks] == ["1–4. Похоже на опечатку.", "", "", ""]
    assert len(marks[0].anchors) == 4  # линия выноски может идти к любой из рамок
    assert _numbers([5, 1, 2, 3, 9]) == "1–3, 5, 9"


def test_repeated_on_many_pages_explained_once() -> None:
    others = tuple((page, (0.0, 0.0, 9.0, 9.0)) for page in range(2, 9))
    marks = _marks([finding("Проверл", [(0, 0, 9, 9)], others=others)])
    assert len(marks) == 8 and [m.page for m in marks if m.note] == [1]
