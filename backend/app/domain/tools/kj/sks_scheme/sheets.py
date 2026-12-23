"""Деление схемы на листы: не помещается в место на А3 с читаемым текстом — несколько чертежей.

Каждый кабель — ровно на одном листе, кабели одной пары шкафов — вместе. Шкаф, связи которого попали на разные
листы, повторяется на каждом из них, под схемой написано, на каких ещё листах он есть.
"""

from collections import defaultdict
from collections.abc import Collection, Sequence

from app.domain.tools.kj.sks_scheme import layout
from app.domain.tools.kj.sks_scheme.drawing import Drawing
from app.domain.tools.kj.sks_scheme.links import Bundle, Node, Scheme, natural_key

# Сколько строк под схемой оставить при подборе для «Лист 1 из 3» и списка повторённых шкафов
_NOTE_LINES = 3

type _Part = tuple[Bundle, ...]


def readable(drawing: Drawing) -> bool:
    """Текст на листе не мельче MIN_TEXT."""
    return layout.TEXT_H * drawing.scale >= layout.MIN_TEXT - layout.EPS


def split(scheme: Scheme, nodes: dict[str, Node]) -> list[Drawing]:
    """Чертежи листов схемы: один, если она читается целиком, иначе — сколько нужно.

    Часть, которую уже не разделить (одна пара шкафов), остаётся на своём листе с мелким текстом.
    """
    whole = layout.build(scheme, nodes)
    if readable(whole):
        return [whole]
    parts = _pack(scheme, _divide(scheme, scheme.bundles, nodes), nodes)
    if len(parts) == 1:
        return [whole]
    return [
        layout.build(_part_scheme(scheme, part, nodes), nodes, notes)
        for part, notes in zip(parts, _notes(parts, nodes), strict=True)
    ]


def _part_scheme(scheme: Scheme, part: _Part, nodes: dict[str, Node]) -> Scheme:
    """Схема из части связей — со шкафами только этих связей."""
    keys = sorted(_cabinets(part), key=lambda k: natural_key(nodes[k].code))
    return Scheme(scheme.name, scheme.file, tuple(keys), part)


def _cabinets(part: Collection[Bundle]) -> set[str]:
    """Шкафы на концах связей."""
    return {key for bundle in part for key in (bundle.a, bundle.b)}


def _fits(scheme: Scheme, part: _Part, nodes: dict[str, Node]) -> bool:
    """Часть читается на одном листе вместе с надписями под схемой."""
    return readable(layout.build(_part_scheme(scheme, part, nodes), nodes, ("",) * _NOTE_LINES))


def _divide(scheme: Scheme, part: _Part, nodes: dict[str, Node]) -> list[_Part]:
    """Части, каждая из которых помещается на лист.

    Сначала режется по шкафу, без которого схема распадается (ветки расходятся по листам, кольца остаются
    целыми), а если такого нет — кольцо пополам.
    """
    if len(part) == 1 or _fits(scheme, part, nodes):
        return [part]
    pieces = _branches(part, None)
    if len(pieces) == 1:
        cuts = [_branches(part, key) for key in sorted(_cabinets(part))]
        pieces = min(cuts, key=lambda pieces: max(len(piece) for piece in pieces))
    if len(pieces) == 1:
        order = _walk(part)
        pieces = [order[: len(order) // 2], order[len(order) // 2 :]]
    return [found for piece in pieces for found in _divide(scheme, piece, nodes)]


def _branches(part: _Part, cut: str | None) -> list[_Part]:
    """Группы связей, соединённых между собой не через шкаф cut (None — просто связные группы)."""
    adjacent: dict[str, list[Bundle]] = defaultdict(list)
    for bundle in part:
        for key in (bundle.a, bundle.b):
            if key != cut:
                adjacent[key].append(bundle)
    result: list[_Part] = []
    seen: set[str] = set()
    for start in adjacent:
        if start in seen:
            continue
        seen.add(start)
        stack, found = [start], set[Bundle]()
        while stack:
            for bundle in adjacent[stack.pop()]:
                found.add(bundle)
                for key in (bundle.a, bundle.b):
                    if key != cut and key not in seen:
                        seen.add(key)
                        stack.append(key)
        result.append(tuple(b for b in part if b in found))
    return result


def _walk(part: _Part) -> _Part:
    """Связи в порядке обхода от шкафа с наибольшим числом связей: соседние по кольцу — рядом."""
    adjacent: dict[str, list[Bundle]] = defaultdict(list)
    for bundle in part:
        adjacent[bundle.a].append(bundle)
        adjacent[bundle.b].append(bundle)
    order: dict[Bundle, None] = {}
    stack = [max(sorted(adjacent), key=lambda key: len(adjacent[key]))]
    while stack:
        key = stack[-1]
        bundle = next((b for b in adjacent[key] if b not in order), None)
        if bundle is None:
            stack.pop()
            continue
        order[bundle] = None
        stack.append(bundle.b if key == bundle.a else bundle.a)
    return tuple(order)


def _pack(scheme: Scheme, parts: Sequence[_Part], nodes: dict[str, Node]) -> list[_Part]:
    """Части по листам: крупные первыми, каждая — на лист, где больше всего её шкафов и ещё есть место."""
    sheets: list[_Part] = []
    for part in sorted(parts, key=len, reverse=True):
        order = sorted(
            range(len(sheets)), key=lambda i: len(_cabinets(sheets[i]) & _cabinets(part)), reverse=True
        )
        target = next((i for i in order if _fits(scheme, sheets[i] + part, nodes)), None)
        if target is None:
            sheets.append(part)
        else:
            sheets[target] += part
    return sheets


def _notes(parts: Sequence[_Part], nodes: dict[str, Node]) -> list[tuple[str, ...]]:
    """Надписи листов: «Лист 1 из 3» и шкафы, которые есть и на других листах."""
    where: dict[str, list[int]] = defaultdict(list)
    for number, part in enumerate(parts, 1):
        for key in _cabinets(part):
            where[key].append(number)
    result: list[tuple[str, ...]] = []
    for number, part in enumerate(parts, 1):
        lines = [f"Лист {number} из {len(parts)}"]
        by_sheets: dict[str, list[str]] = defaultdict(list)
        for key in sorted(_cabinets(part), key=lambda k: natural_key(nodes[k].code)):
            others = [str(n) for n in where[key] if n != number]
            if others:
                by_sheets[", ".join(others)].append(nodes[key].code)
        repeated = [
            f"{', '.join(codes)} — продолжение на {'листах' if ',' in others else 'листе'} {others}"
            for others, codes in by_sheets.items()
        ]
        if repeated:
            lines.append("; ".join(repeated))
        result.append(tuple(lines))
    return result
