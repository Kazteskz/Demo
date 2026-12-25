"""Порты кабелей колец PROFIBUS: на схеме кабельных связей у номера видны только шкафы.

Порт — по порядку приборов на листе кольца: кабель идёт от последнего прибора одного шкафа к первому прибору
следующего. Кабель между центральными шкафами — по портам OLM, свободным от кабелей кольца из журнала.
"""

import itertools
import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import replace

from app.domain.tools.kj.dismantling.address import cabinet_key
from app.domain.tools.kj.dismantling.found import Found
from app.domain.tools.kj.dismantling.page import Kind, Page
from app.domain.tools.survey.survey_book.extract import Terminal, extract
from app.domain.tools.survey.survey_book.page import Segment, Word
from app.domain.tools.survey.survey_book.page import build_page as survey_page

RING_RE = re.compile(r"-W(\d+)R\d+$")  # «=D00-W1R04» — кольцо 1
_DASH_DOT = (6.0, 1.0, 1.0, 1.0)  # рамки шкафов узнаются по штрихпунктиру
_TERMINAL_PORT_RE = re.compile(r"-F\d+(-\w+)$")
_OLM_RE = re.compile(r"^(.*-CH)([23])$")
_OTHER_PORT = {"2": "3", "3": "2"}


def read_terminals(pages: Sequence[Page]) -> list[Terminal]:
    """Приборы колец по порядку — тем же разбором, что в «Книге обследования»."""
    prepared = [
        survey_page(
            p.number,
            p.width,
            p.height,
            [
                Word(t.text, t.x0, t.x1, t.top, t.bottom, t.bottom - t.top)
                for t in (*p.texts, *p.stamp)
                if not t.vertical
            ],
            [Segment(n.x0, n.x1, n.top, n.bottom, _DASH_DOT if n.dashed else ()) for n in p.lines],
        )
        for p in pages
        if p.kind is Kind.RING
    ]
    return extract(prepared).rings if prepared else []


def _links(terminals: Sequence[Terminal]) -> dict[tuple[int, frozenset[str]], tuple[str, str]]:
    """(кольцо, пара шкафов) → адреса последнего прибора первого шкафа и первого прибора второго."""
    links: dict[tuple[int, frozenset[str]], tuple[str, str]] = {}
    ordered = sorted(terminals, key=lambda t: (t.network, t.order))
    for a, b in itertools.pairwise(ordered):
        if a.network == b.network and a.cabinet != b.cabinet:
            pair = (a.network, frozenset((cabinet_key(a.cabinet), cabinet_key(b.cabinet))))
            links.setdefault(pair, (a.cabinet + a.device, b.cabinet + b.device))
    return links


def ring_ends(found: Sequence[Found], terminals: Sequence[Terminal]) -> list[Found]:
    """Находки с портами для кабелей колец, у которых на схеме видны только шкафы."""
    links = _links(terminals)
    journal: dict[int, list[str]] = {}  # кольцо → адреса его кабелей в журнале
    for item in found:
        ring = RING_RE.search(item.number)
        if ring and item.kind is Kind.JOURNAL:
            journal.setdefault(int(ring[1]), []).extend((*item.left, *item.right))
    known = {item.number for item in found if item.kind is Kind.JOURNAL}
    result: list[Found] = []
    for item in found:
        ring = RING_RE.search(item.number)
        if not ring or item.kind is not Kind.SCHEME or item.number in known or not (item.left and item.right):
            continue
        network = int(ring[1])
        addresses = journal.get(network, [])
        pair = (cabinet_key(item.left[0]), cabinet_key(item.right[0]))
        ends = links.get((network, frozenset(pair)))
        if ends is not None:
            ports = Counter(m[1] for a in addresses if (m := _TERMINAL_PORT_RE.search(a)))
            port = ports.most_common(1)[0][0] if len(ports) == 1 else ""
            ends = (ends[0] + port, ends[1] + port)
        else:
            olm = {cabinet_key(a): m for a in addresses if (m := _OLM_RE.match(a))}
            if pair[0] not in olm or pair[1] not in olm:
                continue
            a, b = (olm[key] for key in pair)
            ends = (a[1] + _OTHER_PORT[a[2]], b[1] + _OTHER_PORT[b[2]])
        result.append(replace(item, kind=Kind.RING, left=(ends[0],), right=(ends[1],)))
    return result
