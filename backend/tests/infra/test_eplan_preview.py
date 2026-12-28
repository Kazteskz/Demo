"""Показ листов EPLAN (.emp) картинкой."""

from pathlib import Path
from xml.etree import ElementTree as ET

import pytest

from app.infra.eplan import EmpReadError, emp_to_svg

PAGE = """<EplanPxfRoot Type="PageMacro"><O14>
<O4><P11 P11011="??_??@ВХОДЫ;"/><P49 P1100="X00" P1200="W1" P11012="33"/>
<O30 A501="100/93" A511="??_??@ОТКЛ &lt;F1&gt;;"><S54x505 A961="2.5" A962="1.5707963267949"/></O30>
<O17 A1262="30"><S40x1201 A762="97/56.5"/><P11 P20030="23"/><P144 P20013="X" P20014="1"/></O17>
<O17 A1262="30"><S40x1201 A762="97/230"/><P11 P20030="1.01"/></O17>
<O17 A1262="4" A191="60/0"><S40x1201 A762="40/70.5"/><P11 P20040="NYCY" P20100_1="NYCY (7x1,5)"/>
<P150 P20014="(=D00-W212*)"/></O17>
<O59 R1031="17/1"><S40x1201 A762="97/70.5"/><P11 P31011="101" P31004="2"/></O59>
<O88 A1631="0/-36.5" A1632="60/0"><S40x1201 A762="40/69.5"/><P11 P20011="??_??@Шкаф;"/>
<P150 P1100="W00" P1200="N1"/></O88></O4><O4/></O14></EplanPxfRoot>"""


def test_sheets_are_drawn(tmp_path: Path) -> None:
    path = tmp_path / "a.emp"
    path.write_text(PAGE, encoding="utf-8")
    svg = ET.fromstring(emp_to_svg(path))
    labels = {"".join(t.itertext()): t for t in svg.iter("{http://www.w3.org/2000/svg}text")}
    assert {"=X00+W1/33  ВХОДЫ", "ОТКЛ <F1>", "23", "-X1", "1.01", "Шкаф", "=W00+N1", "101", "2"} <= set(
        labels
    )
    assert "(=D00-W212*) NYCY (7x1,5)" in labels
    (signal,) = [
        t for t in svg.iter("{http://www.w3.org/2000/svg}text") if "ОТКЛ <F1>" in "".join(t.itertext())
    ]
    assert signal.get("font-size") == "2.5"
    assert svg.get("height") == "594mm"
    wires = list(svg.iter("{http://www.w3.org/2000/svg}line"))
    assert [(w.get("x1"), w.get("y1"), w.get("y2")) for w in wires] == [
        ("97", "240.5", "67"),
        ("40", "226.5", "226.5"),
    ]


@pytest.mark.parametrize("content", ["не xml", "<EplanPxfRoot/>"])
def test_unreadable_file(tmp_path: Path, content: str) -> None:
    path = tmp_path / "a.emp"
    path.write_text(content, encoding="utf-8")
    with pytest.raises(EmpReadError):
        emp_to_svg(path)
