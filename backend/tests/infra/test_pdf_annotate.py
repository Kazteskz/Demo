"""Рамки поверх PDF: стоят на месте надписи и на обычном, и на повёрнутом листе."""

from pathlib import Path

import pdfplumber
import pypdfium2 as pdfium
import pytest
from reportlab.pdfgen.canvas import Canvas

from app.infra.pdf import PdfMark, PdfReadError, annotate_pdf, read_pdf_strings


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
    annotate_pdf(source, target, [PdfMark(1, box, (255, 0, 0), "Заголовок", "Текст")])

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


def test_not_a_pdf(tmp_path: Path) -> None:
    path = tmp_path / "bad.pdf"
    path.write_text("нет")
    with pytest.raises(PdfReadError):
        annotate_pdf(path, tmp_path / "out.pdf", [])
