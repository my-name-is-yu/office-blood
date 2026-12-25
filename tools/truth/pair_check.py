"""Whether a PDF is what Office exported from an Office file as it is now. Run by find_pairs.py for each candidate, in a
process of its own with a limit on memory and time, since both files come from strangers.

    pair_check.py origin PDF          which program made it
    pair_check.py match SOURCE PDF    whether both say the same, and which sheets of a workbook were exported
"""
import collections
import datetime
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

PAGES = 120             # longer documents are left out
CALENDAR = set(("january february march april may june july august september october november december jan feb mar apr jun jul aug sep oct nov "
                "dec mon tue wed thu fri sat sun monday tuesday wednesday thursday friday saturday sunday am pm e true false div ref name "
                "value num null usd eur").split())
HEADERS = ("oddHeader", "oddFooter", "evenHeader", "evenFooter", "firstHeader", "firstFooter")


def local(e):
    return etree.QName(e).localname if isinstance(e.tag, str) else ""


def tokens(text, numbers=False):
    """Words in lower case, and every CJK character on its own. Numbers only if asked for."""
    out = []
    for w in re.findall(r"[^\W\d_]+|\d+", unicodedata.normalize("NFKC", text).lower().replace("\u00ad", "")):
        if w[0].isdigit():
            out += [w] * numbers
        elif any(map(pdfread.is_cjk, w)):
            out += w
        else:
            out.append(w)
    return out


def share(a, b):
    """The share of the items of the counter `a` that `b` has as well."""
    total = sum(a.values())
    return sum(min(n, b[k]) for k, n in a.items()) / total if total else 1.0


def pairs_of(words):
    return collections.Counter(zip(words, words[1:]))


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

def visible_text(root):
    """The text of the paragraphs, `w:` and `a:` alike, without deleted text, field codes and fallbacks."""
    out = []

    def walk(e):
        kind = local(e)
        if kind in ("Fallback", "del", "delText", "instrText", "moveFrom"):
            return
        if kind == "t":
            out.append(e.text or "")
        elif kind in ("tab", "br", "cr"):
            out.append(" ")
        elif kind == "noBreakHyphen":
            out.append("-")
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


def judge(found, shares, date):
    """Adds "ok" or "why". A file saved after the export counts if that was on the same day and its text is the same."""
    late = (found["saved"] - date).total_seconds() / 3600 if found["saved"] and date else None
    worst = min(shares)
    found["hours_late"] = late and round(late, 2)
    if worst < 0.96:
        found["why"] = "text"
    elif late is None and worst < 0.985:
        found["why"] = "no date"
    elif late is not None and late > 0.25 and (late > 24 or worst < 0.99):
        found["why"] = "edited later"
    else:
        found["ok"] = True
    return found


def match(path, document):
    package = source.Package(path)
    date = pdf_date(document.get_metadata_dict().get("CreationDate"))
    found = {"ok": False, "saved": saved(package), "pages": len(document)}
    if len(document) > PAGES:
        return dict(found, why="pages")
    text = pdf_text(document)
    names = package.names
    if "word/document.xml" in names:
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
    elif "xl/workbook.xml" in names:
        return _workbook(package, text, found, date)
    else:
        return dict(found, why="format")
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

def _workbook(package, text, found, date):
    """Excel exports the selected sheets, mostly the one on top. Which ones they were shows in the words that only one sheet has."""
    strings = package.tree("xl/sharedStrings.xml")
    shared = ["".join(t.text or "" for t in si.iter() if local(t) == "t" and not any(local(p) == "rPh" for p in t.iterancestors()))
              for si in strings] if strings is not None else []
    known = ["page of sheet"]
    related = package.rels("xl/workbook.xml")
    sheets, sheet_words = [], {}
    for place, e in enumerate(e for e in package.tree("xl/workbook.xml").iter() if local(e) == "sheet"):
        part = related.get(e.get(source.R_ID), ("", "", True))[1]
        root = package.tree(part) if part else None
        known.append(e.get("name", ""))
        if root is not None:
            words, more = _sheet_text(package, part, root, shared)
            known += more
            if e.get("state", "visible") == "visible":
                sheets.append((place, collections.Counter(tokens("\n".join(words), True))))
                sheet_words[place] = words
    drawn = collections.Counter(tokens(text, True))
    full = [s for s in sheets if s[1] or len(sheets) == 1]
    if not full or len(drawn) < 8:
        return dict(found, why="little text")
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
    need = sum((w for _, w in chosen), collections.Counter())
    there = share(need, drawn)
    if not chosen or unclear and there < 0.95:
        return dict(found, why="which sheets")
    # Words of the sheets that seem not to be there would show that they are.
    vocabulary = set(tokens(" ".join(known + [w for p, _ in chosen for w in sheet_words[p]]))) | CALENDAR
    drawn_words = tokens(text)
    # Cells cut words off, so the start of a word is enough.
    ours = sum(t in vocabulary or any(v.startswith(t) for v in vocabulary) for t in drawn_words) / max(1, len(drawn_words))
    picked = {p for p, _ in chosen}
    found.update(recall=round(there, 4), precision=round(ours, 4),
                 hidden_sheets=[p for p, _ in sheets if p not in picked] if picked != {p for p, _ in full} else [])
    # The names of pivot tables, slicers and number formats are in no part that is read here.
    return judge(found, (min(1.0, ours + 0.03), 1 if there > 0.6 else 0), date)


def _sheet_text(package, part, root, shared):
    """The texts and small whole numbers in the cells (larger ones are shown with separators), and the words of headers, shapes and charts."""
    cells, more = [], []
    for e in root.iter():
        kind = local(e)
        if kind == "c":
            value = next((v.text for v in e if local(v) == "v"), None) or ""
            if e.get("t") == "s":
                cells += shared[int(value):int(value) + 1] if value.isdigit() else []
            elif e.get("t") in ("str", "inlineStr"):
                cells.append(" ".join(e.itertext()))
            elif re.fullmatch(r"\d{1,3}", value):
                cells.append(value)
        elif kind in HEADERS:
            more.append(re.sub(r'&"[^"]*"|&\d+|&\w', " ", e.text or ""))
    for kind, target, _ in package.rels(part).values():
        if kind == "drawing":
            drawing = package.tree(target)
            more += drawing.itertext() if drawing is not None else ()
            for kind2, target2, _ in package.rels(target).values():
                chart = package.tree(target2) if kind2 == "chart" else None
                more += chart.itertext() if chart is not None else ()
    return cells, more


def main():
    sys.setrecursionlimit(20000)
    if sys.argv[1] == "origin":
        out = origin(pypdfium2.PdfDocument(sys.argv[2]))
    else:
        out = match(sys.argv[2], pypdfium2.PdfDocument(sys.argv[3]))
        out["saved"] = out["saved"] and out["saved"].isoformat()
    print(json.dumps(out))


if __name__ == "__main__":
    main()
