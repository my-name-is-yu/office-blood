"""Reads what the scorer needs from a PDF: characters grouped into lines, object boxes, page rasters.

Coordinates are points with the origin at the top left corner of the page and y downwards.
"""
import ctypes
import math
import unicodedata

import numpy as np
import pypdfium2 as pdfium
import pypdfium2.raw as raw

from raster import Raster, common_box

MAX_RASTER = 1600        # longest side of a page raster, in pixels
MAX_CHARS = 60_000       # per page
MAX_OBJECTS = 4_000      # per page
MAX_TEXTS = 200_000      # text objects per page
INK = 8                  # change of a pixel, of 255, that shows that a character was drawn
LINE_GAP = 1.5           # a gap wider than this many ems ends a line, as between table cells
OVERLAP = 0.55           # Japanese punctuation that meets shares half an em; more than this is another line

BULLETS = set("•●○◦▪■□▫◆◇❖➢➔✓✔·‣⁃∙⚫◾◼")


def is_cjk(ch):
    c = ord(ch)
    return (0x2E80 <= c <= 0x9FFF or 0xAC00 <= c <= 0xD7AF or 0xF900 <= c <= 0xFAFF
            or 0xFE30 <= c <= 0xFE4F or 0xFF00 <= c <= 0xFFEF or 0x20000 <= c <= 0x3FFFF)


_folded = {}


def fold(ch):
    """The comparison form of a character: compatibility forms and case folded, spaces and marks that
    carry no text removed, symbol-font bullets made alike. May be empty or longer than one character."""
    r = _folded.get(ch)
    if r is None:
        c = ord(ch)
        if ch in BULLETS or 0xE000 <= c <= 0xF8FF:
            r = "•"
        elif c < 0x20 or c in (0x7F, 0xAD, 0xFFFE, 0xFFFF, 0xFEFF) or 0x200B <= c <= 0x200F \
                or 0x202A <= c <= 0x202E or 0x2060 <= c <= 0x206F or 0xFE00 <= c <= 0xFE0F:
            r = ""
        else:
            r = "".join(unicodedata.normalize("NFKC", ch).casefold().split())
            r = r.replace("‐", "-").replace("‑", "-").replace("−", "-").replace("’", "'")
            r = r.replace("‘", "'").replace("“", '"').replace("”", '"').replace("〜", "~").replace("・", "•")
        _folded[ch] = r
    return r


def fold_text(s):
    return "".join(map(fold, s))


class Text:
    """The characters of a document in reading order, line by line. Parallel lists:
    `s` folded characters; `page`; `x`, `y` origin; `size`; `gap` distance to the next character of the
    line in ems, or for the last one the distance to whatever follows on the same baseline (inf if none);
    `end` whether the character ends its line; `word` whether it starts a word; `box` its cell (x0, y0, x1, y1) or None;
    `shown` whether it leaves a mark on the page, True until `Document.mark_shown` has looked."""

    def __init__(self):
        self.s, self.page, self.x, self.y, self.size = [], [], [], [], []
        self.box, self.shown = [], []
        self.gap, self.end, self.word = [], [], []
        self.bad = 0            # characters without a usable Unicode value
        self.lines = []         # (start, end) index ranges

    def string(self):
        return "".join(self.s)

    def pages(self):
        """Page number -> range of its characters."""
        out, start = {}, 0
        for i in range(1, len(self.page) + 1):
            if i == len(self.page) or self.page[i] != self.page[start]:
                out[self.page[start]] = range(start, i)
                start = i
        return out

    def words(self):
        """Every word, line by line."""
        out = []
        for a, b in self.lines:
            for k in range(a, b):
                if k == a or self.word[k]:
                    out.append(self.s[k])
                else:
                    out[-1] += self.s[k]
        return out

    def seen(self):
        """The text without the characters that leave no mark: only what `compare_text` needs."""
        if all(self.shown):
            return self
        out = Text()
        out.bad = self.bad
        for a, b in self.lines:
            start = len(out.s)
            fresh = True
            for k in range(a, b):
                fresh = fresh or self.word[k]
                if self.shown[k]:
                    out.s.append(self.s[k])
                    out.word.append(fresh)
                    fresh = False
            if len(out.s) > start:
                out.lines.append((start, len(out.s)))
        return out


class Unopened(Exception):
    """The PDF cannot be opened."""


class Document:
    """An open PDF. Raises `Unopened` when it cannot be opened. `loose_fonts` are the names of the fonts
    that `mark_shown` met and that are not in the file, so that another machine shows other letters."""

    def __init__(self, path):
        try:
            self.pdf = pdfium.PdfDocument(path)
        except pdfium.PdfiumError as e:
            raise Unopened(str(e)) from None
        self.n = len(self.pdf)
        self.loose_fonts = set()
        self.keep = {}          # rasters that will be wanted again: page -> None or (scale, Raster)

    def close(self):
        self.pdf.close()

    def size(self, i):
        return self.pdf.get_page_size(i)

    def text(self, pages=None, look_at=()):
        """`look_at` are the pages that `mark_shown` will be asked for; the others get no boxes, which take memory."""
        out = Text()
        for i in (range(self.n) if pages is None else pages):
            page = self.pdf[i]
            try:
                _page_text(page, i, out, i in look_at)
            finally:
                page.close()
        return out

    def raster(self, i, scale):
        """The page as a Raster."""
        if self.keep.get(i) and self.keep[i][0] == scale:
            return self.keep[i][1]
        page = self.pdf[i]
        try:
            return _render(page, scale)
        finally:
            page.close()

    def mark_shown(self, i, scale, text, span):
        """The page as rasters with and without its text. Sets `text.shown` for the characters `span` of `text`, which are those of the page: a
        character is shown when the page looks different in its place without any text. That finds invisible text as
        well as text that is covered, clipped, transparent or of the colour of its background."""
        page = self.pdf[i]
        try:
            whole = _render(page, scale)
            if i in self.keep:
                self.keep[i] = scale, whole
            if not len(span):
                return whole, whole
            _hide_text(page.raw, False, self.loose_fonts, 0, [MAX_TEXTS])
            bare = _render(page, scale)
        finally:
            page.close()
        mark(whole, bare, scale, text, span)
        return whole, bare

    def boxes(self, i):
        """Boxes (kind, x0, y0, x1, y1) of the images and paths of a page, cut to the page."""
        page = self.pdf[i]
        w, h = page.get_size()
        out = []
        try:
            _object_boxes(page.raw, False, _placed(page)[0], out, 0)
        finally:
            page.close()
        kept = []
        for kind, x0, y0, x1, y1 in out:
            x0, x1 = max(0.0, x0), min(w, x1)
            top, bottom = max(0.0, h - y1), min(h, h - y0)
            if x1 > x0 and bottom > top:
                kept.append((kind, x0, top, x1, bottom))
        return kept


def _render(page, scale):
    bitmap = page.render(scale=scale, may_draw_forms=False, prefer_bgrx=True)
    a = Raster.of_bgrx(bitmap.to_numpy())
    bitmap.close()
    return a


def mark(whole, bare, scale, text, span):
    """Sets `text.shown` for the characters `span` from the rasters of their page with and without its text."""
    r0, c0, r1, c1 = box = common_box((whole, bare))
    k = max(len(whole.planes), len(bare.planes))
    a, b = whole.part(box, k), bare.part(box, k)
    changed = ((np.maximum(a, b) - np.minimum(a, b)) >= INK).any(axis=0)
    h, w = changed.shape
    total = np.zeros((h + 1, w + 1), dtype=np.int32)
    np.cumsum(changed, axis=1, dtype=np.int32, out=total[1:, 1:])
    np.cumsum(total[1:, 1:], axis=0, out=total[1:, 1:])
    b = np.array([text.box[k] for k in span]) * scale
    x0, y0 = np.clip(np.floor(b[:, 0]) - c0, 0, w).astype(int), np.clip(np.floor(b[:, 1]) - r0, 0, h).astype(int)
    x1, y1 = np.clip(np.ceil(b[:, 2]) - c0, 0, w).astype(int), np.clip(np.ceil(b[:, 3]) - r0, 0, h).astype(int)
    x1, y1 = np.maximum(x0, x1), np.maximum(y0, y1)
    text.shown[span.start:span.stop] = (total[y1, x1] - total[y0, x1] - total[y1, x0] + total[y0, x0] > 0).tolist()


def _hide_text(holder, is_form, loose, depth, left):
    """Makes the text objects of a loaded page invisible, and adds the fonts missing from the file to `loose`."""
    count = raw.FPDFFormObj_CountObjects(holder) if is_form else raw.FPDFPage_CountObjects(holder)
    get = raw.FPDFFormObj_GetObject if is_form else raw.FPDFPage_GetObject
    for i in range(count):
        o = get(holder, i)
        kind = raw.FPDFPageObj_GetType(o)
        if kind == raw.FPDF_PAGEOBJ_FORM and depth < 8:
            _hide_text(o, True, loose, depth + 1, left)
        elif kind == raw.FPDF_PAGEOBJ_TEXT:
            if left[0] <= 0:
                return
            left[0] -= 1
            font = raw.FPDFTextObj_GetFont(o)
            if font and raw.FPDFTextObj_GetTextRenderMode(o) != raw.FPDF_TEXTRENDERMODE_INVISIBLE and raw.FPDFFont_GetIsEmbedded(font) == 0:
                size = raw.FPDFFont_GetBaseFontName(font, None, 0)
                name = ctypes.create_string_buffer(max(size, 1))
                raw.FPDFFont_GetBaseFontName(font, name, size)
                loose.add(name.value.decode("utf-8", "replace"))
            raw.FPDFTextObj_SetTextRenderMode(o, raw.FPDF_TEXTRENDERMODE_INVISIBLE)


def raster_scale(w, h):
    return min(1.0, MAX_RASTER / max(w, h, 1.0))


def _placed(page):
    """(matrix, quarter turns) from the coordinates of the page's content to points above and right of the lower left
    corner of the page as it is shown, which may be cropped and turned."""
    l, b, r, t = page.get_bbox()
    turns = raw.FPDFPage_GetRotation(page.raw) % 4
    return ((1, 0, 0, 1, -l, -b), (0, -1, 1, 0, -b, r), (-1, 0, 0, -1, r, t), (0, 1, -1, 0, t, -l))[turns], turns


def _page_text(page, number, out, boxes=False):
    tp = raw.FPDFText_LoadPage(page.raw)
    if not tp:
        return
    try:
        width, height = page.get_size()
        (ma, mb, mc, md, me, mf), turns = _placed(page)
        n = min(raw.FPDFText_CountChars(tp), MAX_CHARS)
        x, y = ctypes.c_double(), ctypes.c_double()
        px, py = ctypes.byref(x), ctypes.byref(y)
        box, m = raw.FS_RECTF(), raw.FS_MATRIX()
        pbox, pm = ctypes.byref(box), ctypes.byref(m)
        get_unicode, get_origin, get_box = raw.FPDFText_GetUnicode, raw.FPDFText_GetCharOrigin, raw.FPDFText_GetLooseCharBox
        get_size, get_matrix, generated = raw.FPDFText_GetFontSize, raw.FPDFText_GetMatrix, raw.FPDFText_IsGenerated
        chars = []      # (folded, angle, u0, u1, v, size, x, y)
        space = False
        cell, first = None, 0       # the glyph of the last character, and its first character
        for i in range(n):
            code = get_unicode(tp, i)
            if code in (0x20, 0xA0, 0x0D, 0x0A, 0x09, 0x3000):
                space = True
                cell = None
                continue
            if code == 0 or code == 0xFFFD:
                if generated(tp, i) != 1:
                    out.bad += 1
                continue
            if code == 0xFFFE or 0xD800 <= code < 0xE000 or code > 0x10FFFF:
                continue
            f = fold(chr(code))
            if not f:
                continue
            if not get_origin(tp, i, px, py) or not get_box(tp, i, pbox):
                continue
            ox, oy = ma * x.value + mc * y.value + me, mb * x.value + md * y.value + mf
            size, angle = get_size(tp, i), 0
            if get_matrix(tp, i, pm):
                a, b, c, d = m.a, m.b, m.c, m.d
                if b or c:
                    angle = round(math.degrees(math.atan2(b, a))) % 360
                    size *= math.sqrt(abs(a * d - b * c)) or 1.0
                else:
                    size *= abs(d) or 1.0
                    if a < 0 and d < 0:
                        angle = 180
            if not (0.5 < size < 5000):
                size = min(max(size, 0.5), 5000.0)
            if not (-1 <= ox <= width + 1 and -1 <= oy <= height + 1):
                continue
            angle = (angle - 90 * turns) % 360
            xs = ma * box.left + mc * box.bottom + me, ma * box.right + mc * box.top + me
            ys = mb * box.left + md * box.bottom + mf, mb * box.right + md * box.top + mf
            (l, r), (bt, t) = sorted(xs), sorted(ys)
            if angle == 0:
                u0, u1, v = ox, max(r, ox), oy
            else:
                q = math.radians(angle)
                co, si = math.cos(q), math.sin(q)
                u0, v = ox * co + oy * si, -ox * si + oy * co
                if angle in (90, 270):
                    adv = t - bt
                elif angle == 180:
                    adv = r - l
                else:
                    adv = size * (1.0 if is_cjk(f[0]) else 0.5)
                u1 = u0 + max(adv, 0.0)
            here = (x.value, y.value, box.left, box.right, box.bottom, box.top)
            if here != cell:
                cell, first = here, len(chars)
            chars.append((f, angle, u0, u1, v, size, ox, height - oy, space, (l, height - t, r, height - bt) if boxes else None))
            space = False
            if first < len(chars) - 1:
                _share_cell(chars, first)
    finally:
        raw.FPDFText_ClosePage(tp)
    if chars:
        _group(chars, number, out)


def _share_cell(chars, first):
    """Spreads the characters of a ligature, which PDFium puts all in the place of its glyph, over its width."""
    _, angle, u0, _, _, _, x, y, _, _ = chars[first]
    end, n = max(c[3] for c in chars[first:]), len(chars) - first
    step, q = (end - u0) / n, math.radians(angle)
    for k in range(n):
        c = chars[first + k]
        chars[first + k] = (c[0], angle, u0 + k * step, u0 + (k + 1) * step, c[4], c[5],
                            x + k * step * math.cos(q), y - k * step * math.sin(q), c[8], c[9])


def _group(chars, number, out):
    runs, cur, last = [], [0], chars[0]
    for i in range(1, len(chars)):
        c = chars[i]
        if c[1] == last[1]:
            em = max(c[5], last[5])
            dv = abs(c[4] - last[4])
            same = dv < 0.25 * em or (dv < 0.6 * em and min(c[5], last[5]) < 0.85 * em)
            if same and -OVERLAP * em < c[2] - last[3] < LINE_GAP * em:
                cur.append(i)
                last = c
                continue
        runs.append(cur)
        cur, last = [i], c
    runs.append(cur)
    runs = _vertical_runs(runs, chars)
    lines = _join_runs(runs, chars)
    lines.sort(key=lambda l: min(l[0]))
    for idx, after in lines:
        start = len(out.s)
        for k, i in enumerate(idx):
            f, _, u0, u1, _, size, x, y, space, box = chars[i]
            is_last = k + 1 == len(idx)
            gap = after if is_last else (chars[idx[k + 1]][2] - u1) / size
            if k == 0:
                word = True
            else:
                p = chars[idx[k - 1]]
                word = space or (u0 - p[3]) > 0.22 * size
            for j, ch in enumerate(f):
                out.s.append(ch)
                out.page.append(number)
                out.x.append(x)
                out.y.append(y)
                out.size.append(size)
                out.box.append(box)
                out.shown.append(True)
                tail = j + 1 == len(f)
                out.gap.append(gap if tail else 0.0)
                out.end.append(is_last and tail)
                out.word.append(word and j == 0)
        out.lines.append((start, len(out.s)))


def _vertical_runs(runs, chars):
    """Joins upright characters set one below the other, as in vertical Japanese text."""
    out, i = [], 0
    while i < len(runs):
        j = i
        while j + 1 < len(runs) and len(runs[j]) == 1 and len(runs[j + 1]) == 1:
            a, b = chars[runs[j][0]], chars[runs[j + 1][0]]
            if a[1] or b[1] or not is_cjk(a[0][0]) or not is_cjk(b[0][0]):
                break
            em = max(a[5], b[5])
            if abs((a[2] + a[3]) - (b[2] + b[3])) > 0.5 * em or not 0.6 * em < a[4] - b[4] < 1.7 * em:
                break
            j += 1
        if j - i >= 2:
            out.append([r[0] for r in runs[i:j + 1]])
        else:
            out.extend(runs[i:j + 1])
        i = j + 1
    return out


def _pieces(runs, chars):
    """Cuts horizontal runs at gaps, since characters of a substitute font may come later and belong in there."""
    for r in runs:
        start = 0
        for k in range(1, len(r)):
            a, b = chars[r[k - 1]], chars[r[k]]
            if b[2] - a[3] > 0.22 * b[5] and abs(a[4] - b[4]) < 0.15 * b[5]:
                yield r[start:k]
                start = k
        yield r[start:]


def _join_runs(runs, chars):
    """Joins runs that follow each other on one baseline, whatever their order in the file.
    Returns (character indexes, gap in ems to the next line on the baseline)."""
    keyed = []
    for r in _pieces(runs, chars):
        a, b = chars[r[0]], chars[r[-1]]
        keyed.append((a[1], a[4], a[2], b[3], a[5], r))
    keyed.sort(key=lambda k: (k[0], k[1]))
    out, i = [], 0
    while i < len(keyed):
        angle, v = keyed[i][0], keyed[i][1]
        j = i + 1
        while j < len(keyed) and keyed[j][0] == angle and keyed[j][1] - v < 0.15 * keyed[i][4]:
            j += 1
        band = sorted(keyed[i:j], key=lambda k: k[2])
        done = []
        for _, _, u0, u1, size, r in band:
            best = None
            if done:
                p = done[-1]
                em = max(size, p[2])
                gap = (u0 - p[1]) / em
                if -OVERLAP < gap < LINE_GAP:
                    best = p
                elif gap > 0:
                    p[3] = gap
            if best is None:
                done.append([list(r), u1, size, math.inf])
            else:
                best[0].extend(r)
                best[1], best[2] = max(best[1], u1), max(best[2], size)
        out.extend((d[0], d[3]) for d in done)
        i = j
    return out


def _mul(o, i):
    """The matrix that applies `i` first and `o` second."""
    a, b, c, d, e, f = i
    A, B, C, D, E, F = o
    return (a * A + b * C, a * B + b * D, c * A + d * C, c * B + d * D, e * A + f * C + E, e * B + f * D + F)


def _object_boxes(holder, is_form, matrix, out, depth):
    count = raw.FPDFFormObj_CountObjects(holder) if is_form else raw.FPDFPage_CountObjects(holder)
    get = raw.FPDFFormObj_GetObject if is_form else raw.FPDFPage_GetObject
    l, b, r, t = (ctypes.c_float() for _ in range(4))
    refs = [ctypes.byref(v) for v in (l, b, r, t)]
    m = raw.FS_MATRIX()
    for i in range(min(count, MAX_OBJECTS)):
        if len(out) >= MAX_OBJECTS:
            return
        o = get(holder, i)
        kind = raw.FPDFPageObj_GetType(o)
        if kind == raw.FPDF_PAGEOBJ_FORM:
            if depth < 8 and raw.FPDFPageObj_GetMatrix(o, ctypes.byref(m)):
                _object_boxes(o, True, _mul(matrix, (m.a, m.b, m.c, m.d, m.e, m.f)), out, depth + 1)
            continue
        if kind == raw.FPDF_PAGEOBJ_PATH:
            name = "path"
        elif kind == raw.FPDF_PAGEOBJ_IMAGE:
            name = "image"
        else:
            continue
        if not raw.FPDFPageObj_GetBounds(o, *refs):
            continue
        A, B, C, D, E, F = matrix
        xs = [A * x + C * y + E for x in (l.value, r.value) for y in (b.value, t.value)]
        ys = [B * x + D * y + F for x in (l.value, r.value) for y in (b.value, t.value)]
        out.append((name, min(xs), min(ys), max(xs), max(ys)))
