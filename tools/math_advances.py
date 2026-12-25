#!/usr/bin/env python3
"""Learns the widths of the characters of Cambria Math, which is not here, from PDFs that Office exported.

usage: math_advances.py PDF... > math/cambria_data.blood

The numbers of the glyphs tell the form for running text from the one for small scripts. It needs `pypdf`.
"""
import collections
import io
import re
import sys

import font_advances

# Glyphs are numbered from 1 in some files, so low numbers say nothing.
PLAIN, SCRIPT = (range(160, 2850), range(3390, 3420)), range(2850, 3115)


def is_wanted(c):
    """Signs, digits and the letters of mathematics; others belong to text, and brackets come in many sizes."""
    n = ord(c)
    return c in "!%*+,-./0123456789:;<=>\xb1\xb7\xd7\xf7\u2026\u210e" or 0x2190 <= n < 0x2300 and n != 0x221A or 0x1D400 <= n < 0x1D49C or 0x1D6A8 <= n < 0x1D800


def fonts(pdf):
    seen = set()
    for page in pdf.pages[:80]:
        try:
            found = page["/Resources"]["/Font"].values()
        except (KeyError, TypeError):
            continue
        for f in found:
            mark = getattr(f, "idnum", id(f))
            if mark not in seen:
                seen.add(mark)
                yield f.get_object()


def read(path):
    """[{glyph: (character, width)}] of the fonts of a PDF."""
    import pypdf
    out = []
    try:
        with open(path, "rb") as f:
            pdf = pypdf.PdfReader(io.BytesIO(f.read()))
        found = [f for f in fonts(pdf) if "CambriaMath" in str(f["/BaseFont"]).replace(" ", "") and f["/Subtype"] == "/Type0"]
    except Exception as e:  # damaged files say nothing
        print(path, type(e).__name__, file=sys.stderr)
        return []
    for f in found:
        try:
            widths, pairs = font_advances.glyph_widths(f)
        except (KeyError, ValueError, TypeError, IndexError):
            continue
        known = {}
        for gid, u in pairs:
            text = bytes.fromhex(u).decode("utf-16-be", "replace") if len(u) in (4, 8) else ""
            if len(text) == 1 and widths.get(gid) and any(gid in r for r in (*PLAIN, SCRIPT)):
                known[gid] = text, round(widths[gid])
        out.append(known)
    return out


def main(paths):
    known = [f for path in paths for f in read(path)]
    meant = collections.defaultdict(collections.Counter)
    for f in known:
        for gid, (c, _) in f.items():
            meant[gid][c] += 1
    usual = {gid: v.most_common(1)[0][0] for gid, v in meant.items()}
    votes = collections.defaultdict(lambda: (collections.Counter(), collections.Counter()))
    for f in known:
        # Some files tell wrong characters.
        if sum(usual[gid] != c for gid, (c, _) in f.items()) * 10 > len(f):
            continue
        for gid, (c, width) in f.items():
            if is_wanted(c) and usual[gid] == c:
                votes[c][gid in SCRIPT][width] += 1
    rows = ["(0x%X, %d, %d)" % (ord(c), *(v.most_common(1)[0][0] if v else 0 for v in votes[c])) for c in sorted(votes)]
    print("/// Written by tools/math_advances.py from PDFs that Office exported. Do not edit.")
    print("namespace office.math\n")
    print("/// Characters of Cambria Math with their widths in running text and in scripts, in thousandths of the type size; 0 where unknown.")
    print("const CAMBRIA_ADVANCES: [(u32, u16, u16); %d] = [" % len(rows))
    for i in range(0, len(rows), 7):
        print("    " + ", ".join(rows[i:i + 7]) + ",")
    print("]")


if __name__ == "__main__":
    main(sys.argv[1:])
