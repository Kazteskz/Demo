"""«Сигналы из SAS»: путь по проводам, и лист с двумя входами, собранный вручную (реле, клемма, резерв)."""

from app.domain.tools.kj.dismantling.page import Line, Text, build_page
from app.domain.tools.signals.sas_signals.extract import extract
from app.domain.tools.signals.sas_signals.model import Doubt, Kind, SignalPage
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
    assert project.channels[0].doubts == [Doubt.UNKNOWN_PIN, Doubt.INVERTED]
    assert [i.code for i in issues(project)] == ["sas_signals.unknown_pin", "sas_signals.inverted"]
    row = build_book(project)[0].rows[0]
    assert row[1] == "ДА" and Doubt.INVERTED.value in str(row[2])


def test_same_terminal_twice_and_text_without_wire() -> None:
    stray = _text("ОТКЛ F1", 600, 430, 10, vertical=True)
    first, second = _sheet(), _sheet()
    page = second.page
    changed = build_page(2, page.width, page.height, [*page.texts, *page.stamp, stray], page.lines)
    project = extract([first, SignalPage(changed, second.circles)])
    assert [c.doubts for c in project.of(Kind.SIGNAL)] == [[Doubt.SAME_TERMINAL]] * 2
    assert [(n.code, n.value) for n in project.lost] == [("text", "ОТКЛ F1, стр. 2 (=D00+W2)")]
