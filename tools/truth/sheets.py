"""What Excel saved about its sheets: the results of formulas, the heights of rows that it fitted to their content, and
the scale that fits a sheet to its pages. Each value is taken out of a copy of the file, and worked out by us again."""
import collections
import os
import re
import subprocess
import zipfile

import office

DUMP = os.path.join(office.REPO, "out", "xlsx_dump")
HEIGHT_SLACK = 0.76     # points: a pixel on a screen of 96 dots per inch
# Results that depend on when and where the file is opened.
CHANGING = re.compile(r"\b(NOW|TODAY|RAND|RANDBETWEEN|RANDARRAY|CELL|INFO|RTD|WEBSERVICE|CUBE\w+)\s*\(", re.I)
ATTRIBUTE = r'\s(?:[\w.]+:)?%s="[^"]*"'


def _attr(tag, name):
    m = re.search(r'\s%s="([^"]*)"' % name, tag)
    return m[1] if m else None


def sheet_parts(file):
    """The part of each sheet in the order of the workbook."""
    rels, tree = file.package.rels("xl/workbook.xml"), file.package.tree("xl/workbook.xml")
    out = []
    for e in tree.iter(office.source.q("x:sheet")) if tree is not None else ():
        rel = rels.get(e.get(office.source.q("r:id")))
        out.append(rel[1] if rel else None)
    return out


class Saved:
    """The values of the sheets, by sheet counted from 1, and a copy of the file without them."""

    def __init__(self, file, path):
        self.formulas = {}      # (sheet, cell) -> formula
        self.heights = {}       # (sheet, row) -> points
        self.usual = {}         # sheet -> points
        self.scales = {}        # sheet -> part of 1
        parts = {p: k + 1 for k, p in enumerate(sheet_parts(file)) if p}
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as out:
            for name in file.package.zip.namelist():
                data = file.package.zip.read(name)
                part = name.lstrip("/")
                if part in parts:
                    data = self._strip(data.decode("utf-8"), parts[part]).encode()
                out.writestr(name, data)

    def _strip(self, text, sheet):
        def cell(m):
            tag, body = m[1], m[2]
            f = re.search(r"<f\b[^>]*>([^<]*)</f>|<f\b[^>]*/>", body)
            if not f or "<v>" not in body:
                return m[0]
            self.formulas[sheet, _attr(tag, "r")] = f[1] or ""
            return tag + re.sub(r"<v>[^<]*</v>", "", body) + "</c>"

        def row(m):
            tag, height = m[0], _attr(m[0], "ht")
            if height is None or _attr(tag, "customHeight") in ("1", "true") or _attr(tag, "hidden") in ("1", "true"):
                return tag
            self.heights[sheet, int(_attr(tag, "r") or 0)] = float(height)
            return re.sub(ATTRIBUTE % "ht", "", tag)

        def usual(m):
            tag, height = m[0], _attr(m[0], "defaultRowHeight")
            if height is None or _attr(tag, "customHeight") in ("1", "true") or _attr(tag, "zeroHeight") in ("1", "true"):
                return tag
            self.usual[sheet] = float(height)
            return re.sub(ATTRIBUTE % "defaultRowHeight", "", tag)

        def setup(m):
            self.scales[sheet] = int(_attr(m[0], "scale") or 100) / 100
            return re.sub(ATTRIBUTE % "scale", "", m[0])

        text = re.sub(r"(<c\b[^>]*[^/]>)(.*?)</c>", cell, text, flags=re.S)
        text = re.sub(r"<row\b[^>]*>", row, text)
        text = re.sub(r"<sheetFormatPr\b[^>]*>", usual, text)
        if re.search(r'<pageSetUpPr\b[^>]*\sfitToPage="(1|true)"', text):
            text = re.sub(r"<pageSetup\b[^>]*>", setup, text)
        return text


def dump(path, *options):
    """The lines that `office.tools.xlsx_dump.main` writes, cut at tabs."""
    run = subprocess.run([DUMP, *options, path], capture_output=True, timeout=90)
    return [line.split("\t") for line in run.stdout.decode("utf-8", "replace").split("\n") if line]


def observe(file):
    """The observations of a file. LibreOffice's side is empty: its PDF does not tell these values apart."""
    path = file.pdf[:-4] + "-bare.xlsx"
    try:
        saved = Saved(file, path)
        texts = [{(int(s), c): t for s, c, t in dump(p)} for p in (file.source, path)] if saved.formulas else [{}, {}]
        rows = dump(path, "--rows")
    except (zipfile.BadZipFile, ValueError, subprocess.TimeoutExpired):
        return []
    finally:
        if os.path.exists(path):
            os.remove(path)
    out = []
    for key, formula in saved.formulas.items():
        # Excel cannot name a function that is newer than itself; what it saved then is no truth.
        newer = "_xlfn." in formula and texts[0].get(key) == "#NAME?"
        if key in texts[0] and not newer and not CHANGING.search(formula):
            out.append(office.Observation("value of a formula", "%d!%s =%s" % (*key, formula[:80]), texts[0][key], texts[1].get(key), None))
    ours, scales = {}, {}
    for r in rows:
        if r[1] == "usual":
            ours[int(r[0]), "usual"], scales[int(r[0])] = float(r[2]), float(r[3])
        else:
            ours[int(r[0]), int(r[1])] = float(r[2])
    # Rows of the same height in a sheet say the same thing.
    seen = collections.Counter()
    for (sheet, row), height in saved.heights.items():
        got = ours.get((sheet, row))
        if got is not None and (sheet, height, got) not in seen:
            seen[sheet, height, got] += 1
            out.append(office.Observation("height of a row", "%d!%d" % (sheet, row), height, round(got, 2), None, HEIGHT_SLACK))
    for sheet, height in saved.usual.items():
        got = ours.get((sheet, "usual"))
        if got is not None:
            out.append(office.Observation("default row height", str(sheet), height, round(got, 2), None, HEIGHT_SLACK))
    for sheet, scale in saved.scales.items():
        if sheet in scales:
            out.append(office.Observation("scale to fit pages", str(sheet), scale, round(scales[sheet], 2), None, 0.011))
    return out
