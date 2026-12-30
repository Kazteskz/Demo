"""Проверка тома целиком: все проверки листов → один список замечаний."""

from collections.abc import Sequence

from app.domain.tools.kj.sks_scheme.journal import JournalCable
from app.domain.tools.review.project_check.cabinets import check_cabinets
from app.domain.tools.review.project_check.cable_spec import check_cable_spec
from app.domain.tools.review.project_check.cables import check_cables
from app.domain.tools.review.project_check.channels import check_channels
from app.domain.tools.review.project_check.contents import check_contents
from app.domain.tools.review.project_check.equipment import check_equipment
from app.domain.tools.review.project_check.layout import (
    check_empty_tables,
    check_overlaps,
    check_readable,
)
from app.domain.tools.review.project_check.model import CheckRules, Finding, KnownWord, merge
from app.domain.tools.review.project_check.page import Page
from app.domain.tools.review.project_check.shields import check_shields
from app.domain.tools.review.project_check.spelling import check_text
from app.domain.tools.review.project_check.stamps import check_ciphers, check_stamps, other_stamps
from app.domain.tools.review.project_check.standards import check_standards
from app.domain.tools.review.project_check.terminals import (
    check_strip_cables,
    check_terminals,
    read_terminals,
)


def check_project(
    pages: Sequence[Page],
    cables: Sequence[JournalCable],
    cipher: str,
    rules: CheckRules,
    known: KnownWord,
) -> list[Finding]:
    """Замечания к тому по уровню и странице, без повторов. cables — кабельный журнал тома,
    cipher — шифр проекта."""
    return merge(
        [
            *check_readable(pages),
            *check_ciphers(pages, cipher),
            *check_stamps(pages),
            *(() if other_stamps(pages) else check_contents(pages)),
            *check_empty_tables(pages),
            *check_overlaps(pages),
            *check_text(pages, rules, known),
            *check_equipment(pages),
            *check_cabinets(pages),
            *check_terminals(read_terminals(pages)),
            *check_strip_cables(pages, cables),
            *check_cables(pages, cables),
            *check_cable_spec(pages, cables),
            *check_shields(pages, cables),
            *check_channels(pages),
            *check_standards(pages, rules.standards),
        ]
    )
