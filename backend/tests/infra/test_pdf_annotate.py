"""Рамки поверх PDF: стоят на месте надписи и на обычном, и на повёрнутом листе."""

from pathlib import Path

import numpy as np
import pdfplumber
import pypdfium2 as pdfium
import pytest
from reportlab.pdfgen.canvas import Canvas

from app.infra.pdf import PdfMark, PdfReadError, annotate_pdf, read_pdf_strings
from app.infra.pdf.callouts import wrap


@pytest.mark.parametrize("rotation", [0, 90, 180, 270])
def test_mark_covers_text(tmp_path: Path, rotation: int) -> None:
    plain, source, target = tmp_path / "plain.pdf", tmp_path / "in.pdf", tmp_path / "out.pdf"
    canvas = Canvas(str(plain), pagesize=(400, 300))
    canvas.drawString(50, 220, "CODE")
    canvas.save()
    document = pdfium.PdfDocument(plain)
    document[0].set_rotation(rotation)
    document.save(source)

    text = read_pdf_strings(source)[0].strings
    box = (
        min(t.x0 for t in text),
        min(t.top for t in text),
        max(t.x1 for t in text),
        max(t.bottom for t in text),
    )
    annotate_pdf(source, target, [PdfMark(1, box, (255, 0, 0), "", "Заголовок", "Текст")])

    with pdfplumber.open(target) as pdf:
        note = pdf.pages[0].annots[0]
    assert (note["title"], note["contents"]) == ("Заголовок", "Текст")
    image = pdfium.PdfDocument(target)[0].render(scale=1).to_pil().convert("RGB")
    red = [
        (x, y)
        for x in range(image.width)
        for y in range(image.height)
        if image.getpixel((x, y))[0] > image.getpixel((x, y))[1] + 40  # type: ignore[index,operator]
    ]
    assert abs(min(x for x, _ in red) - box[0]) < 6 and abs(max(x for x, _ in red) - box[2]) < 6
    assert abs(min(y for _, y in red) - box[1]) < 6 and abs(max(y for _, y in red) - box[3]) < 6


def test_text_under_mark_is_visible(tmp_path: Path) -> None:
    """Рамка без заливки, номер — рядом; вид аннотации такой, что Chrome не раскрывает пустое окно."""
    source, target = tmp_path / "in.pdf", tmp_path / "out.pdf"
    canvas = Canvas(str(source), pagesize=(400, 300))
    canvas.drawString(50, 220, "CODE")
    canvas.save()
    annotate_pdf(source, target, [PdfMark(1, (50, 70, 90, 82), (240, 190, 15), "12,345+", "Т", "Текст")] * 9)

    def pixels(path: Path, box: tuple[int, int, int, int]) -> list[tuple[int, int, int]]:
        image = pdfium.PdfDocument(path)[0].render(scale=1).to_pil().convert("RGB").crop(box)
        return [image.getpixel((x, y)) for x in range(image.width) for y in range(image.height)]  # type: ignore[misc]

    inside = (49, 69, 91, 83)
    assert pixels(source, inside) == pixels(target, inside)
    badge = pixels(target, (10, 60, 46, 90))
    assert (240, 190, 15) in badge and any(max(color) < 100 for color in badge)  # ярлык и цифры
    with pdfplumber.open(target) as pdf:
        assert {str(note["data"]["Subtype"]) for note in pdf.pages[0].annots} == {"/'FreeText'"}


@pytest.mark.parametrize("rotation", [0, 90, 180, 270])
@pytest.mark.parametrize("crop", [None, (30, 20, 600, 400)])
def test_callout_keeps_drawing(tmp_path: Path, rotation: int, crop: tuple[int, int, int, int] | None) -> None:
    """Выноска видна и ничего не закрывает — и на повёрнутом листе, и на листе с обрезанными полями."""
    plain, source, target = tmp_path / "plain.pdf", tmp_path / "in.pdf", tmp_path / "out.pdf"
    canvas = Canvas(str(plain), pagesize=(620, 420))
    canvas.drawString(150, 220, "CODE")
    for x in range(40, 600, 14):  # всё, кроме середины листа, занято
        for y in (*range(30, 180, 14), *range(300, 400, 14)):
            canvas.rect(x, y, 5, 5, fill=1)
    canvas.save()
    document = pdfium.PdfDocument(plain)
    document[0].set_rotation(rotation)
    if crop:
        document[0].set_cropbox(*crop)
    document.save(source)
    words = [s for s in read_pdf_strings(source)[0].strings]
    box = (
        min(t.x0 for t in words),
        min(t.top for t in words),
        max(t.x1 for t in words),
        max(t.bottom for t in words),
    )
    mark = PdfMark(
        1, box, (215, 25, 25), "7", "Т", "Текст", "7. Похоже на опечатку: адатер. Возможно: адаптер."
    )
    assert annotate_pdf(source, target, [mark]) == 0

    before, after = (
        np.asarray(pdfium.PdfDocument(path)[0].render(scale=1).to_pil().convert("L")).astype(int)
        for path in (source, target)
    )
    assert (before < 60).sum() > 500
    lighter = after > before + 60  # закрашенное белым
    assert lighter.sum() == 0
    assert ((after < 120) & (before > 250)).sum() > 150  # буквы и рамки


def test_no_room_for_callout(tmp_path: Path) -> None:
    source, target = tmp_path / "in.pdf", tmp_path / "out.pdf"
    canvas = Canvas(str(source), pagesize=(300, 200))
    for y in range(0, 200, 6):
        canvas.line(0, y, 300, y)
    canvas.save()
    marks = [
        PdfMark(1, (50, 70, 90, 82), (215, 25, 25), "1", "Т", "Текст", note) for note in ("1. Текст.", "")
    ]
    assert annotate_pdf(source, target, marks) == 1


def test_wrap() -> None:
    assert wrap("один два три", 8, len) == ["один два", "три"]
    assert wrap("=X00+W1-X300", 5, len) == ["=X00+", "W1-X3", "00"]
    long = wrap("слово " * 20, 5, len)
    assert len(long) == 6 and long[-1].endswith("…")


def test_not_a_pdf(tmp_path: Path) -> None:
    path = tmp_path / "bad.pdf"
    path.write_text("нет")
    with pytest.raises(PdfReadError):
        annotate_pdf(path, tmp_path / "out.pdf", [])
