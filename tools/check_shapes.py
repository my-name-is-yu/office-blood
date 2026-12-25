#!/usr/bin/env python3
"""Compares office.dml's preset shapes with a second reading of the definitions, in EMU and with exact arcs.

usage: check_shapes.py SHAPE_DUMP presetShapeDefinitions.xml [ROUNDS]

SHAPE_DUMP is the built tools/shape_dump.blood; the XML file is in LibreOffice's oox/source/drawingml/customshapes/.
Every preset is evaluated at several sizes with its own and with random adjustments. The outlines are compared as
points along the path; text boxes and connection sites as numbers.
"""
import math
import random
import re
import subprocess
import sys
import tempfile

from lxml import etree

FULL = 21600000


def local(e):
    return etree.QName(e).localname


class Shape:
    def __init__(self, node, w, h, adjust):
        self.v = {}
        s, l = min(w, h), max(w, h)
        for name, value in {"l": 0, "t": 0, "r": w, "b": h, "w": w, "h": h, "hc": w / 2, "vc": h / 2, "ls": l, "ss": s,
                            "cd2": FULL / 2, "cd4": FULL / 4, "cd8": FULL / 8, "3cd4": FULL * 3 / 4, "3cd8": FULL * 3 / 8,
                            "5cd8": FULL * 5 / 8, "7cd8": FULL * 7 / 8, "cd3": FULL / 3}.items():
            self.v[name] = value
        for n in (2, 3, 4, 5, 6, 8, 10, 12, 16, 32):
            self.v[f"wd{n}"], self.v[f"hd{n}"], self.v[f"ssd{n}"] = w / n, h / n, s / n
        self.paths, self.text, self.sites = [], None, []
        for part in node:
            kind = local(part) if isinstance(part.tag, str) else ""
            if kind == "avLst":
                for gd in part:
                    if isinstance(gd.tag, str):
                        self.guide(gd)
                self.v.update(adjust)
            elif kind == "gdLst":
                for gd in part:
                    if isinstance(gd.tag, str):
                        self.guide(gd)
            elif kind == "rect":
                self.text = [self.get(part.get(k)) for k in "ltrb"]
            elif kind == "cxnLst":
                for c in part:
                    if isinstance(c.tag, str):
                        p = [x for x in c if isinstance(x.tag, str)][0]
                        self.sites.append((self.get(p.get("x")), self.get(p.get("y")), self.get(c.get("ang")) / 60000))
            elif kind == "pathLst":
                for p in part:
                    if isinstance(p.tag, str):
                        self.paths.append((p.get("fill", "norm"), p.get("stroke", "true") not in ("0", "false"), self.trace(p, w, h)))

    def get(self, word):
        return self.v[word] if word in self.v else float(word)

    def guide(self, gd):
        op, *args = gd.get("fmla").split()
        a = [self.get(x) for x in args] + [0, 0]
        x, y, z = a[0], a[1], a[2]
        turn = math.pi * 2 / FULL
        self.v[gd.get("name")] = {
            "val": lambda: x, "*/": lambda: x * y / z if z else 0, "+-": lambda: x + y - z, "+/": lambda: (x + y) / z if z else 0,
            "?:": lambda: y if x > 0 else z, "abs": lambda: abs(x), "at2": lambda: math.atan2(y, x) / turn,
            "cat2": lambda: x * math.cos(math.atan2(z, y)), "sat2": lambda: x * math.sin(math.atan2(z, y)),
            "cos": lambda: x * math.cos(y * turn), "sin": lambda: x * math.sin(y * turn), "tan": lambda: x * math.tan(y * turn),
            "max": lambda: max(x, y), "min": lambda: min(x, y), "mod": lambda: math.sqrt(x * x + y * y + z * z),
            "pin": lambda: x if y < x else z if y > z else y, "sqrt": lambda: math.sqrt(max(x, 0)),
        }[op]()

    def trace(self, path, w, h):
        """Points along each subpath, many on every curve."""
        sx = w / float(path.get("w")) if float(path.get("w", 0)) else 1
        sy = h / float(path.get("h")) if float(path.get("h", 0)) else 1
        out, at, start, closed = [], (0, 0), (0, 0), False
        for c in path:
            if not isinstance(c.tag, str):
                continue
            kind = local(c)
            pts = [(self.get(p.get("x")) * sx, self.get(p.get("y")) * sy) for p in c if isinstance(p.tag, str)]
            if kind == "moveTo":
                out.append([pts[0]])
                at, start, closed = pts[0], pts[0], False
                continue
            if not out or kind != "close" and closed:
                out.append([at])
            closed = kind == "close"
            line = out[-1]
            if kind == "lnTo":
                line.append(pts[0])
            elif kind == "close":
                line.append(start)
                at = start
                continue
            elif kind == "quadBezTo":
                line += [tuple((1 - t) ** 2 * a + 2 * t * (1 - t) * b + t * t * e for a, b, e in zip(at, *pts)) for t in steps()]
            elif kind == "cubicBezTo":
                line += [tuple((1 - t) ** 3 * a + 3 * t * (1 - t) ** 2 * b + 3 * t * t * (1 - t) * e + t ** 3 * f for a, b, e, f in zip(at, *pts)) for t in steps()]
            elif kind == "arcTo":
                # In the space of the path, which is stretched to the shape afterwards.
                rx, ry = self.get(c.get("wR")), self.get(c.get("hR"))
                a0, sweep = (self.get(c.get(k)) / 60000 for k in ("stAng", "swAng"))
                # The angles are those seen from the centre of the ellipse.
                def param(deg):
                    r = math.radians(deg)
                    p = math.atan2(rx * math.sin(r), ry * math.cos(r))
                    return p + 2 * math.pi * round((r - p) / (2 * math.pi))
                sweep = max(-360, min(360, sweep))
                p0, p1 = param(a0), param(a0 + sweep)
                cx, cy = at[0] / sx - rx * math.cos(p0), at[1] / sy - ry * math.sin(p0)
                line += [(sx * (cx + rx * math.cos(p0 + (p1 - p0) * t)), sy * (cy + ry * math.sin(p0 + (p1 - p0) * t))) for t in steps(64)]
            at = line[-1]
        return out


def steps(n=24):
    return [i / n for i in range(1, n + 1)]


def read_path(words):
    out, i, at, start, closed = [], 0, (0, 0), (0, 0), False
    while i < len(words):
        k = words[i]
        n = {"m": 1, "l": 1, "q": 2, "c": 3, "z": 0}[k]
        v = [float(x) for x in words[i + 1:i + 1 + 2 * n]]
        p = [(v[2 * j], v[2 * j + 1]) for j in range(n)]
        i += 1 + 2 * n
        if k == "m":
            out.append([p[0]])
            at = start = p[0]
            continue
        if k == "z":
            out[-1].append(start)
            at = start
            continue
        if k == "l":
            out[-1].append(p[0])
        elif k == "q":
            out[-1] += [tuple((1 - t) ** 2 * a + 2 * t * (1 - t) * b + t * t * e for a, b, e in zip(at, *p)) for t in steps()]
        else:
            out[-1] += [tuple((1 - t) ** 3 * a + 3 * t * (1 - t) ** 2 * b + 3 * t * t * (1 - t) * e + t ** 3 * f for a, b, e, f in zip(at, *p)) for t in steps()]
        at = out[-1][-1]
    return out


def along(line, n=200):
    """Points at even distances."""
    d = [0]
    for a, b in zip(line, line[1:]):
        d.append(d[-1] + math.dist(a, b))
    out, k = [], 0
    for i in range(n + 1):
        t = d[-1] * i / n
        while k < len(d) - 2 and d[k + 1] < t:
            k += 1
        if len(line) < 2 or d[k + 1] == d[k]:
            out.append(line[min(k, len(line) - 1)])
            continue
        f = (t - d[k]) / (d[k + 1] - d[k])
        out.append((line[k][0] + (line[k + 1][0] - line[k][0]) * f, line[k][1] + (line[k + 1][1] - line[k][1]) * f))
    return out


FILLS = {"norm": "Normal", "none": "None", "lighten": "Lighten", "lightenLess": "LightenLess", "darken": "Darken", "darkenLess": "DarkenLess"}


def compare(want, line):
    if not line:
        return "is missing"
    body, sites = line.rsplit("@", 1)
    body, text = body.rsplit("#", 1)
    paths = [p.split() for p in body.split("|")[1:]]
    if len(paths) != len(want.paths):
        return f"{len(paths)} paths, not {len(want.paths)}"
    for i, (have, (fill, stroke, lines)) in enumerate(zip(paths, want.paths)):
        if FILLS[fill] not in re.split(r"\W", have[0])[-1:] or have[1] != str(stroke).lower():
            return f"path {i} is {have[:2]}, not {fill} {stroke}"
        mine = [p for p in read_path(have[2:]) if len(p) > 1]
        lines = [[(x / 12700, y / 12700) for x, y in p] for p in lines if len(p) > 1]
        if len(mine) != len(lines):
            return f"path {i} has {len(mine)} parts, not {len(lines)}"
        for a, b in zip(mine, lines):
            far = max(math.dist(p, q) for p, q in zip(along(a), along(b)))
            if far > 0.25:
                return f"path {i} is {far:.2f} pt away"
    box = [v / 12700 for v in want.text] if want.text else None
    if box:
        have = [float(v) for v in text.split()]
        if box[2] > box[0] and box[3] > box[1] and max(abs(a - b) for a, b in zip(have, box)) > 0.05:
            return f"text box {have}, not {box}"
    have = [float(v) for v in sites.split()]
    for i, (x, y, a) in enumerate(want.sites):
        if abs(have[3 * i] - x / 12700) > 0.05 or abs(have[3 * i + 1] - y / 12700) > 0.05 or abs(have[3 * i + 2] - a) % 360 > 0.01:
            return f"site {i} is {have[3 * i:3 * i + 3]}, not {(x / 12700, y / 12700, a)}"
    return ""


def main():
    program, xml = sys.argv[1:3]
    rounds = int(sys.argv[3]) if len(sys.argv) > 3 else 8
    r = random.Random(3)
    cases = []
    for node in etree.parse(xml).getroot():
        if not isinstance(node.tag, str):
            continue
        names = {}
        for part in node:
            if isinstance(part.tag, str) and local(part) == "avLst":
                names = {g.get("name"): int(g.get("fmla").split()[1]) for g in part if isinstance(g.tag, str)}
        for i in range(rounds):
            w, h = [(120, 80), (80, 120), (200, 30)][i] if i < 3 else (r.uniform(5, 300), r.uniform(5, 300))
            adjust = {} if i < 3 else {n: round(v * r.uniform(0, 2) + r.uniform(0, 5000)) if r.random() < 0.7 else v for n, v in names.items()}
            cases.append((node, w, h, adjust))
    with tempfile.NamedTemporaryFile("w", suffix=".txt") as f:
        for node, w, h, adjust in cases:
            f.write(" ".join([local(node), repr(w), repr(h)] + [f"{k}={v}" for k, v in adjust.items()]) + "\n")
        f.flush()
        answers = subprocess.run([program, f.name], check=True, capture_output=True, text=True, timeout=100).stdout.split("\n")
    bad = {}
    for (node, w, h, adjust), line in zip(cases, answers):
        shape = Shape(node, w * 12700, h * 12700, adjust)
        if local(node).startswith("chart"):
            shape.paths.reverse()  # The definition draws the lines first, below the fill; office.dml puts them on top.
        said = compare(shape, line)
        if said:
            bad.setdefault(local(node), []).append(f"{w:.1f} x {h:.1f} {adjust}: {said}")
    for name, all_ in bad.items():
        print(f"{name}: {len(all_)} of {rounds}; {all_[0]}")
    print(f"{len(bad)} presets of {len(cases) // rounds} differ")
    return 1 if bad else 0


sys.exit(main())
