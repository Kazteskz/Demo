"""Новые коды и названия полевых шкафов: «Соответствие шкафов» (из «Нарезки книги обследования») или
справочник «Наименование шкафов», где коды остаются прежними."""

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from app.core.issues import Issue, Severity
from app.domain.kj.table import Rows, cell, locate_columns, normalize_header
from app.domain.kj.text import normalize
from app.domain.tools.kj.sks_scheme.directory import CABINETS_SHEET, Directory, code_key, parse_directory
from app.domain.tools.signals.signal_master.source import Signal
from app.domain.tools.survey.survey_book.book import NO_NAME
from app.domain.tools.survey.survey_book.text import normalize_text

OLD, NEW, NAME = "Код в SAS", "Код в PAS", "Полное наименование в PAS"
_TRAILING_CODE_RE = re.compile(r"\s+=\S*\+\S+$")  # «ОПУ. РЩ: ЩПТ СВ =W00+N2»: код на схеме выводится отдельно


@dataclass(frozen=True)
class Cabinet:
    """Полевой шкаф в новом проекте; known — найден в справочнике."""

    old: str
    code: str
    name: str
    known: bool


@dataclass
class CabinetMap:
    """Соответствие старых шкафов новым; без файла — loaded=False, всё остаётся как в старом проекте."""

    loaded: bool = False
    renamed: dict[str, tuple[str, str]] = field(default_factory=dict)  # ключ старого кода → код и название
    directory: Directory | None = None

    def find(self, code: str, description: str) -> Cabinet:
        """Шкаф по старому коду; не найден — прежние код и название. Латинские двойники внутри русских слов
        названия заменяются («Шкaф TH-110кВ»): оно идёт в подпись на схеме."""
        if match := self.renamed.get(code_key(code)):
            return Cabinet(code, match[0], normalize_text(match[1] or description, full=True), True)
        if self.directory and (found := self.directory.find(code)):
            name = ": ".join(part for part in (found.entry.room, found.entry.name) if part)
            return Cabinet(code, code, normalize_text(name or description, full=True), True)
        return Cabinet(code, code, description, False)


def _read_mapping(rows: Rows, sheet: str) -> tuple[CabinetMap | None, list[Issue]]:
    """Лист «Соответствие_шкафов». Повтор старого кода с другими данными — предупреждение, берётся первый."""
    titles = {t: t for t in (OLD, NEW, NAME)}
    layout, issues = locate_columns(rows, sheet, {t: (t.lower(),) for t in titles}, titles)
    if layout is None:
        return None, issues
    result = CabinetMap(loaded=True)

    def warn(code: str, message: str, row: int, column: str, value: str) -> None:
        issues.append(
            Issue(
                severity=Severity.WARNING,
                code=f"signal_master.{code}",
                message=message,
                sheet=sheet,
                row=row,
                column=column,
                value=value,
            )
        )

    for index in range(layout.data_start, len(rows)):
        old, new, name = (normalize(cell(rows[index], layout.columns[t])) for t in (OLD, NEW, NAME))
        if not old:
            if new or name:
                warn(
                    "no_old_code",
                    "В строке нет кода в SAS: она не используется.",
                    index + 1,
                    OLD,
                    new or name,
                )
            continue
        if NO_NAME in name:
            warn("no_name", "Название шкафа не вписано: взято из старого проекта.", index + 1, NAME, old)
            name = ""
        item = (new or old, _TRAILING_CODE_RE.sub("", name))
        if result.renamed.setdefault(code_key(old), item) != item:
            message = "Код в SAS повторяется с другими данными: взята первая строка. Оставьте одну."
            warn("duplicate", message, index + 1, OLD, old)
    return result, issues


def read_cabinets(sheets: Mapping[str, Rows]) -> tuple[CabinetMap | None, list[Issue]]:
    """Соответствие шкафов из книги: лист со столбцом «Код в SAS», иначе справочник «Наименование шкафов»."""
    for name, rows in sheets.items():
        if any(normalize_header(value) == OLD.lower() for row in rows[:5] for value in row):
            return _read_mapping(rows, name)
    if CABINETS_SHEET not in sheets:
        message = (
            f"В файле шкафов не найден столбец «{OLD}». Нужен файл «<ПС>. Соответствие шкафов» (столбцы "
            f"«{OLD}», «{NEW}», «{NAME}») или справочник «<ПС>. Наименование шкафов»."
        )
        return None, [Issue(severity=Severity.ERROR, code="signal_master.no_mapping", message=message)]
    directory, issues = parse_directory(dict(sheets))
    return (CabinetMap(True, directory=directory) if directory else None), issues


def cabinet_issues(signals: Sequence[Signal], cabinets: CabinetMap) -> list[Issue]:
    """Шкафы, для которых новых кода и названия нет, — по одному предупреждению на шкаф."""
    codes = list(dict.fromkeys(s.cabinet for s in signals if s.cabinet))
    if not cabinets.loaded:
        message = "Соответствие шкафов не загружено: код и название шкафа будут как в старом проекте."
    else:
        message = "Шкафа нет в соответствии шкафов: код и название останутся старыми, строки будут жёлтыми."
    return [
        Issue(severity=Severity.WARNING, code="signal_master.old_cabinet", message=message, value=code)
        for code in codes
        if not cabinets.find(code, "").known
    ]
