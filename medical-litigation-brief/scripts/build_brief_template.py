# -*- coding: utf-8 -*-
"""Build a Taiwan civil-court brief (.docx) from a JSON content file.

Usage:  python build_brief_template.py brief.json "Output/<狀名>.docx"
See example_brief.json for the schema. Requires python-docx.
Formatting: 標楷體 14pt, exact 26pt line spacing, A4, 2.5 cm margins,
"第 X 頁，共 Y 頁" footer, fixed-width caption table, 附表 on a new page
with a repeating header row and cantSplit rows.
"""
import json
import sys

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt

sys.stdout.reconfigure(encoding="utf-8")
SRC, OUT = sys.argv[1], sys.argv[2]
C = json.load(open(SRC, encoding="utf-8"))
FONT = C.get("font", "標楷體")

doc = Document()
sec = doc.sections[0]
sec.page_height, sec.page_width = Cm(29.7), Cm(21.0)
for m in ("top_margin", "bottom_margin", "left_margin", "right_margin"):
    setattr(sec, m, Cm(2.5))
st = doc.styles["Normal"]
st.font.name, st.font.size = FONT, Pt(14)
st.element.rPr.rFonts.set(qn("w:eastAsia"), FONT)  # pitfall: CJK needs w:eastAsia
pf = st.paragraph_format
pf.line_spacing_rule, pf.line_spacing = WD_LINE_SPACING.EXACTLY, Pt(26)
pf.space_after = pf.space_before = Pt(0)


def rf(r, size=None, bold=False):
    r.font.name = FONT
    r._element.rPr.rFonts.set(qn("w:eastAsia"), FONT)
    if size:
        r.font.size = Pt(size)
    r.bold = bold


def P(text="", indent=0.0, hang=0.0, bold=False, size=None, align=None):
    p = doc.add_paragraph()
    if indent or hang:
        p.paragraph_format.left_indent = Cm(indent + hang)
        p.paragraph_format.first_line_indent = Cm(-hang)
    if align is not None:
        p.alignment = align
    rf(p.add_run(text), size, bold)
    return p


H = lambda t: P(t, hang=1.0, bold=True)          # 一、
S = lambda t: P(t, indent=1.0, hang=1.0)         # （一）
T = lambda t: P(t, indent=2.0, hang=0.8)         # 1.


def footer_page_numbers(section):
    p = section.footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    for txt, fld in (("第 ", None), (None, "PAGE"), (" 頁，共 ", None), (None, "NUMPAGES"), (" 頁", None)):
        r = p.add_run()
        rf(r, 10)
        if txt:
            r.text = txt
            continue
        for tag in ("begin", "instr", "end"):
            if tag == "instr":
                e = OxmlElement("w:instrText"); e.set(qn("xml:space"), "preserve"); e.text = fld
            else:
                e = OxmlElement("w:fldChar"); e.set(qn("w:fldCharType"), tag)
            r._r.append(e)


footer_page_numbers(sec)

# Caption
P(C["title"], bold=True, size=20, align=WD_ALIGN_PARAGRAPH.CENTER)
P("案號：" + C["case_no"])
P("股別：" + C["division"])
cap = doc.add_table(rows=0, cols=3)
cap.alignment, cap.autofit = WD_TABLE_ALIGNMENT.LEFT, False  # pitfall: widths ignored unless autofit off
for role, name, addr in C["parties"]:
    for cell, txt, w in zip(cap.add_row().cells, (role, name, addr), (Cm(3.0), Cm(6.0), Cm(7.0))):
        cell.width = w
        cell.paragraphs[0].text = ""
        rf(cell.paragraphs[0].add_run(txt), 14)
P()
P(C["opening"])

P("訴之聲明", bold=True)
for line in C["relief"]:
    S(line)

P("事實及理由", bold=True)
for sect in C["sections"]:
    H(sect["heading"])
    for item in sect.get("items", []):
        S(item)
    for sub in sect.get("numbered", []):
        T(sub)

P()
P("謹狀")
P(C["court"] + "　公鑒")
P()
if C.get("evidence"):
    P("證物：" + C["evidence"])
    P()
P(C["date_line"], align=WD_ALIGN_PARAGRAPH.DISTRIBUTE)
for line in C["signature"]:
    P(line)

# 附表
if C.get("table"):
    tb = C["table"]
    ph = P(tb["title"], bold=True, align=WD_ALIGN_PARAGRAPH.CENTER)
    ph.paragraph_format.page_break_before = True  # pitfall: add_page_break() can leave a blank page
    widths = [Cm(w) for w in tb.get("widths_cm", [2.4, 2.6, 6.4, 1.8, 2.8])]
    tbl = doc.add_table(rows=1, cols=len(tb["header"]))
    tbl.style, tbl.autofit = "Table Grid", False

    def cell(c, txt, w, bold=False):
        c.width = w
        c.paragraphs[0].text = ""
        c.paragraphs[0].paragraph_format.line_spacing = Pt(15)
        rf(c.paragraphs[0].add_run(txt), 10, bold)

    for c, t, w in zip(tbl.rows[0].cells, tb["header"], widths):
        cell(c, t, w, True)
    e = OxmlElement("w:tblHeader"); e.set(qn("w:val"), "true")
    tbl.rows[0]._tr.get_or_add_trPr().append(e)
    for row in tb["rows"]:
        cells = tbl.add_row().cells
        e = OxmlElement("w:cantSplit"); e.set(qn("w:val"), "true")
        tbl.rows[-1]._tr.get_or_add_trPr().append(e)
        for c, t, w in zip(cells, row, widths):
            cell(c, t, w)

doc.save(OUT)
print("saved", OUT)  # CJK path may print as mojibake in Git Bash; the file is fine
