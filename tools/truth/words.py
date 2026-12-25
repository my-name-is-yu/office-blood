"""What Word saved about its pages: where they start, how many there are, and the page numbers in fields."""
import bisect
import os
import re
import subprocess

import metrics
import office
import pdfread
import source

q = source.q
SKIP = {q(n) for n in ("w:del", "w:moveFrom", "w:rPrChange", "w:pPrChange", "w:sectPrChange", "w:instrText", "w:delText", "w:rt",
                       "w:sdtPr", "w:object", "w:pict", "w:drawing", "w:pPr", "w:rPr", "mc:Fallback")}
SCAN = os.path.join(office.REPO, "out", "emf_scan")
PREVIEW_SLACK = 1.0     # points; the previews have letters on whole pixels of 0.75 pt
LEAST_ALIGNED = 0.6     # share of the body text that must be found in a PDF before its page starts say anything


class Body:
    """The text of the body in the order of the file, without text boxes. `text` is a `pdfread.Text` whose lines are the
    paragraphs, `starts` the characters that Word put first on a page, `marks` bookmark names with their characters,
    `references` (name, page) of the page numbers that PAGEREF fields saved, `forced` the characters after a page break
    that the document asks for."""

    def __init__(self, root):
        self.text = pdfread.Text()
        self.starts, self.marks, self.references, self.forced = [], {}, [], set()
        self.fields, self.row = [], None
        body = root.find(q("w:body"))
        if body is not None:
            self._walk(body)

    def _walk(self, e):
        t = self.text
        for c in e:
            if not isinstance(c.tag, str) or c.tag in SKIP:
                continue
            if c.tag == q("w:p"):
                start = len(t.s)
                self._walk(c)
                if len(t.s) > start:
                    t.lines.append((start, len(t.s)))
            elif c.tag == q("w:lastRenderedPageBreak"):
                # A row that goes on to the next page has a mark in each of its cells.
                row = next(c.iterancestors(q("w:tr")), None)
                if (not self.starts or self.starts[-1] != len(t.s)) and (row is None or row is not self.row):
                    self.starts.append(len(t.s))
                self.row = row
            elif c.tag == q("w:br") and c.get(q("w:type")) == "page":
                self.forced.add(len(t.s))
            elif c.tag == q("w:bookmarkStart"):
                self.marks[c.get(q("w:name"))] = len(t.s)
            elif c.tag == q("w:fldChar"):
                self._field(c.get(q("w:fldCharType")))
            elif c.tag == q("w:r"):
                for i in c.iter(q("w:instrText")):
                    if self.fields:
                        self.fields[-1][0] += i.text or ""
                pr = c.find(q("w:rPr"))
                if pr is None or not source.on(pr.find(q("w:vanish"))):
                    self._walk(c)
            elif c.tag == q("w:t"):
                if self.fields and self.fields[-1][1]:
                    self.fields[-1][2] += c.text or ""
                for ch in pdfread.fold_text(c.text or ""):
                    t.s.append(ch)
                    t.page.append(0)
                    t.x.append(0)
                    t.y.append(len(t.s))
            else:
                self._walk(c)

    def _field(self, kind):
        if kind == "begin":
            self.fields.append(["", False, ""])
        elif kind == "separate" and self.fields:
            self.fields[-1][1] = True
        elif kind == "end" and self.fields:
            code, _, result = self.fields.pop()
            m = re.match(r"\s*PAGEREF\s+(\S+)", code)
            if m and result.strip().isdigit():
                self.references.append((m[1], int(result)))


def in_order(pages):
    """The indices of a longest run of `pages`, with gaps, that never goes back. The rest are characters that were matched
    with the same words on another page."""
    ends, last, before = [], [], [-1] * len(pages)
    for i, p in enumerate(pages):
        k = bisect.bisect_right(ends, p)
        before[i] = last[k - 1] if k else -1
        ends[k:k + 1], last[k:k + 1] = [p], [i]
    out, i = [], last[-1] if last else -1
    while i >= 0:
        out.append(i)
        i = before[i]
    return out[::-1]


class Pages:
    """Where the characters of a body are in one PDF."""

    def __init__(self, body, pdf):
        self.count = pdf.n
        self.text = pdf.text()
        self.at = metrics.align(body.text, self.text)
        found = sum(j >= 0 for j in self.at)
        self.known = found >= LEAST_ALIGNED * max(1, len(self.at))
        found = [i for i, j in enumerate(self.at) if j >= 0]
        self.found = [found[k] for k in in_order([self.text.page[self.at[i]] for i in found])]
        self.starts = []        # the characters of the body that come first on a page
        last = 0
        for i in self.found:
            p = self.text.page[self.at[i]]
            if p > last:
                self.starts.append(i)
                last = p

    def page(self, i):
        """The page, from 0, of the first character at or after `i` that was found."""
        k = bisect.bisect_left(self.found, i)
        return self.text.page[self.at[self.found[k]]] if k < len(self.found) else None

    def lines_off(self, i):
        """How many lines of the body are between character `i`, first on a page in Word, and the nearest start of a page here:
        positive when more fits on this page than Word puts there. 0 when a page starts with `i`. None if unknown."""
        if not self.known or not self.starts:
            return None
        k = bisect.bisect_left(self.found, i)
        if k >= len(self.found):
            return None
        i = self.found[k]
        s = min(self.starts, key=lambda s: abs(s - i))
        a, b = min(s, i), max(s, i)
        lines = {(self.text.page[j], round(self.text.y[j])) for j in self.at[a:b] if j >= 0}
        return len(lines) if s > i else -len(lines)


def preview(file):
    """The text of the first page in the metafile that Word saved of it, and the width and height of the picture that
    its places are for. None without a preview."""
    data = file.package.data("docProps/thumbnail.emf")
    if not data:
        return None
    stem = file.pdf[:-4] + "-preview"
    try:
        with open(stem + ".emf", "wb") as f:
            f.write(data)
        run = subprocess.run([SCAN, stem + ".pdf", stem + ".emf"], capture_output=True, text=True, timeout=60)
        pdf = office.read_pdf(stem + ".pdf") if run.returncode == 0 else None
        if pdf is None:
            return None
        text = pdf.text([0])
        pdf.close()
        return text, *map(float, run.stderr.splitlines()[0].split("|")[1:3])
    except (OSError, IndexError, ValueError, subprocess.TimeoutExpired):
        return None
    finally:
        for p in (stem + ".emf", stem + ".pdf"):
            if os.path.exists(p):
                os.remove(p)


def _offsets(text, page, right, down):
    """First character of each line of `text` -> (points right, points down) at which `page` has it. The same words may
    stand in several lines: the nearest ones are taken."""
    string, whole, out = text.string(), page.string(), {}
    at = metrics.align(text, page)
    for a, b in text.lines:
        x, y = text.x[a] * right, text.y[a] * down
        wanted = string[a:min(b, a + 12)]
        found = [m.start() for m in re.finditer("(?=%s)" % re.escape(wanted), whole)] if len(string) == len(text.s) and len(whole) == len(page.s) else []
        found = found or [at[a]] * (at[a] >= 0)
        if found:
            j = min(found, key=lambda j: abs(page.x[j] - x) + abs(page.y[j] - y))
            out[a] = page.x[j] - x, page.y[j] - y
    return out


def preview_lines(file):
    """Where the lines of the first page start, against the preview that Word saved."""
    found = preview(file)
    if found is None or not found[0].s:
        return []
    text, width, height = found
    places = []
    for path in (file.pdf, file.reference):
        pdf = office.read_pdf(path)
        if pdf is None:
            places.append({})
            continue
        places.append(_offsets(text, pdf.text([0]), pdf.size(0)[0] / width, pdf.size(0)[1] / height))
        pdf.close()
    out = []
    for a, b in text.lines:
        # What is no text here, such as WordArt that Word saved as text, says nothing about places.
        if a not in places[0] and a not in places[1]:
            continue
        for k, way in enumerate(("across", "down")):
            ours, theirs = (round(p[a][k], 2) if a in p else None for p in places)
            out.append(office.Observation("line of page 1, " + way, "".join(text.s[a:b])[:30], 0, ours, theirs, PREVIEW_SLACK))
    return out


def observe(file):
    """The observations of a file, and the texts at which its pages start."""
    main = next((t for k, t, ext in file.package.rels("").values() if k == "officeDocument" and not ext), "word/document.xml")
    root = file.package.tree(main)
    if root is None:
        return []
    body = Body(root)
    sides = []
    for path in (file.pdf, file.reference):
        pdf = office.read_pdf(path)
        sides.append(Pages(body, pdf) if pdf else None)
        if pdf:
            pdf.close()
    if not any(sides):
        return []
    out = []
    see = lambda f: [f(p) if p else None for p in sides]
    pages = int(file.app.get("Pages") or 0)
    string = body.text.string()
    out += preview_lines(file)
    # More marks than pages: the marks stand at columns too, or the count is older than the marks.
    if 0 < pages <= len(body.starts):
        return out
    if pages:
        out.append(office.Observation("pages" if pages > 1 else "one page", "", pages, *see(lambda p: p.count)))
    starts = [i for i in body.starts if 0 < i < len(string) and i not in body.forced]
    for i in starts:
        place = "%s | %s" % (string[max(0, i - 20):i], string[i:i + 20])
        out.append(office.Observation("page start", place, 0, *see(lambda p: p.lines_off(i))))
    if starts:
        out.append(office.Observation("starts of all pages", "", True, *see(lambda p: all(p.lines_off(i) == 0 for i in starts))))
    seen = set()
    for name, page in body.references:
        if name in body.marks and (name, page) not in seen:
            seen.add((name, page))
            out.append(office.Observation("page of a heading", name, page,
                                          *see(lambda p: (p.page(body.marks[name]) or 0) + 1 if p.known else None)))
    return out
