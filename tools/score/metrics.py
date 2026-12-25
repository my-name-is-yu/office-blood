"""Comparisons between a candidate PDF and a reference PDF. Definitions are in README.md."""
import collections
import re

import numpy as np
from PIL import Image

import causes
import pdfread
from raster import TILE, Raster, common_box

DPI = 96
SCALE = DPI / 72
TEXT_PAGES = 2500       # pages whose text is compared
IMAGE_PAGES = 24        # pages whose raster is compared, spread evenly over longer documents
TOLERANCE = 2.0         # points
MIN_SHAPE = 6.0         # points; thinner objects (rules, borders) are left to the image comparison


# ---- text alignment ------------------------------------------------------------------------------------

def align(a, b):
    """Maps every character index of Text `a` to its counterpart in `b`, or -1.

    Whole lines first, then ever shorter runs of characters that occur once in what is left of both, then short
    lines. The order of the text need not agree, since two programs may write the objects of a page in a different order.
    """
    m, back = [-1] * len(a.s), [-1] * len(b.s)
    sa, sb = a.s, b.s

    def pair(i, j, n):
        for k in range(n):
            m[i + k], back[j + k] = j + k, i + k

    def lines_of(t, taken, least):
        d = collections.defaultdict(list)
        for s, e in t.lines:
            if e - s >= least and all(taken[k] < 0 for k in range(s, e)):
                d["".join(t.s[s:e])].append((s, e))
        return d

    def match_lines(least, sure=False):
        la, lb = lines_of(a, m, least), lines_of(b, back, least)
        for text, xs in la.items():
            ys = lb.get(text)
            if not ys or sure and len(xs) != len(ys):
                continue
            for (s, e), (s2, _) in _partners(a, b, xs, ys):
                pair(s, s2, e - s)

    def extend(i, j):
        while i < len(sa) and j < len(sb) and m[i] < 0 and back[j] < 0 and sa[i] == sb[j]:
            m[i], back[j] = j, i
            i, j = i + 1, j + 1

    def extend_back(i, j):
        while i >= 0 and j >= 0 and m[i] < 0 and back[j] < 0 and sa[i] == sb[j]:
            m[i], back[j] = j, i
            i, j = i - 1, j - 1

    def anchors(k):
        ga, gb = _grams(sa, m, k), _grams(sb, back, k)
        for g, xs in ga.items():
            ys = gb.get(g)
            if not ys or len(xs) != len(ys) or len(xs) > 4:
                continue
            for i, j in zip(xs, ys):
                if m[i] < 0 and back[j] < 0:
                    extend(i, j)
                    extend_back(i - 1, j - 1)

    def grow():
        for i in range(1, len(sa)):
            if m[i] < 0 and m[i - 1] >= 0:
                extend(i, m[i - 1] + 1)
        for i in range(len(sa) - 2, -1, -1):
            if m[i] < 0 and m[i + 1] >= 0:
                extend_back(i, m[i + 1] - 1)

    match_lines(12)
    # Short lines that both have equally often go before what comes next to a long one: a page number may follow the text in one
    # program and precede it in the other.
    match_lines(4, sure=True)
    grow()
    for k in (16, 8, 5, 3):
        if min(m, default=0) >= 0:
            return m
        anchors(k)
    grow()
    match_lines(1)
    grow()
    return m


def _grams(s, taken, k):
    out = collections.defaultdict(list)
    run = 0
    for i in range(len(s)):
        run = run + 1 if taken[i] < 0 else 0
        if run >= k:
            out["".join(s[i - k + 1:i + 1])].append(i - k + 1)
    return out


def _partners(a, b, xs, ys):
    """Pairs of equal lines. Those at the same place belong together, whatever their order in the file. The rest
    pairs in reading order if as many are left on both sides, else the closest first."""
    if len(xs) == len(ys) == 1:
        return [(xs[0], ys[0])]
    cell = lambda t, k, dx=0, dy=0: (t.page[k], int(t.x[k] // 4) + dx, int(t.y[k] // 4) + dy)
    there = collections.defaultdict(list)
    for y in ys:
        there[cell(b, y[0])].append(y)
    out, used, left = [], set(), []
    for x in xs:
        s, best = x[0], None
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for y in there.get(cell(a, s, dx, dy), ()):
                    far = max(abs(a.x[s] - b.x[y[0]]), abs(a.y[s] - b.y[y[0]]))
                    if far <= 4 and y not in used and (best is None or far < best[0]):
                        best = (far, y)
        if best:
            used.add(best[1])
            out.append((x, best[1]))
        else:
            left.append(x)
    rest = [y for y in ys if y not in used]
    place = lambda t: lambda v: (t.page[v[0]], round(t.y[v[0]] / 3), t.x[v[0]])
    left.sort(key=place(a))
    rest.sort(key=place(b))
    if len(left) == len(rest) or len(left) * len(rest) > 40_000:
        return out + list(zip(left, rest))
    order = sorted((abs(a.page[x[0]] - b.page[y[0]]) * 1e4 + abs(a.x[x[0]] - b.x[y[0]]) + abs(a.y[x[0]] - b.y[y[0]]), p, q)
                   for p, x in enumerate(left) for q, y in enumerate(rest))
    ua, ub = set(), set()
    for _, p, q in order:
        if p not in ua and q not in ub:
            ua.add(p)
            ub.add(q)
            out.append((left[p], rest[q]))
    return out


def _split_by_gap(t, i):
    return t.end[i] and t.gap[i] < 2.5


def line_breaks(cand, ref, m):
    """F1 of the line ends, and the disputed ones as `line_ends` gives them. A line end agrees when the aligned character also ends its line. Gaps close to the
    width that separates two table cells from two words count neither way, nor do ends in text that the reference
    has but does not show, such as the end of a cell that is cut off."""
    ends = list(line_ends(cand, ref, m))
    count = collections.Counter(kind for kind, _, _ in ends)
    tp, fn, fp = count["agree"], count["missing"], count["extra"]
    total = 2 * tp + fn + fp
    return {"f1": 1.0 if total == 0 else 2 * tp / total, "agree": tp, "missing": fn, "extra": fp}, [e for e in ends if e[0] != "agree"]


def line_ends(cand, ref, m):
    """(kind, index in the reference, index in the candidate) of each line end that counts: `agree`, `missing` for one that only
    the reference has, `extra` for one that only the candidate has. An index is -1 where there is no counterpart."""
    back = {j: i for i, j in enumerate(m) if j >= 0}
    for i, end in enumerate(ref.end):
        if not end:
            continue
        j = m[i]
        if j >= 0 and cand.end[j]:
            yield "agree", i, j
        elif ref.shown[i] and not (j >= 0 and _split_by_gap(ref, i) and cand.gap[j] > 1.0):
            yield "missing", i, j
    for j, end in enumerate(cand.end):
        if not end or not cand.shown[j]:
            continue
        i = back.get(j, -1)
        if i >= 0 and (ref.end[i] or not ref.shown[i + 1]):
            continue
        if not (i >= 0 and _split_by_gap(cand, j) and ref.gap[i] > 1.0):
            yield "extra", i, j


# What a reference by LibreOffice says in place of content: its own error codes, `#NAME?` for functions of Excel that it lacks, a number that does
# not fit, and the text that Office keeps for programs that cannot draw a new kind of chart.
_INSTEAD = re.compile(r"err:5\d\d|#name\?|#{3,}")
_NO_CHART = set("this chart isn't isn’t available in your version of excel. word. powerpoint. editing shape or saving workbook document presentation "
                "into a different file format will permanently break the chart.".split())


def excused(ref, m, cand=""):
    """Indexes of reference characters without a partner in `m`, in the text `cand`, that belong to such text. The output shows the content itself there, so they
    are no loss. A program that leaves the content out as well is seen by its warnings and by the other measures."""
    out = {i for f in _INSTEAD.finditer(ref.string()) for i in range(*f.span()) if m[i] < 0}
    words, at = [], 0
    for w in ref.words():
        words.append((w, range(at, at + len(w))))
        at += len(w)
    # The sentence may be cut into lines with other text between them.
    if {"available", "permanently"} <= {w for w, _ in words}:
        out |= {i for w, r in words if w in _NO_CHART for i in r if m[i] < 0}
    # The names that LibreOffice makes up for series without one, such as Column B, where Excel says Series1.
    named = [[i for i in (*r, *q) if m[i] < 0] for (a, r), (b, q) in zip(words, words[1:])
             if a == "column" and re.fullmatch("[a-z]{1,2}", b) or a == "row" and re.fullmatch(r"\d{1,3}", b)]
    named = [n for n in named if n]
    if len(named) <= len(re.findall(r"series\d", cand)):
        out.update(*named)
    return out


def there(cand, ref, m, due):
    """The share of the `due` reference characters that `m` finds, or whose whole word stands anywhere else in the output, such as in a
    chart that another page break cuts, where the order of the lines says nothing."""
    spare = {}
    used, at = {j for j in m if j >= 0}, 0
    for w in cand.words():
        if not any(k in used for k in range(at, at + len(w))) and cand.shown[at]:
            spare[w] = spare.get(w, 0) + 1
        at += len(w)
    found = at = 0
    for w in ref.words():
        r = range(at, at + len(w))
        at += len(w)
        matched = sum(m[i] >= 0 for i in r if ref.shown[i])
        if not matched and ref.shown[r[0]] and spare.get(w):
            spare[w] -= 1
            matched = sum(ref.shown[i] for i in r)
        found += matched
    return found / due if due else 1.0


def word_starts(t):
    """Indexes of the characters whose place is compared: every word, and in text without spaces every tenth character."""
    out, since = [], 0
    for i in range(len(t.s)):
        if t.word[i] or since >= 10:
            out.append(i)
            since = 0
        since += 1
    return out


def text_places(cand, ref, m, starts):
    """(elements, at their place and of about the right size, absent) for the characters `starts` of the reference."""
    hit = lost = 0
    for i in starts:
        j = m[i]
        if j < 0:
            lost += 1
        elif not 0.8 <= cand.size[j] / ref.size[i] <= 1.25:
            continue
        elif cand.page[j] == ref.page[i] and abs(cand.x[j] - ref.x[i]) <= TOLERANCE and abs(cand.y[j] - ref.y[i]) <= TOLERANCE:
            hit += 1
    return len(starts), hit, lost


# ---- shapes --------------------------------------------------------------------------------------------

def shape_places(cand_boxes, ref_boxes, page):
    """(elements, within tolerance, the others) for the visible images and paths of a reference page.

    A reference box agrees when the candidate has an object with the same four edges and shows something there, or when both pages look the
    same along its outline and mostly inside: programs cut the same drawing into different objects.
    The others are listed as (kind, box, the candidate's box of that kind most like it within 100 points or None).
    """
    unique = []
    for kind, x0, y0, x1, y1 in ref_boxes:
        if min(x1 - x0, y1 - y0) < MIN_SHAPE:
            continue
        if not any(abs(x0 - u[0]) < 1 and abs(y0 - u[1]) < 1 and abs(x1 - u[2]) < 1 and abs(y1 - u[3]) < 1 for u in unique[-60:]):
            unique.append((x0, y0, x1, y1, kind))
        if len(unique) >= 400:
            break
    if not unique:
        return 0, 0, []
    boxes = np.array([b[1:] for b in cand_boxes], dtype=float).reshape(-1, 4)
    seen = hit = 0
    others = []
    alike = {k: boxes[np.array([b[0] == k for b in cand_boxes], dtype=bool)] for k in ("image", "path")}
    for *u, kind in unique:
        total, bad = page.outline(u) if page is not None else (1, 1)
        if total < 4 and page is not None:
            total, bad = page.inside(u)
        if total < 4:
            continue        # nothing to see there: the same colour as its surroundings, clipped, or covered
        seen += 1
        if boxes.size and bool((np.abs(boxes - np.array(u)).max(axis=1) <= TOLERANCE).any()) and (page is None or page.draws(u)):
            hit += 1
            continue
        if bad <= 0.1 * total and page is not None:
            # The outline may only have crossed something else, so most of the area has to be right as well.
            total, bad = page.inside(u)
            if bad <= 0.5 * total:
                hit += 1
                continue
        others.append((kind, u, _most_like(u, alike[kind])))
    return seen, hit, others


def _most_like(box, boxes):
    if not boxes.size:
        return None
    far = np.abs(boxes - np.array(box)).max(axis=1)
    k = int(far.argmin())
    return boxes[k].tolist() if far[k] <= 100 else None


# ---- page images ---------------------------------------------------------------------------------------

# Pixels are K x H x W arrays here, one plane for each colour that differs from the others, with a margin of paper
# (see `Raster`), so that nothing outside of them matters.

def _soften(a):
    """3 x 3 box filter, so that a line looks alike wherever it falls between two pixels."""
    p = _pad(a).astype(np.uint16)
    r = p[:, :-2] + p[:, 1:-1]
    r += p[:, 2:]
    q = r[:, :, :-2] + r[:, :, 1:-1]
    q += r[:, :, 2:]
    q //= 9
    return q.astype(np.uint8)


def _pad(a):
    """With the outermost values repeated once around."""
    out = np.empty((a.shape[0], a.shape[1] + 2, a.shape[2] + 2), dtype=a.dtype)
    out[:, 1:-1, 1:-1] = a
    out[:, 0, 1:-1], out[:, -1, 1:-1] = a[:, 0], a[:, -1]
    out[:, :, 0], out[:, :, -1] = out[:, :, 1], out[:, :, -2]
    return out


def _spread(a):
    """Lowest and highest value of each 3 x 3 neighbourhood."""
    p = _pad(a)
    out = []
    for f in (np.minimum, np.maximum):
        v = f(p[:, :-2], p[:, 1:-1])
        f(v, p[:, 2:], out=v)
        u = f(v[:, :, :-2], v[:, :, 1:-1])
        out.append(f(u, v[:, :, 2:], out=u))
    return out


def _outside(a, lo, hi):
    """How far each value lies outside [lo, hi]."""
    return np.maximum(np.maximum(lo, a) - a, np.maximum(hi, a) - hi)


def _tiles(a):
    """Sums over the tiles of the last two axes, for values up to 255."""
    *k, h, w = a.shape
    th, tw = -(-h // TILE), -(-w // TILE)
    if h % TILE or w % TILE:
        p = np.zeros((*k, th * TILE, tw * TILE), dtype=a.dtype)
        p[..., :h, :w] = a
        a = p
    a = a.view(np.uint8) if a.dtype == bool else a
    rows = a.reshape(*k, th, TILE, tw * TILE)
    down = np.add.reduce(rows, axis=-2, dtype=np.uint16)
    return np.add.reduce(down.reshape(*k, th, tw, TILE), axis=-1, dtype=np.int64)


def _fit(r, h, w, beyond=(128, 128, 128)):
    """The raster on a page of this size. What it lacks counts as different, unless `beyond` is the colour of its paper."""
    if r.shape == (h, w):
        return r
    a = r.array()
    out = np.empty((h, w, 3), dtype=np.uint8)
    out[:] = beyond
    out[:r.h, :r.w] = a
    if h - r.h <= 2 and r.h < h:
        out[r.h:] = out[r.h - 1]
    if w - r.w <= 2 and r.w < w:
        out[:, r.w:] = out[:, r.w - 1:r.w]
    return Raster.of(out)


def _trim(a, box, h, w):
    """The page without its outermost pixels. Page sizes round differently, which leaves them half covered."""
    if min(h, w) < 8:
        return a
    a = a.copy()
    if box[0] == 0:
        a[:, 0] = a[:, 1]
    if box[2] == h:
        a[:, -1] = a[:, -2]
    if box[1] == 0:
        a[:, :, 0] = a[:, :, 1]
    if box[3] == w:
        a[:, :, -1] = a[:, :, -2]
    return a


def _dilate(m, n):
    for _ in range(n):
        p = np.pad(m, 1)
        m = p[:-2, 1:-1] | p[2:, 1:-1] | p[1:-1, :-2] | p[1:-1, 2:] | p[1:-1, 1:-1]
    return m


def _regions(mask, least):
    """Boxes (row0, col0, row1, col1) of 4-connected regions of at least `least` tiles."""
    out = []
    todo = set(zip(*np.nonzero(mask)))
    while todo:
        stack, seen = [todo.pop()], []
        while stack:
            r, c = stack.pop()
            seen.append((int(r), int(c)))
            for q in ((r + 1, c), (r - 1, c), (r, c + 1), (r, c - 1)):
                if q in todo:
                    todo.remove(q)
                    stack.append(q)
        if len(seen) >= least:
            rs, cs = [s[0] for s in seen], [s[1] for s in seen]
            out.append((min(rs), min(cs), max(rs) + 1, max(cs) + 1))
    return sorted(out)


def _moved(regions, by):
    return [(r0 + by[0], c0 + by[1], r1 + by[0], c1 + by[1]) for r0, c0, r1, c1 in regions]


def _paper(r):
    """The most frequent colour of a page, coarsely."""
    v = r.planes[:, ::2, ::2] >> 2
    ground = [c >> 2 for c in r.ground]
    outside = ((r.h + 1) // 2) * ((r.w + 1) // 2) - v[0].size
    if len(v) == 1:
        counts = np.bincount(v[0].ravel(), minlength=64)
        counts[ground[0]] += outside
        k = int(counts.argmax())
        return (k * 4 + 2,) * 3
    packed = v[0].astype(np.uint32) << 12 | v[1].astype(np.uint32) << 6 | v[2]
    own = ground[0] << 12 | ground[1] << 6 | ground[2]
    counts = np.bincount(packed.ravel(), minlength=own + 1)
    counts[own] += outside
    k = int(counts.argmax())
    return (k >> 12) * 4 + 2, (k >> 6 & 63) * 4 + 2, (k & 63) * 4 + 2


def _ink(a, paper):
    """Which pixels are not paper."""
    out = np.zeros(a.shape[1:], dtype=bool)
    for p, c in zip(a, paper):
        out |= (p > min(255, c + 24)) | (p < max(0, c - 24))
    return out


def _colour_planes(r, paper):
    """How many planes it takes to compare the page with this colour."""
    return max(len(r.planes), 1 if len(set(paper)) == 1 else 3)


def ink_pixels(r):
    """The number of pixels of a page that are not paper."""
    paper = _paper(r)
    n = int(_ink(r.part(r.box, _colour_planes(r, paper)), paper).sum())
    if any(abs(g - c) > 24 for g, c in zip(r.ground, paper)):
        n += r.h * r.w - r.planes[0].size
    return n


class PageImages:
    """Compares two rasters of one page. `difference` is 0 for pages that look alike and 1 for unrelated ones. The arrays
    `distance`, `ref_content` and `cand_content` cover the rows and columns from `top` and `left`; there is nothing outside."""

    def __init__(self, cand, ref, scale, bare=None):
        """`bare` holds both pages without their text, which are counted in pixels of pictures: `ink` and `ref_ink`
        on each page, `unmatched` those of the reference where the candidate has paper, `lost` those of them in
        missing regions and in solid areas."""
        cand, ref = (r if isinstance(r, Raster) else Raster.of(r) for r in (cand, ref))
        h, w = self.shape = max(cand.h, ref.h), max(cand.w, ref.w)
        self.scale = scale
        self.same_size = abs(cand.h - ref.h) <= 2 and abs(cand.w - ref.w) <= 2
        own_bare = bare or (cand, ref)
        one, two = _fit(cand, h, w), _fit(ref, h, w)
        box = common_box((one, two))
        self.top, self.left = box[:2]
        k = max(len(one.planes), len(two.planes))
        a, b = one.part(box, k), two.part(box, k)
        if np.array_equal(a, b):
            lo, hi = _spread(_soften(b))
            self.ref_content = self.cand_content = (hi - lo).max(axis=0) > 12
            self.distance = np.zeros(a.shape[1:], dtype=np.uint8)
            self.differs = np.zeros(a.shape[1:], dtype=bool)
            self.fine = self.coarse = self.difference = 0.0
            self.blank, self.missing, self.added = False, [], []
            self.lost = self.unmatched = self.ink = self.ref_ink = 0
            return
        a, b = _soften(_trim(a, box, h, w)), _soften(_trim(b, box, h, w))
        alo, ahi = _spread(a)
        blo, bhi = _spread(b)
        d = np.maximum(_outside(a, blo, bhi), _outside(b, alo, ahi)).max(axis=0)
        self.distance, self.differs = d, d > 24
        ca, cb = (ahi - alo).max(axis=0) > 12, (bhi - blo).max(axis=0) > 12
        self.ref_content, self.cand_content = cb, ca
        weight = _tiles(ca | cb | (d > 8))
        active = weight >= 3
        self.fine = float((_tiles(np.clip(d, 8, 56) - np.uint8(8))[active] / (48 * weight[active])).mean()) if active.any() else 0.0
        self.coarse = self._coarse(a, b, active)
        self.difference = 0.6 * self.fine + 0.4 * self.coarse
        ta, tb = _tiles(ca) >= 6, _tiles(cb) >= 6
        off = _tiles(self.differs)
        differs = off >= 6
        self.blank = bool(tb.any() and not ta.any() and differs.any())
        # Flat colour that is absent counts as missing content too: a filled box has no detail inside.
        flat = off > 0.9 * TILE * TILE
        near = min(2, max(h, w) // TILE)
        at = self.top // TILE, self.left // TILE
        self.missing = _moved(_regions(((tb & differs) | (flat & ~ta)) & ~_dilate(ta, near), 6), at)
        self.added = _moved(_regions(ta & differs & ~_dilate(tb, near), 6), at)
        self._count_ink(own_bare)

    def _count_ink(self, bare):
        h, w = self.shape
        paper = _paper(bare[0])
        mine, theirs = (_fit(r, h, w, r.ground) for r in bare)       # paper of another size holds no pictures
        box = common_box((mine, theirs))
        k = max(_colour_planes(mine, paper), _colour_planes(theirs, paper))
        ground = mine.ground
        mine, theirs = _ink(mine.part(box, k), paper), _ink(theirs.part(box, k), paper)
        self.ink, self.ref_ink = int(mine.sum()), int(theirs.sum())
        if any(abs(g - c) > 24 for g, c in zip(ground, paper)):
            outside = h * w - mine.size
            self.ink, self.ref_ink = self.ink + outside, self.ref_ink + outside
        theirs &= ~mine
        self.unmatched = int(theirs.sum())
        self.lost = 0
        if not self.unmatched:
            return
        # A picture may be gone from a frame or a grid that is still there, so solid areas count wherever they are.
        area = np.zeros_like(theirs)
        solid = [q for q in _regions(_tiles(theirs) > 0.9 * TILE * TILE, 4) if min(q[2] - q[0], q[3] - q[1]) > 1]
        r, c = box[0] // TILE, box[1] // TILE
        for r0, c0, r1, c1 in _moved(self.missing, (-r, -c)) + solid:
            area[max(0, r0) * TILE:max(0, r1) * TILE, max(0, c0) * TILE:max(0, c1) * TILE] = True
        self.lost = int((theirs & area).sum())

    @staticmethod
    def _coarse(a, b, active):
        if not active.any():
            return 0.0
        ma, mb = (_tiles(v).astype(np.float32) / (TILE * TILE) for v in (a, b))
        alo, ahi = _spread(ma)
        blo, bhi = _spread(mb)
        near = np.maximum(np.maximum(blo - ma, ma - bhi), np.maximum(alo - mb, mb - ahi)).clip(0).max(axis=0)
        exact = np.abs(ma - mb).max(axis=0)
        d = np.clip((0.5 * near + 0.5 * exact) / 48, 0, 1)
        return float(d[active].mean())

    def _pixels(self, box):
        """The box in pixels of the arrays."""
        x0, y0, x1, y1 = (int(round(v * self.scale)) for v in box)
        return x0 - self.left, y0 - self.top, x1 - self.left, y1 - self.top

    def draws(self, box):
        """Whether the candidate shows anything in the box or along its outline."""
        x0, y0, x1, y1 = self._pixels(box)
        return int(np.count_nonzero(self.cand_content[_span(y0 - 2, y1 + 2), _span(x0 - 2, x1 + 2)])) >= 4

    def _count(self, l, t, r, b):
        rows, columns = _span(t, b), _span(l, r)
        c = self.ref_content[rows, columns]
        return int(np.count_nonzero(c)), int(np.count_nonzero(c & self.differs[rows, columns]))

    def outline(self, box):
        """(pixels with content, of these different) along the outline of a box in points, 2 pt either way.
        Content is that of the reference."""
        x0, y0, x1, y1 = self._pixels(box)
        n = max(1, int(round(2.0 * self.scale)))
        sides = [self._count(*side) for side in ((x0 - n, y0 - n, x1 + n, y0 + n), (x0 - n, y1 - n, x1 + n, y1 + n),
                                                 (x0 - n, y0 + n, x0 + n, y1 - n), (x1 - n, y0 + n, x1 + n, y1 - n))]
        return sum(s[0] for s in sides), sum(s[1] for s in sides)

    def inside(self, box):
        """The same as `outline` for the whole area of the box."""
        return self._count(*self._pixels(box))


def _span(a, b):
    """A slice from `a` to `b` that is empty rather than counted from the end below zero."""
    return slice(max(0, a), max(0, b))


def spread_pages(n, limit):
    """Up to `limit` page numbers, evenly spread, always with the first and the last."""
    if n <= limit:
        return list(range(n))
    return sorted({round(k * (n - 1) / (limit - 1)) for k in range(limit)})


def page_scale(*sizes):
    """Pixels per point at which pages of these sizes are compared."""
    return SCALE * min(pdfread.raster_scale(*(v * SCALE for v in s)) for s in sizes)


def look(doc):
    """The text of a document without a reference, with `shown` set for up to `IMAGE_PAGES` pages."""
    chosen = spread_pages(doc.n, IMAGE_PAGES)
    t = doc.text(range(min(doc.n, TEXT_PAGES)), chosen)
    spans = t.pages()
    for i in chosen:
        if i in spans:
            doc.mark_shown(i, page_scale(doc.size(i)), t, spans[i])
    # There is no saying which text ought to be hidden, unless most of it is.
    return t if 2 * sum(t.shown) >= len(t.shown) else t.seen()


def _on_white(picture):
    """An open picture as a Raster."""
    if picture.mode in ("RGBA", "LA", "PA") or "transparency" in picture.info:
        picture = picture.convert("RGBA")
        if picture.getextrema()[3][0] < 255:
            paper = Image.new("RGBA", picture.size, (255, 255, 255, 255))
            paper.alpha_composite(picture)
            picture = paper
    if picture.mode not in ("RGB", "RGBA", "RGBX"):
        picture = picture.convert("RGB")
    return Raster.of_bgrx(np.frombuffer(picture.tobytes("raw", "BGRX" if picture.mode == "RGB" else "BGRA"), dtype=np.uint8)
                          .reshape(picture.height, picture.width, 4))


def png_pages(n, files):
    """The pages that `compare_png` looks at when the PDF has `n` pages and there are so many files."""
    return spread_pages(min(n, files), 3)


def compare_png(cand, files):
    """The largest difference between the PNG files of a document and its PDF, on up to three pages."""
    worst = 0.0
    for i in png_pages(cand.n, len(files)):
        if max(cand.size(i)) * SCALE > 5000:
            continue
        with Image.open(files[i]) as f:
            drawn = _on_white(f)
        worst = max(worst, PageImages(drawn, cand.raster(i, SCALE), SCALE).difference)
    return worst


def _are_lost(lost, unmatched, ink, ref_ink):
    return bool(lost >= 200 and ref_ink - ink >= 0.5 * lost and lost >= 0.5 * unmatched)


def compare(cand, ref):
    """Compares two open documents. Returns a dictionary for the report and the text of both as far as it is shown."""
    out = {"pages": cand.n, "ref_pages": ref.n}
    chosen = spread_pages(max(cand.n, ref.n), IMAGE_PAGES)
    tc, tr = cand.text(range(min(cand.n, TEXT_PAGES)), chosen), ref.text(range(min(ref.n, TEXT_PAGES)), chosen)
    sc, sr = tc.pages(), tr.pages()
    none = range(0)

    both = min(cand.n, ref.n)
    pages, shapes, shape_hits, out_of_place = [], 0, 0, []
    lost = unmatched = ink = ref_ink = 0        # pixels of pictures
    first = (0, 0, 0, 0)            # those of the first page
    pictures = {}                   # reference pages of which nothing came out -> pixels of their pictures
    for i in chosen:
        if i >= ref.n:
            _, bare = cand.mark_shown(i, page_scale(cand.size(i)), tc, sc.get(i, none))
            ink += ink_pixels(bare)
            pages.append({"page": i + 1, "difference": 1.0, "absent": "reference"})
            continue
        if i >= cand.n:
            _, bare = ref.mark_shown(i, page_scale(ref.size(i)), tr, sr.get(i, none))
            pictures[i] = ink_pixels(bare)
            ref_ink += pictures[i]
            n = sum(min(b[3] - b[1], b[4] - b[2]) >= MIN_SHAPE for b in ref.boxes(i))
            shapes += min(n, 400)
            pages.append({"page": i + 1, "difference": 1.0, "absent": "candidate"})
            continue
        scale = page_scale(ref.size(i), cand.size(i))
        a, bare_a = cand.mark_shown(i, scale, tc, sc.get(i, none))
        b, bare_b = ref.mark_shown(i, scale, tr, sr.get(i, none))
        p = PageImages(a, b, scale, (bare_a, bare_b))
        s, h, others = shape_places(cand.boxes(i), ref.boxes(i), p)
        out_of_place += [(i, *o) for o in others]
        shapes, shape_hits = shapes + s, shape_hits + h
        lost, unmatched, ink, ref_ink = lost + p.lost, unmatched + p.unmatched, ink + p.ink, ref_ink + p.ref_ink
        if i == 0:
            first = (p.lost, p.unmatched, p.ink, p.ref_ink)
        e = {"page": i + 1, "difference": round(p.difference, 4), "fine": round(p.fine, 4), "coarse": round(p.coarse, 4)}
        if not p.same_size:
            e["size"], e["ref_size"] = [round(v, 1) for v in cand.size(i)], [round(v, 1) for v in ref.size(i)]
        if p.blank:
            e["blank"] = True
            pictures[i] = ink_pixels(bare_b)
        t = TILE / scale
        if p.missing:
            e["missing"] = [[round(v * t) for v in (c0, r0, c1, r1)] for r0, c0, r1, c1 in p.missing[:20]]
        if p.added:
            e["added"] = [[round(v * t) for v in (c0, r0, c1, r1)] for r0, c0, r1, c1 in p.added[:20]]
        pages.append(e)

    m = align(tr, tc)
    hidden = [i for i, j in enumerate(m) if j >= 0 and tr.shown[i] and not tc.shown[j]]
    for i in hidden:
        m[i] = -1
    visible = sum(tr.shown)
    out["hidden_text"] = round(len(hidden) / visible, 4) if visible else 0.0
    out["lines"], disputed = line_breaks(tc, tr, m)
    due = visible - sum(tr.shown[i] for i in excused(tr, m, tc.string()))
    out["aligned"] = sum(j >= 0 for i, j in enumerate(m) if tr.shown[i]) / due if due else 1.0
    out["there"] = there(tc, tr, m, due)
    starts = [i for i in word_starts(tr) if tr.shown[i]]
    elements, within, gone = text_places(tc, tr, m, starts)
    out["text_elements"], out["text_within"], out["text_lost"] = elements, within, gone
    out["shapes"], out["shapes_within"] = shapes, shape_hits
    total = elements + shapes
    out["within"] = (within + shape_hits) / total if total else 1.0
    out["difference"] = sum(p["difference"] for p in pages) / len(pages) if pages else 0.0
    out["blank_pages"] = 0
    for p in pages:
        if p.get("blank") or p.get("absent") == "candidate":
            # A page is no loss when all it has is text that stands on another page of the output.
            chars = [k for k in sr.get(p["page"] - 1, none) if tr.shown[k]]
            if chars and pictures[p["page"] - 1] < 200 and sum(m[k] >= 0 for k in chars) >= 0.9 * len(chars):
                p["moved"] = True
            else:
                out["blank_pages"] += 1
                if p["page"] > 1:
                    out["blank_pages_later"] = out.get("blank_pages_later", 0) + 1
    out["missing_regions"] = sum(len(p.get("missing", ())) for p in pages)
    # Pictures that only moved are drawn somewhere, so the output has about as many of their pixels as the reference;
    # and those that came out a little smaller miss pixels everywhere, not mainly in the missing regions.
    out["lost_pictures"] = _are_lost(lost, unmatched, ink, ref_ink)
    out["lost_pictures_later"] = _are_lost(*(a - b for a, b in zip((lost, unmatched, ink, ref_ink), first)))
    out["loose_fonts"] = sorted(cand.loose_fonts)[:20]
    out["images"] = pages
    why = causes.explain(tc, tr, m, disputed, starts, out_of_place)
    if why:
        out["why"] = why
    return out, tc.seen(), tr.seen()
