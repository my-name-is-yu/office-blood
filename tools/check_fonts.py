#!/usr/bin/env python3
"""Compares what office.font reads from font files with FreeType: advances, outlines and character maps.

usage: check_fonts.py FONT_SCAN WORK_DIR FILE...   (FONT_SCAN is the built tools/font_scan.blood)
"""
import ctypes as C
import os
import subprocess
import sys

ft = C.CDLL("libfreetype.so.6")
P, L, I, U, S = C.c_void_p, C.c_long, C.c_int, C.c_uint, C.c_short


class Vec(C.Structure):
    _fields_ = [("x", L), ("y", L)]


class Outline(C.Structure):
    _fields_ = [("n_contours", S), ("n_points", S), ("points", C.POINTER(Vec)), ("tags", C.POINTER(C.c_ubyte)),
                ("contours", C.POINTER(S)), ("flags", I)]


class GMetrics(C.Structure):
    _fields_ = [(n, L) for n in "width height hbx hby hadv vbx vby vadv".split()]


class Bitmap(C.Structure):
    _fields_ = [("rows", U), ("width", U), ("pitch", I), ("buffer", P), ("grays", C.c_ushort),
                ("mode", C.c_ubyte), ("pal", C.c_ubyte), ("palette", P)]


class Slot(C.Structure):
    _fields_ = [("library", P), ("face", P), ("next", P), ("index", U), ("generic", P * 2), ("metrics", GMetrics),
                ("lha", L), ("lva", L), ("advance", Vec), ("format", U), ("bitmap", Bitmap), ("bl", I), ("bt", I),
                ("outline", Outline)]


class Charmap(C.Structure):
    _fields_ = [("face", P), ("encoding", U), ("platform", C.c_ushort), ("enc_id", C.c_ushort)]


class Face(C.Structure):
    _fields_ = [("num_faces", L), ("face_index", L), ("face_flags", L), ("style_flags", L), ("num_glyphs", L),
                ("family", C.c_char_p), ("style", C.c_char_p), ("nfixed", I), ("sizes", P), ("ncharmaps", I),
                ("charmaps", C.POINTER(C.POINTER(Charmap))), ("generic", P * 2), ("bbox", L * 4), ("upem", C.c_ushort),
                ("asc", S), ("desc", S), ("height", S), ("maw", S), ("mah", S), ("upos", S), ("uth", S),
                ("glyph", C.POINTER(Slot)), ("size", P), ("charmap", C.POINTER(Charmap))]


ft.FT_Get_Char_Index.argtypes = [C.POINTER(Face), C.c_ulong]
ft.FT_New_Face.argtypes = [P, C.c_char_p, L, C.POINTER(C.POINTER(Face))]
ft.FT_Load_Glyph.argtypes = [C.POINTER(Face), U, C.c_int32]
lib = P()
ft.FT_Init_FreeType(C.byref(lib))
NO_SCALE, NO_HINT, NO_BITMAP = 1, 2, 8


def moments(o):
    """Box of all points, and area and moments of the flattened outline."""
    s = [0.0, 0.0, 0.0]

    def edge(a, b):
        w = a[0] * b[1] - b[0] * a[1]
        s[0] += w / 2
        s[1] += (a[0] + b[0]) * w / 6
        s[2] += (a[1] + b[1]) * w / 6

    def curve(ps):
        prev = ps[0]
        for k in range(1, 9):
            t = k / 8
            u = 1 - t
            if len(ps) == 3:
                w = (u * u, 2 * u * t, t * t)
            else:
                w = (u ** 3, 3 * u * u * t, 3 * u * t * t, t ** 3)
            q = (sum(a * p[0] for a, p in zip(w, ps)), sum(a * p[1] for a, p in zip(w, ps)))
            edge(prev, q)
            prev = q

    first = 0
    xs, ys = [], []
    for c in range(o.n_contours):
        last = o.contours[c]
        pts = [(o.points[i].x, o.points[i].y, o.tags[i] & 3) for i in range(first, last + 1)]
        first = last + 1
        if len(pts) < 2:
            continue
        xs += [p[0] for p in pts]
        ys += [p[1] for p in pts]
        if not any(p[2] & 1 for p in pts):
            pts.insert(0, ((pts[-1][0] + pts[0][0]) / 2, (pts[-1][1] + pts[0][1]) / 2, 1))
        while not pts[0][2] & 1:
            pts = pts[1:] + pts[:1]
        pts.append(pts[0])
        run = [pts[0]]
        for p in pts[1:]:
            if p[2] & 1:
                run.append(p)
                edge(run[0], run[1]) if len(run) == 2 else curve(run)
                run = [p]
            elif p[2] == 0 and len(run) == 2:
                mid = ((run[1][0] + p[0]) / 2, (run[1][1] + p[1]) / 2, 1)
                curve([run[0], run[1], mid])
                run = [mid, p]
            else:
                run.append(p)
    return ((min(xs), min(ys), max(xs), max(ys)) if xs else (0, 0, 0, 0)), s


def check(scan, work, path):
    out = os.path.join(work, "dump.txt")
    subprocess.run([scan, "dump", path, out], check=True)
    rows = {}
    maps = {}
    pictures = {}
    for line in open(out):
        f = line.split()
        if f[0] == "g":
            rows.setdefault(int(f[1]), []).append([float(v) for v in f[3:5] + f[6:]])
        elif f[0] == "b":
            pictures.setdefault(int(f[1]), {})[int(f[2])] = [float(v) for v in f[3:]]
        else:
            maps.setdefault(int(f[1]), {})[int(f[2])] = int(f[3])
    total = [0, 0, 0, 0]
    for n, (key, glyphs) in enumerate(sorted(rows.items())):
        face = C.POINTER(Face)()
        if ft.FT_New_Face(lib, path.encode(), n, C.byref(face)):
            print(path, "FreeType cannot open it")
            return
        f = face.contents
        assert f.num_glyphs == len(glyphs), (path, f.num_glyphs, len(glyphs))
        bad_adv = bad_box = bad_area = 0
        note = ""
        for g, r in enumerate(glyphs):
            if ft.FT_Load_Glyph(face, g, NO_SCALE | NO_HINT | NO_BITMAP):
                continue
            slot = f.glyph.contents
            if abs(slot.lha - r[0]) > 0.51 and abs(slot.metrics.hadv - r[0]) > 0.51:
                bad_adv += 1
                note = note or f"glyph {g} advance {slot.metrics.hadv} {r[0]}"
            box, s = moments(slot.outline)
            if max(abs(a - b) for a, b in zip(box, r[2:6])) > 2:
                bad_box += 1
                note = note or f"glyph {g} box {box} {r[2:6]}"
            size = (box[2] - box[0]) + (box[3] - box[1])
            if abs(s[0] - r[6]) > 4 * size + 4 or abs(s[1] - r[7]) > 4 * size * f.upem or abs(s[2] - r[8]) > 4 * size * f.upem:
                bad_area += 1
                note = note or f"glyph {g} area {s} {r[6:]}"
        if f.nfixed and pictures:
            ft.FT_Select_Size(face, 0)
            size = f.size and C.cast(f.size + 24, C.POINTER(C.c_ushort)).contents.value
            for g, p in pictures[key].items():
                if ft.FT_Load_Glyph(face, g, 1 << 20):
                    continue
                s = f.glyph.contents
                want = [s.bl / size, s.bt / size, s.bitmap.width / size, s.bitmap.rows / size]
                if max(abs(a - b) for a, b in zip(want, p)) > 1e-6:
                    bad_box += 1
                    note = note or f"picture {g} {want} {p}"
        bad_map = 0
        cm = f.charmap
        symbol = bool(cm) and cm.contents.encoding == 0x73796D62
        if cm:
            mine = maps.get(key, {})
            for c in range(1, 0x30000):
                want = ft.FT_Get_Char_Index(face, c)
                if symbol and not want and c < 256:
                    want = ft.FT_Get_Char_Index(face, 0xF000 + c)
                if want != mine.get(c, 0):
                    bad_map += 1
                    note = note or f"U+{c:04X} {want} {mine.get(c, 0)}"
        for i, v in enumerate((bad_adv, bad_box, bad_area, bad_map)):
            total[i] += v
        ft.FT_Done_Face(face)
        if note:
            print(path, "face", n, "advance", bad_adv, "box", bad_box, "area", bad_area, "map", bad_map, "of", len(glyphs), "|", note)
    print("ok" if not any(total) else "DIFFERS", os.path.basename(path), flush=True)


for p in sys.argv[3:]:
    check(sys.argv[1], sys.argv[2], p)
