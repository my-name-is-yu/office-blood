#!/usr/bin/env python3
"""Compares the substitutions and kerning of office.font with HarfBuzz on made-up strings.

usage: check_shaping.py FONT_SCAN WORK_DIR FILE...   (FONT_SCAN is the built tools/font_scan.blood)
"""
import ctypes as C
import os
import random
import subprocess
import sys

hb = C.CDLL("libharfbuzz.so.0")
ft = C.CDLL("libfreetype.so.6")
P, U = C.c_void_p, C.c_uint


class Info(C.Structure):
    _fields_ = [("codepoint", U), ("mask", U), ("cluster", U), ("v1", U), ("v2", U)]


class Pos(C.Structure):
    _fields_ = [("xa", C.c_int), ("ya", C.c_int), ("xo", C.c_int), ("yo", C.c_int), ("v", U)]


class Feature(C.Structure):
    _fields_ = [("tag", U), ("value", U), ("start", U), ("end", U)]


for name in ("hb_blob_create_from_file", "hb_face_create", "hb_font_create", "hb_buffer_create"):
    getattr(hb, name).restype = P
hb.hb_blob_create_from_file.argtypes = [C.c_char_p]
hb.hb_face_create.argtypes = [P, U]
hb.hb_font_create.argtypes = [P]
hb.hb_buffer_add_utf8.argtypes = [P, C.c_char_p, C.c_int, U, C.c_int]
hb.hb_buffer_set_direction.argtypes = [P, C.c_int]
hb.hb_buffer_set_script.argtypes = [P, U]
hb.hb_buffer_set_cluster_level.argtypes = [P, C.c_int]
hb.hb_ot_tag_to_script.argtypes = [U]
hb.hb_shape.argtypes = [P, P, P, U]
hb.hb_buffer_destroy.argtypes = [P]
hb.hb_font_get_nominal_glyph.argtypes = [P, U, C.POINTER(U)]
hb.hb_font_get_glyph_h_advance.argtypes = [P, U]
for name, kind in (("hb_buffer_get_glyph_infos", Info), ("hb_buffer_get_glyph_positions", Pos)):
    getattr(hb, name).restype = C.POINTER(kind)
    getattr(hb, name).argtypes = [P, C.POINTER(U)]


def tag(s):
    return int.from_bytes(s.encode(), "big")


WORDS = """office affluent fjord waffle suffix AVATAR Tomato Wave Type To. Yes, P.A. f(x) fi fl ffi ffl fj LT "quote" 1/2
-> => != === <- |> www :: ... 0x12 12:34 (A) a-b A-B 10x10 #{ /* */ <!-- -- --- T.o. Vo r. rf fT""".split()
RANGES = {
    "latn": [(0x21, 0x7E), (0x41, 0x5A), (0x61, 0x7A), (0xC0, 0x17F), (0x2010, 0x2027)],
    "grek": [(0x391, 0x3A9), (0x3B1, 0x3C9), (0x3AC, 0x3CE)],
    "cyrl": [(0x410, 0x44F), (0x400, 0x45F)],
    "kana": [(0x3041, 0x3096), (0x30A1, 0x30FC), (0x3001, 0x3015), (0x4E00, 0x4E80), (0xFF01, 0xFF5E)],
}

# Marks that HarfBuzz decomposes or hides before it looks at the font.
NOT_PLAIN = {0x340, 0x341, 0x343, 0x344, 0x34F}


def lines(font):
    rnd = random.Random(1)

    def has(c):
        g = U()
        return bool(hb.hb_font_get_nominal_glyph(font, ord(c), C.byref(g)))

    out = [("latn", "h", w) for w in WORDS if all(map(has, w))]
    for script, ranges in RANGES.items():
        chars = [[c for c in map(chr, range(a, b + 1)) if has(c)] for a, b in ranges]
        chars = [c for c in chars if len(c) > 10]
        if not chars:
            continue
        for i in range(1500):
            word = "".join(rnd.choice(rnd.choice(chars)) for _ in range(rnd.randint(2, 9)))
            out.append((script, "h", word))
        if script == "kana":
            for i in range(300):
                out.append((script, "v", "".join(rnd.choice(rnd.choice(chars)) for _ in range(6))))
    marks = [c for c in map(chr, range(0x300, 0x36F)) if has(c) and ord(c) not in NOT_PLAIN]
    bases = [c for c in "xqwtXQWThnv" if has(c)]
    if marks and bases:
        out += [("latn", "m", rnd.choice(bases) + rnd.choice(marks)) for _ in range(500)]
    return out


def check(scan, work, path):
    blob = hb.hb_blob_create_from_file(path.encode())
    font = hb.hb_font_create(hb.hb_face_create(blob, 0))
    todo = lines(font)
    # Without a `mark` feature HarfBuzz guesses places from the boxes of the glyphs.
    has_marks = b"mark" in open(path, "rb").read()
    src, dst = os.path.join(work, "text.txt"), os.path.join(work, "shaped.txt")
    with open(src, "w", encoding="utf-8") as f:
        f.writelines(f"{s} {d.replace('m', 'h')} {t}\n" for s, d, t in todo)
    subprocess.run([scan, "shape", path, src, dst], check=True)
    got = open(dst).read().split("\n")
    bad_glyphs = bad_kern = bad_marks = 0
    note = ""
    off = (Feature * 1)(Feature(tag("curs"), 0, 0, 0xFFFFFFFF))
    for (script, d, text), line in zip(todo, got):
        b = hb.hb_buffer_create()
        hb.hb_buffer_add_utf8(b, text.encode(), -1, 0, -1)
        hb.hb_buffer_set_direction(b, 6 if d == "v" else 4)
        hb.hb_buffer_set_script(b, hb.hb_ot_tag_to_script(tag(script)))
        hb.hb_buffer_set_cluster_level(b, 1)
        hb.hb_shape(font, b, off, 1)
        n = U()
        infos = hb.hb_buffer_get_glyph_infos(b, C.byref(n))
        pos = hb.hb_buffer_get_glyph_positions(b, C.byref(n))
        want = [(infos[i].codepoint, infos[i].cluster) for i in range(n.value)]
        kern = [pos[i].xa - hb.hb_font_get_glyph_h_advance(font, infos[i].codepoint) if d == "h" else 0 for i in range(n.value)]
        moved = [(pos[i].xo, pos[i].yo) for i in range(n.value)]
        hb.hb_buffer_destroy(b)
        mine = [x.split(":") for x in line.split()]
        if d == "m" and len(want) < 2:
            continue  # HarfBuzz composed the pair, which is left to office.text here.
        if [int(m[0]) for m in mine] != [w[0] for w in want]:
            bad_glyphs += 1
            note = note or f"{script} {d} {text!r} {want} {line}"
        elif d == "h" and any(abs(float(m[2]) - k) > 1 for m, k in zip(mine, kern)):
            bad_kern += 1
            note = note or f"{script} kern {text!r} {kern} {line}"
        elif d == "m" and len(mine) == 2 and len(mine[1]) == 5:
            x = float(mine[1][3]) - hb.hb_font_get_glyph_h_advance(font, int(mine[0][0]))
            if abs(x - moved[1][0]) > 1 or abs(float(mine[1][4]) - moved[1][1]) > 1:
                bad_marks += 1
                note = note or f"mark {text!r} {want} {moved} {line}"
        elif d == "m" and len(mine) == 2 and moved[1][1] != 0 and has_marks:
            bad_marks += 1
            note = note or f"mark {text!r} {want} {moved} {line}"
    print("ok" if not note else "DIFFERS", os.path.basename(path), len(todo), "glyphs", bad_glyphs, "kern", bad_kern, "marks", bad_marks, note[:600], flush=True)


for p in sys.argv[3:]:
    check(sys.argv[1], sys.argv[2], p)
