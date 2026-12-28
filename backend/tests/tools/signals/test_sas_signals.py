"""«Сигналы из SAS»: файлы, из которых таблицу не построить, — понятная ошибка вместо пустой книги."""

from pathlib import Path

from reportlab.pdfgen.canvas import Canvas

from app.infra.pdf import read_pdf_strings
from app.tools.base import ToolFile
from app.tools.signals.sas_signals import SasSignalsTool


def _codes(path: Path) -> list[str]:
    """Коды проблем при проверке файла."""
    return [i.code for i in SasSignalsTool().prepare({"pdf": ToolFile(path)}).issues]


def test_wrong_files(tmp_path: Path) -> None:
    broken = tmp_path / "broken.pdf"
    broken.write_bytes(b"not a pdf")
    assert _codes(broken) == ["file.unreadable"]
    assert _codes(tmp_path / "signals.xlsx") == ["file.format"]

    scan, other = tmp_path / "scan.pdf", tmp_path / "other.pdf"
    canvas = Canvas(str(scan))
    canvas.line(10, 10, 100, 100)
    canvas.save()
    canvas = Canvas(str(other))
    canvas.drawString(100, 100, "Report")
    canvas.save()
    assert _codes(scan) == ["file.scan"]
    assert _codes(other) == ["sas_signals.no_inputs"]


def test_circles_and_slants_are_read(tmp_path: Path) -> None:
    path = tmp_path / "drawing.pdf"
    canvas = Canvas(str(path), pagesize=(200, 200))
    canvas.circle(50, 150, 2)
    canvas.circle(80, 150, 30)  # не клемма
    canvas.line(10, 20, 15, 25)
    canvas.line(10, 40, 90, 40)
    canvas.save()
    (page,) = read_pdf_strings(path)
    assert [(round(c.x), round(c.y), round(c.radius)) for c in page.circles] == [(50, 50, 2)]
    assert [(s.a, s.b) for s in page.slants] == [((10, 180), (15, 175))]
