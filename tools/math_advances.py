#!/usr/bin/env python3
"""Learns the measures of Cambria Math, which is not here, from PDFs that Office exported and that embed parts of it.

usage: math_advances.py PDF... > math/cambria_data.blood

Every part holds the characters that its document uses, and the measures that the font gives for setting formulas. What one
PDF lacks another has. No outlines are taken, only advances, the boxes of the ink and the sizes of brackets. It needs `pypdf`.
"""
import collections
import io
import struct
import sys

GLYPHS = 7614  # of the version that all of them hold
UNKNOWN = 0
# Signs that come in sizes.
TALL = "()[]{}|\u221a\u2211\u220f\u2210\u222b\u222c\u222d\u222e\u222f\u2230\u2016\u2308\u2309\u230a\u230b\u27e8\u27e9\u22c0\u22c1\u22c2\u22c3\u2a00\u2a01\u2a02\u2a04\u2a06/"


class Font:
    def __init__(self, data):
        self.d = data
        self.t = {}
        for i in range(self.u16(4)):
            tag, _, at, _ = struct.unpack(">4sIII", data[12 + 16 * i:28 + 16 * i])
            self.t[tag.decode("latin1")] = at
        self.glyphs = self.u16(self.t["maxp"] + 4)

    def u16(self, at):
        return struct.unpack(">H", self.d[at:at + 2])[0]

    def i16(self, at):
        return struct.unpack(">h", self.d[at:at + 2])[0]

    def u32(self, at):
        return struct.unpack(">I", self.d[at:at + 4])[0]

    def advances(self):
        """{glyph: advance}: subsets keep those of the glyphs that they hold."""
        for g in range(self.u16(self.t["hhea"] + 34)):
            if a := self.u16(self.t["hmtx"] + 4 * g):
                yield g, a

    def boxes(self):
        long = self.i16(self.t["head"] + 50)
        loca, glyf = self.t["loca"], self.t["glyf"]
        for g in range(self.glyphs):
            a, b = (self.u32(loca + 4 * g), self.u32(loca + 4 * g + 4)) if long else (2 * self.u16(loca + 2 * g), 2 * self.u16(loca + 2 * g + 2))
            if a < b:
                yield g, tuple(self.i16(glyf + a + 2 + 2 * k) for k in range(4))

    def characters(self):
        at = self.t.get("cmap")
        if at is None:
            return
        for i in range(self.u16(at + 2)):
            q = self.u32(at + 8 + 8 * i) + at
            if self.u16(q) == 4:
                n = self.u16(q + 6) // 2
                for k in range(n):
                    end, start = self.u16(q + 14 + 2 * k), self.u16(q + 16 + 2 * n + 2 * k)
                    delta, offset = self.u16(q + 16 + 4 * n + 2 * k), self.u16(q + 16 + 6 * n + 2 * k)
                    for c in range(start, min(end, 0xFFFE) + 1):
                        g = c if offset == 0 else self.u16(q + 16 + 6 * n + 2 * k + offset + 2 * (c - start))
                        if g:
                            yield c, (g + delta) & 0xFFFF
            elif self.u16(q) == 12:
                for k in range(self.u32(q + 12)):
                    start, end, g = (self.u32(q + 16 + 12 * k + 4 * j) for j in range(3))
                    for c in range(start, end + 1):
                        yield c, g + c - start

    def covered(self, at):
        if self.u16(at) == 1:
            return [self.u16(at + 4 + 2 * i) for i in range(self.u16(at + 2))]
        return [g for i in range(self.u16(at + 2)) for g in range(self.u16(at + 4 + 6 * i), self.u16(at + 6 + 6 * i) + 1)]

    def script_forms(self):
        """{glyph: [form for scripts, form for scripts of scripts]} from the feature `ssty`."""
        g = self.t["GSUB"]
        features, lookups = g + self.u16(g + 6), g + self.u16(g + 8)
        wanted = set()
        for i in range(self.u16(features)):
            if self.d[features + 2 + 6 * i:features + 6 + 6 * i] == b"ssty":
                f = features + self.u16(features + 6 + 6 * i)
                wanted |= {self.u16(f + 4 + 2 * k) for k in range(self.u16(f + 2))}
        out = {}
        for i in sorted(wanted):
            lookup = lookups + self.u16(lookups + 2 + 2 * i)
            for s in range(self.u16(lookup + 4)):
                sub, kind = lookup + self.u16(lookup + 6 + 2 * s), self.u16(lookup)
                if kind == 7:
                    kind, sub = self.u16(sub + 2), sub + self.u32(sub + 4)
                if kind != 3:
                    continue
                for k, glyph in enumerate(self.covered(sub + self.u16(sub + 2))):
                    a = sub + self.u16(sub + 6 + 2 * k)
                    out.setdefault(glyph, [self.u16(a + 2 + 2 * j) for j in range(self.u16(a))])
        return out

    def leans(self):
        """{glyph: italics correction}"""
        m = self.t["MATH"]
        info = m + self.u16(m + 6)
        at = info + self.u16(info)
        return {g: self.i16(at + 4 + 4 * k) for k, g in enumerate(self.covered(at + self.u16(at)))}

    def sizes(self):
        """{glyph: ([(larger glyph, its length)], [(piece, start, end, length, repeats)])} of signs that grow upwards"""
        m = self.t["MATH"]
        v = m + self.u16(m + 8)
        out = {}
        for k, g in enumerate(self.covered(v + self.u16(v + 2))):
            at = v + self.u16(v + 10 + 2 * k)
            larger = [(self.u16(at + 4 + 4 * j), self.u16(at + 6 + 4 * j)) for j in range(self.u16(at + 2))]
            pieces = []
            if self.u16(at):
                a = at + self.u16(at)
                pieces = [tuple(self.u16(a + 6 + 10 * j + 2 * i) for i in range(5)) for j in range(self.u16(a + 4))]
            out[g] = larger, pieces
        return out


def fonts(path):
    """The files of Cambria Math inside a PDF."""
    import pypdf
    try:
        with open(path, "rb") as f:
            pdf = pypdf.PdfReader(io.BytesIO(f.read()))
        pages = list(pdf.pages)[:100]
    except Exception as e:  # damaged files say nothing
        print(path, type(e).__name__, file=sys.stderr)
        return
    seen = set()
    for page in pages:
        try:
            found = page["/Resources"]["/Font"].values()
        except (KeyError, TypeError):
            continue
        for f in found:
            mark = getattr(f, "idnum", id(f))
            if mark in seen:
                continue
            seen.add(mark)
            try:
                f = f.get_object()
                if "CambriaMath" not in str(f["/BaseFont"]).replace(" ", ""):
                    continue
                top = f["/DescendantFonts"][0].get_object() if f["/Subtype"] == "/Type0" else f
                font = Font(top["/FontDescriptor"].get_object()["/FontFile2"].get_object().get_data())
                if font.glyphs == GLYPHS and "glyf" in font.t:
                    yield font
            except (KeyError, IndexError, TypeError, struct.error):
                continue


def wanted(c):
    return c >= 0x20 and not 0xE000 <= c < 0xF900


def main(paths):
    votes, advances, boxes = (collections.defaultdict(collections.Counter) for _ in range(3))
    full = None
    for path in paths:
        for font in fonts(path):
            for c, g in font.characters():
                votes[c][g] += 1
            for g, a in font.advances():
                advances[g][a] += 1
            for g, b in font.boxes():
                boxes[g][b] += 1
            if "GSUB" in font.t and "MATH" in font.t:
                full = full or font
    # There are versions of the font with other widths for a few letters: what most files say holds.
    glyph, advance, box = ({k: v.most_common(1)[0][0] for k, v in x.items()} for x in (votes, advances, boxes))
    glyph = {c: g for c, g in glyph.items() if wanted(c)}
    # Letters stand in the order of their codes: one between two known ones is known as well.
    known = sorted(glyph)
    for a, b in zip(known, known[1:]):
        if glyph[b] - glyph[a] == b - a and b - a < 60:
            glyph.update({c: glyph[a] + c - a for c in range(a, b)})
    small, leans, sizes = full.script_forms(), full.leans(), full.sizes()

    def row(c, g):
        b = box.get(g)
        return (c, advance[g], b[3] if b else 0, -b[1] if b else 0, max(leans.get(g, 0), 0))

    forms = [[], [], []]
    for c in sorted(glyph):
        for form, g in enumerate([glyph[c], *small.get(glyph[c], [])][:3]):
            if advance.get(g):
                forms[form].append(row(c, g))
    print("/// Written by tools/math_advances.py from PDFs that Office exported. Do not edit.")
    print("namespace office.math\n")
    print("/// Characters of Cambria Math in 2048ths of the type size: the code, the advance, how far the ink reaches above and below the baseline")
    print("/// (both 0 where nobody knows), and how far a superscript moves out.")
    for name, rows, note in zip(("PLAIN", "SCRIPT", "SCRIPTSCRIPT"), forms, ("", "/// The forms for scripts.\n", "/// The forms for scripts of scripts.\n")):
        print(note + "const CAMBRIA_%s: [(u32, u16, i16, i16, u16); %d] = [" % (name, len(rows)))
        write(["(0x%X, %d, %d, %d, %d)" % r for r in rows])
    rows, parts = [], []
    for c in sorted(TALL):
        g = glyph.get(ord(c))
        larger, pieces = sizes.get(g, ([], []))
        for x, length in larger:
            b = box.get(x)
            # Forms that nobody has seen stand around the middle line, as the seen ones do.
            middle = (box[x][3] + box[x][1]) / 2 if b else 585 if c not in "\u221a" else 0.0
            if c == "\u221a" and not b:
                middle = 669
            up = round(middle + length / 2)
            rows.append((ord(c), advance.get(x, 0), up, length - up, max(leans.get(x, 0), 0)))
        if pieces:
            fixed = sum(p[3] for p in pieces if not p[4] & 1) - 200 * (sum(not p[4] & 1 for p in pieces) - 1)
            parts.append((ord(c), max(advance.get(p[0], 0) for p in pieces), fixed))
    print("/// The sizes of brackets and other signs that grow, smallest first: the code, the advance, the reach above and below the baseline,")
    print("/// and how far a superscript stands beyond a subscript.")
    print("const CAMBRIA_SIZES: [(u32, u16, i16, i16, u16); %d] = [" % len(rows))
    write(["(0x%X, %d, %d, %d, %d)" % r for r in rows])
    print("/// Signs put together from pieces beyond the last size: the code, the advance, and the least height.")
    print("const CAMBRIA_BUILT: [(u32, u16, u16); %d] = [" % len(parts))
    write(["(0x%X, %d, %d)" % r for r in parts])


def write(rows):
    line = "   "
    for r in rows:
        if len(line) + len(r) + 2 > 140:
            print(line)
            line = "   "
        line += " " + r + ","
    print(line + "\n]")


if __name__ == "__main__":
    main(sys.argv[1:])
