"""python3 -I tools/truth/test_pairs.py"""
import datetime
import os
import sys
import tempfile
import unittest
import zipfile

from lxml import etree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import find_pairs  # noqa: E402
import pair_check  # noqa: E402
import pairs  # noqa: E402

WORKBOOK = ('<workbook><bookViews><workbookView activeTab="0"/></bookViews><sheets><sheet name="A" sheetId="1"/>'
            '<sheet name="B" state="visible" sheetId="2"/></sheets></workbook>')


class Pairs(unittest.TestCase):
    def test_names_match_in_the_same_or_a_sister_directory(self):
        files = [("a/One two.docx", "1"), ("a/one_two.pdf", "2"), ("src/xx.xlsx", "3"), ("pdf/xx.pdf", "4"), ("other/deep/xx.pdf", "5"),
                 ("yy.pptx", "6"), ("out/yy.pptx.pdf", "7"), ("~$z.docx", "8"), ("~$z.pdf", "9")]
        self.assertEqual([(p[1], p[3]) for p in find_pairs.match_names(files)], [("1", "2"), ("3", "4"), ("6", "7")])

    def test_ambiguous_names_match_nothing(self):
        self.assertEqual(find_pairs.match_names([("a/b/x.docx", "1"), ("c/x.pdf", "2"), ("d/x.pdf", "3")]), [])

    def test_a_part_of_the_name_is_enough_beside_the_file(self):
        files = [("a/budget.xlsx", "1"), ("a/Budget 2024.pdf", "2"), ("a/other.pdf", "3"), ("b/budget_v2.pdf", "4")]
        self.assertEqual([(p[1], p[3]) for p in find_pairs.match_names(files)], [("1", "2")])

    def test_sheets_that_were_not_exported_are_hidden(self):
        with tempfile.TemporaryDirectory() as room:
            a, b = os.path.join(room, "a.xlsx"), os.path.join(room, "b.xlsx")
            with zipfile.ZipFile(a, "w") as z:
                z.writestr("xl/workbook.xml", WORKBOOK)
            pairs.hide_sheets(a, b, [0])
            with zipfile.ZipFile(b) as z:
                text = z.read("xl/workbook.xml").decode()
        self.assertIn('<sheet state="hidden" name="A"', text)
        self.assertIn('activeTab="1"', text)
        self.assertEqual(text.count("hidden"), 1)

    def test_font_names_of_pdfs(self):
        self.assertEqual(pairs.family("ABCDEF+TimesNewRomanPS-BoldItalicMT"), ("timesnewroman", True, True))
        self.assertEqual(pairs.family("BCDEEE+Calibri,Bold"), ("calibri", True, False))
        self.assertEqual(pairs.family("ArialMT"), ("arial", False, False))
        self.assertEqual(pairs.family("Calibri-Light"), ("calibriLight".lower(), False, False))
        self.assertEqual(pairs.family("MS-PGothic"), ("mspgothic", False, False))

    def test_the_program_that_made_a_pdf(self):
        says = lambda text: find_pairs.names_office(text)
        self.assertTrue(says(b"<</Creator(\xfe\xff\0M\0i\0c\0r\0o\0s\0o\0f\0t\0\xae)/Producer(x)>>"))
        self.assertTrue(says(b"/Producer <FEFF004D006900630072006F0073006F00660074>"))
        self.assertFalse(says(b"/Producer (pdfTeX-1.40) Microsoft Sans Serif"))
        self.assertTrue(says(b"/Type /ObjStm"))

    def test_dates_are_compared_in_universal_time(self):
        self.assertEqual(pair_check.pdf_date("D:20240102030405+09'00'"), datetime.datetime(2024, 1, 1, 18, 4, 5))
        self.assertEqual(pair_check.pdf_date("D:20240102030405Z"), datetime.datetime(2024, 1, 2, 3, 4, 5))
        self.assertIsNone(pair_check.pdf_date("yesterday"))

    def test_a_file_saved_after_the_export_does_not_count(self):
        at = datetime.datetime(2024, 1, 2)
        verdict = lambda hours, share: pair_check.judge({"ok": False, "saved": at + datetime.timedelta(hours=hours)}, (share, 1), at)
        self.assertTrue(verdict(-1000, 0.97)["ok"])
        self.assertTrue(verdict(0.9, 1)["ok"])
        self.assertEqual(verdict(0.9, 0.98)["why"], "edited later")
        self.assertEqual(verdict(3, 1)["why"], "edited later")
        self.assertEqual(verdict(-1, 0.9)["why"], "text")

    def test_words_of_mixed_scripts(self):
        self.assertEqual(pair_check.tokens("\u8a08\u7b97Excel\u8868 v2", True), ["\u8a08", "\u7b97", "excel", "\u8868", "v", "2"])

    def test_texts_that_are_nearly_the_same(self):
        words = [str(n) for n in range(1000)]
        first, second, other = (pair_check.marks(" ".join(w)) for w in (words, words[:990] + ["x"], words[500:] + words[100:300]))
        self.assertGreater(find_pairs.alike(first, second), 0.9)
        self.assertLess(find_pairs.alike(first, other), 0.75)
        self.assertEqual(find_pairs.alike([1], [2]), 0)

    def test_a_replaced_paragraph_shows(self):
        body = "The exam takes place on Monday\nOne two three four five six\n" + pair_check.FORMULA + "a = b + c + d + e"
        self.assertEqual(pair_check.lost_lines(body, "The exam takes place on\nMonday One two three four five six"), 0)
        self.assertEqual(pair_check.lost_lines(body, "Final exam of September\nOne two three four five six"), 1)

    def test_contents_that_only_the_pdf_has(self):
        pdf = "1.1 First .......... 3\n1.2 Second ......... 4\n1.3 Third one ...... 5\n"
        self.assertTrue(pair_check.new_contents("First\nSecond\nThird one\n", pdf))
        self.assertFalse(pair_check.new_contents("1.1 First 3\n1.2 Second 4\n1.3 Third one 5\nFirst\nSecond\nThird one\n", pdf))

    def test_values_of_cells_are_found_as_they_are_shown(self):
        values = [1234567.891, 0.4567, 12.5, 26.8756, 3017651.26, 9.125]
        self.assertEqual(pair_check.shown_values(values, "1.234.567,89 45.7% 12,50 27 3.0M 9.13"), 1)
        self.assertEqual(pair_check.shown_values(values, "1 0 0.0018"), 0)
        self.assertIsNone(pair_check.shown_values([1.5], "1.5"))

    def test_hidden_text_is_not_expected(self):
        w = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
        runs = "<w:r><w:t>a</w:t></w:r><w:r><w:rPr><w:vanish/></w:rPr><w:t>b</w:t></w:r><w:r><w:rPr><w:vanish w:val='0'/></w:rPr><w:t>c</w:t></w:r>"
        self.assertEqual(pair_check.visible_text(etree.fromstring("<w:p %s>%s</w:p>" % (w, runs))), "ac\n")
        shape = "<sp><nvSpPr><cNvPr id='1' hidden='%d'/></nvSpPr><p><t>x</t></p></sp>"
        self.assertEqual(pair_check.visible_text(etree.fromstring("<a>%s</a>" % (shape % 0 + shape % 1))), "x\n")

    def test_a_repository_belongs_to_one_half(self):
        self.assertEqual(find_pairs.half("Owner/Name"), find_pairs.half("owner/name"))


if __name__ == "__main__":
    unittest.main()
