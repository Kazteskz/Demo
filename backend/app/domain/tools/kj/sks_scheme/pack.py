"""Расстановка групп шкафов на листе: каждая группа — в одном из вариантов, масштаб — наибольший возможный."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from itertools import product

from app.domain.tools.kj.sks_scheme.drawing import Entity

_STEP = 0.985  # шаг подбора масштаба


@dataclass(frozen=True)
class Variant:
    """Вариант раскладки группы: размеры, левый нижний угол в своих координатах, примитивы."""

    w: float
    h: float
    origin: tuple[float, float]
    entities: list[Entity]


type Placed = tuple[Variant, float, float]  # вариант и его левый нижний угол на листе
type _Rect = tuple[float, float, float, float]  # свободное место: x, y, ширина, высота

# Порядок расстановки: сначала самые большие по площади, высоте или ширине
_ORDERS: tuple[Callable[[Variant], float], ...] = (
    lambda v: v.w * v.h,
    lambda v: v.h,
    lambda v: v.w,
)


def _cut(free: list[_Rect], x: float, y: float, w: float, h: float) -> list[_Rect]:
    """Свободные места после занятия прямоугольника (вложенные друг в друга убираются)."""
    result: list[_Rect] = []
    for fx, fy, fw, fh in free:
        if x >= fx + fw or x + w <= fx or y >= fy + fh or y + h <= fy:
            result.append((fx, fy, fw, fh))
            continue
        parts = [
            (fx, fy, x - fx, fh),
            (x + w, fy, fx + fw - x - w, fh),
            (fx, fy, fw, y - fy),
            (fx, y + h, fw, fy + fh - y - h),
        ]
        result += [p for p in parts if p[2] > 0 and p[3] > 0]
    unique = list(dict.fromkeys(result))
    return [
        a
        for a in unique
        if not any(
            b != a
            and b[0] <= a[0]
            and b[1] <= a[1]
            and b[0] + b[2] >= a[0] + a[2]
            and b[1] + b[3] >= a[1] + a[3]
            for b in unique
        )
    ]


def _place(
    groups: Sequence[Sequence[Variant]], w: float, h: float, gap: float, compact: bool
) -> list[Placed] | None:
    """Группы по очереди в свободные места листа w × h, сверху слева; не помещаются — None.

    Вариант группы: compact — наименьший по площади, иначе — не вытянутый в столбец или строку.
    """
    free: list[_Rect] = [(0.0, 0.0, w + gap, h + gap)]
    placed: list[Placed] = []
    for variants in groups:
        best: tuple[tuple[float, float], Variant, float, float] | None = None
        for variant in variants:
            vw, vh = variant.w + gap, variant.h + gap
            for fx, fy, fw, fh in free:
                if vw <= fw + 1e-6 and vh <= fh + 1e-6:
                    size = variant.w * variant.h if compact else max(variant.w / w, variant.h / h)
                    score = (size, min(fw - vw, fh - vh))
                    if best is None or score < best[0]:
                        best = (score, variant, fx, fy + fh - vh)
        if best is None:
            return None
        _, variant, x, y = best
        placed.append((variant, x, y))
        free = _cut(free, x, y, variant.w + gap, variant.h + gap)
    return placed


def fit(
    groups: Sequence[Sequence[Variant]],
    width: float,
    height: float,
    gap: float,
    bottom: float,
    step_at: float,
) -> tuple[float, list[Placed]]:
    """Наибольший масштаб (не больше 1), при котором группы помещаются в width × height, и их места.

    Места — в координатах до уменьшения; снизу остаётся полоса bottom под примечание.
    step_at — масштаб, который проверяется обязательно (наименьший для читаемого текста).
    """
    orders = [sorted(groups, key=lambda g, size=size: -min(size(v) for v in g)) for size in _ORDERS]
    scale = 1.0
    while True:
        for compact, order in product((False, True), orders):
            placed = _place(order, width / scale, height / scale - bottom, gap, compact)
            if placed is not None:
                lowest = min((y for _, _, y in placed), default=0.0)  # примечание — сразу под схемой
                return scale, [(variant, x, y - lowest + bottom) for variant, x, y in placed]
        following = scale * _STEP
        scale = step_at if following < step_at < scale else following
