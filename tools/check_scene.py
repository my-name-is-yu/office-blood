#!/usr/bin/env python3
"""Draws random scenes with tools/scene_draw.blood, and compares the PNG with cairo and the PDF, drawn by PDFium, with both.

    python3 -I tools/check_scene.py out/scene_draw WORK_DIR [--seed 1] [--count 100] [--dpi 96] [--only KIND,..]

Gradients, patterns and tiles are computed here pixel by pixel from the definitions in scene/page.blood and handed to
cairo as pictures, so that they are checked against the contract and not against another library's reading of it.
A pixel may take any value found within a pixel of it, as upright rectangles are drawn on whole pixels. Dashes of no
length are left out, since cairo drops their caps, and so are closed lines there and back, which cairo gives joins
at both ends where office-blood and PDFium draw caps. Lines are at least a pixel wide in the PNG.
Lists every scene whose difference passes a limit, and exits with 1 if there is one. WORK_DIR keeps the files, and for
those scenes a picture with the PNG, cairo, PDFium and the two differences side by side.
"""
import argparse
import ctypes as C
import math
import os
import random
import subprocess
import sys

import numpy as np
import pypdfium2
from PIL import Image

cairo = C.CDLL("libcairo.so.2")
D, P = C.c_double, C.c_void_p
for name, result, args in [
    ("image_surface_create_for_data", P, [P, C.c_int, C.c_int, C.c_int, C.c_int]), ("create", P, [P]), ("destroy", None, [P]),
    ("surface_destroy", None, [P]), ("surface_flush", None, [P]), ("set_source_rgba", None, [P, D, D, D, D]),
    ("set_source_surface", None, [P, P, D, D]), ("paint", None, [P]), ("move_to", None, [P, D, D]), ("line_to", None, [P, D, D]),
    ("curve_to", None, [P] + [D] * 6), ("close_path", None, [P]), ("new_path", None, [P]), ("fill", None, [P]),
    ("stroke", None, [P]), ("clip", None, [P]), ("set_fill_rule", None, [P, C.c_int]), ("set_line_width", None, [P, D]),
    ("set_line_cap", None, [P, C.c_int]), ("set_line_join", None, [P, C.c_int]), ("set_miter_limit", None, [P, D]),
    ("set_dash", None, [P, P, C.c_int, D]), ("save", None, [P]), ("restore", None, [P]), ("push_group", None, [P]),
    ("pop_group_to_source", None, [P]), ("paint_with_alpha", None, [P, D]), ("set_antialias", None, [P, C.c_int]),
    ("set_tolerance", None, [P, D]),
]:
    f = getattr(cairo, "cairo_" + name)
    f.restype, f.argtypes = result, args
    globals()["c_" + name] = f

TEXTS = ["Hamburgefonstiv AVATAR", "日本語の文章、カタカナ。", "Mixed 混在 text 2024年", "(ﾊﾝｶｸ) 「縦書き」ー", "e\u0301x\u0323 office fi", "שלום abc العربية"]
COLORS = ["#d02020ff", "#2060c0ff", "#30a040ff", "#202020ff", "#f0b000ff", "#8030a080", "#00808060", "#ffffffff"]


def rgba(word):
    v = int(word[1:], 16)
    return np.array([v >> 24 & 255, v >> 16 & 255, v >> 8 & 255, v & 255], float)


def concat(m, n):
    return (m[0] * n[0] + m[2] * n[1], m[1] * n[0] + m[3] * n[1], m[0] * n[2] + m[2] * n[3], m[1] * n[2] + m[3] * n[3],
            m[0] * n[4] + m[2] * n[5] + m[4], m[1] * n[4] + m[3] * n[5] + m[5])


def invert(m):
    d = m[0] * m[3] - m[1] * m[2]
    return (m[3] / d, -m[1] / d, -m[2] / d, m[0] / d, (m[2] * m[5] - m[3] * m[4]) / d, (m[1] * m[4] - m[0] * m[5]) / d)


def apply(m, x, y):
    return m[0] * x + m[2] * y + m[4], m[1] * x + m[3] * y + m[5]


class Reference:
    """Runs a scene on a cairo surface."""

    def __init__(self, text, dpi):
        self.k = dpi / 72.0
        self.m, self.saved, self.path = (1, 0, 0, 1, 0, 0), [], []
        self.keep = []
        for line in text.split("\n"):
            self.w = line.split(" ")
            getattr(self, "do_" + self.w[0], lambda: None)() if len(self.w) > 1 or self.w[0] else None
        c_surface_flush(self.surface)
        c_destroy(self.c)
        a = np.frombuffer(self.data, np.uint8).reshape(self.h, self.width, 4)
        self.image = a[:, :, [2, 1, 0]].copy()

    def numbers(self, i, n):
        return [float(v) for v in self.w[i:i + n]]

    def do_size(self):
        w, h = self.numbers(1, 2)
        self.width, self.h = round(w * self.k), round(h * self.k)
        self.data = (C.c_ubyte * (self.width * self.h * 4))()
        self.surface = c_image_surface_create_for_data(self.data, 0, self.width, self.h, self.width * 4)
        self.c = c_create(self.surface)
        c_set_source_rgba(self.c, 1, 1, 1, 1)
        c_paint(self.c)
        c_set_antialias(self.c, 6)
        c_set_tolerance(self.c, 0.02)

    def do_path(self):
        self.path = self.w[1:]

    def trace(self, m=None):
        m = m or self.m
        k = self.k
        c, i, w = self.c, 0, self.path
        c_new_path(c)
        at = (0, 0)
        while i < len(w):
            n = {"m": 1, "l": 1, "q": 2, "c": 3, "z": 0}[w[i]]
            v = [float(x) for x in w[i + 1:i + 1 + 2 * n]]
            p = [tuple(k * q for q in apply(m, v[2 * j], v[2 * j + 1])) for j in range(n)]
            if w[i] == "m":
                c_move_to(c, *p[0])
            elif w[i] == "l":
                c_line_to(c, *p[0])
            elif w[i] == "q":
                a = [(at[j] + 2 * p[0][j]) / 3 for j in (0, 1)]
                b = [(p[1][j] + 2 * p[0][j]) / 3 for j in (0, 1)]
                c_curve_to(c, *a, *b, *p[1])
            elif w[i] == "c":
                c_curve_to(c, *p[0], *p[1], *p[2])
            else:
                c_close_path(c)
            if p:
                at = p[-1]
            i += 1 + 2 * n

    def source(self, i):
        kind = self.w[i]
        if kind[0] == "#":
            c_set_source_rgba(self.c, *(rgba(kind) / 255))
            return
        # The page point of every pixel centre.
        y, x = np.mgrid[0:self.h, 0:self.width]
        x, y = (x + 0.5) / self.k, (y + 0.5) / self.k
        out = getattr(self, "paint_" + kind)(i + 1, x, y)
        a = out[..., 3:] / 255
        pixels = np.concatenate([out[..., [2, 1, 0]] * a, out[..., 3:]], -1)
        raw = np.ascontiguousarray(np.rint(pixels).astype(np.uint8))
        s = c_image_surface_create_for_data(raw.ctypes.data, 0, self.width, self.h, self.width * 4)
        self.keep.append(raw)
        c_set_source_surface(self.c, s, 0, 0)

    def stops(self, i, t):
        n = int(self.w[i])
        offsets = [float(v) for v in self.w[i + 1:i + 1 + 2 * n:2]]
        colors = np.array([rgba(v) for v in self.w[i + 2:i + 2 + 2 * n:2]])
        t = np.clip(t, 0, 1)
        return np.stack([np.interp(t, offsets, colors[:, j]) for j in range(4)], -1)

    @staticmethod
    def spread(kind, t):
        if kind == "repeat":
            return t - np.floor(t)
        if kind == "reflect":
            u = t - 2 * np.floor(t / 2)
            return np.where(u > 1, 2 - u, u)
        return t

    def paint_linear(self, i, x, y):
        x, y = apply(invert(self.m), x, y)
        x0, y0, x1, y1 = self.numbers(i + 1, 4)
        t = ((x - x0) * (x1 - x0) + (y - y0) * (y1 - y0)) / ((x1 - x0) ** 2 + (y1 - y0) ** 2)
        return self.stops(i + 5, self.spread(self.w[i], t))

    def paint_radial(self, i, x, y):
        x, y = apply(invert(self.m), x, y)
        x0, y0, r0, x1, y1, r1 = self.numbers(i + 1, 6)
        # |p - c(t)| = r(t), the larger t with r(t) >= 0.
        dx, dy, dr = x1 - x0, y1 - y0, r1 - r0
        a = dx * dx + dy * dy - dr * dr
        b = (x - x0) * dx + (y - y0) * dy + r0 * dr
        c = (x - x0) ** 2 + (y - y0) ** 2 - r0 * r0
        with np.errstate(all="ignore"):
            if abs(a) < 1e-9:
                t = c / (2 * b)
                t = np.where(r0 + t * dr >= 0, t, np.nan)
            else:
                root = np.sqrt(b * b - a * c)
                hi, lo = np.maximum((b + root) / a, (b - root) / a), np.minimum((b + root) / a, (b - root) / a)
                t = np.where(r0 + hi * dr >= 0, hi, np.where(r0 + lo * dr >= 0, lo, np.nan))
        out = self.stops(i + 7, self.spread(self.w[i], np.nan_to_num(t)))
        out[np.isnan(t)] = 0
        return out

    def paint_box(self, i, x, y):
        x, y = apply(invert(self.m), x, y)
        ix, iy, iw, ih, ox, oy, ow, oh = self.numbers(i, 8)
        with np.errstate(all="ignore"):
            def side(p, a, b, c, d):  # outer a .. inner b .. inner c .. outer d
                lo = np.where(p < b, (b - p) / (b - a) if b > a else np.inf, 0)
                hi = np.where(p > c, (p - c) / (d - c) if d > c else np.inf, 0)
                return np.maximum(lo, hi)
            t = np.maximum(side(x, ox, ix, ix + iw, ox + ow), side(y, oy, iy, iy + ih, oy + oh))
        return self.stops(i + 8, t)

    def paint_pattern(self, i, x, y):
        bits = int(self.w[i], 16)
        cell, ox, oy = self.numbers(i + 1, 3)
        ox, oy = apply(self.m, ox, oy)
        # Four by four samples in each pixel, as cells are about as large as pixels. Their average is premultiplied.
        out = np.zeros(x.shape + (4,))
        table = np.array([bits >> (63 - j) & 1 for j in range(64)])
        fg, bg = (np.concatenate([c[:3] * c[3] / 255, c[3:]]) for c in (rgba(self.w[i + 4]), rgba(self.w[i + 5])))
        for sx in range(4):
            for sy in range(4):
                cx = np.floor((x + (sx - 1.5) / 4 / self.k - ox) / cell).astype(int) % 8
                cy = np.floor((y + (sy - 1.5) / 4 / self.k - oy) / cell).astype(int) % 8
                out += np.where(table[cy * 8 + cx][..., None] == 1, fg, bg) / 16
        out[..., :3] *= 255 / np.maximum(out[..., 3:], 1e-9)
        return out

    def paint_tile(self, i, x, y):
        im = np.asarray(Image.open(self.w[i]).convert("RGBA"), float)
        m = concat(self.m, tuple(self.numbers(i + 2, 6)))
        u, v = apply(invert(m), x, y)
        for axis, t in (("x", u), ("y", v)):
            if axis in self.w[i + 1]:
                t[...] = self.spread("reflect", t)
        u, v = u - np.floor(u), v - np.floor(v)
        out = sample(im, u, v)
        out[..., 3] *= float(self.w[i + 8])
        return out

    def do_rect(self):
        x, y, w, h = self.numbers(1, 4)
        keep, self.path = self.path, f"m {x} {y} l {x + w} {y} l {x + w} {y + h} l {x} {y + h} z".split(" ")
        self.source(5)
        self.trace()
        c_set_fill_rule(self.c, 0)
        c_fill(self.c)
        self.path = keep

    def do_fill(self):
        self.source(2)
        self.trace()
        c_set_fill_rule(self.c, int(self.w[1] == "eo"))
        c_fill(self.c)

    def do_stroke(self):
        self.source(7)
        self.trace()
        scale = math.sqrt(abs(self.m[0] * self.m[3] - self.m[1] * self.m[2])) * self.k
        c_set_line_width(self.c, float(self.w[1]) * scale)
        c_set_line_cap(self.c, ["butt", "round", "square"].index(self.w[2]))
        c_set_line_join(self.c, ["miter", "round", "bevel"].index(self.w[3]))
        c_set_miter_limit(self.c, float(self.w[4]))
        dash = [] if self.w[6] == "-" else [float(v) * scale for v in self.w[6].split(",")]
        c_set_dash(self.c, (D * len(dash))(*dash), len(dash), float(self.w[5]) * scale)
        c_stroke(self.c)

    def do_clip(self):
        c_save(self.c)
        self.trace()
        c_set_fill_rule(self.c, int(self.w[1] == "eo"))
        c_clip(self.c)

    def do_unclip(self):
        c_restore(self.c)

    def do_save(self):
        self.saved.append(self.m)

    def do_restore(self):
        self.m = self.saved.pop()

    def do_concat(self):
        self.m = concat(self.m, tuple(self.numbers(1, 6)))

    def do_layer(self):
        c_push_group(self.c)
        self.keep.append(float(self.w[1]))
        self.opacity = getattr(self, "opacity", []) + [float(self.w[1])]

    def do_shadow(self):
        """Draws the group on a surface of its own first."""
        self.shadows = getattr(self, "shadows", []) + [(self.c, self.surface, self.data, self.w[1:])]
        self.data = (C.c_ubyte * (self.width * self.h * 4))()
        self.surface = c_image_surface_create_for_data(self.data, 0, self.width, self.h, self.width * 4)
        self.c = c_create(self.surface)
        c_set_antialias(self.c, 6)
        c_set_tolerance(self.c, 0.02)

    def end_shadow(self):
        c_surface_flush(self.surface)
        c_destroy(self.c)
        top = np.frombuffer(self.data, np.uint8).reshape(self.h, self.width, 4) / 255
        self.keep.append(self.data)
        self.c, self.surface, self.data, (opacity, dx, dy, blur, color) = self.shadows.pop()
        color, sigma = rgba(color) / 255, float(blur) / 2 * self.k
        # Room around the page would matter only for what is drawn off it.
        a = shift(shift(top[..., 3], float(dx) * self.k, 1), float(dy) * self.k, 0)
        if sigma > 0:
            r = int(4 * sigma) + 1
            g = np.exp(-np.arange(-r, r + 1) ** 2 / (2 * sigma * sigma))
            for axis in (0, 1):
                a = np.apply_along_axis(lambda v: np.convolve(v, g / g.sum())[r:-r], axis, a)
        a = a[..., None] * color[3]
        below = np.concatenate([a * color[[2, 1, 0]], a], -1)
        raw = np.ascontiguousarray(np.rint((top + below * (1 - top[..., 3:])) * 255).astype(np.uint8))
        self.keep.append(raw)
        c_set_source_surface(self.c, c_image_surface_create_for_data(raw.ctypes.data, 0, self.width, self.h, self.width * 4), 0, 0)
        c_paint_with_alpha(self.c, float(opacity))

    def do_unlayer(self):
        if getattr(self, "shadows", []):
            return self.end_shadow()
        c_pop_group_to_source(self.c)
        c_paint_with_alpha(self.c, self.opacity.pop())

    def do_image(self):
        y, x = np.mgrid[0:self.h, 0:self.width]
        m = concat(self.m, tuple(self.numbers(2, 6)))
        u, v = apply(invert(m), (x + 0.5) / self.k, (y + 0.5) / self.k)
        cx, cy, cw, ch = self.numbers(8, 4)
        im = np.asarray(Image.open(self.w[1]).convert("RGBA"), float)
        out = sample(im, cx + u * cw, cy + v * ch)
        out[..., 3] *= float(self.w[12])
        a = out[..., 3:] / 255
        raw = np.ascontiguousarray(np.rint(np.concatenate([out[..., [2, 1, 0]] * a, out[..., 3:]], -1)).astype(np.uint8))
        self.keep.append(raw)
        c_set_source_surface(self.c, c_image_surface_create_for_data(raw.ctypes.data, 0, self.width, self.h, self.width * 4), 0, 0)
        # Only what lies inside both the crop and the image is drawn.
        x0, x1 = max(0, -cx / cw), min(1, (1 - cx) / cw)
        y0, y1 = max(0, -cy / ch), min(1, (1 - cy) / ch)
        if x1 > x0 and y1 > y0:
            keep, self.path = self.path, f"m {x0} {y0} l {x1} {y0} l {x1} {y1} l {x0} {y1} z".split(" ")
            self.trace(m)
            c_set_fill_rule(self.c, 0)
            c_fill(self.c)
            self.path = keep


def shift(a, by, axis):
    """Moves the picture by a part of a pixel or more; what comes in is empty."""
    n, i = a.shape[axis], np.arange(a.shape[axis]) - by
    lo = np.floor(i).astype(int)
    f = np.expand_dims(i - lo, 1 - axis)
    part = lambda j: np.take(a, np.clip(j, 0, n - 1), axis) * np.expand_dims((j >= 0) & (j < n), 1 - axis)
    return part(lo) * (1 - f) + part(lo + 1) * f


def sample(im, u, v):
    """Bilinear samples at fractions of the picture, with its edge pixels repeated outside."""
    h, w = im.shape[:2]
    x, y = np.clip(u, 0, 1) * w - 0.5, np.clip(v, 0, 1) * h - 0.5
    x0, y0 = np.floor(x), np.floor(y)
    fx, fy = (x - x0)[..., None], (y - y0)[..., None]
    at = lambda a, b: im[np.clip(b, 0, h - 1).astype(int), np.clip(a, 0, w - 1).astype(int)]
    return (at(x0, y0) * (1 - fx) + at(x0 + 1, y0) * fx) * (1 - fy) + (at(x0, y0 + 1) * (1 - fx) + at(x0 + 1, y0 + 1) * fx) * fy


class Maker:
    """Makes random scenes, one kind of feature in each."""

    KINDS = ["fill", "stroke", "dash", "linear", "radial", "box", "pattern", "tile", "image", "clip", "layer", "mixed", "shadow", "text"]

    def __init__(self, seed, kind, picture):
        self.r, self.kind, self.picture = random.Random(seed), kind, picture

    def n(self, a, b):
        return f"{self.r.uniform(a, b):.3f}"

    def path(self, lines=False):
        r = self.r
        out = []
        for _ in range(r.randint(1, 3)):
            cx, cy = r.uniform(40, 200), r.uniform(40, 160)
            p = lambda: f"{cx + r.uniform(-45, 45):.2f} {cy + r.uniform(-45, 45):.2f}"
            out.append("m " + p())
            for _ in range(r.randint(1, 5)):
                k = "l" if lines else r.choice("lllqcc")
                out.append(k + "".join(" " + p() for _ in range({"l": 1, "q": 2, "c": 3}[k])))
            if r.random() < 0.6 and out[-2][0] != "m":
                out.append("z")
        return "path " + " ".join(out)

    def color(self, opaque=False):
        return self.r.choice(COLORS[:5] if opaque else COLORS)

    def stops(self):
        n = self.r.randint(2, 4)
        offsets = sorted([0, 1] + [round(self.r.random(), 3) for _ in range(n - 2)])
        return f"{n} " + " ".join(f"{o} {self.color(self.r.random() < 0.8)}" for o in offsets)

    def paint(self, kind=None):
        r, kind = self.r, kind or self.kind
        if kind == "mixed":
            kind = r.choice(["solid", "linear", "radial", "box", "pattern"])
        spread = r.choice(["pad", "pad", "repeat", "reflect"])
        if kind == "linear":
            x, y, a, l = r.uniform(30, 200), r.uniform(30, 160), r.uniform(0, 6.3), r.uniform(20, 150)
            return f"linear {spread} {x:.2f} {y:.2f} {x + l * math.cos(a):.2f} {y + l * math.sin(a):.2f} {self.stops()}"
        if kind == "radial":
            x, y, big = r.uniform(60, 180), r.uniform(50, 150), r.uniform(30, 100)
            small, a, d = r.uniform(0, big * 0.4) * (r.random() < 0.5), r.uniform(0, 6.3), r.uniform(0, big * 0.5)
            return f"radial {spread} {x + d * math.cos(a):.2f} {y + d * math.sin(a):.2f} {small:.2f} {x:.2f} {y:.2f} {big:.2f} {self.stops()}"
        if kind == "box":
            x, y, w, h = r.uniform(10, 80), r.uniform(10, 60), r.uniform(80, 150), r.uniform(80, 130)
            a, b, c, d = r.random(), r.random(), r.random(), r.random()
            iw, ih = w * a * 0.8, h * b * 0.8
            if r.random() < 0.3:
                iw = ih = 0
            if r.random() < 0.3:  # from a corner or a side
                c, d = r.choice([(0, 0), (0, 1), (1, 0), (1, 1), (0, d), (c, 1)])
            return f"box {x + (w - iw) * c:.2f} {y + (h - ih) * d:.2f} {iw:.2f} {ih:.2f} {x:.2f} {y:.2f} {w:.2f} {h:.2f} {self.stops()}"
        if kind == "pattern":
            return f"pattern {r.getrandbits(64):016x} {r.choice(['0.75', '1.5', self.n(0.5, 4)])} {self.n(0, 9)} {self.n(0, 9)} {self.color()} {self.color()}"
        if kind == "tile":
            return f"tile {self.picture} {r.choice(['none', 'x', 'y', 'xy'])} {self.matrix(30, 60)} {r.choice(['1', '0.5'])}"
        return self.color()

    def matrix(self, lo, hi, place=True):
        r = self.r
        a, sx, sy = r.choice([0, 0, r.uniform(0, 6.3)]), r.uniform(lo, hi), r.uniform(lo, hi) * r.choice([1, 1, -1])
        k = r.choice([0, 0, r.uniform(-0.4, 0.4)])
        m = (sx * math.cos(a), sx * math.sin(a), sy * (k * math.cos(a) - math.sin(a)), sy * (math.cos(a) + k * math.sin(a)))
        e, f = (r.uniform(60, 160), r.uniform(50, 130)) if place else (0, 0)
        return " ".join(f"{v:.4f}" for v in m + (e, f))

    def turn(self):
        """A transform about the middle of the page."""
        m = tuple(float(v) for v in self.matrix(0.6, 1.3, False).split(" "))
        x, y = apply(m, 120, 100)
        return "concat " + " ".join(f"{v:.4f}" for v in m[:4] + (120 - x, 100 - y))

    def style(self, dash):
        r = self.r
        d = "-"
        if dash:
            d = ",".join(self.n(0.5, 14) for _ in range(r.randint(1, 4)))
        return (f"{r.choice([self.n(1.3, 3), self.n(1.3, 14)])} {r.choice(['butt', 'round', 'square'])} "
                f"{r.choice(['miter', 'round', 'bevel'])} {r.choice(['10', '4', '1.5'])} {self.n(-5, 20) if dash else 0} {d}")

    def scene(self):
        r, k, out = self.r, self.kind, ["size 240 198"]
        for _ in range(r.randint(1, 3)):
            out.append("save")
            if r.random() < 0.5:
                out.append(self.turn())
            if k == "text":
                family = r.choice(["Liberation_Sans", "Liberation_Serif", "IPAGothic", "IPAPGothic", "Carlito", "Inter", "WenQuanYi_Zen_Hei", "DejaVu_Sans", "Loma"])
                looks = "".join(c for c in "biswvogr" if r.random() < 0.2)
                paint = self.paint(r.choice(["solid", "solid", "linear", "radial"]))
                x, y = (r.uniform(120, 220), 10) if "v" in looks else (r.uniform(5, 60), r.uniform(20, 190))
                out.append(f"text {self.n(5, 40)} {x:.2f} {y:.2f} {paint} {family}:{looks} {r.choice(TEXTS)}")
            elif k in ("stroke", "dash"):
                out += [self.path(r.random() < 0.6), f"stroke {self.style(k == 'dash')} {self.color(True)}"]
            elif k == "image":
                crop = r.choice(["0 0 1 1", f"{self.n(-.3, .3)} {self.n(-.3, .3)} {self.n(.4, 1.4)} {self.n(.4, 1.4)}"])
                out.append(f"image {self.picture} {self.matrix(40, 120)} {crop} {r.choice(['1', '0.6'])}")
            elif k == "shadow":
                blur = r.choice(["0", self.n(1, 14)])
                out += [f"shadow {self.n(0.3, 1)} {self.n(-15, 15)} {self.n(-15, 15)} {blur} {self.color()}", self.path()]
                out += [f"fill nz {self.color(r.random() < 0.7)}", self.path(), f"stroke {self.style(False)} {self.color(True)}", "unlayer"]
            elif k in ("clip", "layer", "mixed"):
                open_, close = (f"clip {r.choice(['nz', 'eo'])}", "unclip") if k == "clip" or r.random() < 0.3 else (f"layer {self.n(0.2, 1)}", "unlayer")
                out += [self.path(), open_, self.path(), f"fill {r.choice(['nz', 'eo'])} {self.paint()}"]
                out += [f"rect {self.n(20, 120)} {self.n(20, 100)} {self.n(5, 120)} {self.n(5, 90)} {self.paint()}"]
                out += [self.path(), f"stroke {self.style(r.random() < 0.3)} {self.paint()}", close]
            else:
                if r.random() < 0.3:
                    out.append(f"rect {self.n(0, 100)} {self.n(0, 80)} {self.n(30, 140)} {self.n(30, 120)} {self.paint()}")
                else:
                    out += [self.path(), f"fill {r.choice(['nz', 'eo'])} {self.paint()}"]
            out.append("restore")
        return "\n".join(out) + "\n"


def spread_box(a, reach):
    """The least and the greatest value within `reach` pixels."""
    lo, hi = a.copy(), a.copy()
    for axis in (0, 1):
        l0, h0 = lo.copy(), hi.copy()
        for d in range(1, reach + 1):
            for s in (d, -d):
                idx = np.clip(np.arange(a.shape[axis]) + s, 0, a.shape[axis] - 1)
                lo = np.minimum(lo, np.take(l0, idx, axis))
                hi = np.maximum(hi, np.take(h0, idx, axis))
    return lo, hi


def box_mean(a, reach):
    """The mean over the square of `reach` pixels to each side."""
    n = 2 * reach + 1
    a = np.pad(a.astype(float), ((reach + 1, reach), (reach + 1, reach), (0, 0)), "edge").cumsum(0).cumsum(1)
    return (a[n:, n:] - a[:-n, n:] - a[n:, :-n] + a[:-n, :-n]) / (n * n)


def difference(a, b, reach):
    """How far each pixel of `a` is outside the values of `b` around it, and the other way round."""
    a, b = a.astype(float), b.astype(float)
    lo, hi = spread_box(b, reach)
    one = np.maximum(np.maximum(lo - a, a - hi), 0)
    lo, hi = spread_box(a, reach)
    return np.maximum(one, np.maximum(np.maximum(lo - b, b - hi), 0)).max(-1)


def main():
    a = argparse.ArgumentParser()
    a.add_argument("program")
    a.add_argument("work")
    a.add_argument("--seed", type=int, default=1)
    a.add_argument("--count", type=int, default=100)
    a.add_argument("--dpi", type=float, default=96.0)
    a.add_argument("--only", default=",".join(Maker.KINDS))
    a.add_argument("--limit", type=float, default=24.0, help="difference of a pixel that counts, of 255")
    a.add_argument("--pixels", type=int, default=150, help="how many such pixels are allowed; edges and sharp changes of colour give some")
    a = a.parse_args()
    os.makedirs(a.work, exist_ok=True)
    picture = os.path.abspath(os.path.join(a.work, "picture.png"))
    y, x = np.mgrid[0:48, 0:64] / 48.0
    im = np.stack([x * 190, y * 250, 128 + 120 * np.sin(x * 9) * np.cos(y * 7), np.clip(420 - 260 * np.hypot(x - .66, y - .5), 0, 255)], -1)
    Image.fromarray(np.rint(im).astype(np.uint8), "RGBA").save(picture)

    kinds, names = a.only.split(","), []
    for i in range(a.seed, a.seed + a.count):
        kind = kinds[i % len(kinds)]
        name = os.path.join(a.work, f"{kind}-{i}")
        with open(name, "w") as f:
            f.write(Maker(i, kind, picture).scene())
        names.append(name)
    subprocess.run([a.program, str(a.dpi)] + names, check=True, timeout=100)
    failed, worst = 0, {}
    for name in names:
        ours = np.asarray(Image.open(name + ".png").convert("RGB"))
        page = pypdfium2.PdfDocument(name + ".pdf")[0].render(scale=a.dpi / 72.0 * 4).to_pil().convert("RGB")
        pdf = np.asarray(page.resize((ours.shape[1], ours.shape[0]), Image.Resampling.BOX))
        # There is no second reading of text: its PDF, whose glyphs PDFium takes from the embedded fonts, has to do.
        want = pdf if os.path.basename(name).startswith("text-") else Reference(open(name).read(), a.dpi).image
        d1 = difference(ours, want, 1)
        # PDFium draws the cells of a pattern on whole pixels and drifts away from it.
        coarse = (lambda a: box_mean(a, 4)) if "pattern" in open(name).read() else (lambda a: a)
        d2 = difference(coarse(pdf), coarse(want), 1)
        n1, n2 = int((d1 > a.limit).sum()), int((d2 > a.limit).sum())
        kind = os.path.basename(name).split("-")[0]
        have = worst.get(kind, (0, 0))
        worst[kind] = (max(have[0], n1), max(have[1], n2))
        if n1 > a.pixels or n2 > a.pixels:
            failed += 1
            grey = lambda d: np.repeat((255 - np.clip(d * 3, 0, 255)).astype(np.uint8)[..., None], 3, -1)
            Image.fromarray(np.concatenate([ours, want, pdf, grey(d1), grey(d2)], 1)).save(name + ".diff.png")
            print(f"{os.path.basename(name)}: PNG {n1} pixels, at most {d1.max():.0f}; PDF {n2} pixels, at most {d2.max():.0f}")
    print(f"{failed} of {len(names)} scenes differ; most pixels by kind (PNG, PDF): {worst}")
    return 1 if failed else 0


sys.exit(main())
