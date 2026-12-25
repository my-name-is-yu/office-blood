#!/usr/bin/env python3
"""Converts the sample files beside this script and compares what comes out with `expected.json`: pages, warnings and lines of text.

usage: python3 -I tools/samples/check.py [BINARY] [--write]

The files are synthetic: a contract, a vertical letter, a notice with ruby and text boxes, an estimate in a dense grid, a budget with charts and
slides. Every line of a page is kept with its place, rounded to points, so that a change in the layout shows. `--write` takes the output as
the new truth: look at the pages first. It needs `pypdfium2`, and the fonts with which `expected.json` was made (IPA, Liberation, Carlito).
"""
import ctypes
import json
import os
import subprocess
import sys
import tempfile

import pypdfium2
import pypdfium2.raw as raw

HERE = os.path.dirname(os.path.abspath(__file__))
SLACK = 1.5     # points


def lines(page):
    """[[x, y, text]] of the lines of a page, from the places of their characters: what stands on one height is one line."""
    text, height, rows = page.get_textpage(), page.get_height(), []
    for i in range(text.count_chars()):
        c = chr(raw.FPDFText_GetUnicode(text, i))
        if not c.isspace():
            x, y = ctypes.c_double(), ctypes.c_double()
            raw.FPDFText_GetCharOrigin(text, i, x, y)
            rows.append((height - y.value, x.value, c))
    out = []
    for y, x, c in sorted(rows):
        if not out or y - out[-1][0] > 1:
            out.append((y, []))
        out[-1][1].append((x, c))
    return [[round(min(line)[0], 1), round(y, 1), "".join(c for _, c in sorted(line))] for y, line in out]


def convert(binary, name, folder):
    pdf = os.path.join(folder, name + ".pdf")
    report = pdf + ".json"
    run = subprocess.run([binary, "--warnings", report, os.path.join(HERE, "files", name), pdf], capture_output=True, timeout=60)
    if run.returncode:
        return {"error": run.stderr.decode("utf-8", "replace")}
    with open(report, encoding="utf-8") as f:
        warnings = sorted({w["kind"] for w in json.load(f).get("warnings", []) if w.get("level") != "Info"})
    document = pypdfium2.PdfDocument(pdf)
    return {"warnings": warnings, "pages": [lines(p) for p in document]}


def difference(want, got):
    """The first thing that differs, or None."""
    if "error" in got:
        return got["error"]
    if want["warnings"] != got["warnings"]:
        return "warnings %s, not %s" % (got["warnings"], want["warnings"])
    if len(want["pages"]) != len(got["pages"]):
        return "%d pages, not %d" % (len(got["pages"]), len(want["pages"]))
    for number, (a, b) in enumerate(zip(want["pages"], got["pages"]), 1):
        for x, y in zip(a, b):
            if x[2] != y[2] or abs(x[0] - y[0]) > SLACK or abs(x[1] - y[1]) > SLACK:
                return "page %d: %s, not %s" % (number, y, x)
        if len(a) != len(b):
            return "page %d: %d lines, not %d" % (number, len(b), len(a))
    return None


def main():
    named = [a for a in sys.argv[1:] if not a.startswith("--")]
    binary = os.path.abspath(named[0] if named else os.path.join(HERE, "..", "..", "out", "office-blood"))
    store = os.path.join(HERE, "expected.json")
    with tempfile.TemporaryDirectory() as folder:
        found = {n: convert(binary, n, folder) for n in sorted(os.listdir(os.path.join(HERE, "files")))}
    if "--write" in sys.argv:
        with open(store, "w", encoding="utf-8") as f:
            f.write("{\n" + ",\n".join("%s: %s" % (json.dumps(n), json.dumps(v, ensure_ascii=False)) for n, v in found.items()) + "\n}\n")
        return 0
    with open(store, encoding="utf-8") as f:
        expected = json.load(f)
    bad = 0
    for name in sorted(expected.keys() | found.keys()):
        what = difference(expected[name], found[name]) if name in expected and name in found else "not in both"
        bad += what is not None
        print("%-22s %s" % (name, what or "ok"))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
