"""python3 -I tools/truth/test_pairs.py"""
import datetime
import os
import sys
import tempfile
import unittest
import zipfile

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

    def test_a_part_of_the_name_is_enough_for_workbooks(self):
        files = [("a/budget.xlsx", "1"), ("a/Budget 2024.pdf", "2"), ("a/other.pdf", "3"), ("b/budget_v2.pdf", "4"), ("a/budget 24.docx", "5")]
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

    def test_dates_are_compared_in_universal_time(self):
        self.assertEqual(pair_check.pdf_date("D:20240102030405+09'00'"), datetime.datetime(2024, 1, 1, 18, 4, 5))
        self.assertEqual(pair_check.pdf_date("D:20240102030405Z"), datetime.datetime(2024, 1, 2, 3, 4, 5))
        self.assertIsNone(pair_check.pdf_date("yesterday"))

    def test_a_file_saved_after_the_export_does_not_count(self):
        at = datetime.datetime(2024, 1, 2)
        verdict = lambda hours, share: pair_check.judge({"ok": False, "saved": at + datetime.timedelta(hours=hours)}, (share, 1), at)
        self.assertTrue(verdict(-1000, 0.97)["ok"])
        self.assertTrue(verdict(5, 1)["ok"])
        self.assertEqual(verdict(5, 0.98)["why"], "edited later")
        self.assertEqual(verdict(48, 1)["why"], "edited later")
        self.assertEqual(verdict(-1, 0.9)["why"], "text")

    def test_a_repository_belongs_to_one_half(self):
        self.assertEqual(find_pairs.half("Owner/Name"), find_pairs.half("owner/name"))


if __name__ == "__main__":
    unittest.main()
