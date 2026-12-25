#!/usr/bin/env python3
"""Tests of font_advances.py and office_pdf.py: python3 -I tools/test_font_advances.py"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import font_advances as fa  # noqa: E402
import office_pdf  # noqa: E402


class Names(unittest.TestCase):
    def test_family(self):
        self.assertEqual(fa.family("/BCDEEE+Aptos,Bold"), ("aptos", True, False))
        self.assertEqual(fa.family("/ABCDEE+MicrosoftYaHei-Bold"), ("microsoftyahei", True, False))
        self.assertEqual(fa.family("/TimesNewRomanPS-BoldItalicMT"), ("timesnewroman", True, True))
        self.assertEqual(fa.family("/ABCDEE+\u5b8b\u4f53"), ("simsun", False, False))
        self.assertIsNone(fa.family("/CIDFont+F1"))

    def test_bold_in_the_name(self):
        self.assertEqual(fa.family_among("/ABCDEE+MalgunGothicBold", {"malgungothic"}), ("malgungothic", True, False))
        self.assertEqual(fa.family_among("/ABCDEE+ArialRoundedMTBold", {"arial"}), ("arialroundedmtbold", False, False))


class Text(unittest.TestCase):
    def test_runs(self):
        data = b"q 2 0 0 2 10 0 cm BT /F1 11.04 Tf 1 0 0 1 72 700 Tm -0.5 Tc [(A\\051)12(\\\\)-3( )] TJ ET Q BT /F2 9 Tf 1 0 0 1 5 6 Tm <00410042> Tj ET"
        first, second = office_pdf.runs(data)
        self.assertEqual(first, ("F1", 11.04, (2, 0, 0, 2, 154, 1400), [[b"A)", 12.0], [b"\\", -3.0], [b" ", 0.0]], -0.5))
        self.assertEqual(second[:4], ("F2", 9.0, (1, 0, 0, 1, 5, 6), [[b"\0A\0B", 0.0]]))
        self.assertEqual(office_pdf.spaces([[b"ab", 5.0], [b"c", 0.0]], 1), [(97, 0.0), (98, 5.0), (99, 0.0)])
        self.assertEqual(office_pdf.spaces([[b"\1\2\3\4", 7.0]], 2), [(0x102, 0.0), (0x304, 7.0)])


class Tables(unittest.TestCase):
    def test_a_font_of_the_same_name_does_not_count(self):
        good = {c: 500 + k for k, c in enumerate("abcdefgh")}
        odd = {c: 300 for c in "abcdefghx"}
        self.assertEqual(fa.vote([good, dict(good), odd]), good)

    def test_what_is_not_measured_follows_from_other_styles(self):
        letters = "abcdefghijklmnopqrstuvwxyz"
        plain = {c: 400 + k for k, c in enumerate(letters + "012")}
        bold = {c: round(plain[c] * 1.1) for c in letters if c != "q"}
        tables, guessed = fa.complete({("f", False, False): plain, ("f", True, False): bold})
        self.assertAlmostEqual(tables["f", True, False]["q"], 1.1 * plain["q"], delta=1)
        self.assertIn("q", guessed["f", True, False])
        self.assertNotIn("a", guessed["f", True, False])

    def test_kerning_that_documents_agree_on(self):
        text = {"Te": [4, 80], "ra": [3, 20], "ab": [9, 1], "x ": [2, 30], **{"a" + c: [1, 0] for c in "cdefghijklmnop"}}
        spaced = {**text, "x ": [2, -90]}
        records = [{"program": "Word", "font": "Some", "kern": k} for k in (text, dict(text), spaced, {**text, "x ": [1, 300]}, {p: [3, 0] for p in text})]
        self.assertEqual(fa.kerning(records), {("some", False, False): {"Te": 80, "ra": 20}})
        self.assertEqual(fa.kerning(records[3:]), {})
        rounded = [{**r, "kern": {p: [n, x + 7 * (ord(p[0]) % 2)] for p, (n, x) in r["kern"].items()}} for r in records]
        self.assertEqual(fa.kerning(rounded), {})


if __name__ == "__main__":
    unittest.main()
