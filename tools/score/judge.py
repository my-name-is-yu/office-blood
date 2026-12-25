"""The acceptance criteria of SCOPE.md applied to file records, and the tables made of them."""
import json
import os
import statistics

import thumbnail
from sets import FORMATS

PNG_DIFFERS = 0.2      # page image difference between the PNG and the PDF of one page that cannot be antialiasing
WORSE = 0.05            # page image difference above the baseline that counts as clearly worse
# Median seconds per file measured for LibreOffice 24.2.7 in SCOPE.md, used when no measured baseline is given.
SCOPE_SPEED = {"docx": (0.32, 0.06), "pptx": (0.35, 0.15), "xlsx": (0.26, 0.14)}

with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "features.json"), encoding="utf-8") as f:
    _known = json.load(f)
FEATURES, INFORMATION = _known["features"], set(_known["information"])


def honesty(record, engine):
    """Reasons to disbelieve a clean report: a feature the program does not claim to draw, without a warning, or
    text or whole pages that are gone."""
    report = record.get("report")
    if report is None:
        if engine == "office-blood" and record["outcome"] == "ok":
            return ["no report"]
        report = {}
    kinds = set(report.get("kinds", ()))
    out = []
    for name in record.get("features", ()):
        f = FEATURES.get(name)
        if f and not f.get(engine, False) and not kinds & set(f["kinds"]):
            out.append("silent " + name)
    if report.get("clean", True):
        # What the reference shows on the first slide and PowerPoint does not is no loss.
        confirmed = thumbnail.confirms(record)
        t = record.get("text")
        if t and t["recall"] < 0.9:
            out.append("silent text loss")
        c = record.get("compare")
        if t and t.get("numbers", 1.0) < 0.9:
            out.append("silent loss of numbers")
        # Against the reference as well, which has labels and results that the source only implies. Tracked changes
        # are text that the reference shows and SCOPE.md does not want.
        elif c and c.get("there", c.get("aligned", 1.0)) < 0.8 and not (confirmed and c["ref_pages"] == 1) and not record.get("tracked") and "silent text loss" not in out:
            out.append("silent text loss")
        if c and (c.get("blank_pages_later", 0) if confirmed else c["blank_pages"]) and not _pages_as_saved(record):
            out.append("silent blank page")
        if c and c.get("lost_pictures_later" if confirmed else "lost_pictures"):
            out.append("silent loss of pictures")
        if (c or record).get("loose_fonts"):
            out.append("silent font not embedded")
        if bad_png(record):
            out.append("silent PNG unlike the PDF")
    return out


def _pages_as_saved(record):
    """Whether all the pages that are gone are pages at the end that the reference has too many: Word stored the page count of
    the output in the file and not that of the reference, and no text of the source is missing."""
    c, t = record["compare"], record.get("text")
    absent = sum(p.get("absent") == "candidate" for p in c.get("images", ()))
    return (c["pages"] == record.get("saved_pages") != c["ref_pages"] and c["blank_pages"] <= absent
            and t is not None and t.get("source_recall", t["recall"]) >= 0.98)


def bad_png(record):
    """Whether PNG output is absent, short of pages or looks different from the PDF."""
    p = record.get("png")
    return p is not None and (p["outcome"] != "ok" or p["pages"] != p["expected"] or p["difference"] > PNG_DIFFERS)


def hopeless(record):
    """Whether there was nothing to convert: not an Office file, or one so damaged that neither the scorer nor
    the program that made the references could open it, and that was refused."""
    return bool(record.get("foreign") or (record.get("source_error") and not record["has_ref"] and record["outcome"] == "error"))


def stable(record):
    """The verdict on item 1."""
    return not ({record["outcome"], (record.get("png") or {}).get("outcome")} & {"crash", "timeout"}) and (record.get("rss") or 0) <= 1024


def items(record, engine, baseline=None):
    """The verdict on each per-file item: True, False or None when it cannot be judged."""
    made = record["outcome"] == "ok" and not record.get("unreadable")
    out = {"stable": stable(record)}
    if hopeless(record):
        return {**out, "clean": None, "pages": None, "lines": None, "places": None, "image": None, "text": None}
    report = record.get("report")
    out["clean"] = made and (bool(report.get("clean")) if report else engine != "office-blood") and not honesty(record, engine)
    c = record.get("compare")
    if not record["has_ref"]:
        out.update(pages=None, lines=None, places=None, image=None)
    elif not made or not c:
        out.update(pages=False, lines=False, places=False, image=False if baseline else None)
    else:
        out["pages"] = c["pages"] == c["ref_pages"]
        out["lines"] = c["lines"]["f1"] >= 0.98
        out["places"] = c["within"] >= 0.95
        b = baseline.get("compare") if baseline else None
        out["image"] = None if not baseline else (True if not b else c["difference"] <= b["difference"] + WORSE)
    t = record.get("text")
    out["text"] = made and bool(t) and t["recall"] >= 0.98 and t["bad_share"] <= 0.01 and t["extra"] <= 0.2 and t.get("numbers", 1.0) >= 0.9
    return out


def difference(record):
    """The page image difference, 1 for a file without output, None without a reference."""
    if not record["has_ref"] or hopeless(record):
        return None
    c = record.get("compare")
    return c["difference"] if c else 1.0


def severity(record, verdict):
    """How bad a file looks, for the list of the worst."""
    if record["outcome"] in ("crash", "timeout"):
        return 10.0
    if hopeless(record):
        return 0.0
    if record["outcome"] != "ok" or record.get("unreadable"):
        return 9.0
    s, c, t = 0.0, record.get("compare"), record.get("text")
    if c:
        s += 2 * c["difference"] + (1 - c["within"]) + (1 - c["lines"]["f1"]) + 0.5 * (c["pages"] != c["ref_pages"])
        s += min(1.0, 0.5 * c["blank_pages"]) + min(0.5, 0.1 * c["missing_regions"])
    if t:
        s += 2 * (1 - t["recall"])
    return s + 0.3 * (verdict["clean"] is False)


def reasons(record, engine):
    if record["outcome"] != "ok":
        first = (record.get("error") or record.get("stderr") or "").strip().splitlines()
        return [record["outcome"] + (": " + first[-1][:100] if first else "")]
    if record.get("unreadable"):
        return ["the PDF cannot be opened"]
    out, c, t = [], record.get("compare"), record.get("text")
    if c:
        if c["pages"] != c["ref_pages"]:
            out.append("%d pages, not %d" % (c["pages"], c["ref_pages"]))
        if c["blank_pages"]:
            out.append("%d blank or absent" % c["blank_pages"])
        if c["lines"]["f1"] < 0.98:
            out.append("lines %.2f" % c["lines"]["f1"])
        if c["within"] < 0.95:
            out.append("places %.2f" % c["within"])
        if c["difference"] > 0.05:
            out.append("image %.2f" % c["difference"])
        if c["missing_regions"]:
            out.append("%d missing regions" % c["missing_regions"])
    if t and t["recall"] < 0.98:
        out.append("text %.2f" % t["recall"])
    if t and t.get("numbers", 1.0) < 0.9:
        out.append("numbers %.2f" % t["numbers"])
    if c and c.get("hidden_text", 0) > 0.02:
        out.append("hidden text %.2f" % c["hidden_text"])
    if t and t["extra"] > 0.2:
        out.append("strange text %.2f" % t["extra"])
    if t and t["bad_share"] > 0.01:
        out.append("text without Unicode %.2f" % t["bad_share"])
    out += honesty(record, engine)
    kinds = (record.get("report") or {}).get("kinds")
    if kinds:
        out.append("warns " + ",".join(kinds[:4]))
    if record.get("tracked"):
        out.append("(tracked changes)")
    return out


def share(values):
    known = [v for v in values if v is not None]
    return (sum(known) / len(known), len(known)) if known else (None, 0)


def median(values):
    known = [v for v in values if v is not None]
    return statistics.median(known) if known else None


def aggregate(records, engine, base=None, size=None, speed=None):
    """The summary of a run: for each format the measured values and verdicts by item. Holds no file names."""
    out = {"engine": engine, "formats": {}, "baseline": bool(base)}
    for ext in FORMATS:
        rs = [r for r in records if r["ext"] == ext]
        if not rs:
            continue
        vs = [items(r, engine, (base or {}).get(r["id"]) if base else None) for r in rs]
        real = [r for r in rs if not hopeless(r)]
        diffs = [difference(r) for r in rs]
        both = [(difference(r), difference(base[r["id"]])) for r in rs if base and r["id"] in base]
        both = [x for x in both if None not in x]
        d = {"files": len(rs), "foreign": len(rs) - len(real), "without_reference": sum(not r["has_ref"] for r in real)}
        for k in ("ok", "error", "crash", "timeout"):
            d[k] = sum(r["outcome"] == k for r in rs)
        d["errors_on_office_files"] = sum(r["outcome"] == "error" for r in real)
        d["over_memory"] = sum((r.get("rss") or 0) > 1024 for r in rs)
        d["unstable"] = sum(not v["stable"] for v in vs)
        for k in ("clean", "pages", "lines", "places", "text"):
            d[k], d[k + "_n"] = share([v[k] for v in vs])
        d["warned"] = share([bool(r.get("report")) and not r["report"].get("clean", True) for r in real if r["outcome"] == "ok"])[0]
        d["dishonest"] = sum(bool(honesty(r, engine)) for r in real if r["outcome"] == "ok" and not r.get("unreadable"))
        d["difference_median"] = median(diffs)
        known = [v for v in diffs if v is not None]
        d["difference_mean"] = sum(known) / len(known) if known else None
        d["blank_files"] = sum(1 for r in real if r.get("compare") and r["compare"]["blank_pages"])
        d["region_files"] = sum(1 for r in real if r.get("compare") and r["compare"]["missing_regions"])
        d["line_f1_mean"] = share([r["compare"]["lines"]["f1"] if r.get("compare") else 0.0 for r in real if r["has_ref"]])[0]
        d["within_mean"] = share([r["compare"]["within"] if r.get("compare") else 0.0 for r in real if r["has_ref"]])[0]
        if base:
            d["base_difference_median"], d["own_difference_median"] = median([y for _, y in both]), median([x for x, _ in both])
            d["without_baseline"] = sum(r["id"] not in base for r in real if r["has_ref"])
            d["worse"], d["worse_n"] = share([None if v["image"] is None else not v["image"] for v in vs])
        d["wall_median"] = median([r["wall"] for r in rs if r["outcome"] == "ok"])
        d["rss_median"] = median([r["rss"] for r in real if r["outcome"] != "error"])
        d["bad_png"] = sum(bad_png(r) for r in real)
        d["rss_max"] = max([r["rss"] or 0 for r in rs]) or None
        if speed and ext in speed:
            d["speed"] = speed[ext]
        out["formats"][ext] = d
    out["size"] = size
    return out


def rows(summary):
    """(number, title, criterion, {format: (shown, passed or None)}) for each acceptance item."""
    f = summary["formats"]
    pct = lambda v: "-" if v is None else "%.1f%%" % (100 * v)
    num = lambda v, s="%.3f": "-" if v is None else s % v

    def row(n, title, criterion, fn):
        return (n, title, criterion, {e: fn(e, d) for e, d in f.items()})

    def least(key, bar):
        return lambda e, d: (pct(d[key]), None if d[key] is None else d[key] >= bar)

    def image(e, d):
        a, b = d["difference_median"], d.get("base_difference_median")
        if a is None:
            return "-", None
        if b is None:
            return num(a), None
        a, lacking = d["own_difference_median"], d["without_baseline"]
        text = "%s vs %s, %s worse" % (num(a), num(b), pct(d["worse"]))
        return (text + ", %d without baseline" % lacking, None) if lacking else (text, a <= b and (d["worse"] or 0) <= 0.10)

    def one(e, d):
        s = d.get("speed")
        if s and s.get("one"):
            b = s.get("base_one") or SCOPE_SPEED[e][0]
            return "%.3fs vs %.3fs" % (s["one"], b), s["one"] <= b / 10
        return ("(%.3fs, shared cpu)" % d["wall_median"], None) if d["wall_median"] is not None else ("-", None)

    def batch(e, d):
        s = d.get("speed")
        if s and s.get("batch"):
            b = s.get("base_batch") or SCOPE_SPEED[e][1]
            return "%.3fs vs %.3fs" % (s["batch"], b), s["batch"] <= b / 2
        return "-", None

    size = summary.get("size")
    return [
        row(1, "Crashes, hangs, limits", "0", lambda e, d: (str(d["unstable"]), d["unstable"] == 0)),
        row(2, "Without warnings, honestly", ">=90%", least("clean", 0.90)),
        row(3, "Page count", ">=95%", least("pages", 0.95)),
        row(4, "Files with line breaks >=98%", ">=90%", least("lines", 0.90)),
        row(5, "Files with places >=95%", ">=90%", least("places", 0.90)),
        row(6, "Page image difference", "<= baseline", image),
        row(7, "Text matches the source", ">=98%", least("text", 0.98)),
        row(8, "One process per file", "<=1/10", one),
        row(9, "Batch, per file", "<=1/2", batch),
        row(10, "Peak memory, median", "<=100MB", lambda e, d: (num(d["rss_median"], "%.0fMB"), None if d["rss_median"] is None else d["rss_median"] <= 100)),
        row(11, "Executable size", "<=20MB", lambda e, d: ("-", None) if size is None else ("%.1fMB" % (size / 1e6), size <= 20e6)),
    ]


def table(summary):
    f = summary["formats"]
    if not f:
        return "no files"
    exts = list(f)
    lines = [[" #", "Item", "Criterion"] + exts]
    for n, title, criterion, cells in rows(summary):
        lines.append(["%2d" % n, title, criterion] + [
            shown + ("" if ok is None else "  ok" if ok else "  FAIL") for shown, ok in (cells[e] for e in exts)])
    extra = [("files", "files"), ("not convertible (must be refused)", "foreign"), ("without reference", "without_reference"),
             ("converted", "ok"), ("refused Office files", "errors_on_office_files"), ("crashed", "crash"), ("timed out", "timeout"),
             ("reports disbelieved", "dishonest"), ("with blank pages", "blank_files"), ("with missing regions", "region_files"),
             ("PNG unlike the PDF", "bad_png")]
    for title, key in extra:
        lines.append(["", title, ""] + [str(f[e][key]) for e in exts])
    lines.append(["", "mean line agreement", ""] + ["-" if f[e]["line_f1_mean"] is None else "%.3f" % f[e]["line_f1_mean"] for e in exts])
    lines.append(["", "mean share of places", ""] + ["-" if f[e]["within_mean"] is None else "%.3f" % f[e]["within_mean"] for e in exts])
    lines.append(["", "mean image difference", ""] + ["-" if f[e]["difference_mean"] is None else "%.3f" % f[e]["difference_mean"] for e in exts])
    widths = [max(len(l[i]) for l in lines) for i in range(len(lines[0]))]
    return "\n".join("  ".join(c.ljust(w) for c, w in zip(l, widths)).rstrip() for l in lines)
