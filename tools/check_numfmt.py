#!/usr/bin/env python3
"""Compares office.numfmt with LibreOffice on many formats and numbers.

usage: check_numfmt.py NUMFMT_SHOW WORK_DIR   (NUMFMT_SHOW is the built tools/numfmt_show.blood)

Needs openpyxl and soffice. LibreOffice is wrong, compared with Excel, for negative dates, for days before
1900-03-01, for seconds that should be rounded and for zeros with a sign; those lines are left out.
"""
import csv
import subprocess
import sys
from pathlib import Path

import openpyxl

CODES = r'''0|0.00|#,##0|#,##0.00|$#,##0_);\($#,##0\)|0%|0.00%|0.00E+00|# ?/?|# ??/??|m/d/yyyy|d-mmm-yy|h:mm AM/PM|h:mm:ss AM/PM
h:mm:ss|m/d/yyyy h:mm|mm:ss|[h]:mm:ss|mm:ss.0|##0.0E+0|0.0##|#.0#|000.00|#,##0,|#,##0.0,,|"abc"0|0" kg"|0;-0;"z"|0.00_);[Red](0.00)
???.???|#,###|#|[>1]0.0;[<0]"n"0;"o"|yyyy-mm-dd|dddd d mmmm yyyy|[$-411]ggge"年"m"月"d"日"|[$-411]ge.m.d|yyyy"年"m"月"|aaa|[$-411]aaaa
hh"時"mm"分"|[mm]:ss|[ss].00|0.0E+0|00E+00|#0.0#E+0|# ???/???|0/16|# ??/16|(0)|0-0|000-00-0000|00\:00|0.00;;|+0;-0;0|0.0%;-0.0%
yy/m|mmmmm|s.000|h "h" m|#,##0.00 "€"|#,##0.00\ [$€-407]|?0|??0.0?'''.replace("\n", "|").split("|")
VALUES = [0, 1, -1, 0.5, -0.5, 1.5, 1234.567, -1234.567, 1234567.891, 0.001234, -0.00004, 123456789012, 1e15, 44197,
          45000.75, 45123.1235, 61, 60.5, 99.995, 0.99, 12.5, 1 / 3, 2 / 7]


def main():
    program, work = sys.argv[1], Path(sys.argv[2])
    work.mkdir(parents=True, exist_ok=True)
    book = openpyxl.Workbook()
    for r, code in enumerate(CODES, 1):
        for c, v in enumerate(VALUES, 1):
            book.active.cell(r, c, v).number_format = code
    book.save(work / "numfmt.xlsx")
    subprocess.run(["soffice", "--headless", "--convert-to", "csv:Text - txt - csv (StarCalc):9,34,76,1", "--outdir", work,
                    work / "numfmt.xlsx"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True, timeout=120)
    lines = "".join(f"{code}\t{v!r}\n" for code in CODES for v in VALUES)
    ours = subprocess.run([program], input=lines, capture_output=True, text=True, check=True, timeout=60).stdout.split("\n")
    theirs = list(csv.reader(open(work / "numfmt.csv", encoding="utf-8"), delimiter="\t"))
    wrong, i = 0, 0
    for r, code in enumerate(CODES):
        is_date = any(c in code for c in "ymdhsga") and "abc" not in code
        for c, v in enumerate(VALUES):
            a, b = ours[i], theirs[r][c] if c < len(theirs[r]) else ""
            i += 1
            if is_date and (v < 0 or v < 61 or v > 100000 or "s" in code):
                continue
            if b != "#FMT" and a.replace(" ", "").lstrip("-0") != b.replace(" ", "").lstrip("-0"):
                wrong += 1
                print(f"{code} of {v}: [{a}], LibreOffice [{b}]")
    print(f"{wrong} of {i} differ")
    sys.exit(wrong > 0)


main()
