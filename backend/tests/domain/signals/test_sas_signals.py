"""«Сигналы из SAS»: путь по проводам, и лист с двумя входами, собранный вручную (реле, клемма, резерв)."""

from app.domain.tools.kj.dismantling.page import Line, Page, Text, build_page
from app.domain.tools.signals.sas_signals.extract import extract
from app.domain.tools.signals.sas_signals.links import Link, LinkFollower, parse_link
from app.domain.tools.signals.sas_signals.model import Channel, Doubt, Kind, SignalPage
from app.domain.tools.signals.sas_signals.report import build_book, issues
from app.domain.tools.signals.sas_signals.wires import Circle, Wire, Wiring


def test_crossing_is_not_a_connection() -> None:
    signal, crossing = Wire((10, 0), (10, 100)), Wire((0, 50), (90, 50))
    net = Wiring([signal, crossing], []).trace(signal, (10, 0))
    assert net.wires == [signal]
    joined = Wire((10, 60), (90, 60))
    assert len(Wiring([signal, joined], []).trace(signal, (10, 0)).wires) == 2


def test_joint_mark_over_wire_does_not_connect_to_bus() -> None:
    # короткий отрезок знака соединения лежит на проводе и кончается ровно на чужой шине
    signal, mark, bus = Wire((10, 0), (10, 100)), Wire((10, 40), (10, 50)), Wire((0, 50), (90, 50))
    net = Wiring([signal, mark, bus], []).trace(signal, (10, 0))
    assert net.wires == [signal]


def test_terminal_passes_only_to_the_opposite_side() -> None:
    terminal = Circle(10, 50, 2)
    above, supply, below = Wire((10, 0), (10, 48)), Wire((8, 50), (8.5, 0)), Wire((10, 52), (10, 90))
    wiring = Wiring([above, supply, below], [terminal])
    net = wiring.trace(above, (10, 0))
    assert below in net.wires and supply not in net.wires
    assert [c for _, c in net.circles] == [terminal]
    assert wiring.trace(above, (10, 0), lambda _: True).wires == [above]


def _box(x0: float, x1: float, top: float, bottom: float, dashed: bool = False) -> list[Line]:
    """Стороны прямоугольника."""
    return [
        Line(x0, x1, top, top, dashed),
        Line(x0, x1, bottom, bottom, dashed),
        Line(x0, x0, top, bottom, dashed),
        Line(x1, x1, top, bottom, dashed),
    ]


def _text(text: str, x: float, y: float, size: float = 7, vertical: bool = False) -> Text:
    """Надпись с левым верхним углом (x, y)."""
    length = len(text) * size * 0.55
    if vertical:
        return Text(text, x, x + size, y, y + length, True)
    return Text(text, x, x + length, y, y + size, False)


def _sheet(pin: str = "8", contact: str = "14") -> SignalPage:
    """Лист =D00+W2/41: E0.0 через реле на клемму =W00+N2 -X9; к E0.1…E0.3 ничего не подключено."""
    texts = [
        _text("-A404", 60, 60, 10),
        _text("6MD1021-0AA00", 700, 60),
        _text("=W00+N2", 60, 640, 10),
        _text("ЩПТ СВ", 60, 652),
        _text("-X9", 170, 595, 10),
        _text(pin, 206, 597),
        _text("-K21.01", 160, 330, 10, vertical=True),
        _text("ОТКЛ 1SF3", 189, 430, 10, vertical=True),
        _text("ШУ1 SAS", 201, 430, 10, vertical=True),
        _text("133", 192, 540, vertical=True),
        _text("=", 1000, 745),
        _text("D00", 1006, 745),
        _text("+", 1000, 756),
        _text("W2", 1006, 756),
        _text('ПС-220кВ "Боран"', 500, 760),
    ]
    lines = [
        *_box(50, 900, 580, 670, dashed=True),
        *_box(180, 240, 320, 370),
        Line(200, 200, 130, 320),
        Line(200, 200, 370, 598),
    ]
    for number in range(4):
        texts.append(_text(f"E0.{number}", 195 + 100 * number, 110))
        if number:
            lines.append(Line(200 + 100 * number, 200 + 100 * number, 130, 160))
    texts += [_text(contact, 202, 310), _text("A1", 202, 372)]
    return SignalPage(build_page(1, 1100, 800, texts, lines), [Circle(200, 600, 2)])


def test_signal_through_relay_to_field_terminal() -> None:
    project = extract([_sheet()])
    (signal,) = project.of(Kind.SIGNAL)
    assert (signal.module, signal.name) == ("=D00+W2-A404", "E0.0")
    assert (signal.relay, signal.contact) == ("-K21.01", "14")
    assert signal.text == "ОТКЛ 1SF3 ШУ1 SAS"
    assert (signal.cabinet, signal.description) == ("=W00+N2", "ЩПТ СВ")
    assert (signal.strip, signal.terminal, signal.wire) == ("-X9", "8", "133")
    assert [c.name for c in project.of(Kind.SPARE)] == ["E0.1", "E0.2", "E0.3"]
    assert project.substation == "Боран"
    assert issues(project) == []


def test_doubtful_signal_is_marked() -> None:
    project = extract([_sheet(pin="?", contact="12")])
    assert project.channels[0].terminal == "?"
    assert project.channels[0].doubts == [Doubt.INVERTED]
    assert [i.code for i in issues(project)] == ["sas_signals.inverted"]
    row = build_book(project)[0].rows[0]
    assert row[1] == "ДА" and Doubt.INVERTED.value in str(row[2])


def test_spare_with_wired_relay_is_checked() -> None:
    sheet = _sheet()
    texts = [t for t in sheet.page.texts if t.text not in {"ОТКЛ 1SF3", "ШУ1 SAS"}]
    texts.append(_text("РЕЗЕРВ", 189, 430, 10, vertical=True))
    page = build_page(1, 1100, 800, [*texts, *sheet.page.stamp], sheet.page.lines)
    project = extract([SignalPage(page, sheet.circles)])
    (signal,) = project.of(Kind.SIGNAL)
    assert (signal.text, signal.terminal, signal.doubts) == ("РЕЗЕРВ", "8", [Doubt.SPARE_WIRED])


def test_same_terminal_twice_and_text_without_wire() -> None:
    stray = _text("ОТКЛ F1", 600, 430, 10, vertical=True)
    first, second = _sheet(), _sheet()
    page = second.page
    changed = build_page(2, page.width, page.height, [*page.texts, *page.stamp, stray], page.lines)
    project = extract([first, SignalPage(changed, second.circles)])
    assert [c.doubts for c in project.of(Kind.SIGNAL)] == [[Doubt.SAME_TERMINAL]] * 2
    assert [(n.code, n.value) for n in project.lost] == [("text", "ОТКЛ F1, стр. 2 (=D00+W2)")]


def test_parse_link() -> None:
    assert parse_link("34.3/3601") == Link("", "", "34", "3", "3601")
    assert parse_link("3601/48.3") == Link("", "", "48", "3", "3601")
    assert parse_link("+W1/31.2/MAIN1") == Link("", "+W1", "31", "2", "MAIN1")
    assert parse_link("11.a.5/3601") == Link("", "", "11.a", "5", "3601")
    assert parse_link("3601") is None


def _linked_sheet(number: int, answer: str, wires: tuple[str, str] = ("36011", "3601")) -> SignalPage:
    """Лист 34: стрелка 3601/<answer>, шина и две клеммы =D40+S0_VT1 с проводами wires."""
    texts = [
        _text("3601/", 304, 97.5, 5),
        _text(answer, 319, 97.5, 5),
        _text("=D40+S0_VT1", 60, 640, 10),
        _text("-X02", 65, 595, 10),
    ]
    lines = [*_box(50, 400, 580, 670, dashed=True), Line(100, 300, 100, 100)]
    for x, pin, wire in ((100, "6", wires[0]), (150, "5", wires[1])):
        texts += [_text(pin, x + 6, 597), _text(wire, x - 8, 500, vertical=True)]
        lines.append(Line(x, x, 100, 598))
    page = Page(number, 1100, 800, texts, [], lines, function="=D00", location="+W2", sheet="34")
    return SignalPage(page, [Circle(100, 600, 2), Circle(150, 600, 2)])


def _follow(*targets: SignalPage, link: str = "34.3/3601") -> Channel:
    """Сигнал листа 48, цепь которого уходит по ссылке link."""
    source = Page(1, 1100, 800, [], [], [], function="=D00", location="+W2", sheet="48")
    channel = Channel(source, "=D00+W2-A405", "6MD1021", "E3.2", text="Потеря", link=link)
    channel.doubts = [Doubt.OTHER_SHEET]
    LinkFollower([SignalPage(source), *targets], {1: 7}).follow([channel])
    return channel


def test_link_is_followed_to_terminal_with_the_same_wire() -> None:
    found = _follow(_linked_sheet(2, "48.3"))
    assert (found.cabinet, found.strip, found.terminal, found.wire) == ("=D40+S0_VT1", "-X02", "5", "3601")
    assert found.followed and found.doubts == []
    # номера проводов на листе другие: берётся ближайшая клемма, и её нужно проверить
    assert _follow(_linked_sheet(2, "48.3", ("1", "2"))).doubts == [Doubt.BY_LINK]


def test_link_without_answering_arrow_stays_unresolved() -> None:
    for channel in (
        _follow(_linked_sheet(2, "47.3")),  # стрелка ведёт на другой лист
        _follow(_linked_sheet(2, "48.3"), link="35.3/3601"),  # такого листа нет
        _follow(_linked_sheet(2, "48.3"), link="34.3/W2.3+"),  # питание шкафов SAS
    ):
        assert not channel.followed and channel.terminal == "" and channel.doubts == [Doubt.OTHER_SHEET]


def test_link_chooses_answer_among_sheets_with_the_same_number() -> None:
    assert _follow(_linked_sheet(2, "47.3"), _linked_sheet(3, "48.3")).terminal == "5"
