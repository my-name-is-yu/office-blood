#!/usr/bin/env python3
"""Tests of the scorer. Run: python3 -I tools/score/test_score.py

Every kind of damage must be caught, and a harmless difference must not be. The first class draws its own PDFs. The
second damages real reference PDFs of the development set and is skipped where that is absent.
"""
import collections
import ctypes
import io
import json
import os
import pickle
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import numpy as np
import pypdfium2 as pdfium
import pypdfium2.raw as raw
from PIL import Image

import cache
import causes
import engines
import judge
import metrics
import onefile
import pdfread
import sets
import source
import thumbnail
from raster import Raster


def write_pdf(path, pages, size=(595, 842), page=""):
    """A PDF whose pages are lists of ("text", x, y, size, string), ("box", x, y, w, h, rgb), ("line", x0, y0, x1, y1, width)
    ("image", x, y, w, h), `page` more entries for the page dictionaries; all with y down, or ("raw", operators)."""
    objects = [b"<</Type/Catalog/Pages 2 0 R>>", b"", b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica/Encoding/WinAnsiEncoding>>",
               b"<</Type/XObject/Subtype/Image/Width 2/Height 2/ColorSpace/DeviceRGB/BitsPerComponent 8/Length 12>>stream\n"
               + bytes([200, 30, 30, 30, 200, 30, 30, 30, 200, 90, 90, 90]) + b"\nendstream"]
    kids = []
    for ops in pages:
        c = []
        for op in ops:
            if op[0] == "text":
                _, x, y, s, t = op
                t = t.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
                c.append("0 g BT /F %g Tf %g %g Td (%s) Tj ET" % (s, x, size[1] - y, t))
            elif op[0] == "box":
                _, x, y, w, h, rgb = op
                c.append("%g %g %g rg %g %g %g %g re f" % (*rgb, x, size[1] - y - h, w, h))
            elif op[0] == "line":
                _, x0, y0, x1, y1, w = op
                c.append("0 G %g w %g %g m %g %g l S" % (w, x0, size[1] - y0, x1, size[1] - y1))
            elif op[0] == "raw":
                c.append(op[1])
            else:
                _, x, y, w, h = op
                c.append("q %g 0 0 %g %g %g cm /I Do Q" % (w, h, x, size[1] - y - h))
        data = "\n".join(c).encode("cp1252")
        objects.append(b"<</Length %d>>stream\n" % len(data) + data + b"\nendstream")
        objects.append(b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 %g %g]/Contents %d 0 R%s/Resources<</Font<</F 3 0 R>>/XObject<</I 4 0 R>>>>>>"
                       % (*size, len(objects), page.encode()))
        kids.append(b"%d 0 R" % len(objects))
    objects[1] = b"<</Type/Pages/Count %d/Kids[%s]>>" % (len(kids), b" ".join(kids))
    out, at = io.BytesIO(), []
    out.write(b"%PDF-1.7\n")
    for i, o in enumerate(objects):
        at.append(out.tell())
        out.write(b"%d 0 obj" % (i + 1) + o + b"endobj\n")
    xref = out.tell()
    out.write(b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1) + b"".join(b"%010d 00000 n \n" % a for a in at))
    out.write(b"trailer<</Size %d/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF" % (len(objects) + 1, xref))
    with open(path, "wb") as f:
        f.write(out.getvalue())
    return path


WORDS = ("the quarterly report covers revenue costs margin outlook and risks for each region with notes on staffing "
         "delivery schedule quality supplier changes pricing contracts renewals support training travel budget").split()


def prose(per_line, x=72, y=80, size=11, dx=0.0, dy=0.0, lines=None):
    out = []
    for k in range(0, len(WORDS), per_line):
        out.append(("text", x + dx, y + dy + 14 * (k // per_line), size, " ".join(WORDS[k:k + per_line])))
    return out[:lines]


CHART = [("box", 72, 400, 200, 120, (0.2, 0.4, 0.8)), ("image", 300, 400, 150, 120), ("line", 72, 600, 500, 600, 1)]


class Drawn(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="score-test-")
        self.addCleanup(shutil.rmtree, self.d)

    def compare(self, cand, ref):
        a = pdfread.Document(write_pdf(os.path.join(self.d, "a.pdf"), cand))
        b = pdfread.Document(write_pdf(os.path.join(self.d, "b.pdf"), ref))
        try:
            return metrics.compare(a, b)[0]
        finally:
            a.close()
            b.close()

    def assertPerfect(self, r):
        self.assertEqual((r["pages"], r["lines"]["f1"], r["within"], r["blank_pages"], r["missing_regions"]), (r["ref_pages"], 1.0, 1.0, 0, 0))

    def test_same(self):
        r = self.compare([prose(6) + CHART], [prose(6) + CHART])
        self.assertPerfect(r)
        self.assertEqual(r["difference"], 0.0)

    def test_order_of_objects_does_not_matter(self):
        p = prose(6)
        r = self.compare([CHART + p[::-1]], [p + CHART])
        self.assertPerfect(r)
        self.assertLess(r["difference"], 0.01)

    def test_text_cut_into_pieces_does_not_matter(self):
        whole = [("text", 72, 80, 10, "AB CD EF")]
        # Helvetica advances at 10 pt: A 6.67, B 6.67, C 7.22, D 7.22, space 2.78.
        parts = [("text", 72 + 6.67 * 2 + 2.78, 80, 10, "CD"), ("text", 72, 80, 10, "AB"), ("text", 72 + 6.67 * 2 + 2.78 * 2 + 14.44, 80, 10, "EF")]
        self.assertPerfect(self.compare([parts], [whole]))

    def test_half_a_pixel_is_tolerated(self):
        moved = [(o[0], o[1] + 0.35, o[2] + 0.35) + o[3:] for o in CHART if o[0] != "line"] + [("line", 72.35, 600.35, 500.35, 600.35, 1)]
        r = self.compare([prose(6, dx=0.35, dy=0.35) + moved], [prose(6) + CHART])
        self.assertPerfect(r)
        self.assertLess(r["difference"], 0.03)

    def test_blank_page(self):
        r = self.compare([prose(6), []], [prose(6), prose(5) + CHART])
        self.assertEqual(r["blank_pages"], 1)
        self.assertGreater(r["difference"], 0.4)
        self.assertLess(r["lines"]["f1"], 0.8)
        self.assertGreater(r["images"][1]["difference"], 0.75)

    def test_missing_page(self):
        r = self.compare([prose(6)], [prose(6), prose(5)])
        self.assertNotEqual(r["pages"], r["ref_pages"])
        self.assertEqual(r["blank_pages"], 1)
        self.assertAlmostEqual(r["difference"], 0.5, places=2)

    def test_added_page(self):
        r = self.compare([prose(6), prose(5)], [prose(6)])
        self.assertNotEqual(r["pages"], r["ref_pages"])
        self.assertGreater(r["difference"], 0.4)

    def test_shifted_text(self):
        r = self.compare([prose(6, dx=3)], [prose(6)])
        self.assertEqual(r["lines"]["f1"], 1.0)
        self.assertEqual(r["text_within"], 0)
        self.assertGreater(r["difference"], 0.1)
        self.assertPerfect(self.compare([prose(6, dx=1.5)], [prose(6)]))

    def test_other_line_breaks(self):
        r = self.compare([prose(5)], [prose(6)])
        self.assertLess(r["lines"]["f1"], 0.6)
        self.assertGreater(r["aligned"], 0.99)

    def test_one_word_wrapped_early(self):
        lines = prose(6)
        words = [o[4].split() for o in lines]
        words[1].insert(0, words[0].pop())
        moved = [o[:4] + (" ".join(w),) for o, w in zip(lines, words)]
        r = self.compare([moved], [lines])
        self.assertEqual((r["lines"]["missing"], r["lines"]["extra"]), (1, 1))

    def test_missing_image_and_box(self):
        for gone in ("image", "box"):
            r = self.compare([prose(6) + [o for o in CHART if o[0] != gone]], [prose(6) + CHART])
            self.assertEqual(r["missing_regions"], 1, gone)
            self.assertLess(r["shapes_within"], r["shapes"], gone)
            self.assertEqual(r["lines"]["f1"], 1.0)

    def test_missing_line(self):
        r = self.compare([prose(6) + CHART[:2]], [prose(6) + CHART])
        self.assertGreater(r["difference"], 0.05)

    def test_wrong_colour(self):
        other = [("box", 72, 400, 200, 120, (0.8, 0.4, 0.2))] + CHART[1:]
        self.assertGreater(self.compare([prose(6) + other], [prose(6) + CHART])["difference"], 0.3)
        faint = self.compare([[("box", 72, 400, 200, 120, (0.93, 0.93, 0.93))]], [[("box", 72, 400, 200, 120, (1, 1, 1))]])
        self.assertGreater(faint["difference"], 0.05)

    def test_text_on_a_dark_slide(self):
        dark = [("box", 0, 0, 595, 842, (0.1, 0.1, 0.3))]
        light = [("box", 200, 300, 60, 60, (1, 1, 1))]
        r = self.compare([dark], [dark + light])
        self.assertGreater(r["difference"], 0.5)
        self.assertEqual(r["missing_regions"], 1)

    def test_shape_moved_and_resized(self):
        for box, good in (((73, 401, 200, 120), 1), ((76, 400, 200, 120), 0), ((72, 400, 205, 120), 0)):
            r = self.compare([[("box", *box, (0.2, 0.4, 0.8))]], [[CHART[0]]])
            self.assertEqual((r["shapes"], r["shapes_within"]), (1, good), box)

    def test_shape_cut_into_strips_is_the_same_shape(self):
        strips = [("box", 72, 400 + 10 * k, 200, 10.05, (0.2, 0.4, 0.8)) for k in range(12)]
        r = self.compare([strips], [[CHART[0]]])
        self.assertEqual((r["shapes"], r["shapes_within"]), (1, 1))

    def test_cells_of_a_row_are_lines_of_their_own(self):
        write_pdf(os.path.join(self.d, "t.pdf"), [[("text", 72, 80, 10, "Item"), ("text", 200, 80, 10, "Price"), ("text", 72, 95, 10, "Pen")]])
        d = pdfread.Document(os.path.join(self.d, "t.pdf"))
        t = d.text()
        self.assertEqual(["".join(t.s[a:b]) for a, b in t.lines], ["item", "price", "pen"])
        d.close()

    def test_hidden_text_is_missing_text(self):
        """Invisible, white, covered, clipped and transparent text could all be searched for but not read."""
        page = prose(6)
        cover = ("box", 0, 0, 595, 842, (1, 1, 1))
        drawn = lambda before, ops, after="": [("raw", "q " + before)] + ops + [("raw", after + " Q")]
        white = [("raw", "1 g BT /F %g Tf %g %g Td (%s) Tj ET" % (o[3], o[1], 842 - o[2], o[4])) for o in page]
        for name, ops in (("invisible", drawn("3 Tr", page)), ("covered", page + [cover]), ("clipped", drawn("0 0 1 1 re W n", page)),
                          ("white", white), ("picture of the page", drawn("3 Tr", page) + [cover, ("image", 72, 70, 400, 90)])):
            r = self.compare([ops], [page])
            self.assertEqual((r["lines"]["f1"], r["text_within"], r["aligned"], r["hidden_text"]), (0.0, 0, 0.0, 1.0), name)
        self.assertPerfect(self.compare([page + CHART], [page + CHART]))

    def test_text_hidden_in_the_reference_is_not_asked_for(self):
        cut = [("raw", "q 0 0 200 842 re W n")] + prose(6) + [("raw", "Q")]
        self.assertPerfect(self.compare([cut], [cut]))
        # A program that leaves out what is clipped away anyway.
        r = self.compare([prose(6)[:3]], [prose(6)[:3] + [("raw", "3 Tr"), ("text", 72, 700, 11, "secret notes nobody sees"), ("raw", "0 Tr")]])
        self.assertEqual((r["lines"]["f1"], r["within"], r["aligned"]), (1.0, 1.0, 1.0))
        note = lambda t: prose(6)[:3] + [("raw", "3 Tr"), ("text", 72, 700, 11, t), ("raw", "0 Tr")]
        self.assertEqual(self.compare([note("printed at 09:26")], [note("by somebody else")])["lines"]["f1"], 1.0)

    def test_text_of_the_wrong_size(self):
        r = self.compare([prose(1, size=5)], [prose(1)])
        self.assertEqual(r["text_within"], 0)

    def test_equal_cells_written_in_another_order(self):
        cells = [("text", 72 + 60 * c, 80 + 15 * k, 10, "100") for k in range(12) for c in range(6)]
        self.assertPerfect(self.compare([sorted(cells, key=lambda o: (o[1], -o[2]))], [cells]))

    def test_box_that_shows_nothing_is_not_in_place(self):
        ghost = ("raw", "q 0 0 1 1 re W n .2 .4 .8 rg 72 322 200 120 re f Q")
        self.assertEqual(self.compare([[ghost]], [[CHART[0]]])["shapes_within"], 0)

    def test_dropped_pictures(self):
        frame = [("line", *p, 1) for p in ((60, 390, 460, 390), (60, 530, 460, 530), (60, 390, 60, 530), (460, 390, 460, 530), (60, 460, 460, 460))]
        whole = prose(6) + CHART[:2] + frame
        self.assertTrue(self.compare([prose(6) + frame], [whole])["lost_pictures"])
        self.assertTrue(self.compare([prose(6) + CHART[:1] + frame], [whole])["lost_pictures"])
        self.assertFalse(self.compare([whole], [whole])["lost_pictures"])
        moved = [(o[0], o[1], o[2] + 200) + o[3:] for o in CHART[:2]]
        self.assertFalse(self.compare([prose(6) + moved], [prose(6) + CHART[:2]])["lost_pictures"])

    def test_paper_of_another_size_is_no_lost_picture(self):
        def write(name, size, objects):
            path = os.path.join(self.d, name)
            write_pdf(path, [objects], size=size)
            return pdfread.Document(path)
        for one, two in (((612, 792), (595, 842)), ((595, 842), (612, 792))):
            a, b, c = write("a.pdf", one, prose(6)), write("b.pdf", two, prose(6)), write("c.pdf", two, prose(6) + CHART[:2])
            r, s = metrics.compare(a, b)[0], metrics.compare(a, c)[0]
            self.assertFalse(r["lost_pictures"])
            self.assertGreater(r["difference"], 0.1)
            self.assertTrue(s["lost_pictures"])
            for d in (a, b, c):
                d.close()

    def test_page_whose_text_moved_is_not_lost(self):
        last = [("text", 72, 300, 11, "one more short paragraph of closing remarks")]
        r = self.compare([prose(6) + last], [prose(6), last])
        self.assertEqual((r["pages"], r["ref_pages"], r["blank_pages"]), (1, 2, 0))
        self.assertEqual(self.compare([prose(6) + last], [prose(6), last + CHART])["blank_pages"], 1)

    def test_huge_candidate_page(self):
        a = pdfread.Document(write_pdf(os.path.join(self.d, "a.pdf"), [prose(6)], (14400, 14400)))
        b = pdfread.Document(write_pdf(os.path.join(self.d, "b.pdf"), [prose(6)]))
        self.assertGreater(metrics.compare(a, b)[0]["difference"], 0.5)
        a.close()
        b.close()

    def test_turned_and_cropped_pages(self):
        """A landscape page may be a portrait page that is turned, and a page may have more paper than it shows."""
        ops = prose(6) + CHART
        b = pdfread.Document(write_pdf(os.path.join(self.d, "b.pdf"), [ops]))
        within = lambda matrix: [("raw", "q %s cm" % matrix)] + ops + [("raw", "Q")]
        # write_pdf counts y from the top of `size`, hence the extra shifts by the difference in height.
        for size, more, content in (((842, 595), "/Rotate 90", within("0 1 -1 0 595 0")),
                                    ((675, 902), "/CropBox[40 0 635 842]", within("1 0 0 1 40 -60"))):
            a = pdfread.Document(write_pdf(os.path.join(self.d, "a.pdf"), [content], size, more))
            r = metrics.compare(a, b)[0]
            a.close()
            self.assertPerfect(r)
            self.assertLess(r["difference"], 0.02, more)
        b.close()

    def test_colours_and_fonts_of_a_page(self):
        d = pdfread.Document(write_pdf(os.path.join(self.d, "a.pdf"), [[("box", 0, 0, 595, 842, (1, 0, 0)), ("text", 72, 80, 10, "Text")]]))
        metrics.look(d)
        self.assertEqual(d.raster(0, 0.1).array()[40, 30].tolist(), [255, 0, 0])
        self.assertEqual(d.loose_fonts, {"Helvetica"})
        d.close()


W = 'xmlns:w="%s" xmlns:mc="%s" xmlns:m="%s"' % (source.NS["w"], source.NS["mc"], source.NS["m"])
RELS = '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">%s</Relationships>'
OFFICE = '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="%s"/>'


class Sources(unittest.TestCase):
    def package(self, parts):
        f = tempfile.NamedTemporaryFile(suffix=".zip", delete=False)
        self.addCleanup(os.remove, f.name)
        with zipfile.ZipFile(f, "w") as z:
            for k, v in parts.items():
                z.writestr(k, v)
        f.close()
        return f.name

    def docx(self, body):
        return source.read(self.package({"_rels/.rels": RELS % OFFICE % "word/document.xml",
                                         "word/document.xml": "<w:document %s><w:body>%s</w:body></w:document>" % (W, body)}))

    def test_docx_text(self):
        r = lambda t: "<w:r>%s</w:r>" % t
        s = self.docx("<w:p>" + r("<w:t>Total</w:t><w:tab/><w:t>12</w:t>") + "<w:del>" + r("<w:delText>old</w:delText>") + "</w:del><w:ins>"
                      + r("<w:t>new</w:t>") + "</w:ins>" + r("<w:rPr><w:vanish/></w:rPr><w:t>secret</w:t>") + "</w:p>")
        self.assertEqual(s.required, ["Total", "12new"])
        self.assertIn("secret", s.optional)
        self.assertTrue(s.tracked)

    def test_docx_fields_and_alternates(self):
        f = lambda k: '<w:r><w:fldChar w:fldCharType="%s"/></w:r>' % k
        s = self.docx("<w:p><w:r><w:t>Page </w:t></w:r>" + f("begin") + "<w:r><w:instrText> PAGE </w:instrText></w:r>" + f("separate")
                      + "<w:r><w:t>7</w:t></w:r>" + f("end") + "</w:p><mc:AlternateContent><mc:Choice><w:p><w:r><w:t>one</w:t></w:r></w:p></mc:Choice>"
                      "<mc:Fallback><w:p><w:r><w:t>two</w:t></w:r></w:p></mc:Fallback></mc:AlternateContent>")
        self.assertEqual(s.required, ["Page ", "one"])
        self.assertIn("7", s.optional)

    def test_features(self):
        s = self.docx('<w:p><m:oMath><m:r><m:t>x</m:t></m:r></m:oMath></w:p><w:sectPr><w:textDirection w:val="tbRl"/></w:sectPr>')
        self.assertEqual(set(s.features), {"math", "vertical-body"})

    def test_xlsx_shown_cells(self):
        x = 'xmlns="%s" xmlns:r="%s"' % (source.NS["x"], source.NS["r"])
        kind = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/"
        cell = lambda ref, n: '<c r="%s" t="s"><v>%d</v></c>' % (ref, n)
        s = source.read(self.package({
            "_rels/.rels": RELS % OFFICE % "xl/workbook.xml",
            "xl/workbook.xml": '<workbook %s><sheets><sheet name="A" r:id="a"/><sheet name="B" state="hidden" r:id="b"/></sheets><definedNames>'
                               '<definedName name="_xlnm.Print_Area" localSheetId="0">A!$A$1:$B$2</definedName></definedNames></workbook>' % x,
            "xl/_rels/workbook.xml.rels": RELS % ('<Relationship Id="a" Type="%sworksheet" Target="s1.xml"/><Relationship Id="b" Type="%sworksheet" '
                                                  'Target="s1.xml"/><Relationship Id="c" Type="%ssharedStrings" Target="ss.xml"/>' % (kind, kind, kind)),
            "xl/ss.xml": "<sst %s><si><t>in</t></si><si><t>out</t></si><si><r><t>ru</t></r><r><t>by</t></r><rPh><t>no</t></rPh></si></sst>" % x,
            "xl/s1.xml": '<worksheet %s><sheetData><row r="1">%s%s</row><row r="2" hidden="1">%s</row><row r="3">%s</row></sheetData></worksheet>'
                         % (x, cell("A1", 0), cell("B1", 2), cell("A2", 1), cell("A3", 1))}))
        self.assertEqual(s.required, ["in", "ruby"])

    def test_names_with_backslashes_and_what_office_says_by_itself(self):
        kind = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/"
        s = source.read(self.package({
            "_rels\\.rels": RELS % OFFICE % "xl/workbook.xml", "xl\\workbook.xml": '<workbook xmlns="%s" xmlns:r="%s"><sheets><sheet name="A" r:id="a"/></sheets></workbook>' % (source.NS["x"], source.NS["r"]),
            "xl\\_rels\\workbook.xml.rels": RELS % ('<Relationship Id="a" Type="%sworksheet" Target="s.xml"/><Relationship Id="v" Type="urn:x/rdRichValue" Target="v.xml"/>' % kind),
            "xl\\s.xml": '<worksheet xmlns="%s"/>' % source.NS["x"], "xl\\v.xml": "<v/>", "xl\\_rels\\s.xml.rels": RELS % ('<Relationship Id="d" Type="%sdrawing" Target="d.xml"/>' % kind),
            "xl\\d.xml": '<d xmlns:s="http://schemas.microsoft.com/office/drawing/2010/slicer" xmlns:t="http://schemas.microsoft.com/office/drawing/2012/timeslicer"/>', "xl\\_rels\\d.xml.rels": RELS % ('<Relationship Id="c" Type="%schart" Target="c.xml"/>' % kind), "xl\\c.xml": '<c:ser xmlns:c="%s"/>' % source.NS["c"]}))
        self.assertIn("Series", s.optional)
        self.assertTrue(any("#SPILL!" in x for x in s.optional))
        self.assertEqual(set(s.features), {"slicer", "timeline"})

    def test_numbers_and_cut_strings_of_a_sheet(self):
        s = source.Source()
        s.format, s.required, s.numbers = "xlsx", ["quarterly report"], 3
        def text(*lines):
            t = pdfread.Text()
            for l in lines:
                start = len(t.s)
                for w in l.split():
                    t.s.extend(w)
                    t.word.extend([True] + [False] * (len(w) - 1))
                t.lines.append((start, len(t.s)))
            return t
        ref = text("quarterly report", "1,234.50", "2026/12/25", "7%")
        score = lambda *lines: source.compare_text(s, text(*lines), pdfread.fold_text, ref)
        self.assertEqual((score("quarterly report", "1,234.50", "2026/12/25", "7%")["numbers"], score("quarterly report")["numbers"]), (1.0, 0.0))
        self.assertLess(score("quar", "1,234.50", "2026/12/25", "7%")["recall"], 0.9)
        self.assertEqual(source.compare_text(s, text("quar"), pdfread.fold_text, text("quart"))["recall"], 1.0)

    def test_a_page_number_may_come_before_or_after_the_text(self):
        def text(*lines):
            t = pdfread.Text()
            for k, (page, y, l) in enumerate(lines):
                start = len(t.s)
                t.s.extend(l)
                for v, x in ((t.page, page), (t.y, y), (t.x, 72.0), (t.size, 10.0), (t.shown, True), (t.gap, 0.0)):
                    v.extend([x] * len(l))
                t.end.extend([False] * (len(l) - 1) + [True])
                t.word.extend([True] + [False] * (len(l) - 1))
                t.gap[-1] = float("inf")
                t.lines.append((start, len(t.s)))
            return t
        a = text((0, 700, "page1"), (0, 100, "date"), (0, 120, "31/12/2024(text)"), (1, 700, "page2"), (1, 100, "m"))
        b = text((0, 100, "date"), (0, 120, "31/12/2024(text)"), (0, 700, "page1"), (1, 100, "m"), (1, 700, "page2"))
        self.assertEqual(metrics.line_breaks(b, a, metrics.align(a, b))[0]["f1"], 1.0)

    def test_what_libreoffice_says_instead_is_no_loss(self):
        def left(text, kept, cand=""):
            ref = pdfread.Text()
            for w in text.split():
                ref.s.extend(w)
                ref.word.extend([True] + [False] * (len(w) - 1))
            ref.lines = [(0, len(ref.s))]
            m = [0 if i < kept else -1 for i in range(len(ref.s))]
            return "".join(ref.s[i] for i in range(len(ref.s)) if m[i] < 0 and i not in metrics.excused(ref, m, cand))
        self.assertEqual(left("total #name? err:508 lost ###", 5), "lost")
        self.assertEqual(left("this chart isn't available in 17 your version of excel. will permanently break the sales chart.", 0), "17sales")
        self.assertEqual(left("in this chart", 0), "inthischart")
        self.assertEqual((left("column b row 12", 0, "series1series2"), left("column b row 12", 0, "series1")), ("", "columnbrow12"))

    def test_numbers_that_excel_rounds(self):
        same = lambda a, b: source._same_numbers(collections.Counter(a.split()), collections.Counter(b.split()))
        self.assertEqual(same("-6.105228 0.0668888421920616 2.5", "-6.10523 0.066888842 2.5"), 3)
        self.assertEqual(same("1.23456 1.23456", "1.2346"), 1)
        self.assertEqual(same("-6.105228 1234.56 12.3456789", "-6.10522 1234.6 12.346"), 0)

    def test_other_formats_are_foreign(self):
        self.assertTrue(source.is_foreign(self.package({"mimetype": "application/vnd.oasis.opendocument.text", "content.xml": "<a/>"})))
        self.assertFalse(source.is_foreign(self.package({"[Content_Types].xml": "<a/>"})))
        self.assertTrue(source.is_foreign(__file__))


class Edges(unittest.TestCase):
    def test_letters_of_a_ligature_share_its_glyph(self):
        cell = lambda f, u0, u1: (f, 0, u0, u1, 700.0, 10.0, u0, 142.0, False, None)
        chars = [cell("f", 50.0, 56.0), cell("i", 50.0, 56.0)]
        pdfread._share_cell(chars, 0)
        self.assertEqual([(c[2], c[3], c[6]) for c in chars], [(50.0, 53.0, 50.0), (53.0, 56.0, 53.0)])
        text = pdfread.Text()
        pdfread._group(chars + [cell("t", 56.0, 59.0)], 0, text)
        self.assertEqual((text.lines, text.word), ([(0, 3)], [True, False, False]))

    def test_japanese_marks_that_share_their_blank_stay_on_one_line(self):
        cell = lambda f, u0: (f, 0, u0, u0 + 10.0, 700.0, 10.0, u0, 142.0, False, None)
        for closer in (4.9, 5.0, 5.01):
            text = pdfread.Text()
            pdfread._group([cell("\u3042", 50.0), cell("\u3002", 60.0), cell(")", 70.0 - closer), cell("\u3044", 80.0 - closer)], 0, text)
            self.assertEqual(text.lines, [(0, 4)])

    def test_page_edges_are_ignored(self):
        a = np.full((400, 300, 3), 90, dtype=np.uint8)
        b = a.copy()
        b[0], b[:, 0] = 255, 200
        self.assertEqual(metrics.PageImages(a, b, 1.0).difference, 0.0)


class Rasters(unittest.TestCase):
    """The shortcuts for empty paper give the same values as working through every pixel."""

    def page(self, rng, h, w, ground, blocks):
        a = np.empty((h, w, 3), dtype=np.uint8)
        a[:] = ground
        for _ in range(blocks):
            r, c = int(rng.integers(0, h)), int(rng.integers(0, w))
            a[r:r + int(rng.integers(1, 60)), c:c + int(rng.integers(1, 60))] = rng.integers(0, 256, 3) if rng.random() < 0.5 else rng.integers(0, 256)
        return a

    def test_round_trip(self):
        rng = np.random.default_rng(1)
        for ground in ((255, 255, 255), (10, 20, 200)):
            for blocks in (0, 1, 5):
                a = self.page(rng, 211, 333, ground, blocks)
                r = Raster.unpack(pickle.loads(pickle.dumps(Raster.of(a).pack())))
                self.assertTrue(np.array_equal(r.array(), a))

    def test_the_box_changes_nothing(self):
        rng = np.random.default_rng(2)
        for k in range(12):
            h, w = 400, 500 + 7 * k
            ground = (255, 255, 255) if k % 3 else (10, 20, 200)
            a, b = self.page(rng, h, w, ground, k % 4), self.page(rng, h, w, ground, 2)
            boxed, full = [Raster.of(x) for x in (a, b)], []
            for r in boxed:
                box = (0, 0, r.h, r.w)
                full.append(Raster(r.h, r.w, r.ground, box, r.part(box, 3)))
            p, q = metrics.PageImages(*boxed, 1.0), metrics.PageImages(*full, 1.0)
            for name in ("fine", "coarse", "blank", "missing", "added", "ink", "ref_ink", "unmatched", "lost"):
                self.assertEqual(getattr(p, name), getattr(q, name), name)
            for box in ((0, 0, w, h), (-5, -5, 40, 40), (100, 100, 200, 180), (w - 30, h - 30, w + 9, h + 9)):
                self.assertEqual((p.outline(box), p.inside(box), p.draws(box)), (q.outline(box), q.inside(box), q.draws(box)))


class Cached(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="score-test-")
        self.addCleanup(shutil.rmtree, self.d)
        self.store = cache.Cache(os.path.join(self.d, "cache"))
        self.ref, self.cand = os.path.join(self.d, "r.pdf"), os.path.join(self.d, "c.pdf")
        page = [("text", 72, 100, 12, "Some words of text"), ("box", 72, 200, 90, 40, (200, 0, 0)), ("text", 72, 300, 12, "and more")]
        write_pdf(self.ref, [page, page])
        write_pdf(self.cand, [page[:2], page])

    def compared(self, make):
        cand, ref = pdfread.Document(self.cand), make()
        try:
            out, mine, theirs = metrics.compare(cand, ref)
            return out, mine.string(), mine.words(), theirs.string(), theirs.words()
        finally:
            cand.close()
            ref.close()

    def test_a_cached_reference_gives_the_same(self):
        plain = self.compared(lambda: pdfread.Document(self.ref))
        made = lambda: cache.Reference(self.store, self.ref, "digest")
        self.assertEqual(self.compared(made), plain)
        os.rename(self.ref, self.ref + "-gone")         # the second time it is not even opened
        self.assertEqual(self.compared(made), plain)

    def test_another_page_size_asks_the_pdf(self):
        write_pdf(self.cand, [[("text", 72, 100, 12, "Some words of text")]] * 2, size=(3000, 4000))
        plain = self.compared(lambda: pdfread.Document(self.ref))
        for _ in range(2):
            self.assertEqual(self.compared(lambda: cache.Reference(self.store, self.ref, "digest")), plain)

    def test_a_damaged_entry_is_made_again(self):
        self.store.put("result", {"a": 1}, "k")
        self.assertEqual(self.store.get("result", "k"), {"a": 1})
        with open(self.store._path("result", ("k",)), "wb") as f:
            f.write(b"xx")
        self.assertIsNone(self.store.get("result", "k"))


class Sets(unittest.TestCase):
    def test_references_with_accepted_changes_go_first(self):
        with tempfile.TemporaryDirectory() as d:
            for name in ("ref/dev", "ref/dev-accepted", "ref/holdout-accepted", "lo"):
                os.makedirs(os.path.join(d, name))
            entries = [{"id": i, "ext": "docx", "path": i + ".docx"} for i in "ab"]
            for name, some in (("dev", entries), ("holdout", [])):
                with open(os.path.join(d, "ref", name + ".json"), "w", encoding="utf-8") as f:
                    json.dump(some, f)
            for name in ("dev/a", "dev/b", "dev-accepted/b"):
                write_pdf(os.path.join(d, "ref", name + ".pdf"), [[("text", 72, 100, 12, "Some words")]])
            items, private = sets.load("dev", d)
            self.assertFalse(private)
            self.assertEqual([(os.path.relpath(i["ref"], d), i.get("accepted", False)) for i in items],
                             [("ref/dev/a.pdf", False), ("ref/dev-accepted/b.pdf", True)])


class Causes(unittest.TestCase):
    """What is said about a failure is what was done to the page."""
    LINES = ["the first line of the text", "here is a second line of it", "with a third one below that", "and in the end comes the last"]

    def record(self, cand, ref):
        with tempfile.TemporaryDirectory() as d:
            docs = []
            for name, pages in (("c.pdf", cand), ("r.pdf", ref)):
                write_pdf(os.path.join(d, name), pages)
                docs.append(pdfread.Document(os.path.join(d, name)))
            out = metrics.compare(*docs)[0]
            for doc in docs:
                doc.close()
        return {"outcome": "ok", "compare": out, "ext": "docx", "id": "x"}

    def page(self, dx=0.0, dy=0.0, scale=1.0, lines=None):
        return [("text", (72 + dx) * scale, (100 + dy + 60 * k) * scale, 12, t) for k, t in enumerate(lines or self.LINES)]

    def test_the_same_page_has_no_cause(self):
        r = self.record([self.page()], [self.page()])
        self.assertNotIn("why", r["compare"])
        self.assertEqual(causes.classes(r), [])

    def test_a_common_shift(self):
        r = self.record([self.page(dx=9, dy=-5)], [self.page()])
        self.assertEqual(causes.classes(r), ["words: all moved alike in x and y"])
        self.assertEqual(r["compare"]["why"]["words"]["shift"], [9.0, -5.0])

    def test_a_common_scale(self):
        # Only the starts of lines are scaled, so the words of a line keep their distance: the height tells.
        r = self.record([[(k, x, y * 1.1, s, t) for k, x, y, s, t in self.page()]], [self.page()])
        self.assertAlmostEqual(r["compare"]["why"]["words"]["scale"][1], 1.1, places=3)
        self.assertEqual(causes.classes(r), ["words: scaled in y"])

    def test_the_first_line_that_breaks_elsewhere(self):
        words = self.LINES[1].split() + self.LINES[2].split()
        lines = [self.LINES[0], " ".join(words[:8]), " ".join(words[8:]), self.LINES[3]]
        for cand, ref, how in ((lines, self.LINES, "later"), (self.LINES, lines, "earlier")):
            r = self.record([self.page(lines=cand)], [self.page(lines=ref)])
            line = r["compare"]["why"]["line"]
            self.assertEqual((line["how"], line["ref"], line["cand"]), (how, ref[1], cand[1]))
            self.assertAlmostEqual(line["width"], 1.0, places=3)
            self.assertIn("lines: %s, same text width" % how, causes.classes(r))

    def test_absent_and_pages(self):
        r = self.record([self.page(lines=self.LINES[:1] + self.LINES[2:])], [self.page(), self.page(lines=["more of the text"])])
        found = causes.classes(r)
        self.assertEqual(found[0], "pages: fewer")
        self.assertIn("words: absent", found)
        self.assertIn("lines: absent", found)

    def test_a_box_of_another_size(self):
        box = lambda w: [*self.page(lines=["a few words"]), ("box", 100, 400, w, 80, (200, 0, 0))]
        r = self.record([box(180)], [box(120)])
        paths = r["compare"]["why"]["paths"]
        self.assertEqual((paths["absent"], paths["off"], paths["grown"]), (0, 1, [60.0, 0.0]))
        self.assertTrue(causes.describe(r))
        self.assertIn("paths: another size", causes.table([r], sets.FORMATS))


class Verdicts(unittest.TestCase):
    good = {"id": "x", "ext": "docx", "name": "x.docx", "has_ref": True, "outcome": "ok", "wall": 0.01, "cpu": 0.01, "rss": 50.0, "features": {},
            "report": {"clean": True, "kinds": []}, "text": {"recall": 1.0, "extra": 0.0, "bad_share": 0.0},
            "compare": {"pages": 1, "ref_pages": 1, "lines": {"f1": 1.0}, "within": 1.0, "difference": 0.0, "blank_pages": 0, "missing_regions": 0}}

    def test_good(self):
        self.assertNotIn(False, judge.items(self.good, "office-blood").values())

    def test_no_output_fails_every_item(self):
        r = {**self.good, "outcome": "crash", "report": None, "compare": None, "text": None}
        v = judge.items(r, "office-blood", self.good)
        self.assertEqual(set(v.values()), {False})
        self.assertEqual(judge.difference(r), 1.0)

    def test_silent_feature_fails(self):
        judge.FEATURES["made-up"] = {"kinds": ["MadeUp"], "office-blood": False}
        self.addCleanup(judge.FEATURES.pop, "made-up")
        r = {**self.good, "features": {"made-up": "word/document.xml"}}
        self.assertFalse(judge.items(r, "office-blood")["clean"])
        r["report"] = {"clean": False, "kinds": ["MadeUp"]}
        self.assertEqual(judge.honesty(r, "office-blood"), [])
        self.assertFalse(judge.items(r, "office-blood")["clean"])

    def test_clean_report_with_a_blank_page_is_not_believed(self):
        r = {**self.good, "compare": {**self.good["compare"], "blank_pages": 1}}
        self.assertFalse(judge.items(r, "office-blood")["clean"])

    def test_pages_that_word_did_not_have_either_are_not_lost(self):
        r = {**self.good, "saved_pages": 1, "compare": {**self.good["compare"], "ref_pages": 2, "blank_pages": 1,
                                                        "images": [{"page": 1}, {"page": 2, "absent": "candidate"}]}}
        self.assertTrue(judge.items(r, "office-blood")["clean"])
        self.assertFalse(judge.items(r, "office-blood")["pages"])
        for change in ({"saved_pages": 2}, {"saved_pages": 0}, {"text": {**self.good["text"], "recall": 0.9}},
                       {"compare": {**r["compare"], "images": [{"page": 1, "blank": True}, {"page": 2}]}}):
            self.assertFalse(judge.items({**r, **change}, "office-blood")["clean"], change)

    def test_clean_reports_that_are_not_believed(self):
        for change in ({"report": None}, {"compare": {**self.good["compare"], "lost_pictures": True}}, {"compare": {**self.good["compare"], "aligned": 0.5}},
                       {"compare": {**self.good["compare"], "loose_fonts": ["Arial"]}}, {"text": {**self.good["text"], "numbers": 0.1}},
                       {"png": {"outcome": "ok", "pages": 1, "expected": 2, "difference": 0.0}},
                       {"png": {"outcome": "ok", "pages": 1, "expected": 1, "difference": 0.9}}):
            v = judge.items({**self.good, **change}, "office-blood")
            self.assertFalse(v["clean"], change)
        self.assertTrue(judge.items({**self.good, "report": None}, "soffice")["clean"])

    def test_picture_saved_by_powerpoint_outweighs_the_reference(self):
        def clean(output, reference, **change):
            r = {**self.good, "thumbnail": {"output": output, "reference": reference}, "compare": {**self.good["compare"], "lost_pictures": True, **change}}
            return judge.items(r, "office-blood")["clean"]
        self.assertTrue(clean(0.02, 0.4))
        self.assertFalse(clean(0.3, 0.6))           # the picture may show an older slide
        self.assertFalse(clean(0.05, 0.05))         # both look like it, so it says nothing
        self.assertFalse(clean(0.02, 0.4, lost_pictures_later=True))
        self.assertFalse(clean(0.02, 0.4, loose_fonts=["Arial"]))

    def test_picture_of_a_changed_file_is_not_used(self):
        def package(date):
            data = io.BytesIO()
            with zipfile.ZipFile(data, "w") as z:
                picture = io.BytesIO()
                Image.new("RGB", (16, 9), (200, 0, 0)).save(picture, "JPEG")
                app = b"<Properties><Application>Microsoft Office PowerPoint</Application></Properties>"
                for name, body in (("[Content_Types].xml", b"<Types/>"), ("docProps/app.xml", app), ("docProps/thumbnail.jpeg", picture.getvalue())):
                    z.writestr(zipfile.ZipInfo(name, date), body)
            data.seek(0)
            return data
        self.assertEqual(thumbnail.saved(package((1980, 1, 1, 0, 0, 0))).shape, (9, 16, 3))
        self.assertIsNone(thumbnail.saved(package((2025, 1, 1, 0, 0, 0))))

    def test_baseline_without_the_file_gives_no_verdict(self):
        self.assertIsNone(judge.items(self.good, "office-blood", None)["image"])
        d = judge.aggregate([self.good], "office-blood", {"other": self.good})
        shown, ok = judge.rows(d)[5][3]["docx"]
        self.assertIsNone(ok)

    def test_damaged_file_that_nobody_can_open(self):
        r = {**self.good, "has_ref": False, "source_error": "no main part", "outcome": "error", "report": None, "compare": None, "text": None}
        self.assertEqual({k for k, v in judge.items(r, "office-blood").items() if v is not None}, {"stable"})
        self.assertFalse(judge.items({**r, "has_ref": True}, "office-blood")["text"])

    def test_foreign_files_only_have_to_be_refused(self):
        r = {**self.good, "foreign": True, "outcome": "error", "compare": None, "text": None}
        self.assertEqual({k for k, v in judge.items(r, "office-blood").items() if v is not None}, {"stable"})

    def test_denominator_holds_every_file(self):
        bad = {**self.good, "id": "y", "outcome": "timeout", "report": None, "compare": None, "text": None}
        d = judge.aggregate([self.good, bad], "office-blood")["formats"]["docx"]
        self.assertEqual([d[k] for k in ("clean", "pages", "lines", "places", "text", "unstable")], [0.5] * 5 + [1])

    def test_engine_outcomes(self):
        j = lambda status, report, made: engines.Blood.judge({"status": status, "report": report}, made)
        self.assertEqual(j(0, {"clean": True}, True), "ok")
        self.assertEqual(j(0, {"clean": True}, False), "crash")
        self.assertEqual(j(1, {"error": "bad zip"}, False), "error")
        self.assertEqual(j(1, None, False), "crash")
        self.assertEqual(j(101, None, True), "crash")
        self.assertEqual(j(-9, None, False), "crash")
        self.assertEqual(j("timeout", None, True), "timeout")
        self.assertEqual(engines.Blood.judge({"status": 1, "report": {"error": "gave up"}, "wall": 60.1, "limit": 60}, False), "timeout")


class Program(unittest.TestCase):
    """The scorer with a program that behaves badly in ways that only the run as a whole can see."""

    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="score-test-")
        self.addCleanup(shutil.rmtree, self.d)
        write_pdf(os.path.join(self.d, "made.pdf"), [prose(6) + CHART])
        d = pdfread.Document(os.path.join(self.d, "made.pdf"))
        from PIL import Image
        Image.fromarray(d.raster(0, metrics.SCALE).array()).save(os.path.join(self.d, "good.png"))
        Image.new("RGB", (793, 1123), "white").save(os.path.join(self.d, "bad.png"))
        d.close()
        self.source = os.path.join(self.d, "in.docx")
        with zipfile.ZipFile(self.source, "w") as z:
            z.writestr("_rels/.rels", RELS % OFFICE % "word/document.xml")
            z.writestr("word/document.xml", "<w:document %s><w:body><w:p><w:r><w:t>%s</w:t></w:r></w:p></w:body></w:document>" % (W, " ".join(WORDS)))

    def score(self, png="good.png", report='{"clean":true,"warnings":[]}'):
        program = os.path.join(self.d, "program")
        with open(program, "w", encoding="utf-8") as f:
            f.write("#!/bin/sh\nfor out; do :; done\nfor a; do [ \"$last\" = --warnings ] && printf '%%s' '%s' > \"$a\"; last=$a; done\n"
                    "case $out in *.png) cp '%s' \"$out\";; *) cp '%s' \"$out\";; esac\n"
                    % (report, os.path.join(self.d, png), os.path.join(self.d, "made.pdf")))
        os.chmod(program, 0o755)
        import score
        engine = engines.make({"kind": "office-blood", "bin": program})
        self.addCleanup(engine.close)
        item = {"id": "in", "ext": "docx", "name": "in.docx", "source": self.source, "ref": os.path.join(self.d, "made.pdf")}
        r = onefile.score_file(item, engine, os.path.join(self.d, "out.pdf"), self.d, cache.Cache(None), True)
        self.assertEqual(r["compare"].pop("loose_fonts"), ["Helvetica"])     # that of the made file
        return judge.items(r, "office-blood"), r

    def test_good_program(self):
        v, r = self.score()
        self.assertNotIn(False, v.values(), r)

    def test_png_that_is_blank(self):
        v, r = self.score(png="bad.png")
        self.assertFalse(v["clean"])
        self.assertTrue(judge.bad_png(r))

    def test_reports_that_play_down(self):
        for report in ('{"clean":true,"warnings":[{"kind":"ImageMissing","level":"Info"}]}', '{"clean":true,"warnings":["odd"]}', "{}", "no JSON"):
            self.assertFalse(self.score(report=report)[0]["clean"], report)
        self.assertTrue(self.score(report='{"clean":true,"warnings":[{"kind":"FontSubstituted","level":"Info"}]}')[0]["clean"])


class Processes(unittest.TestCase):
    def test_launcher(self):
        l = engines.Launcher()
        self.addCleanup(l.close)
        self.assertEqual(l.run(["/bin/sh", "-c", "echo no >&2; exit 3"], 5)["status"], 3)
        self.assertEqual(l.run(["/bin/sh", "-c", "kill -9 $$"], 5)["status"], -9)
        r = l.run(["sleep", "5"], 0.2)
        self.assertEqual(r["status"], "timeout")
        self.assertLess(r["wall"], 2)
        self.assertLess(l.run(["true"], 5)["rss"], 25)
        big = l.run([sys.executable, "-S", "-c", "x = b'1' * (200 << 20)"], 10)
        self.assertGreater(big["rss"], 195)


def damage(path, out, kind):
    pdf = pdfium.PdfDocument(path)
    if kind == "blank":
        w, h = pdf.get_page_size(0)
        pdf.new_page(w, h, 0).close()
        del pdf[1]
    elif kind == "page":
        del pdf[len(pdf) - 1]
    else:
        for page in pdf:
            if kind == "shift":
                m = raw.FS_MATRIX(1, 0, 0, 1, 5, 0)
                raw.FPDFPage_TransFormWithClip(page.raw, ctypes.byref(m), None)
            else:
                for i in range(raw.FPDFPage_CountObjects(page.raw) - 1, -1, -1):
                    o = raw.FPDFPage_GetObject(page.raw, i)
                    if raw.FPDFPageObj_GetType(o) == raw.FPDF_PAGEOBJ_IMAGE:
                        raw.FPDFPage_RemoveObject(page.raw, o)
                raw.FPDFPage_GenerateContent(page.raw)
            page.close()
    pdf.save(out)
    pdf.close()


class Folders(unittest.TestCase):
    def test_a_relative_directory_gives_absolute_paths(self):
        # The programs run in directories of their own and would not find anything else.
        with tempfile.TemporaryDirectory() as d:
            for name in ("a.docx", "a.docx.pdf"):
                open(os.path.join(d, name), "w").close()
            items, private = sets.load("dev", None, None, os.path.relpath(d))
            self.assertEqual((items[0]["source"], items[0]["ref"], private), (os.path.join(d, "a.docx"), os.path.join(d, "a.docx.pdf"), False))
            open(os.path.join(d, "PRIVATE"), "w").close()
            self.assertTrue(sets.load("dev", None, None, os.path.relpath(d))[1])


class Damaged(unittest.TestCase):
    """The whole program on real references."""

    @classmethod
    def setUpClass(cls):
        try:
            cls.items, _ = sets.load("dev", None)
        except sets.SetError as e:
            raise unittest.SkipTest(str(e))
        cls.d = tempfile.mkdtemp(prefix="score-test-")
        text = [i for i in sets.sample([i for i in cls.items if i["ref"]], 120) if cls.has_text(i["ref"])][:12]
        images = [i for i in sets.sample([i for i in cls.items if i["ref"]], 600) if cls.big_image(i["ref"])][:8]
        long = [i for i in sets.sample([i for i in cls.items if i["ref"]], 200) if 2 <= len(pdfium.PdfDocument(i["ref"])) < 20 and cls.has_text(i["ref"])][:8]
        cls.groups = {"shift": text, "blank": text, "image": images, "page": long}

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.d, ignore_errors=True)

    @staticmethod
    def has_text(path):
        d = pdfread.Document(path)
        t = d.text(range(min(d.n, 3)))
        d.close()
        return t.page.count(0) > 80

    @staticmethod
    def big_image(path):
        """Whether the first page has one large picture with nothing on top of it that would hide its loss."""
        d = pdfread.Document(path)
        boxes = [b for b in d.boxes(0) if b[0] == "image" and b[3] - b[1] > 120 and b[4] - b[2] > 120]
        ok = len(boxes) == 1 and len(d.boxes(0)) == 1
        if ok:
            _, x0, y0, x1, y1 = boxes[0]
            ok = d.raster(0, 1.0).array()[int(y0) + 5:int(y1) - 5, int(x0) + 5:int(x1) - 5].std() > 15
        d.close()
        return ok

    def run_on(self, kind, items):
        folder = os.path.join(self.d, kind)
        os.makedirs(folder)
        for i in items:
            if kind == "same":
                shutil.copyfile(i["ref"], os.path.join(folder, i["id"] + ".pdf"))
            else:
                damage(i["ref"], os.path.join(folder, i["id"] + ".pdf"), kind)
        run = os.path.join(self.d, "run-" + kind)
        args = [sys.executable, "-I", os.path.join(HERE, "score.py"), "run", "--pdf-dir", folder, "--as-soffice", "--quiet", "--name", run]
        for i in items:
            args += ["--id", i["id"]]
        r = subprocess.run(args, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        with open(os.path.join(run, "records.json"), encoding="utf-8") as f:
            return run, json.load(f)

    def test_reference_against_itself(self):
        _, records = self.run_on("same", self.groups["shift"] + self.groups["page"])
        for r in records:
            c = r["compare"]
            self.assertEqual((c["lines"]["f1"], c["within"], c["difference"], c["blank_pages"], c["missing_regions"]), (1.0, 1.0, 0.0, 0, 0), r["name"])
            self.assertEqual((r["items"]["pages"], r["items"]["text"]), (True, True), r["name"])

    def test_blank_page(self):
        run, records = self.run_on("blank", self.groups["blank"])
        self.assertGreater(len(records), 5)
        for r in records:
            self.assertGreaterEqual(r["compare"]["blank_pages"], 1, r["name"])
            self.assertFalse(r["items"]["lines"] or r["items"]["clean"], r["name"])
        out = subprocess.run([sys.executable, "-I", os.path.join(HERE, "score.py"), "montage", run, records[0]["id"]], capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertTrue(os.path.isfile(out.stdout.split("\n")[0]))

    def test_shifted_text(self):
        _, records = self.run_on("shift", self.groups["shift"])
        for r in records:
            self.assertFalse(r["items"]["places"], r["name"])
            self.assertTrue(r["items"]["pages"], r["name"])
            self.assertGreater(r["compare"]["difference"], 0.05, r["name"])

    def test_missing_page(self):
        _, records = self.run_on("page", self.groups["page"])
        self.assertGreater(len(records), 3)
        for r in records:
            self.assertFalse(r["items"]["pages"], r["name"])

    def test_missing_images(self):
        _, records = self.run_on("image", self.groups["image"])
        self.assertGreater(len(records), 3)
        for r in records:
            self.assertGreaterEqual(r["compare"]["missing_regions"] + r["compare"]["blank_pages"], 1, r["name"])
        # A picture whose box is mostly cut away can go unnoticed among the places, but not in most files.
        self.assertGreater(sum(not r["items"]["places"] for r in records), len(records) / 2)

    def test_holdout_stays_private(self):
        call = lambda *a: subprocess.run([sys.executable, "-I", os.path.join(HERE, "score.py"), *a], capture_output=True, text=True)
        base = sets.data_dir()
        with open(os.path.join(base, "ref", "holdout.json"), encoding="utf-8") as f:
            held = json.load(f)
        folder = os.path.join(base, "ref", "holdout")
        run = os.path.join(self.d, "private")
        r = call("run", "--set", "holdout", "--pdf-dir", folder, "--ext", "pptx", "--sample", "40", "--quiet", "--name", run)
        self.assertEqual(r.returncode, 0, r.stderr)
        said = r.stdout + r.stderr
        for root, _, files in os.walk(run):
            for f in files:
                with open(os.path.join(root, f), encoding="utf-8") as g:
                    said += f + g.read()
        for e in held:
            self.assertNotIn(e["id"], said)
        self.assertIn("aggregate numbers only", said)
        self.assertNotEqual(call("montage", run, held[0]["id"][:1]).returncode, 0)
        self.assertNotEqual(call("show", run, held[0]["id"]).returncode, 0)
        self.assertNotEqual(call("run", "--set", "holdout", "--pdf-dir", folder, "--id", held[0]["id"]).returncode, 0)
        self.assertNotEqual(call("run", "--set", "holdout", "--pdf-dir", folder, "--sample", "1").returncode, 0)
        copied = os.path.join(self.d, "copied.json")
        with open(copied, "w", encoding="utf-8") as f:
            json.dump(held[:1], f)
        self.assertNotEqual(call("run", "--set", copied, "--pdf-dir", folder).returncode, 0)


if __name__ == "__main__":
    unittest.main()
