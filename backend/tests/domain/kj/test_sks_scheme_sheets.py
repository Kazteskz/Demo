"""Деление большой схемы на листы А3: кабели без потерь и повторов, читаемый текст, надписи о продолжении."""

from collections import Counter

import pytest

from app.domain.tools.kj.sks_scheme.directory import Directory
from app.domain.tools.kj.sks_scheme.drawing import Drawing, Polyline, Text
from app.domain.tools.kj.sks_scheme.links import Analysis, Cable, analyze
from app.domain.tools.kj.sks_scheme.schemes import parse_schemes
from app.domain.tools.kj.sks_scheme.sheets import readable, split
from tests.domain.kj.test_sks_scheme_layout import check_frame, check_routes

RULES = parse_schemes({"schemes": [{"name": "Медь", "file": "Схема_Медь", "brand": ["NYCY"]}]})


def scheme(links: list[tuple[str, str]]) -> Analysis:
    cables = [
        Cable(f"=D00-W{i}*", "NYCY", "7x1,5", f"={a}-X1", f"={b}-X1", "") for i, (a, b) in enumerate(links, 1)
    ]
    return analyze(cables, Directory(), RULES)


def numbers(drawing: Drawing) -> list[str]:
    return [e.cable for e in drawing.entities if isinstance(e, Polyline) and e.cable]


STAR = [("X00+W1", f"D{i:02}+U1") for i in range(1, 61)]
RING = [(f"D{i:03}+U1", f"D{(i + 1) % 90:03}+U1") for i in range(90)]
CHAINS = [
    ("X00+W1" if j == 0 else f"D{i}{j:02}+U1", f"D{i}{j + 1:02}+U1") for i in range(1, 9) for j in range(15)
]


@pytest.mark.parametrize("links", [STAR, RING, CHAINS], ids=["звезда", "кольцо", "цепочки"])
def test_big_scheme_is_split(links: list[tuple[str, str]]) -> None:
    analysis = scheme(links)
    drawings = split(analysis.schemes[0], analysis.nodes)
    assert len(drawings) > 1
    drawn = Counter(number for d in drawings for number in numbers(d))
    assert drawn == Counter(f"=D00-W{i}*" for i in range(1, len(links) + 1))  # каждый кабель один раз
    for number, drawing in enumerate(drawings, 1):
        assert readable(drawing)
        check_frame(drawing)
        check_routes(drawing)
        legend = next(e.text for e in drawing.entities if isinstance(e, Text) and "Лист" in e.text)
        assert f"Лист {number} из {len(drawings)}" in legend and "продолжение на лист" in legend


def test_small_scheme_is_one_sheet_without_notes() -> None:
    analysis = scheme(STAR[:5])
    [drawing] = split(analysis.schemes[0], analysis.nodes)
    assert not any("Лист" in e.text for e in drawing.entities if isinstance(e, Text))


def test_one_pair_is_not_split() -> None:
    analysis = scheme([("X00+W1", "X00+W2")] * 90)
    [drawing] = split(analysis.schemes[0], analysis.nodes)
    assert not readable(drawing) and len(numbers(drawing)) == 90
