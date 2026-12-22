"""Компоновка схемы: ортогональные трассы без прохода через блоки, наложений и пересечений; подписи."""

from app.domain.tools.kj.sks_scheme.directory import parse_directory
from app.domain.tools.kj.sks_scheme.drawing import (
    CABLES_NEW,
    FRAME,
    LABELS,
    NODES_UNKNOWN,
    Drawing,
    Polyline,
    Text,
    bounds,
)
from app.domain.tools.kj.sks_scheme.layout import FRAME_H, FRAME_MARGIN, FRAME_W, LEGEND, PITCH, build
from app.domain.tools.kj.sks_scheme.links import Cable, analyze
from app.domain.tools.kj.sks_scheme.schemes import parse_schemes

RULES = parse_schemes({"schemes": [{"name": "Медь", "file": "Схема_Медь", "brand": ["NYCY"]}]})
DIRECTORY = parse_directory(
    {
        "Шкафы": [
            ["Присоединение", "Полное наименование в проекте PAS"],
            *[[f"=W00+N{i}", f"ОПУ: Панель {i}"] for i in range(1, 12)],
            ["=X00+W1", "ОПУ: Шкаф СМиУ SICAM PAS"],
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
    """Рамки шкафов (x1, y1, x2, y2)."""
    result = []
    for frame in (e for e in drawing.entities if isinstance(e, Polyline) and e.closed):
        (x1, y2), _, (x2, y1), _ = frame.points
        result.append((x1, y1, x2, y2))
    return result


def cable_lines(drawing: Drawing) -> list[Polyline]:
    return [e for e in drawing.entities if isinstance(e, Polyline) and e.layer == CABLES_NEW.name]


type Points = tuple[tuple[float, float], ...]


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


def crossings(drawing: Drawing) -> int:
    """Число пересечений линий разных кабелей (горизонталь одной через вертикаль другой, не в концах)."""
    horizontal: list[tuple[int, float, float, float]] = []  # (линия, y, x1, x2)
    vertical: list[tuple[int, float, float, float]] = []  # (линия, x, y1, y2)
    for index, line in enumerate(cable_lines(drawing)):
        for (x1, y1), (x2, y2) in segments(line):
            if y1 == y2:
                horizontal.append((index, y1, min(x1, x2), max(x1, x2)))
            else:
                vertical.append((index, x1, min(y1, y2), max(y1, y2)))
    return sum(
        1
        for hi, y, x1, x2 in horizontal
        for vi, x, y1, y2 in vertical
        if hi != vi and x1 < x < x2 and y1 < y < y2
    )


def check_frame(drawing: Drawing) -> None:
    """Схема вместе с надписями — по середине прямоугольника для листа А3, с отступом от краёв."""
    assert bounds(drawing.entities) == (0, 0, FRAME_W, FRAME_H)  # метки углов
    x1, y1, x2, y2 = bounds(e for e in drawing.entities if e.layer != FRAME.name)
    assert min(x1, y1) >= FRAME_MARGIN - 0.01
    assert abs(x1 + x2 - FRAME_W) < 0.01 and abs(y1 + y2 - FRAME_H) < 0.01


def test_huge_scheme_fits_frame() -> None:
    """Звезда на 60 шкафов, цепочка на 40 и 15 отдельных пар: помещаются, хотя и с мелким текстом."""
    pairs = [("=X00+W1", f"=A{i}+U1") for i in range(60)]
    pairs += [(f"=B{i}+U1", f"=B{i + 1}+U1") for i in range(40)]
    pairs += [(f"=C{i}+U1", f"=C{i}+U2") for i in range(15)]
    cables = [
        Cable(f"=D00-W{i}*", "NYCY", "7x1,5", f"{a}-X1", f"{b}-X1", "") for i, (a, b) in enumerate(pairs)
    ]
    assert DIRECTORY is not None
    analysis = analyze(cables, DIRECTORY, RULES)
    drawing = build(analysis.schemes[0], analysis.nodes)
    check_frame(drawing)
    check_routes(drawing)
    assert 0 < drawing.scale < 1
    assert len(cable_lines(drawing)) == len(pairs)


def test_routes() -> None:
    drawing = star_with_extras()
    assert len(cable_lines(drawing)) == 15  # каждый кабель — своя линия, W2 и W100 идут параллельно
    check_routes(drawing)
    check_frame(drawing)
    assert crossings(drawing) == 0


def test_labels_one_per_cable_and_unknown_layer() -> None:
    drawing = star_with_extras()
    texts = [e for e in drawing.entities if isinstance(e, Text) and e.layer == LABELS.name]
    numbers = sorted(t.text for t in texts if t.text != LEGEND)
    assert len(numbers) == 15 == len(set(numbers))
    assert "(=D00-W100*)" in numbers and "(=D00-W2*)" in numbers
    assert all("\n" not in t.text for t in texts)
    assert LEGEND in {t.text for t in texts}
    assert not [e for e in drawing.entities if isinstance(e, Polyline) and e.layer == LABELS.name]
    unknown = [
        e for e in drawing.entities if isinstance(e, Polyline) and e.closed and e.layer == NODES_UNKNOWN.name
    ]
    assert len(unknown) == 1
    hub = max(boxes(drawing), key=lambda b: b[2] - b[0])  # центральный шкаф — над всем первым рядом
    assert hub[2] - hub[0] >= 70


def test_rays_from_hub_are_straight_and_pair_is_parallel() -> None:
    drawing = star_with_extras()
    hx1, hy1, hx2, hy2 = max(boxes(drawing), key=lambda b: b[2] - b[0])

    def touches_hub(x: float, y: float) -> bool:
        return hx1 <= x <= hx2 and hy1 <= y <= hy2

    rays = [
        line.points
        for line in cable_lines(drawing)
        if len(line.points) == 2 and any(touches_hub(x, y) for x, y in line.points)
    ]
    # Все кабели центрального шкафа — прямые лучи (вниз или вбок): 12 шкафов, к N2 два кабеля
    assert len(rays) == 13

    # Два кабеля к N2 — параллельные линии одной длины на расстоянии PITCH
    def parallel(p: Points, q: Points) -> bool:
        (px1, py1), (px2, py2) = p
        (qx1, qy1), (qx2, qy2) = q
        if px1 == px2 and qx1 == qx2:  # вертикальные
            return abs(abs(px1 - qx1) - PITCH) < 0.01 and {py1, py2} == {qy1, qy2}
        return abs(abs(py1 - qy1) - PITCH) < 0.01 and {px1, px2} == {qx1, qx2}

    assert any(parallel(p, q) for i, p in enumerate(rays) for q in rays[i + 1 :])


def test_long_chain_is_split_in_two_branches() -> None:
    """Цепочка из 9 шкафов: центр — средний, под ним по 4 шкафа в ветке, а не 8 в столбец."""
    chain = [
        Cable(f"=D00-W{i}", "NYCY", "7x1,5", f"=W00+N{i}-X1", f"=W00+N{i + 1}-X1", "") for i in range(1, 9)
    ]
    assert DIRECTORY is not None
    analysis = analyze(chain, DIRECTORY, RULES)
    drawing = build(analysis.schemes[0], analysis.nodes)
    check_routes(drawing)
    assert len({round(box[3]) for box in boxes(drawing)}) == 5
