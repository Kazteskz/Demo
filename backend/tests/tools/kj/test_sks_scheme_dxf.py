"""DXF схем СКС: надписи внутри рамок шкафов, пунктир — штрихами, у линии свой блок (для EPLAN P8 2.4)."""

import itertools
import math
from pathlib import Path

from ezdxf import bbox
from ezdxf.entities.insert import Insert
from ezdxf.filemanagement import readfile

from app.domain.tools.kj.sks_scheme.directory import parse_directory
from app.domain.tools.kj.sks_scheme.drawing import CABLES_EXIST, DASH_GAP, Polyline, dashes
from app.domain.tools.kj.sks_scheme.layout import build
from app.domain.tools.kj.sks_scheme.links import Cable, analyze
from app.domain.tools.kj.sks_scheme.schemes import parse_schemes
from app.tools.kj.sks_scheme import write_scheme

LONG_NAME = "Шкаф защиты и управления выключателем и автоматики управления трансформатором Т-1 220кВ"
LONG_CODE = "=СГП+RP50S_A74_WWWWWWWWWWWWWWWWWWWWWW"


def check_simple(path: Path) -> None:
    """В модели — ломаные, однострочные тексты и блоки пунктирных линий; всё синее, тип линии не нужен."""
    doc = readfile(path)
    model = doc.modelspace()
    assert {e.dxftype() for e in model} <= {"LWPOLYLINE", "TEXT", "INSERT"}
    inserts = [e for e in model if isinstance(e, Insert)]
    assert {e.dxf.layer for e in inserts} <= {CABLES_EXIST.name}
    assert not model.query(f"LWPOLYLINE[layer=='{CABLES_EXIST.name}']")  # отдельных штрихов в модели нет
    assert len({e.dxf.name for e in inserts}) == len(inserts)  # у каждой линии свой блок
    dashes_ = [part for e in inserts for part in e.virtual_entities()]
    assert all(e.dxf.color == 5 for e in [*model, *dashes_])
    assert {layer.dxf.linetype for layer in doc.layers} == {"Continuous"}


def check_text_inside(path: Path) -> None:
    """Каждая надпись на слоях шкафов — внутри своей секции рамки, не касается линий и соседних строк."""
    model = readfile(path).modelspace()
    for layer in ("NODES", "NODES_UNKNOWN"):
        lines = [bbox.extents([e]) for e in model.query(f"LWPOLYLINE[layer=='{layer}']")]
        frames = [b for b in lines if b.size.y > 1]
        texts = [(e.dxf.text, bbox.extents([e])) for e in model.query(f"TEXT[layer=='{layer}']")]
        assert len(texts) >= len(frames)
        for text, box in texts:
            [frame] = [f for f in frames if f.inside(box.center)]
            assert frame.extmin.x + 1 < box.extmin.x and box.extmax.x < frame.extmax.x - 1, text
            assert frame.extmin.y < box.extmin.y and box.extmax.y < frame.extmax.y, text
            for line in (b for b in lines if b.size.y < 1 and b.extmin.x < box.center.x < b.extmax.x):
                assert not box.extmin.y <= line.extmin.y <= box.extmax.y, text
            assert not any(box.has_intersection(other) for _, other in texts if other is not box), text


def check_labels_between_lines(path: Path) -> None:
    """Подпись кабеля не ближе половины высоты букв к любой линии; у концов подписи — 0,4."""
    model = readfile(path).modelspace()
    lines = [
        bbox.extents([part])
        for e in model
        if e.dxftype() != "TEXT"
        for part in (e.virtual_entities() if isinstance(e, Insert) else [e])
        if len(list(part.vertices())) == 2  # pyright: ignore[reportAttributeAccessIssue]
    ]
    for text in model.query("TEXT[layer=='LABELS_CALLOUTS']"):
        if not text.dxf.text.startswith("("):  # примечание под схемой
            continue
        box, h = bbox.extents([text]), text.dxf.height
        along, across = (0.5 * h, 0.4 * h) if text.dxf.rotation else (0.4 * h, 0.5 * h)
        assert not any(
            box.extmin.x - along < b.extmax.x
            and b.extmin.x < box.extmax.x + along
            and box.extmin.y - across < b.extmax.y
            and b.extmin.y < box.extmax.y + across
            for b in lines
        ), text.dxf.text


def test_long_names_fit(tmp_path: Path) -> None:
    rooms = "Общеподстанционный пункт управления, релейный зал второго этажа"
    directory = parse_directory(
        {
            "Шкафы": [
                ["Присоединение", "Полное наименование в проекте PAS"],
                ["=X00+W1", "ОПУ: Шкаф СМиУ"],
                ["=D01+U1", f"{rooms}: {LONG_NAME}"],
                ["=D02+U1", "ОПУ: Электротрансформаторноподстанционнооборудование"],
                [LONG_CODE, f"ОПУ: {LONG_NAME} {LONG_NAME}"],
            ]
        }
    )[0]
    assert directory is not None
    codes = ["=D01+U1", "=D02+U1", LONG_CODE, "=D09+U1"]
    cables = [Cable(f"=D00-W{i}", "NYCY", "7x1,5", "=X00+W1-X1", c, "") for i, c in enumerate(codes)]
    rules = parse_schemes({"schemes": [{"name": "Медь", "file": "Схема_Медь", "brand": ["NYCY"]}]})
    analysis = analyze(cables, directory, rules)
    path = tmp_path / "Схема.dxf"
    write_scheme(path, build(analysis.schemes[0], analysis.nodes))
    check_simple(path)
    check_text_inside(path)
    check_labels_between_lines(path)
    text = " ".join(e.dxf.text for e in readfile(path).modelspace().query("TEXT[layer=='NODES']"))
    assert LONG_NAME in text and rooms in text and LONG_CODE in text  # ничего не обрезано
    plan = [e for e in build(analysis.schemes[0], analysis.nodes).entities if e.layer == CABLES_EXIST.name]
    inserts = [e for e in readfile(path).modelspace() if isinstance(e, Insert)]
    assert sorted(e.dxf.name for e in inserts) == [f"CABLE__D00_W{i}" for i in range(4)]
    for line, insert in zip(plan, inserts, strict=True):  # блок стоит на месте линии
        assert isinstance(line, Polyline)
        box, xs, ys = bbox.extents([insert]), *zip(*line.points, strict=True)
        assert box.extmin.isclose((min(xs), min(ys))) and box.extmax.isclose((max(xs), max(ys)))


def test_dashes_cover_line_with_corners_and_ends() -> None:
    line = Polyline(((0, 0), (0, -20), (31, -20), (31, -21)), CABLES_EXIST.name)
    points = [d.points for d in dashes(line)]
    assert points[0][0] == (0, 0) and points[-1][1] == (31, -21)
    for corner in line.points[1:-1]:
        assert sum(math.dist(corner, p) < 1e-9 for pair in points for p in pair) == 2
    gaps = [math.dist(a[1], b[0]) for a, b in itertools.pairwise(points)]
    assert all(math.isclose(g, DASH_GAP) or g < 1e-9 for g in gaps)
    assert sum(gaps) > 10
