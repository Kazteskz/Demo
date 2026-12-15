"""Компоновка схемы: ортогональные трассы, без прохода через блоки и наложений, подписи и таблички."""

from app.domain.tools.kj.sks_scheme.directory import parse_directory
from app.domain.tools.kj.sks_scheme.drawing import (
    CABLES_BUNDLE,
    CABLES_NEW,
    LABELS,
    NODES_UNKNOWN,
    BlockRef,
    Drawing,
    Polyline,
    Text,
)
from app.domain.tools.kj.sks_scheme.layout import LEGEND, build
from app.domain.tools.kj.sks_scheme.links import Cable, analyze
from app.domain.tools.kj.sks_scheme.schemes import parse_schemes

RULES = parse_schemes({"schemes": [{"name": "Медь", "file": "Схема_Медь", "brand": ["NYCY"]}]})
DIRECTORY = parse_directory(
    {
        "Шкафы": [
            ["Помещение", "Присоединение", "Экспликация"],
            *[["ОПУ", f"=W00+N{i}", f"Панель {i}"] for i in range(1, 12)],
            ["ОПУ", "=X00+W1", "Шкаф СМиУ SICAM PAS"],
        ]
    }
)[0]


def star_with_extras() -> Drawing:
    """Звезда из W1 на 11 панелей (пучок к N2), цепочка N1–N5–N9 и шкаф без справочника."""
    cables = [Cable(f"=D00-W{i}*", "NYCY", "7x1,5", "=X00+W1-X1", f"=W00+N{i}-X1", "") for i in range(1, 12)]
    cables += [
        Cable("=D00-W100*", "NYCY", "7x1,5", "=W00+N2-X1", "=X00+W1-X2", ""),
        Cable("=D00-W200*", "NYCY", "7x1,5", "=W00+N1-X1", "=W00+N5-X1", ""),
        Cable("=D00-W201*", "NYCY", "7x1,5", "=W00+N5-X1", "=W00+N9-X1", ""),
        Cable("=D00-W300*", "NYCY", "7x1,5", "=X00+W1-X3", "=D00+RR-X1", ""),
    ]
    assert DIRECTORY is not None
    analysis = analyze(cables, DIRECTORY, RULES)
    [scheme] = analysis.schemes
    return build(scheme, analysis.nodes)


def boxes(drawing: Drawing) -> list[tuple[float, float, float, float]]:
    """Прямоугольники блоков (x1, y1, x2, y2) по рамкам из определений блоков."""
    result = []
    for ref in (e for e in drawing.entities if isinstance(e, BlockRef)):
        frame = drawing.blocks[ref.name][0]
        assert isinstance(frame, Polyline) and frame.closed
        (_, _), (w, _), (_, h) = frame.points[0], frame.points[1], frame.points[2]
        result.append((ref.x, ref.y + h, ref.x + w, ref.y))
    return result


def cable_lines(drawing: Drawing) -> list[Polyline]:
    return [
        e
        for e in drawing.entities
        if isinstance(e, Polyline) and e.layer in (CABLES_NEW.name, CABLES_BUNDLE.name)
    ]


def segments(line: Polyline):
    return list(zip(line.points, line.points[1:], strict=False))


def _overlap(lo: float, hi: float, a: float, b: float) -> bool:
    """Отрезок [lo, hi] (или точка) заходит внутрь открытого интервала (a, b)."""
    return a < lo < b if lo == hi else lo < b and hi > a


def check_routes(drawing: Drawing) -> None:
    """Трассы ортогональны, не заходят внутрь блоков (касаться края в точке подключения можно)
    и не накладываются друг на друга на одной прямой."""
    rects = boxes(drawing)
    horizontal: list[tuple[float, float, float]] = []
    vertical: list[tuple[float, float, float]] = []
    for line in cable_lines(drawing):
        for (x1, y1), (x2, y2) in segments(line):
            assert x1 == x2 or y1 == y2, line
            for bx1, by1, bx2, by2 in rects:
                inside = _overlap(min(x1, x2), max(x1, x2), bx1, bx2) and _overlap(
                    min(y1, y2), max(y1, y2), by1, by2
                )
                assert not inside, (line, (bx1, by1, bx2, by2))
            if y1 == y2:
                horizontal.append((y1, min(x1, x2), max(x1, x2)))
            else:
                vertical.append((x1, min(y1, y2), max(y1, y2)))
    for items in (horizontal, vertical):
        for i, (c1, a1, b1) in enumerate(items):
            for c2, a2, b2 in items[i + 1 :]:
                assert not (abs(c1 - c2) < 0.01 and min(b1, b2) - max(a1, a2) > 0.01), (c1, a1, b1, a2, b2)


def test_routes() -> None:
    drawing = star_with_extras()
    assert len(cable_lines(drawing)) == 14  # 15 кабелей, W2 и W100 — один пучок
    check_routes(drawing)


def test_labels_bundle_table_and_unknown_layer() -> None:
    drawing = star_with_extras()
    texts = [e for e in drawing.entities if isinstance(e, Text) and e.layer == LABELS.name]
    tables = [t for t in texts if "\n" in t.text]
    assert [t.text for t in tables] == ["=D00-W2*\n=D00-W100*"]
    assert all(t.rotation == 90 for t in texts if t.text != LEGEND)
    assert LEGEND in {t.text for t in texts}
    frames = [e for e in drawing.entities if isinstance(e, Polyline) and e.layer == LABELS.name and e.closed]
    assert len(frames) == 1
    unknown = [e for e in drawing.entities if isinstance(e, BlockRef) and e.layer == NODES_UNKNOWN.name]
    assert len(unknown) == 1
    hub = max(boxes(drawing), key=lambda b: b[3])  # верхний блок — центральный шкаф
    assert hub[2] - hub[0] >= 70
