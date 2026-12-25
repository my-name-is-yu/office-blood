"""Makes large files that show where time or memory grows faster than the content, and times a converter on them.

    python3 -I tools/make_large.py make DIR [NAME...]
    python3 -I tools/make_large.py time DIR out/office-blood

`make` needs python-docx, python-pptx, openpyxl and Pillow, and takes some minutes for all cases. `time` prints
seconds, peak memory and the exit status for every file in DIR.
"""
import io
import os
import random
import sys
import time

import docx
import openpyxl
import pptx
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls
from openpyxl.styles import Border, Font, PatternFill, Side
from pptx.util import Inches

WORDS = "alpha beta gamma delta report value total client market service growth quarter plan budget".split()
JAPANESE = "この報告書では各部門の業務内容と課題を整理し今後の方針について説明する売上高は前年と比べて増加しており"


def english(n):
    return " ".join(random.choice(WORDS) for _ in range(n))


def japanese(n):
    return "".join(random.choice(JAPANESE) for _ in range(n)) + "。"


def picture():
    from PIL import Image
    out = io.BytesIO()
    Image.effect_noise((125, 88), 60).resize((1000, 700)).convert("RGB").save(out, "JPEG")
    out.seek(0)
    return out


# DOCX

def paragraph(text, properties=""):
    return f'<w:p>{properties}<w:r><w:t xml:space="preserve">{text}</w:t></w:r></w:p>'


def table(rows, columns, cell):
    grid = '<w:gridCol w:w="1500"/>' * columns
    body = "".join("<w:tr>" + "".join(f"<w:tc>{cell()}</w:tc>" for _ in range(columns)) + "</w:tr>" for _ in range(rows))
    lines = "".join(f'<w:{side} w:val="single" w:sz="4"/>' for side in ("top", "insideH", "insideV"))
    return f'<w:tbl><w:tblPr><w:tblW w:w="0" w:type="auto"/><w:tblBorders>{lines}</w:tblBorders></w:tblPr><w:tblGrid>{grid}</w:tblGrid>{body}</w:tbl>'


def raw_docx(path, body):
    d = docx.Document()
    tree = parse_xml(f'<w:body {nsdecls("w")}>{body}</w:body>')
    for i, element in enumerate(list(tree)):
        d.element.body.insert(i, element)
    d.save(path)


def report(path):
    """300 pages of headings, paragraphs, lists, tables and pictures."""
    d = docx.Document()
    for chapter in range(100):
        d.add_heading(f"Chapter {chapter + 1} " + english(3), 1)
        for i in range(9):
            p = d.add_paragraph(english(40) + " ")
            p.add_run(english(8) + " ").bold = True
            p.add_run(japanese(130))
            if i % 3 == 0:
                for _ in range(3):
                    d.add_paragraph(english(12), style="List Bullet")
        for row in d.add_table(rows=12, cols=5, style="Light Grid Accent 1").rows:
            for cell in row.cells:
                cell.text = english(3)
        if chapter % 5 == 0:
            d.add_picture(picture())
    d.save(path)


def sections(path):
    cols = lambda n: f'<w:pPr><w:sectPr><w:type w:val="continuous"/><w:pgSz w:w="12240" w:h="15840"/><w:cols w:num="{n}"/></w:sectPr></w:pPr>'
    raw_docx(path, "".join(paragraph(english(10), cols(1 + i % 2)) for i in range(4000)))


def many_runs(path):
    run = lambda i: f'<w:r><w:rPr><w:sz w:val="{18 + i % 5}"/></w:rPr><w:t xml:space="preserve">{english(1)} </w:t></w:r>'
    raw_docx(path, "<w:p>" + "".join(run(i) for i in range(100000)) + "</w:p>")


# XLSX

def workbook(path, fill):
    book = openpyxl.Workbook()
    fill(book.active)
    book.save(path)


def data_sheet(sheet):
    """300,000 cells of text, numbers and dates."""
    side = Side(style="thin")
    lines, shade, bold = Border(side, side, side, side), PatternFill("solid", fgColor="DDEEFF"), Font(bold=True)
    formats = {4: "#,##0.00", 7: "0.0%", 8: "yyyy/mm/dd"}
    for r in range(1, 30001):
        row = [r, english(2), japanese(10), random.random() * 1e5, random.randrange(1000), english(1), random.random(), 45000 + r % 700, "ID%05d" % r, r % 9]
        for c, value in enumerate(row, 1):
            cell = sheet.cell(r, c, value)
            cell.number_format = formats.get(c, "General")
            if c < 4:
                cell.border = lines
            if c == 1:
                cell.font = bold
            if c == 2 and r % 2 == 0:
                cell.fill = shade


def formulas(sheet):
    """Running sums and lookups without saved values."""
    sheet["A1"] = 1
    for r in range(2, 30001):
        sheet.cell(r, 1, f"=A{r - 1}+1")
        sheet.cell(r, 2, f"=SUM(A$1:A{r})")
        sheet.cell(r, 3, f"=VLOOKUP(A{r},A$1:B$30000,1,FALSE)")


# PPTX

def deck(path):
    """200 slides of text, tables, charts and pictures."""
    from pptx.chart.data import CategoryChartData
    from pptx.enum.chart import XL_CHART_TYPE as Kind
    d = pptx.Presentation()
    for i in range(200):
        s = d.slides.add_slide(d.slide_layouts[1 if i % 4 < 2 else 5])
        s.shapes.title.text = english(4)
        if i % 4 < 2:
            frame = s.placeholders[1].text_frame
            for k in range(6):
                p = frame.add_paragraph()
                p.text, p.level = english(6) + japanese(15), k % 3
        elif i % 4 == 2:
            t = s.shapes.add_table(10, 6, Inches(.5), Inches(1.6), Inches(9), Inches(4)).table
            for cell in t.iter_cells():
                cell.text = english(2)
        else:
            data = CategoryChartData()
            data.categories = [english(1) for _ in range(8)]
            for k in range(3):
                data.add_series(f"S{k}", [random.random() * 100 for _ in range(8)])
            kind = [Kind.COLUMN_CLUSTERED, Kind.LINE, Kind.PIE][i // 4 % 3]
            s.shapes.add_chart(kind, Inches(.5), Inches(1.6), Inches(5), Inches(4), data)
            s.shapes.add_picture(picture(), Inches(6), Inches(2), Inches(3.5))
    d.save(path)


def shapes(path):
    """8,000 shapes with shadows on one slide."""
    d = pptx.Presentation()
    s = d.slides.add_slide(d.slide_layouts[6]).shapes
    for i in range(8000):
        s.add_shape(1 + i % 5, Inches(i % 10), Inches(i % 7), Inches(1), Inches(1)).text_frame.text = "a"
    d.save(path)


CASES = {
    "report.docx": report,
    "table.docx": lambda path: raw_docx(path, table(15000, 5, lambda: paragraph(english(3)))),
    "nested.docx": lambda path: raw_docx(path, table(1500, 2, lambda: table(3, 2, lambda: paragraph(english(3))) + paragraph("x"))),
    "cell.docx": lambda path: raw_docx(path, table(1, 2, lambda: "".join(paragraph(english(12)) for _ in range(8000)))),
    "paragraph.docx": lambda path: raw_docx(path, paragraph(english(150000))),
    "runs.docx": many_runs,
    "sections.docx": sections,
    "data.xlsx": lambda path: workbook(path, data_sheet),
    "formulas.xlsx": lambda path: workbook(path, formulas),
    "deck.pptx": deck,
    "shapes.pptx": shapes,
}


def make(folder, names):
    os.makedirs(folder, exist_ok=True)
    for name in names or CASES:
        random.seed(name)
        CASES[name](os.path.join(folder, name))
        print(name, flush=True)


def measure(folder, program):
    for name in sorted(os.listdir(folder)):
        out = os.path.join(folder, name + ".pdf")
        if name not in CASES:
            continue
        start = time.time()
        _, status, used = os.wait4(os.spawnv(os.P_NOWAIT, program, [program, os.path.join(folder, name), out]), 0)
        print("%-16s %6.2f s %5d MB  status %d" % (name, time.time() - start, used.ru_maxrss // 1024, os.waitstatus_to_exitcode(status)), flush=True)


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "make":
        make(sys.argv[2], sys.argv[3:])
    elif len(sys.argv) == 4 and sys.argv[1] == "time":
        measure(sys.argv[2], sys.argv[3])
    else:
        sys.exit(__doc__)
