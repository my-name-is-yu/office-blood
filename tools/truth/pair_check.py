"""Whether a PDF is what Office exported from an Office file as it is now. Run by find_pairs.py for each candidate, in a
process of its own with a limit on memory and time, since both files come from strangers.

    pair_check.py origin PDF          which program made it
    pair_check.py match SOURCE PDF    whether both say the same, and which sheets of a workbook were exported
"""
import bisect
import collections
import datetime
import functools
import hashlib
import itertools
import json
import os
import re
import sys
import unicodedata

import pypdfium2
from lxml import etree

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "score"))

import pdfread  # noqa: E402
import source  # noqa: E402

LONG_SIDES = (595.3, 756, 792, 841.9, 1008, 1031.8, 1190.6, 1224, 1683.8)      # of common papers, in points
PAGES = 120             # longer documents are left out
CALENDAR = set(("january february march april may june july august september october november december jan feb mar apr jun jul aug sep oct nov "
                "dec mon tue wed thu fri sat sun monday tuesday wednesday thursday friday saturday sunday am pm e true false div ref name "
                "value num null usd eur").split())
FORMULA = "\ue000"      # stands before a formula, whose parts a PDF holds in another order
HEADERS = ("oddHeader", "oddFooter", "evenHeader", "evenFooter", "firstHeader", "firstFooter")


def local(e):
    return etree.QName(e).localname if isinstance(e.tag, str) else ""


def tokens(text, numbers=False):
    """Words in lower case, and every CJK character on its own. Numbers only if asked for."""
    out = []
    for w in re.findall(r"[^\W\d_]+|\d+", unicodedata.normalize("NFKC", text).lower().replace("\u00ad", "")):
        if w[0].isdigit():
            out += [w] * numbers
            continue
        for cjk, some in itertools.groupby(w, pdfread.is_cjk):
            out += some if cjk else ["".join(some)]
    return out


def share(a, b):
    """The share of the items of the counter `a` that `b` has as well."""
    total = sum(a.values())
    return sum(min(n, b[k]) for k, n in a.items()) / total if total else 1.0


def marks(text):
    """The 128 smallest hashes of the groups of four words in a text. What two texts share of them is about what the texts share."""
    words = tokens(text, True)
    groups = {" ".join(words[i:i + 4]) for i in range(max(1, len(words) - 3))}
    return sorted(int(hashlib.md5(g.encode()).hexdigest()[:12], 16) for g in groups)[:128]


def pairs_of(words):
    return collections.Counter(zip(words, words[1:]))


def lost_lines(body, text):
    """How many paragraphs of five words or more are not in the text of the PDF: most neighbours in them are nowhere neighbours there."""
    drawn = set(pairs_of(tokens(text, True)))
    lines = (list(pairs_of(tokens(line, True))) for line in body.splitlines() if FORMULA not in line)
    return sum(len(line) >= 4 and sum(p in drawn for p in line) < 0.4 * len(line) for line in lines)


def new_contents(body, text):
    """Whether the PDF has a table of contents that the file does not hold: Word can fill it in when it opens the file."""
    entries = ["".join(tokens(" ".join(t), True)) for t in re.findall(r"^\s*(.{3,}?)\s*(?:\.\s?){6,}\s*(\d+)\s*$", text, re.M)]
    said = "".join(tokens(body, True))
    return len(entries) >= 3 and sum(e not in said for e in entries) > 0.7 * len(entries)


# ---- the PDF

def pdf_date(text):
    m = re.match(r"D:(\d{4})(\d\d)(\d\d)(\d\d)?(\d\d)?(\d\d)?([+\-Z])?(\d\d)?'?(\d\d)?", text or "")
    if not m:
        return None
    sign = {"+": -1, "-": 1}.get(m[7], 0)
    try:
        at = datetime.datetime(*(int(m[i] or 0) for i in range(1, 6)), min(59, int(m[6] or 0)))
    except ValueError:
        return None
    return at + sign * datetime.timedelta(hours=int(m[8] or 0), minutes=int(m[9] or 0))


def origin(document):
    """{"class", "ext"}: `office` for Windows, `mac` for Quartz, `acrobat` for PDFMaker, `print` for the PDF printer of Windows, which does
    not tell the program, None for everything else."""
    info = document.get_metadata_dict()
    creator, producer = info.get("Creator", ""), info.get("Producer", "")
    both = (creator + " " + producer).lower()
    ext = next((e for word, e in (("word", "docx"), ("excel", "xlsx"), ("powerpoint", "pptx")) if word in both), None)
    kind = None
    if "quartz" in both:
        kind = "mac"
    elif "pdfmaker" in both:
        kind = "acrobat"
    elif "microsoft: print to pdf" in both:
        return {"class": "print", "ext": None, "creator": creator[:80], "producer": producer[:80]}
    elif re.match(r"\W*microsoft", producer, re.I):
        kind = "office"
    return {"class": kind if ext else None, "ext": ext, "creator": creator[:80], "producer": producer[:80]}


def pdf_text(document):
    text = "\n".join(page.get_textpage().get_text_range() for page in document)
    text = text.replace("\ufffe", "").replace("\x02", "")
    return re.sub(r"-\r?\n(?=[a-z])", "", text)


# ---- the source

def hidden(e):
    """Whether a run or a shape is hidden."""
    if local(e) == "r":
        return any(local(v) == "vanish" and v.get(v.tag.replace(local(v), "val")) not in ("0", "false") for p in e if local(p) == "rPr" for v in p)
    return len(e) > 0 and local(e[0]).startswith("nv") and any(local(c) == "cNvPr" and c.get("hidden") in ("1", "true") for c in e[0])


def visible_text(root):
    """The text of the paragraphs, `w:` and `a:` alike, without deleted text, field codes and fallbacks."""
    out = []

    def walk(e):
        kind = local(e)
        if kind in ("Fallback", "del", "delText", "instrText", "moveFrom") or hidden(e):
            return
        if kind == "t":
            out.append(e.text or "")
        elif kind in ("tab", "br", "cr"):
            out.append(" ")
        elif kind == "noBreakHyphen":
            out.append("-")
        elif kind == "oMath":
            out.append(FORMULA)
        for c in e:
            walk(c)
        if kind == "p":
            out.append("\n")
    if root is not None:
        walk(root)
    return "".join(out)


def saved(package):
    """When the file was saved last, or None."""
    root = package.tree("docProps/core.xml")
    text = next((e.text for e in root if local(e) == "modified"), None) if root is not None else None
    m = re.match(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d", text or "")
    return datetime.datetime.fromisoformat(m[0]) if m else None


def packed(package):
    """When another program than Office wrote the package, or None: Office gives all parts the date 1980-01-01. In the time of its place."""
    last = max((i.date_time for i in package.zip.infolist()), default=(1980,))
    try:
        return datetime.datetime(*last) if last[0] > 1980 else None
    except ValueError:
        return None


def judge(found, shares, date):
    """Adds "ok" or "why". A file saved up to an hour after the export counts if its text is the same."""
    late = (found["saved"] - date).total_seconds() / 3600 if found["saved"] and date else None
    worst = min(shares)
    found["hours_late"] = late and round(late, 2)
    if worst < 0.96:
        found["why"] = "text"
    elif late is None and worst < 0.985:
        found["why"] = "no date"
    elif late is not None and late > 0.25 and (late > 1 or worst < 0.99):
        found["why"] = "edited later"
    else:
        found["ok"] = True
    return found


def unrelated(package, document):
    """Whether most words of the first pages are nowhere in the package: a quick answer for the many files that only lie beside each other."""
    drawn = set(tokens(" ".join(page.get_textpage().get_text_range() for page, _ in zip(document, range(3)))))
    parts = (package.data(n) for n in package.names if re.match(r"(word|ppt/slides|ppt/slidelayouts|ppt/slidemasters|xl|xl/worksheets|xl/charts|xl/drawings)/[\w-]+\.xml$", n))
    text = re.sub(r"</(\w+:)?(p|si|c|f|v)>|<(\w+:)?(tab|br|cr)\b", " <", " ".join((p or b"").decode("utf-8", "replace") for p in parts))
    there = set(tokens(re.sub(r"<[^>]*>", "", text)))
    ordered = sorted(there) + ["\U0010ffff"]
    known = sum(ordered[bisect.bisect_left(ordered, w)].startswith(w) for w in drawn)
    return len(drawn) > 20 and known < 0.5 * len(drawn)


def markup(package, text):
    """Whether Word exported comments or deleted text as well: it then makes the page smaller to have room for them."""
    remarks = []
    for name, kind in (("word/comments.xml", "comment"), ("word/document.xml", "del")):
        root = package.tree(name)
        if root is not None:
            remarks += [" ".join(t.text or "" for t in e.iter() if local(t) in ("t", "delText")) for e in root.iter() if local(e) == kind]
    wanted = [r for r in remarks if len(tokens(r, True)) >= 3]
    # Deleted words often stay in the text elsewhere, so that only most of them together tell.
    return bool(wanted) and len(wanted) - gone(wanted, text) > 0.6 * len(wanted)


def same_paper(package, document):
    """Whether every page of the PDF has the size of a section of the document, turned or not."""
    twips = [(int(float(e.get(w % "w", 0))), int(float(e.get(w % "h", 0)))) for e in package.tree("word/document.xml").iter() if local(e) == "pgSz"
             for w in ["{%s}%%s" % etree.QName(e).namespace]]
    sizes = [sorted((w / 20, h / 20)) for w, h in twips if w and h]
    return not sizes or all(any(abs(w - a) < 3 and abs(h - b) < 3 for a, b in sizes) for w, h in (sorted(page.get_size()) for page in document))


def gone(remarks, text):
    drawn = set(pairs_of(tokens(text, True)))
    return sum(sum(p in drawn for p in pairs_of(tokens(r, True))) < 0.8 * len(pairs_of(tokens(r, True))) for r in remarks)


def match(path, document):
    package = source.Package(path)
    date = pdf_date(document.get_metadata_dict().get("CreationDate"))
    found = {"ok": False, "saved": saved(package), "pages": len(document)}
    late = packed(package)
    if late and date and late - date > datetime.timedelta(hours=26):
        return dict(found, why="packed again later")
    if len(document) > PAGES:
        return dict(found, why="pages")
    if not any(n in package.names for n in ("word/document.xml", "ppt/presentation.xml", "xl/workbook.xml")):
        return dict(found, why="format")
    if unrelated(package, document):
        return dict(found, why="text")
    text = pdf_text(document)
    names = package.names
    if "word/document.xml" in names:
        if markup(package, text):
            return dict(found, why="markup")
        if not same_paper(package, document):
            return dict(found, why="page size")
        body = visible_text(package.tree("word/document.xml"))
        around = [visible_text(package.tree(n)) for n in names if re.match(r"word/(header|footer|footnotes|endnotes|comments|charts/chart|diagrams/data)\w*\.xml$", n)]
        numbering = package.tree("word/numbering.xml")
        if numbering is not None:
            around += [v for e in numbering.iter() if local(e) == "lvlText" for v in e.attrib.values()]
        around.append("i ii iii iv v vi vii viii ix x " + " ".join("abcdefghijklmnopqrstuvwxyz"))
    elif "ppt/presentation.xml" in names:
        body, around, same = _slides(package, document)
        if not same:
            return dict(found, why="slides")
    else:
        return _workbook(package, document, text, found, date)
    words, other, drawn = tokens(body), set(tokens(" ".join(around))), tokens(text)
    if len(words) < 15:
        return dict(found, why="little text")
    there = share(collections.Counter(words), collections.Counter(drawn))
    in_order = share(pairs_of(words), pairs_of(drawn))
    known = other.union(words)
    ours = sum(t in known for t in drawn) / max(1, len(drawn))
    # Headers repeat on every page, so the amount of text is compared without their words.
    a, b = (sum(t not in other for t in side) for side in (words, drawn))
    found.update(recall=round(there, 4), order=round(in_order, 4), precision=round(ours, 4))
    if in_order <= 0.8 or min(a, b) <= 0.93 * max(1, a, b):
        return dict(found, why="text")
    # A title, a date or an amount is often all that a new version changes.
    figures = [collections.Counter(filter(str.isdigit, unicodedata.normalize("NFKC", side))) for side in (body, text)]
    found["numbers"] = round(share(*figures), 4)
    if found["numbers"] < 0.97 and sum((figures[0] - figures[1]).values()) > 2:
        return dict(found, why="numbers")
    if new_contents(body, text):
        return dict(found, why="contents")
    lost = lost_lines(body, text)
    if lost:
        return dict(found, why="lines", lost=lost)
    return judge(found, (there, ours), date)


def _slides(package, document):
    """The text of the slides, that of what lies behind them, and whether the PDF has a page of the same shape for each."""
    main = package.tree("ppt/presentation.xml")
    related = package.rels("ppt/presentation.xml")
    body, around, count = [], [], 0
    for e in main.iter():
        if local(e) != "sldId":
            continue
        part = related.get(e.get(source.R_ID), ("", "", True))[1]
        slide = package.tree(part) if part else None
        if slide is None or slide.get("show") in ("0", "false"):
            continue
        count += 1
        body.append(visible_text(slide))
        for kind, target, _ in package.rels(part).values():
            if re.search("slideLayout|chart|diagram", kind) and target.endswith(".xml"):
                root = package.tree(target)
                around += root.itertext() if root is not None else ()
    around += [visible_text(package.tree(n)) for n in package.names if re.match(r"ppt/slidemasters/\w+\.xml$", n)]
    size = next(e for e in main.iter() if local(e) == "sldSz")
    shape = int(size.get("cx")) / int(size.get("cy"))
    w, h = document[0].get_size()
    return "\n".join(body), around, count == len(document) and abs(shape - w / h) <= 0.02 * shape


# ---- workbooks

def cell_sizes(package, root, shared):
    """How many characters of the texts and numbers of a sheet have which size of type."""
    styles = package.tree("xl/styles.xml")
    if styles is None:
        return collections.Counter()
    parts = {local(e): list(e) for e in styles}
    sizes = [next((float(v.get("val")) for v in font if local(v) == "sz"), 11.0) for font in parts.get("fonts", ())]
    of_style = [int(x.get("fontId", "0")) for x in parts.get("cellXfs", ())]
    out = collections.Counter()
    for cell in root.iter():
        value = local(cell) == "c" and next(("".join(v.itertext()) for v in cell if local(v) in ("v", "is")), None)
        style = int(cell.get("s", "0")) if value else 0
        if value and style < len(of_style) and of_style[style] < len(sizes):
            text = shared[int(value)] if cell.get("t") == "s" and value.isdigit() and int(value) < len(shared) else value
            out[sizes[of_style[style]]] += min(len(text), 12)
    return out


def as_set_up(package, root, shared, drawn, least, enlarged):
    """Whether the type of a sheet has the size in the PDF that its page setup asks for. Who chooses "fit to a page" while printing and does
    not save leaves another one in the file. `drawn` counts the characters of each size in
    the PDF, and `least` is the share of them that one sheet has at least. Excel now and then makes the page larger instead of the type smaller."""
    if any(local(e) == "pageSetUpPr" and e.get("fitToPage") in ("1", "true") for e in root.iter()):
        return True
    scale = next((int(e.get("scale", "100")) for e in root.iter() if local(e) == "pageSetup"), 100) / 100
    sizes = cell_sizes(package, root, shared)
    total = sum(sizes.values())
    if total < 60 or not drawn:
        return True
    if scale < 0.96 and enlarged:
        scale = 1
    common = [size * scale for size, n in sizes.items() if n >= 0.3 * total]
    return not common or any(n >= least * sum(drawn.values()) and abs(at - size) <= 0.05 * size for at, n in drawn.items() for size in common)


def drawn_sizes(path):
    text = pdfread.Document(path).text()
    return collections.Counter(round(float(s), 1) for s in text.size)


def date_styles(package):
    """The cell styles that show dates and times, or nothing at all."""
    root = package.tree("xl/styles.xml")
    if root is None:
        return set()
    codes = {e.get("numFmtId"): re.sub(r'"[^"]*"|\\.|\[[^\]hms]*\]', "", e.get("formatCode", "")) for e in root.iter() if local(e) == "numFmt"}
    styles = next((list(e) for e in root if local(e) == "cellXfs"), [])

    def is_date(number):
        code = codes.get(number)
        return re.search("[ymdhs]", code, re.I) or code.startswith(";") if code is not None else number in ("14 15 16 17 18 19 20 21 22 45 46 47").split()
    return {str(i) for i, x in enumerate(styles) if is_date(x.get("numFmtId", "0"))}


def visible_fractions(root, dates):
    """The numbers with a fraction in the cells that show numbers and are not hidden."""
    hidden_columns = [(int(e.get("min")), int(e.get("max"))) for e in root.iter() if local(e) == "col" and e.get("hidden") in ("1", "true")]
    out = []
    for row in root.iter():
        if local(row) != "row" or row.get("hidden") in ("1", "true"):
            continue
        for cell in row:
            value = next((v.text for v in cell if local(v) == "v"), None) or ""
            if cell.get("s", "0") in dates or cell.get("t", "n") != "n" or not re.fullmatch(r"-?\d+\.\d+(E-?\d+)?", value):
                continue
            column = functools.reduce(lambda n, c: n * 26 + ord(c) - 64, re.sub("[^A-Z]", "", cell.get("r", "")), 0)
            if not any(a <= column <= b for a, b in hidden_columns):
                out.append(float(value))
    return out


def shown_values(values, text):
    """The share of the fractions among the values of cells that the PDF shows, to as many digits as it does, or None if there are few.
    It is nearly always 1; other versions often differ in nothing else."""
    values = {v for v in values if v != int(v) and 0.001 <= abs(v) < 1e9}
    drawn = []
    for word in set(re.findall(r"\d[\d.,']*", text.replace("\u00a0", ""))):
        for grouping, point in ((",'", "."), (".'", ",")):
            whole, _, rest = re.sub("[%s]" % grouping, "", word.rstrip(".,'")).partition(point)
            if whole.isdigit() and (rest.isdigit() or not rest):
                drawn.append((float(whole + "." + (rest or "0")), 0.51 * 10 ** -len(rest)))
    drawn.sort()
    places = [d[0] for d in drawn]

    def shown(v):
        near = drawn[bisect.bisect_left(places, v - 0.51):bisect.bisect_right(places, v + 0.51)]
        return any(abs(v - at) <= slack <= 0.2 * v for at, slack in near)
    return sum(any(shown(abs(v) * k) for k in (1, 100, 1e-3, 1e-6)) for v in values) / len(values) if len(values) >= 5 else None


def _workbook(package, document, text, found, date):
    """Excel exports the selected sheets, mostly the one on top. Which ones they were shows in the words that only one sheet has."""
    strings = package.tree("xl/sharedStrings.xml")
    shared = ["".join(t.text or "" for t in si.iter() if local(t) == "t" and not any(local(p) == "rPh" for p in t.iterancestors()))
              for si in strings] if strings is not None else []
    known = ["page of sheet"]
    related = package.rels("xl/workbook.xml")
    sheets, sheet_words, with_drawing, numbers, roots, dates = [], {}, {}, {}, {}, date_styles(package)
    for place, e in enumerate(e for e in package.tree("xl/workbook.xml").iter() if local(e) == "sheet"):
        part = related.get(e.get(source.R_ID), ("", "", True))[1]
        root = package.tree(part) if part else None
        known.append(e.get("name", ""))
        if root is not None:
            words, drawings, more = _sheet_text(package, part, root, shared)
            known += more
            if e.get("state", "visible") == "visible":
                sheets.append((place, collections.Counter(tokens("\n".join(words + drawings), True))))
                sheet_words[place] = words + drawings
                roots[place] = root
                numbers[place] = visible_fractions(root, dates)
                with_drawing[place] = any(kind == "drawing" for kind, _, _ in package.rels(part).values())
    drawn = collections.Counter(tokens(text, True))
    full = [s for s in sheets if s[1] or len(sheets) == 1]
    if not full or len(drawn) < 8:
        return dict(found, why="little text")
    if len(sheets) > 1 and any(not words and with_drawing[place] for place, words in sheets):
        return dict(found, why="which sheets")      # one with nothing but charts or pictures
    chosen, unclear = [], False
    for place, words in full:
        others = set().union(*(w for p, w in full if p != place))
        own = [w for w in words if w not in others]
        if len(own) < 2:
            unclear = unclear or len(full) > 1
            own = words
        there = sum(w in drawn for w in own) / max(1, len(own))
        unclear = unclear or 0.25 < there < 0.5
        if there >= 0.5:
            chosen.append((place, words))
    fractions = shown_values([v for place, _ in chosen for v in numbers[place]], text)
    if fractions is not None and fractions < 0.8 and "##" not in text:
        return dict(found, why="values", values=round(fractions, 3))
    sizes = drawn_sizes(sys.argv[3])
    enlarged = not any(abs(max(document[0].get_size()) - side) < 3 for side in LONG_SIDES)
    if not all(as_set_up(package, roots[place], shared, sizes, 0.1 if len(chosen) == 1 else 0.03, enlarged) for place, _ in chosen):
        return dict(found, why="page setup")
    need = sum((w for _, w in chosen), collections.Counter())
    there = share(need, drawn)
    if not chosen or unclear and there < 0.95:
        return dict(found, why="which sheets")
    # Words of the sheets that seem not to be there would show that they are.
    vocabulary = set(tokens(" ".join(known + [w for p, _ in chosen for w in sheet_words[p]]))) | CALENDAR
    drawn_words = tokens(text)
    # Cells cut words off, so the start of a word is enough.
    ordered = sorted(vocabulary) + ["\U0010ffff"]
    ours = sum(ordered[bisect.bisect_left(ordered, t)].startswith(t) for t in drawn_words) / max(1, len(drawn_words))
    picked = {p for p, _ in chosen}
    found.update(recall=round(there, 4), precision=round(ours, 4),
                 hidden_sheets=[p for p, _ in sheets if p not in picked] if picked != {p for p, _ in full} else [])
    # The names of pivot tables, slicers and number formats are in no part that is read here.
    return judge(found, (min(1.0, ours + 0.03), 1 if there > 0.6 else 0), date)


def _sheet_text(package, part, root, shared):
    """The texts and small whole numbers in the cells (larger ones are shown with separators), the texts of shapes, and the words of headers
    and charts."""
    cells, drawings, more = [], [], []
    for e in root.iter():
        kind = local(e)
        if kind == "c":
            value = next((v.text for v in e if local(v) == "v"), None) or ""
            if e.get("t") == "s":
                cells += shared[int(value):int(value) + 1] if value.isdigit() else []
            elif e.get("t") in ("str", "inlineStr"):
                cells.append(value or " ".join(t.text or "" for t in e.iter() if local(t) == "t"))
            elif re.fullmatch(r"\d{1,3}", value):
                cells.append(value)
        elif kind in HEADERS:
            more.append(re.sub(r'&"[^"]*"|&\d+|&\w', " ", e.text or ""))
    for kind, target, _ in package.rels(part).values():
        if kind == "drawing":
            drawing = package.tree(target)
            drawings += visible_text(drawing).splitlines()
            for kind2, target2, _ in package.rels(target).values():
                chart = package.tree(target2) if kind2 == "chart" else None
                more += chart.itertext() if chart is not None else ()
    return cells, drawings, more


def main():
    sys.setrecursionlimit(20000)
    if sys.argv[1] == "origin":
        out = origin(pypdfium2.PdfDocument(sys.argv[2]))
    else:
        out = match(sys.argv[2], pypdfium2.PdfDocument(sys.argv[3]))
        out["saved"] = out["saved"] and out["saved"].isoformat()
        if out["ok"]:
            out["marks"] = marks(pdf_text(pypdfium2.PdfDocument(sys.argv[3])))
    print(json.dumps(out))


if __name__ == "__main__":
    main()
