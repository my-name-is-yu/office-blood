"""python3 -I tools/truth/test_truth.py"""
import os
import sys
import tempfile
import unittest
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import numpy as np  # noqa: E402
from lxml import etree  # noqa: E402

import office  # noqa: E402
import sheets  # noqa: E402
import slides  # noqa: E402
import words  # noqa: E402

W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
S = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
APP = '<Properties><Application>%s</Application><AppVersion>16.0300</AppVersion></Properties>'


def package(folder, name, parts, date=(1980, 1, 1, 0, 0, 0)):
    path = os.path.join(folder, name)
    with zipfile.ZipFile(path, "w") as z:
        for part, text in {"[Content_Types].xml": "<Types/>", **parts}.items():
            z.writestr(zipfile.ZipInfo(part, date), text)
    return office.File({"id": name, "ext": name.rsplit(".", 1)[1], "source": path, "ref": None})


class Truth(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)

    def test_only_untouched_packages_count(self):
        app = {"docProps/app.xml": APP % "Microsoft Excel"}
        self.assertTrue(package(self.folder.name, "a.xlsx", app).by_office)
        self.assertFalse(package(self.folder.name, "b.xlsx", app, (2020, 5, 1, 0, 0, 0)).by_office)
        self.assertFalse(package(self.folder.name, "c.docx", app).by_office)
        self.assertFalse(package(self.folder.name, "d.xlsx", {"docProps/app.xml": APP % "LibreOffice/7.0"}).by_office)

    def test_agreement(self):
        o = office.Observation("c", "", 10, 11, None, 1)
        self.assertTrue(o.agrees("ours"))
        self.assertFalse(o.agrees("theirs"))
        self.assertFalse(office.Observation("c", "", "x", "y", "x").agrees("ours"))

    def test_page_starts_of_a_body(self):
        body = words.Body(etree.fromstring(
            '<w:document %s><w:body><w:p><w:r><w:t>One two</w:t></w:r></w:p><w:tbl><w:tr>'
            '<w:tc><w:p><w:r><w:lastRenderedPageBreak/><w:t>a</w:t></w:r></w:p></w:tc>'
            '<w:tc><w:p><w:r><w:lastRenderedPageBreak/><w:t>b</w:t></w:r></w:p></w:tc></w:tr></w:tbl>'
            '<w:p><w:r><w:br w:type="page"/></w:r><w:r><w:lastRenderedPageBreak/><w:t>c</w:t></w:r>'
            '<w:r><w:rPr><w:vanish/></w:rPr><w:t>hidden</w:t></w:r></w:p></w:body></w:document>' % W))
        self.assertEqual(body.text.string(), "onetwoabc")
        self.assertEqual(body.starts, [6, 8])       # a row has one mark
        self.assertEqual(body.forced, {8})

    def test_pages_go_forward(self):
        """Words that were matched with the same ones on a later page do not hide the starts of pages."""
        self.assertEqual(words.in_order([0, 0, 5, 1, 1, 2, 0, 3]), [0, 1, 3, 4, 5, 7])
        self.assertEqual(words.in_order([]), [])

    def test_saved_page_references(self):
        run = "<w:r>%s</w:r>"
        body = words.Body(etree.fromstring('<w:document %s><w:body><w:p>%s</w:p></w:body></w:document>' % (W, "".join((
            run % '<w:fldChar w:fldCharType="begin"/>', run % "<w:instrText> PAGEREF _Toc1 \\h </w:instrText>",
            run % '<w:fldChar w:fldCharType="separate"/>', run % "<w:t>12</w:t>", run % '<w:fldChar w:fldCharType="end"/>')))))
        self.assertEqual(body.references, [("_Toc1", 12)])

    def test_values_leave_a_workbook(self):
        sheet = ('<worksheet %s><sheetPr><pageSetUpPr fitToPage="1"/></sheetPr><sheetFormatPr defaultRowHeight="14.4"/><sheetData>'
                 '<row r="1" ht="30"><c r="A1"><v>2</v></c><c r="B1" s="1"><f>A1*2</f><v>4</v></c><c r="C1" s="2"/></row>'
                 '<row r="2" ht="40" customHeight="1"/></sheetData><pageSetup scale="74"/></worksheet>' % S)
        f = package(self.folder.name, "a.xlsx", {
            "xl/workbook.xml": '<workbook %s xmlns:r="%s"><sheets><sheet name="S" sheetId="1" r:id="r1"/></sheets></workbook>' % (S, R),
            "xl/_rels/workbook.xml.rels": '<Relationships><Relationship Id="r1" Type="%s/worksheet" Target="worksheets/sheet1.xml"/></Relationships>' % R,
            "xl/worksheets/sheet1.xml": sheet})
        bare = os.path.join(self.folder.name, "bare.xlsx")
        saved = sheets.Saved(f, bare)
        self.assertEqual((saved.formulas, saved.heights, saved.usual, saved.scales), ({(1, "B1"): "A1*2"}, {(1, 1): 30.0}, {1: 14.4}, {1: 0.74}))
        with zipfile.ZipFile(bare) as z:
            left = z.read("xl/worksheets/sheet1.xml").decode()
        self.assertIn('<c r="B1" s="1"><f>A1*2</f></c>', left)
        self.assertIn('<c r="A1"><v>2</v></c>', left)
        self.assertIn('<row r="2" ht="40" customHeight="1"/>', left)
        for gone in ('ht="30"', "defaultRowHeight", "scale="):
            self.assertNotIn(gone, left)

    def test_a_shifted_line_is_found(self):
        n = slides.FINE
        rng = np.random.default_rng(1)
        fine = np.full((60 * n, 256 * n), 255, dtype=np.float32)
        fine[20 * n:26 * n, 40 * n:80 * n] = np.repeat(np.repeat(rng.integers(0, 256, (6, 40)), n, 0), n, 1)
        moved = np.roll(np.roll(fine, 5, axis=0), -9, axis=1).reshape(60, n, 256, n).mean((1, 3))
        like, dx, dy = slides._best_shift(fine, moved, (36, 17, 84, 29))
        self.assertEqual((dx, dy), (-9, 5))
        self.assertGreater(like, 0.99)


if __name__ == "__main__":
    unittest.main()
