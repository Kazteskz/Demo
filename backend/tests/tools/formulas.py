"""Пересчёт простых формул Excel в тестах (LibreOffice нет): SUM диапазона, + − *, проценты, ссылки."""

import re
from pathlib import Path

from openpyxl import load_workbook

_RANGE_RE = re.compile(r"SUM\(([A-Z]+)(\d+):([A-Z]+)(\d+)\)")
_REF_RE = re.compile(r"\b([A-Z]+)(\d+)\b")


def recalculate(path: Path, sheet: str) -> tuple[dict[str, object], dict[str, object]]:
    """(пересчитанные значения, сохранённые в файле значения) по адресам ячеек («E13»)."""
    formulas = load_workbook(path)[sheet]
    cached = load_workbook(path, data_only=True)[sheet]
    raw = {c.coordinate: c.value for row in formulas.iter_rows() for c in row if c.value is not None}
    stored: dict[str, object] = {
        c.coordinate: c.value for row in cached.iter_rows() for c in row if c.value is not None
    }
    done: dict[str, object] = {}

    def value(ref: str) -> float:
        if ref not in done:
            done[ref] = evaluate(raw.get(ref))
        result = done[ref]
        return float(result) if isinstance(result, int | float) else 0.0

    def evaluate(cell: object) -> object:
        if not (isinstance(cell, str) and cell.startswith("=")):
            return cell
        expr = cell[1:]

        def total(m: re.Match[str]) -> str:
            col1, r1, col2, r2 = m.group(1), int(m.group(2)), m.group(3), int(m.group(4))
            cols = range(ord(col1), ord(col2) + 1)
            return repr(sum(value(f"{chr(c)}{r}") for c in cols for r in range(r1, r2 + 1)))

        expr = _RANGE_RE.sub(total, expr)
        expr = _REF_RE.sub(lambda m: repr(value(m.group(0))), expr)
        expr = re.sub(r"(\d+(?:\.\d+)?)%", r"(\1/100)", expr)
        return eval(expr, {"__builtins__": {}})  # после подстановки — только числа и + − * /

    for ref in raw:
        value(ref)
    return done, stored
