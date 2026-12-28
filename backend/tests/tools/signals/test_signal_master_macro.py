"""Листы EPLAN (.emp) из раскладки: образец — листы 33–38 ПС Боран, выгруженные из EPLAN P8 2.4."""

import re
from dataclasses import replace
from pathlib import Path
from xml.etree import ElementTree as ET

import pytest

from app.domain.tools.signals.signal_master.cabinets import CabinetMap
from app.domain.tools.signals.signal_master.cables import lay_cables
from app.domain.tools.signals.signal_master.macro import Sample, SampleError, build_macro, read_sample
from app.domain.tools.signals.signal_master.plan import Plan, Settings, build_plan, parse_modules
from app.domain.tools.signals.signal_master.source import Signal

SAMPLE = Path(__file__).resolve().parents[4] / "docs" / "сигналы еплан" / "Боран_33-38.emp"

needs_sample = pytest.mark.skipif(not SAMPLE.exists(), reason="нет docs/ с образцом листов ПС Боран")


@pytest.fixture(scope="module")
def sample() -> Sample:
    """Разобранный образец: тесты его не меняют."""
    return read_sample(SAMPLE.read_bytes())


def _signal(number: int, cabinet: str, strip: str = "-X1", text: str = "") -> Signal:
    """Сигнал с проводом 100+number и клеммой number."""
    return Signal(
        row=number, text=text or f"Сигнал {number}", cabinet=cabinet, description=f"Шкаф {cabinet}",
        strip=strip, pin=str(number), power=("-X13:7",), wire=str(100 + number),
        module="-K1", channel="1", relay="", page="", doubt="",
    )  # fmt: skip


def _plan(signals: list[Signal]) -> Plan:
    """Раскладка с листа 833."""
    return build_plan(signals, CabinetMap(), Settings("=X00+W1", 833, parse_modules("-A302.7 2.17"), power=5))


def _pages(content: bytes) -> list[ET.Element]:
    """Листы готового макроса."""
    return list(ET.fromstring(content).iter("O4"))


def _at(page: ET.Element, tag: str, y: str) -> dict[float, ET.Element]:
    """Элементы вида tag на высоте y по координате x."""
    found: dict[float, ET.Element] = {}
    for element in page.findall(tag):
        place = element.find("S40x1201")
        x, height = (place.attrib["A762"] if place is not None else element.attrib["A501"]).split("/")
        if height == y:
            found[float(x)] = element
    return found


def _prop(element: ET.Element, name: str, block: str = "P11") -> str | None:
    """Свойство EPLAN из блока элемента."""
    found = element.find(block)
    return found.get(name) if found is not None else None


@needs_sample
def test_sheet_has_only_planned_field_part(sample: Sample) -> None:
    signals = [_signal(1, "=W00+N1"), _signal(2, "=W00+N1"), _signal(3, "=E40+S0_VT1", "-X4.1")]
    content, issues = build_macro(sample, _plan(signals).slots, "Проба")
    (page,) = _pages(content)
    assert not issues
    assert page.get("A1101") == "833" and _prop(page, "P11012", "P49") == "833"
    assert _prop(page, "P11011") == "??_??@ДИСКРЕТНЫЕ ВХОДЫ МОДУЛЯ -A302.7;"
    texts = _at(page, "O30", "93")
    assert [texts[x].get("A511") for x in sorted(texts)] == [
        "??_??@Сигнал 1;", "??_??@Сигнал 2;", "??_??@Сигнал 3;", *["??_??@РЕЗЕРВ;"] * 5
    ]  # fmt: skip
    wires = _at(page, "O59", "70.5")
    assert {x: _prop(w, "P31011") for x, w in sorted(wires.items())} == {
        81: "W1.3+", 97: "101", 129: "102", 147: "W1.3+", 161: "103"
    }  # fmt: skip
    pins = _at(page, "O17", "56.5")
    assert [(_prop(p, "P20030"), p.find("P144") is not None) for _, p in sorted(pins.items())] == [
        ("7", True), ("1", True), ("2", False), ("7", True), ("3", True)
    ]  # fmt: skip
    assert [bool(p.get("A145")) for _, p in sorted(pins.items())] == [True, True, False, True, True]
    last = pins[161].find("P150")
    assert last is not None
    assert last.attrib == {"P1100": "E40", "P1200": "S0_VT1", "P20013": "X", "P20014": "4", "P20015": "1"}
    assert [_prop(p, "P20030") for _, p in sorted(_at(page, "O17", "82").items())] == ["5", "6"]
    x300 = _at(page, "O17", "230")
    assert [_prop(x300[x], "P20030") for x in sorted(x300)] == [f"2.{n}" for n in range(17, 25)]
    frames = _at(page, "O88", "69.5")
    assert {x: f.get("A1632") for x, f in frames.items()} == {40: "96/0", 138: "30/0"}


@needs_sample
def test_nothing_of_sample_field_part_is_left(sample: Sample) -> None:
    content, _ = build_macro(sample, _plan([_signal(1, "=K01+Q1")]).slots, "Проба")
    text = ET.tostring(_pages(content)[0], encoding="unicode")
    for foreign in ("W200", 'P20014="101"', 'P20014="301"', "ШС", "R1031", '"N1"'):
        assert foreign not in text


@needs_sample
def test_cables_cross_their_wires(sample: Sample) -> None:
    signals = [_signal(n, "=W00+N1" if n < 11 else "=K04+Q1") for n in range(1, 14)]
    slots = lay_cables(_plan(signals).slots, "=D00-W212", "2,5")
    content, issues = build_macro(sample, slots, "Проба")
    assert not issues
    found: dict[str, list[str | None]] = {}
    for page in _pages(content):
        lines = {e.attrib["A1"]: e for e in page.findall("O17") if _prop(e, "P20040")}
        for wire in page.findall("O59"):
            if (line := lines.get(wire.get("R1031", ""))) is None:
                continue
            number = _prop(line, "P20014", "P150") or ""
            assert _prop(wire, "P20014", "P150") == number and _prop(line, "P20046") is None
            x, width = (
                float(str(v).split("/")[0]) for v in (_prop(line, "A762", "S40x1201"), line.get("A191"))
            )
            assert x < float(str(_prop(wire, "A762", "S40x1201")).split("/")[0]) < x + width
            found.setdefault(f"{number} {_prop(line, 'P20100_1')}", []).append(_prop(wire, "P31004"))
    assert {k: sorted(int(c or 0) for c in v) for k, v in found.items()} == {
        "(=D00-W212*) NYCY (14x2,5)": [*range(1, 12)],
        "(=D00-W213*) NYCY (5x2,5)": [*range(1, 5)],
    }


@needs_sample
def test_long_name_stays_inside_narrow_frame(sample: Sample) -> None:
    signals = [
        _signal(1, "=W00+N1"),
        replace(_signal(2, "=D00+W12"), description="ОПУ. РЩ: Шкаф Sicam A8000"),
    ]
    content, _ = build_macro(sample, _plan(signals).slots, "Проба")
    frames = _pages(content)[0].findall("O88")
    corners = [[s.attrib["A501"] for s in f.findall("S53x5") if s.get("A501")] for f in frames]
    assert corners == [["0.83/-35"], ["0.83/-31.7"]]


@needs_sample
def test_occupied_cable_number_is_reported(sample: Sample) -> None:
    slots = lay_cables(_plan([_signal(1, "=W00+N1")]).slots, "=D00-W200", "1,5")
    assert [i.code for i in build_macro(sample, slots, "Проба")[1]] == ["signal_master.emp_cable"]


@needs_sample
def test_ids_are_unique_and_references_live(sample: Sample) -> None:
    content, _ = build_macro(
        sample, _plan([_signal(n, f"=K0{n % 4}+Q1") for n in range(1, 40)]).slots, "Проба"
    )
    pages = _pages(content)
    assert [p.get("A1101") for p in pages] == ["833", "834", "835", "836", "837"]
    ids = [e.attrib["A1"] for p in pages for e in p.iter() if e.tag.startswith("O") and "A1" in e.attrib]
    assert len(ids) == len(set(ids))
    for element in (e for p in pages for e in p.iter("S53x5")):
        assert element.attrib["R7"] in ids
        reference = element.get("A502", "")
        if re.fullmatch(r"(17|59|70|88)/\d+/\d+", reference):
            assert reference.rsplit("/", 1)[0] == element.attrib["R7"]


@needs_sample
def test_new_cabinets_are_in_structure(sample: Sample) -> None:
    content, _ = build_macro(sample, _plan([_signal(1, "=H12+U7")]).slots, "Проба")
    codes = {(e.get("A81"), e.get("A82")) for e in ET.fromstring(content).iter("O6")}
    assert {("1100", "H12"), ("1200", "U7")} <= codes


@needs_sample
def test_device_and_semicolon_are_reported(sample: Sample) -> None:
    signals = [_signal(1, "=W00+N1", "-P101"), _signal(2, "=W00+N1", text="Откл; QF1")]
    content, issues = build_macro(sample, _plan(signals).slots, "Проба")
    assert [i.code for i in issues] == ["signal_master.emp_device", "signal_master.emp_text"]
    assert "Откл, QF1;" in content.decode()


@pytest.mark.parametrize(
    "content",
    [b"PK\x03\x04", b"<a/>", b'<EplanPxfRoot Type="WindowMacro"/>', b'<EplanPxfRoot Type="PageMacro"/>'],
)
def test_wrong_file_is_refused(content: bytes) -> None:
    with pytest.raises(SampleError):
        read_sample(content)
