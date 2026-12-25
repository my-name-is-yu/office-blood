"""Why a file fails: where the first line differs, what kinds of elements are out of place and by how much, and whether they
all moved or grew alike. `explain` describes one comparison; `classes` turns a record into the names of its failure classes."""
import collections

import numpy as np

OFF = 2.0               # points, the tolerance of the measure for places
ALIKE = 0.8             # share of the elements out of place that have to agree on a common movement
SAMPLE = 40             # characters of a line that are shown


# ---- one comparison ------------------------------------------------------------------------------------

def explain(cand, ref, m, ends, starts, shapes):
    """`m` maps the characters of Text `ref` to those of Text `cand`, `ends` are the disputed line ends (kind, index in the
    reference or -1, index in the candidate or -1), `starts` the compared characters of the reference, and `shapes` the boxes that
    did not agree: (page, kind, box, the candidate's box most like it or None)."""
    out = {}
    first = _first_line(cand, ref, m, ends)
    if first:
        out["line"] = first
    words = _words(cand, ref, m, starts)
    if words:
        out["words"] = words
    for kind in ("image", "path"):
        some = [s for s in shapes if s[1] == kind]
        if some:
            out[kind + "s"] = _shapes(some)
    return out


def _line_of(t, k):
    lo, hi = 0, len(t.lines)
    while hi - lo > 1:
        mid = (lo + hi) // 2
        lo, hi = (mid, hi) if t.lines[mid][0] <= k else (lo, mid)
    return t.lines[lo]


def _show(t, a, b):
    s = "".join(" " + t.s[k] if t.word[k] and k > a else t.s[k] for k in range(a, b))
    return s if len(s) <= 2 * SAMPLE else s[:SAMPLE] + " ... " + s[-SAMPLE:]


def _first_line(cand, ref, m, ends):
    """The first line, in the order of the reference, whose end is disputed. `how` says what the output does with it: `absent`,
    `earlier` or `later` for a line that ends before or after that of the reference, `split` and `joined` for pieces on one
    baseline. `width` is the width of the text that both lines share, as a multiple of that in the reference."""
    disputed = [(i, j, kind) for kind, i, j in ends if i >= 0]
    if not disputed:
        return {"how": "added", "count": len(ends)} if ends else None
    i, j, kind = min(disputed)
    a, b = _line_of(ref, i)
    out = {"page": ref.page[i] + 1, "ref": _show(ref, a, b), "count": len(ends)}
    if j < 0:
        return {**out, "how": "absent"}
    c, d = _line_of(cand, j)
    out["cand"] = _show(cand, c, d)
    if kind == "missing":
        follows = b < len(ref.s) and m[b] == j + 1
        same = follows and cand.page[j] == cand.page[j + 1] and ref.page[i] == ref.page[b] and abs(ref.y[b] - ref.y[i]) < 0.3 * ref.size[i]
        out["how"] = "joined" if same else "later"
    else:
        same = j + 1 < len(cand.s) and i + 1 < b and m[i + 1] >= 0 and cand.page[m[i + 1]] == cand.page[j] \
            and abs(cand.y[m[i + 1]] - cand.y[j]) < 0.3 * cand.size[j]
        out["how"] = "split" if same else "earlier"
    # From the first to the last character that the two lines have in common.
    both = [k for k in range(a, b) if c <= m[k] < d]
    if len(both) > 5:
        p, q = both[0], both[-1]
        theirs, own = ref.x[q] - ref.x[p], cand.x[m[q]] - cand.x[m[p]]
        if theirs > 20 and own > 0:
            out["width"] = round(own / theirs, 4)
    return out


def _movement(at, by):
    """What moves the points `at` (N x 2) by `by`, as far as most of them agree: {"shift": [x, y]} or {"scale": [x, y],
    "shift": [x, y]}, the shift then being that of the origin; {} when they do not agree."""
    if len(at) < 3:
        return {}
    middle = np.median(by, axis=0)
    if (np.abs(by - middle).max(axis=1) <= 1.0).mean() >= ALIKE:
        return {"shift": [round(float(v), 1) for v in middle]}
    scale, shift, left = [], [], np.zeros(len(at), dtype=bool)
    for axis in (0, 1):
        x, y = at[:, axis], by[:, axis]
        slope, base = _line(x, y)
        left |= np.abs(y - slope * x - base) > 1.0
        scale.append(round(1 + slope, 4))
        shift.append(round(base, 1))
    if (~left).mean() >= ALIKE and len(at) >= 5:
        return {"scale": scale, "shift": shift}
    return {}


def _line(x, y):
    """(slope, value at 0) of a line through most of the points."""
    keep = np.ones(len(x), dtype=bool)
    slope, base = 0.0, float(np.median(y))
    for _ in range(4):
        if keep.sum() < 3 or np.ptp(x[keep]) < 20:
            break
        slope, base = (float(v) for v in np.polyfit(x[keep], y[keep], 1))
        off = np.abs(y - slope * x - base)
        keep = off <= max(0.5, float(np.median(off)))
    return slope, base


def _words(cand, ref, m, starts):
    at, by, order, size = [], [], [], []
    absent = other_page = 0
    pages = collections.Counter()
    for i in starts:
        j = m[i]
        if j < 0:
            absent += 1
        elif cand.page[j] != ref.page[i]:
            other_page += 1
            pages[cand.page[j] - ref.page[i]] += 1
        else:
            dx, dy, k = cand.x[j] - ref.x[i], cand.y[j] - ref.y[i], cand.size[j] / ref.size[i]
            if not 0.8 <= k <= 1.25:
                size.append(k)
            if abs(dx) > OFF or abs(dy) > OFF:
                at.append((ref.x[i], ref.y[i]))
                by.append((dx, dy))
                order.append(i)
    if not (absent or other_page or by or size):
        return None
    out = {"of": len(starts), "absent": absent, "other_page": other_page, "moved": len(by)}
    if pages:
        out["pages"] = pages.most_common(1)[0][0]
    if size:
        out["resized"], out["size"] = len(size), round(float(np.median(size)), 3)
    if by:
        at, by = np.array(at), np.array(by)
        out["x"], out["y"] = int((np.abs(by[:, 0]) > OFF).sum()), int((np.abs(by[:, 1]) > OFF).sum())
        out["by"] = [round(float(v), 1) for v in np.median(by, axis=0)]
        out.update(_movement(at, by))
        k = min(range(len(order)), key=order.__getitem__)
        a, b = _line_of(ref, order[k])
        out["first"] = {"page": ref.page[order[k]] + 1, "at": [round(float(v), 1) for v in at[k]], "by": [round(float(v), 1) for v in by[k]],
                        "text": _show(ref, order[k], b)[:SAMPLE]}
    return out


def _shapes(some):
    out = {"absent": sum(s[3] is None for s in some), "off": sum(s[3] is not None for s in some)}
    page, _, box, _ = some[0]
    out["first"] = {"page": page + 1, "box": [round(v, 1) for v in box]}
    known = [(s[2], s[3]) for s in some if s[3] is not None]
    if known:
        a, b = np.array([k[0] for k in known]), np.array([k[1] for k in known])
        d = b - a
        grown = np.stack([d[:, 2] - d[:, 0], d[:, 3] - d[:, 1]], axis=1)
        out["moved"] = int((np.abs(grown).max(axis=1) <= OFF).sum())
        out["by"] = [round(float(v), 1) for v in np.median(d[:, :2], axis=0)]
        out["grown"] = [round(float(v), 1) for v in np.median(grown, axis=0)]
        out.update(_movement(a[:, :2], d[:, :2]))
    return out


# ---- classes -------------------------------------------------------------------------------------------

def classes(record):
    """The failure classes of a record, the most telling first."""
    if record["outcome"] != "ok":
        return ["no output: " + record["outcome"]]
    if record.get("unreadable"):
        return ["the PDF cannot be opened"]
    c = record.get("compare")
    if not c:
        return []
    why, out = c.get("why") or {}, []
    if c["pages"] != c["ref_pages"]:
        out.append("pages: more" if c["pages"] > c["ref_pages"] else "pages: fewer")
    if any("size" in p for p in c.get("images", ())):
        out.append("pages: another size")
    line = why.get("line")
    if line and c["lines"]["f1"] < 0.98:
        width = line.get("width")
        text = "" if width is None or line["how"] not in ("earlier", "later") else \
            ", text wider" if width > 1.003 else ", text narrower" if width < 0.997 else ", same text width"
        out.append("lines: " + line["how"] + text)
    if c["within"] < 0.95:
        out += _place_classes(why)
    return out


def _place_classes(why):
    out = []
    w = why.get("words")
    if w:
        parts = {"words: absent": w["absent"], "words: on another page": w["other_page"], "words: another size": w.get("resized", 0)}
        out += [k for k, v in parts.items() if v > 0.05 * w["of"]]
        if w["moved"] > 0.05 * w["of"]:
            out.append("words: " + _moved(w))
    for kind in ("images", "paths"):
        s = why.get(kind)
        if s:
            if s["absent"]:
                out.append(kind + ": absent")
            if s["off"]:
                out.append(kind + ": " + (_moved(s) if 2 * s["moved"] >= s["off"] else "another size"))
    return out


def _moved(w):
    x, y = (abs(v) > OFF for v in w["by"])
    along = "x and y" if x and y else "x" if x else "y" if y else "scattered"
    if "scale" in w:
        sx, sy = (abs(v - 1) > 0.002 for v in w["scale"])
        return "scaled in " + ("x and y" if sx and sy else "x" if sx else "y")
    return ("all moved alike in " if "shift" in w else "moved in ") + along if along != "scattered" else "scattered"


def describe(record):
    """Lines that say what is known about a failure."""
    c = record.get("compare")
    if not c:
        return []
    why, out = c.get("why") or {}, []
    if c["pages"] != c["ref_pages"]:
        out.append("pages      %d, not %d (%+d)" % (c["pages"], c["ref_pages"], c["pages"] - c["ref_pages"]))
    line = why.get("line")
    if line:
        width = "  width x%.3f" % line["width"] if "width" in line else ""
        out.append("line       %s%s%s, %d line ends differ" % (line["how"], ", page %d" % line["page"] if "page" in line else "", width, line["count"]))
        out += ["  %s  %s" % (k, line[k]) for k in ("ref", "cand") if k in line]
    w = why.get("words")
    if w:
        out.append("words      of %d: %d absent, %d on another page%s, %d moved (x %d, y %d)%s" % (
            w["of"], w["absent"], w["other_page"], " (%+d)" % w["pages"] if "pages" in w else "", w["moved"], w.get("x", 0), w.get("y", 0),
            ", %d resized x%.2f" % (w["resized"], w["size"]) if "size" in w else ""))
        out += _movement_lines(w)
        if "first" in w:
            f = w["first"]
            out.append("  first    page %d at %.1f, %.1f by %+.1f, %+.1f  %s" % (f["page"], *f["at"], *f["by"], f["text"]))
    for kind in ("images", "paths"):
        s = why.get(kind)
        if s:
            out.append("%-10s %d absent, %d off, of these %d only moved; first on page %d at %s" % (
                kind, s["absent"], s["off"], s.get("moved", 0), s["first"]["page"], ", ".join("%.1f" % v for v in s["first"]["box"])))
            out += _movement_lines(s)
    return out


def _movement_lines(w):
    if "scale" in w:
        return ["  common   scale %.4f, %.4f and shift %+.1f, %+.1f" % (*w["scale"], *w["shift"])]
    if "shift" in w:
        return ["  common   shift %+.1f, %+.1f" % tuple(w["shift"])]
    if "by" in w:
        return ["  median   %+.1f, %+.1f%s" % (*w["by"], "  grown %+.1f, %+.1f" % tuple(w["grown"]) if "grown" in w else "")]
    return []


def table(records, exts):
    """The classes with the number of files of each format, the number of files for which it is the most telling one, and some of
    their files, the most frequent first."""
    found, first = collections.defaultdict(list), collections.Counter()
    for r in records:
        names = classes(r)
        first.update(names[:1])
        for name in names:
            found[name].append(r)
    if not found:
        return "no class of failure"
    out = ["%-44s %s %6s   examples" % ("class (a file can be in several)", " ".join("%5s" % e for e in exts), "first")]
    for name, rs in sorted(found.items(), key=lambda kv: (-len(kv[1]), kv[0])):
        counts = collections.Counter(r["ext"] for r in rs)
        out.append("%-44s %s %6d   %s" % (name, " ".join("%5d" % counts[e] for e in exts), first[name], " ".join(r["id"] for r in rs[:4])))
    return "\n".join(out)
