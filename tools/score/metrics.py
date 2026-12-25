"""Comparisons between a candidate PDF and a reference PDF. Definitions are in README.md."""
import collections

import numpy as np
from PIL import Image

import pdfread

DPI = 96
SCALE = DPI / 72
TILE = 16               # pixels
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

    def match_lines(least):
        la, lb = lines_of(a, m, least), lines_of(b, back, least)
        for text, xs in la.items():
            ys = lb.get(text)
            if not ys:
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
    """F1 of the line ends. A line end agrees when the aligned character also ends its line. Gaps close to the
    width that separates two table cells from two words count neither way, nor do ends in text that the reference
    has but does not show, such as the end of a cell that is cut off."""
    back = {j: i for i, j in enumerate(m) if j >= 0}
    tp = fn = fp = 0
    for i, end in enumerate(ref.end):
        if not end:
            continue
        j = m[i]
        if j >= 0 and cand.end[j]:
            tp += 1
        elif not ref.shown[i]:
            continue
        elif not (j >= 0 and _split_by_gap(ref, i) and cand.gap[j] > 1.0):
            fn += 1
    for j, end in enumerate(cand.end):
        if not end or not cand.shown[j]:
            continue
        i = back.get(j, -1)
        if i >= 0 and (ref.end[i] or not ref.shown[i + 1]):
            continue
        if not (i >= 0 and _split_by_gap(cand, j) and ref.gap[i] > 1.0):
            fp += 1
    total = 2 * tp + fn + fp
    return {"f1": 1.0 if total == 0 else 2 * tp / total, "agree": tp, "missing": fn, "extra": fp}


def word_starts(t):
    """Indexes of the characters whose place is compared: every word, and in text without spaces every tenth character."""
    out, since = [], 0
    for i in range(len(t.s)):
        if t.word[i] or since >= 10:
            out.append(i)
            since = 0
        since += 1
    return out


def text_places(cand, ref, m):
    """(elements, at their place and of about the right size, absent) for the text that the reference shows."""
    starts = [i for i in word_starts(ref) if ref.shown[i]]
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
    """(elements, within tolerance) for the visible images and paths of a reference page.

    A reference box agrees when the candidate has an object with the same four edges and shows something there, or when both pages look the
    same along its outline and mostly inside: programs cut the same drawing into different objects.
    """
    unique = []
    for _, x0, y0, x1, y1 in ref_boxes:
        if min(x1 - x0, y1 - y0) < MIN_SHAPE:
            continue
        if not any(abs(x0 - u[0]) < 1 and abs(y0 - u[1]) < 1 and abs(x1 - u[2]) < 1 and abs(y1 - u[3]) < 1 for u in unique[-60:]):
            unique.append((x0, y0, x1, y1))
        if len(unique) >= 400:
            break
    if not unique:
        return 0, 0
    boxes = np.array([b[1:] for b in cand_boxes], dtype=float).reshape(-1, 4)
    seen = hit = 0
    for u in unique:
        total, bad = page.outline(u) if page is not None else (1, 1)
        if total < 4 and page is not None:
            total, bad = page.inside(u)
        if total < 4:
            continue        # nothing to see there: the same colour as its surroundings, clipped, or covered
        seen += 1
        if boxes.size and bool((np.abs(boxes - np.array(u)).max(axis=1) <= TOLERANCE).any()) and (page is None or page.draws(u)):
            hit += 1
        elif bad <= 0.1 * total and page is not None:
            # The outline may only have crossed something else, so most of the area has to be right as well.
            total, bad = page.inside(u)
            hit += bad <= 0.5 * total
    return seen, hit


# ---- page images ---------------------------------------------------------------------------------------

def _soften(a):
    """3 x 3 box filter, so that a line looks alike wherever it falls between two pixels."""
    p = np.pad(a.astype(np.uint16), ((1, 1), (1, 1), (0, 0)), mode="edge")
    r = p[:-2] + p[1:-1] + p[2:]
    r = r[:, :-2] + r[:, 1:-1] + r[:, 2:]
    return (r // 9).astype(np.uint8)


def _spread(a):
    """Lowest and highest value of each 3 x 3 neighbourhood."""
    p = np.pad(a, ((1, 1), (1, 1), (0, 0)), mode="edge")
    lo = np.minimum(np.minimum(p[:-2], p[1:-1]), p[2:])
    lo = np.minimum(np.minimum(lo[:, :-2], lo[:, 1:-1]), lo[:, 2:])
    hi = np.maximum(np.maximum(p[:-2], p[1:-1]), p[2:])
    hi = np.maximum(np.maximum(hi[:, :-2], hi[:, 1:-1]), hi[:, 2:])
    return lo, hi


def _outside(a, lo, hi):
    """How far each value lies outside [lo, hi]."""
    return np.maximum(np.maximum(lo, a) - a, np.maximum(hi, a) - hi)


def _tiles(a, fn):
    h, w = a.shape[:2]
    th, tw = -(-h // TILE), -(-w // TILE)
    p = np.zeros((th * TILE, tw * TILE) + a.shape[2:], dtype=a.dtype)
    p[:h, :w] = a
    return fn(p.reshape((th, TILE, tw, TILE) + a.shape[2:]), (1, 3))


def _fit(a, h, w):
    if a.shape[:2] == (h, w):
        return a
    out = np.full((h, w, 3), 128, dtype=np.uint8)      # paper that one side lacks counts as different
    out[:min(h, a.shape[0]), :min(w, a.shape[1])] = a[:h, :w]
    if abs(a.shape[0] - h) <= 2 and a.shape[0] < h:
        out[a.shape[0]:] = out[a.shape[0] - 1]
    if abs(a.shape[1] - w) <= 2 and a.shape[1] < w:
        out[:, a.shape[1]:] = out[:, a.shape[1] - 1:a.shape[1]]
    return out


def _trim(a):
    """The page without its outermost pixels. Page sizes round differently, which leaves them half covered."""
    if min(a.shape[:2]) < 8:
        return a
    a = a.copy()
    a[0], a[-1] = a[1], a[-2]
    a[:, 0], a[:, -1] = a[:, 1], a[:, -2]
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
    return out


def _paper(a):
    """The most frequent colour of a page."""
    v = (a[::2, ::2] >> 2).astype(np.uint32).reshape(-1, 3)
    counts = np.bincount(v[:, 0] << 12 | v[:, 1] << 6 | v[:, 2], minlength=1)
    k = int(counts.argmax())
    return np.array([(k >> 12) * 4 + 2, (k >> 6 & 63) * 4 + 2, (k & 63) * 4 + 2], dtype=np.int16)


def _ink(a, paper):
    """Which pixels are not paper."""
    return np.abs(a.astype(np.int16) - paper).max(axis=2) > 24


class PageImages:
    """Compares two rasters of one page. `difference` is 0 for pages that look alike and 1 for unrelated ones."""

    def __init__(self, cand, ref, scale, bare=None):
        """`bare` holds both pages without their text, which are counted in pixels of pictures: `ink` and `ref_ink`
        on each page, `unmatched` those of the reference where the candidate has paper, `lost` those of them in
        missing regions and in solid areas."""
        h, w = max(cand.shape[0], ref.shape[0]), max(cand.shape[1], ref.shape[1])
        self.scale = scale
        self.same_size = abs(cand.shape[0] - ref.shape[0]) <= 2 and abs(cand.shape[1] - ref.shape[1]) <= 2
        a, b = _fit(cand, h, w), _fit(ref, h, w)
        if np.array_equal(a, b):
            lo, hi = _spread(_soften(b))
            self.content = self.ref_content = self.cand_content = (hi - lo).max(axis=2) > 12
            self.distance = np.zeros((h, w), dtype=np.uint8)
            self.fine = self.coarse = self.difference = 0.0
            self.blank, self.missing, self.added = False, [], []
            self.lost = self.unmatched = self.ink = self.ref_ink = 0
            return
        a, b = _soften(_trim(a)), _soften(_trim(b))
        alo, ahi = _spread(a)
        blo, bhi = _spread(b)
        d = np.maximum(_outside(a, blo, bhi), _outside(b, alo, ahi)).max(axis=2)
        self.distance = d
        ca, cb = (ahi - alo).max(axis=2) > 12, (bhi - blo).max(axis=2) > 12
        severity = np.clip((d.astype(np.float32) - 8) / 48, 0, 1)
        self.ref_content, self.cand_content = cb, ca
        self.content = ca | cb | (d > 8)
        weight = _tiles(self.content.astype(np.float32), np.sum)
        lost = _tiles(severity, np.sum)
        active = weight >= 3
        self.fine = float((lost[active] / weight[active]).mean()) if active.any() else 0.0
        self.coarse = self._coarse(a, b, active)
        self.difference = 0.6 * self.fine + 0.4 * self.coarse
        ta, tb = _tiles(ca.astype(np.float32), np.sum) >= 6, _tiles(cb.astype(np.float32), np.sum) >= 6
        differs = _tiles((d > 24).astype(np.float32), np.sum) >= 6
        self.blank = bool(tb.sum() >= 1 and ta.sum() == 0 and differs.any())
        # Flat colour that is absent counts as missing content too: a filled box has no detail inside.
        flat = _tiles((d > 24).astype(np.float32), np.mean) > 0.9
        near = min(2, max(h, w) // TILE)
        self.missing = _regions(((tb & differs) | (flat & ~ta)) & ~_dilate(ta, near), 6)
        self.added = _regions(ta & differs & ~_dilate(tb, near), 6)
        if bare is None:
            bare = (cand, ref)
        paper = _paper(bare[0])
        mine, theirs = _ink(_fit(bare[0], h, w), paper), _ink(_fit(bare[1], h, w), paper)
        self.ink, self.ref_ink = int(mine.sum()), int(theirs.sum())
        theirs &= ~mine
        self.unmatched = int(theirs.sum())
# A picture may be gone from a frame or a grid that is still there, so solid areas count wherever they are.
        area = np.zeros((h, w), dtype=bool)
        solid = [q for q in _regions(_tiles(theirs.astype(np.float32), np.mean) > 0.9, 4) if min(q[2] - q[0], q[3] - q[1]) > 1]
        for r0, c0, r1, c1 in self.missing + solid:
            area[r0 * TILE:r1 * TILE, c0 * TILE:c1 * TILE] = True
        self.lost = int((theirs & area).sum())

    @staticmethod
    def _coarse(a, b, active):
        if not active.any():
            return 0.0
        ma, mb = _tiles(a.astype(np.float32), np.mean), _tiles(b.astype(np.float32), np.mean)
        alo, ahi = _spread(ma)
        blo, bhi = _spread(mb)
        near = np.maximum(np.maximum(blo - ma, ma - bhi), np.maximum(alo - mb, mb - ahi)).clip(0).max(axis=2)
        exact = np.abs(ma - mb).max(axis=2)
        d = np.clip((0.5 * near + 0.5 * exact) / 48, 0, 1)
        return float(d[active].mean())

    def draws(self, box):
        """Whether the candidate shows anything in the box or along its outline."""
        h, w = self.distance.shape
        x0, y0, x1, y1 = (int(round(v * self.scale)) for v in box)
        return int(self.cand_content[max(0, y0 - 2):min(h, y1 + 2), max(0, x0 - 2):min(w, x1 + 2)].sum()) >= 4

    def outline(self, box):
        """(pixels with content, of these different) along the outline of a box in points, 2 pt either way.
        Content is that of the reference."""
        s, r = self.scale, 2.0
        h, w = self.distance.shape
        x0, y0, x1, y1 = (int(round(v * s)) for v in box)
        n = max(1, int(round(r * s)))
        total = bad = 0
        for (l, t, rr, bb) in ((x0 - n, y0 - n, x1 + n, y0 + n), (x0 - n, y1 - n, x1 + n, y1 + n),
                               (x0 - n, y0 + n, x0 + n, y1 - n), (x1 - n, y0 + n, x1 + n, y1 - n)):
            l, t, rr, bb = max(0, l), max(0, t), min(w, rr), min(h, bb)
            if rr <= l or bb <= t:
                continue
            c = self.ref_content[t:bb, l:rr]
            total += int(c.sum())
            bad += int((c & (self.distance[t:bb, l:rr] > 24)).sum())
        return total, bad

    def inside(self, box):
        """The same as `outline` for the whole area of the box."""
        h, w = self.distance.shape
        x0, y0, x1, y1 = (int(round(v * self.scale)) for v in box)
        c = self.ref_content[max(0, y0):min(h, y1), max(0, x0):min(w, x1)]
        d = self.distance[max(0, y0):min(h, y1), max(0, x0):min(w, x1)]
        return int(c.sum()), int((c & (d > 24)).sum())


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


def compare_png(cand, files):
    """The largest difference between the PNG files of a document and its PDF, on up to three pages."""
    worst = 0.0
    for i in spread_pages(min(cand.n, len(files)), 3):
        if max(cand.size(i)) * SCALE > 5000:
            continue
        with Image.open(files[i]) as f:
            drawn = Image.new("RGBA", f.size, (255, 255, 255, 255))
            drawn.alpha_composite(f.convert("RGBA"))
        worst = max(worst, PageImages(np.asarray(drawn)[:, :, :3], cand.raster(i, SCALE), SCALE).difference)
    return worst


def compare(cand, ref):
    """Compares two open documents. Returns a dictionary for the report and the text of both as far as it is shown."""
    out = {"pages": cand.n, "ref_pages": ref.n}
    chosen = spread_pages(max(cand.n, ref.n), IMAGE_PAGES)
    tc, tr = cand.text(range(min(cand.n, TEXT_PAGES)), chosen), ref.text(range(min(ref.n, TEXT_PAGES)), chosen)
    sc, sr = tc.pages(), tr.pages()
    none = range(0)

    both = min(cand.n, ref.n)
    pages, shapes, shape_hits = [], 0, 0
    lost = unmatched = ink = ref_ink = 0        # pixels of pictures
    pictures = {}                   # reference pages of which nothing came out -> pixels of their pictures
    for i in chosen:
        if i >= ref.n:
            _, bare = cand.mark_shown(i, page_scale(cand.size(i)), tc, sc.get(i, none))
            ink += int(_ink(bare, _paper(bare)).sum())
            pages.append({"page": i + 1, "difference": 1.0, "absent": "reference"})
            continue
        if i >= cand.n:
            _, bare = ref.mark_shown(i, page_scale(ref.size(i)), tr, sr.get(i, none))
            pictures[i] = int(_ink(bare, _paper(bare)).sum())
            ref_ink += pictures[i]
            n = sum(min(b[3] - b[1], b[4] - b[2]) >= MIN_SHAPE for b in ref.boxes(i))
            shapes += min(n, 400)
            pages.append({"page": i + 1, "difference": 1.0, "absent": "candidate"})
            continue
        scale = page_scale(ref.size(i), cand.size(i))
        a, bare_a = cand.mark_shown(i, scale, tc, sc.get(i, none))
        b, bare_b = ref.mark_shown(i, scale, tr, sr.get(i, none))
        p = PageImages(a, b, scale, (bare_a, bare_b))
        s, h = shape_places(cand.boxes(i), ref.boxes(i), p)
        shapes, shape_hits = shapes + s, shape_hits + h
        lost, unmatched, ink, ref_ink = lost + p.lost, unmatched + p.unmatched, ink + p.ink, ref_ink + p.ref_ink
        e = {"page": i + 1, "difference": round(p.difference, 4), "fine": round(p.fine, 4), "coarse": round(p.coarse, 4)}
        if not p.same_size:
            e["size"], e["ref_size"] = [round(v, 1) for v in cand.size(i)], [round(v, 1) for v in ref.size(i)]
        if p.blank:
            e["blank"] = True
            pictures[i] = int(_ink(bare_b, _paper(bare_b)).sum())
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
    out["lines"] = line_breaks(tc, tr, m)
    out["aligned"] = sum(j >= 0 for i, j in enumerate(m) if tr.shown[i]) / visible if visible else 1.0
    elements, within, gone = text_places(tc, tr, m)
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
    out["missing_regions"] = sum(len(p.get("missing", ())) for p in pages)
    # Pictures that only moved are drawn somewhere, so the output has about as many of their pixels as the reference;
    # and those that came out a little smaller miss pixels everywhere, not mainly in the missing regions.
    out["lost_pictures"] = bool(lost >= 200 and ref_ink - ink >= 0.5 * lost and lost >= 0.5 * unmatched)
    out["loose_fonts"] = sorted(cand.loose_fonts)[:20]
    out["images"] = pages
    return out, tc.seen(), tr.seen()
