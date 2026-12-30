"""PDF читают несколько заданий сразу: PDFium сам потоки не разделяет."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from reportlab.pdfgen.canvas import Canvas

from app.infra.pdf import read_pdf_text


def test_parallel_reading(tmp_path: Path) -> None:
    path = tmp_path / "book.pdf"
    canvas = Canvas(str(path))
    for page in range(60):
        for line in range(30):
            canvas.drawString(50, 20 * line + 20, f"page {page} line {line} 243-121-0606")
        canvas.showPage()
    canvas.save()
    expected = read_pdf_text(path)
    with ThreadPoolExecutor(4) as pool:
        assert all(result == expected for result in pool.map(read_pdf_text, [path] * 24))
