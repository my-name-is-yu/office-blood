#!/usr/bin/env python3
"""Checks font subsets: FreeType draws each glyph as in the whole font, and pdffonts and PDFium read them in a PDF.

usage: check_subsets.py FONT_SCAN WORK_DIR FILE...   (FONT_SCAN is the built tools/font_scan.blood)
"""
import ctypes as C
import importlib.util
import os
import random
import subprocess
import sys

import pypdfium2 as pdfium

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("check_fonts", os.path.join(HERE, "check_fonts.py"))
cf = importlib.util.module_from_spec(spec)
argv, sys.argv = sys.argv, sys.argv[:1]
spec.loader.exec_module(cf)
sys.argv = argv


def pdf(kind, font, widths):
    """One page with every glyph of the subset at 20 pt, 25 to a line."""
    lines = []
    for i in range(0, len(widths), 25):
        y = 800 - 24 * (i // 25)
        for k in range(i, min(i + 25, len(widths))):
            lines.append(f"BT /F1 20 Tf 1 0 0 1 {20 + 22 * (k - i)} {y} Tm <{k:04X}> Tj ET")
    page = "\n".join(lines).encode()
    file3 = "/FontFile2" if kind == "TrueType" else "/FontFile3"
    sub = "/CIDFontType2 /CIDToGIDMap /Identity" if kind == "TrueType" else "/CIDFontType0"
    extra = f"/Length1 {len(font)}" if kind == "TrueType" else "/Subtype /CIDFontType0C"
    objs = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n" % len(page) + page + b"\nendstream",
        b"<< /Type /Font /Subtype /Type0 /BaseFont /ABCDEF+Test /Encoding /Identity-H /DescendantFonts [6 0 R] >>",
        f"<< /Type /Font /Subtype {sub} /BaseFont /ABCDEF+Test /CIDSystemInfo << /Registry (Adobe) /Ordering (Identity) /Supplement 0 >> /FontDescriptor 7 0 R /DW 1000 /W [0 [{' '.join(f'{w:.2f}' for w in widths)}]] >>".encode(),
        f"<< /Type /FontDescriptor /FontName /ABCDEF+Test /Flags 4 /FontBBox [-1000 -1000 2000 2000] /ItalicAngle 0 /Ascent 900 /Descent -200 /CapHeight 700 /StemV 80 {file3} 8 0 R >>".encode(),
        f"<< /Length {len(font)} {extra} >>\nstream\n".encode() + font + b"\nendstream",
    ]
    out = bytearray(b"%PDF-1.7\n")
    at = []
    for i, o in enumerate(objs):
        at.append(len(out))
        out += b"%d 0 obj\n" % (i + 1) + o + b"\nendobj\n"
    x = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)
    out += b"".join(b"%010d 00000 n \n" % a for a in at)
    out += b"trailer << /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, x)
    return bytes(out)


def ink(file):
    doc = pdfium.PdfDocument(file)
    image = doc[0].render(scale=2).to_pil().convert("L")
    cells = []
    for k in range(25 * 33):
        x, y = 20 + 22 * (k % 25), 842 - 800 + 24 * (k // 25)
        cells.append(sum(255 - v for v in image.crop((2 * x - 4, 2 * y - 36, 2 * x + 40, 2 * y + 12)).tobytes()))
    return cells


def face_of(path, n):
    face = C.POINTER(cf.Face)()
    if cf.ft.FT_New_Face(cf.lib, path.encode(), n, C.byref(face)):
        return None
    return face


def glyph(face, g):
    if cf.ft.FT_Load_Glyph(face, g, cf.NO_SCALE | cf.NO_HINT | cf.NO_BITMAP):
        return None
    s = face.contents.glyph.contents
    return s.lha, *cf.moments(s.outline)


def check(scan, work, path, n):
    whole = face_of(path, n)
    if whole is None:
        return
    count = whole.contents.num_glyphs
    rnd = random.Random(2)
    gids = rnd.sample(range(1, count), min(count - 1, 400))
    out = os.path.join(work, "subset.bin")
    r = subprocess.run([scan, "subset", path, str(n), ",".join(map(str, gids)), out], capture_output=True, text=True)
    if r.returncode:
        print("refused", os.path.basename(path), r.stderr.strip())
        return
    kind, took, *used = r.stdout.split()
    kind = kind.split(".")[1]
    used = [int(g) for g in used]
    assert used[0] == 0 and used[1:len(gids) + 1] == gids
    part = face_of(out, 0)
    if part is None:
        print("DIFFERS", path, "FreeType cannot open the subset")
        return
    assert part.contents.num_glyphs == len(used), (part.contents.num_glyphs, len(used))
    bad, note, widths = 0, "", []
    em = whole.contents.upem
    for i, g in enumerate(used):
        a, b = glyph(whole, g), glyph(part, i)
        widths.append((a[0] if a else 0) * 1000 / em)
        if a is None:
            continue
        # Parts of CFF accents are rounded, so allow a unit along the edges.
        size = (a[1][2] - a[1][0]) + (a[1][3] - a[1][1])
        if b is None or abs(a[0] - b[0]) > 1 or max(abs(p - q) for p, q in zip(a[1], b[1])) > 1 or abs(a[2][0] - b[2][0]) > 2 * size + 2:
            bad += 1
            note = note or f"glyph {g} as {i}: {a} {b}"
    data = open(out, "rb").read()
    file = os.path.join(work, "subset.pdf")
    with open(file, "wb") as f:
        f.write(pdf(kind, data, widths[:800]))
    listed = subprocess.run(["pdffonts", file], capture_output=True, text=True)
    row = listed.stdout.split("\n")[2]
    fine = "ABCDEF+Test" in row and " yes yes " in row and not listed.stderr.strip()
    blank = 0
    cells = ink(file)
    for i, g in enumerate(used[:800]):
        a = glyph(whole, g)
        if a and abs(a[2][0]) > (em / 5) ** 2 and a[1][0] < em and a[1][2] > em / 5 and a[1][3] > em / 5 and a[1][1] < em * 0.9 and cells[i] == 0:
            blank += 1
            note = note or f"glyph {g} as {i} is blank in PDFium"
    print("ok" if fine and not bad and not blank else "DIFFERS", os.path.basename(path), n, kind, f"{len(used)} glyphs {len(data)} bytes {took} us",
          "bad", bad, "blank", blank, note[:300], "" if fine else row + listed.stderr, flush=True)


for p in sys.argv[3:]:
    for face in range(cf.C.c_long(1).value if not p.endswith("c") else 3):
        check(sys.argv[1], sys.argv[2], p, face)
