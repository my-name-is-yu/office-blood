"""What PowerPoint saved about its slides: the picture of the first one, and the heights of boxes and table rows that it
fitted to their text."""
import io
import re

import numpy as np
from PIL import Image

import metrics
import office
import pdfread
from source import on, q

EMU = 12700
LINE = 1.2              # height of a line in type sizes; the baseline is 1.0 below its top
PICTURE_SLACK = 0.12    # difference of two pictures of a slide that still look alike at the size of a thumbnail
TEXT_SLACK = 2.5        # points


def thumbnail(file):
    """The saved picture of the first slide as an array, or None. PowerPoint shows the first slide even if it is hidden."""
    data = file.package.data("docProps/thumbnail.jpeg")
    if not data:
        return None
    try:
        return np.asarray(Image.open(io.BytesIO(data)).convert("RGB"))
    except OSError:
        return None


def slides(file):
    """The slides in the order of the show: (part, tree, whether hidden)."""
    rels, tree = file.package.rels("ppt/presentation.xml"), file.package.tree("ppt/presentation.xml")
    out = []
    for e in tree.iter(q("p:sldId")) if tree is not None else ():
        rel = rels.get(e.get(q("r:id")))
        slide = file.package.tree(rel[1]) if rel else None
        if slide is not None:
            out.append((rel[1], slide, slide.get("show") in ("0", "false")))
    return out


def picture_difference(pdf, picture):
    """How far the first page is from a picture of it: 0 alike, 1 unrelated."""
    scale = picture.shape[1] / pdf.size(0)[0]
    drawn = Image.fromarray(pdf.raster(0, scale * 4).array()).resize((picture.shape[1], picture.shape[0]), Image.LANCZOS)
    return round(metrics.PageImages(np.asarray(drawn), picture, scale).difference, 3)


class SlideText:
    """The lines of one page of a PDF, to find the text of a shape by its characters."""

    def __init__(self, pdf, page):
        self.text = pdf.text([page]) if page < pdf.n else pdfread.Text()
        self.string = self.text.string()

    def find(self, wanted):
        """The baselines (y, size) of the first and the last character of a text that stands on the page once, or None."""
        t = self.text
        # Cut into lines, a text is still in one piece unless something stands beside it.
        if not wanted or len(self.string) != len(t.s) or self.string.count(wanted) != 1:
            return None
        a = self.string.index(wanted)
        b = a + len(wanted) - 1
        return (t.y[a], t.size[a]), (t.y[b], t.size[b])


def shape_text(body):
    return "".join(pdfread.fold_text(t.text or "") for p in body.iter(q("a:p")) for t in p.iter(q("a:t")))


def _inset(pr, name, usual):
    return int(pr.get(name, usual)) / EMU


def _box(sp):
    """(top, height) of a shape that PowerPoint fitted to its text, without the insets, or None. Shapes in groups, turned
    ones and those with empty paragraphs at either end are left out: the page does not tell how high these are."""
    body, xfrm = sp.find(q("p:txBody")), sp.find(q("p:spPr") + "/" + q("a:xfrm"))
    if body is None or xfrm is None or sp.getparent().tag != q("p:spTree") or xfrm.get("rot"):
        return None
    pr = body.find(q("a:bodyPr"))
    if pr is None or pr.find(q("a:spAutoFit")) is None or pr.get("vert", "horz") != "horz" or pr.get("rot", "0") != "0":
        return None
    paragraphs = body.findall(q("a:p"))
    if any(next(p.iter(q("a:t")), None) is None for p in (paragraphs[0], paragraphs[-1])):
        return None
    top, bottom = _inset(pr, "tIns", 45720), _inset(pr, "bIns", 45720)
    return int(xfrm.find(q("a:off")).get("y")) / EMU + top, int(xfrm.find(q("a:ext")).get("cy")) / EMU - top - bottom


def _table(frame):
    """(text, points from the top of the table to that of its row) for the cells whose text is at the top."""
    out, top = [], 0
    for row in frame.iter(q("a:tr")):
        for cell in row.findall(q("a:tc")):
            pr, text = cell.find(q("a:tcPr")), shape_text(cell)
            if text and (pr is None or pr.get("anchor", "t") == "t" and not pr.get("vert") and not pr.get("marT")):
                out.append((text, top / EMU))
        top += int(row.get("h"))
    return out


def observe(file):
    """The observations of a file."""
    sides = [office.read_pdf(p) for p in (file.pdf, file.reference)]
    out, shown = [], slides(file)
    see = lambda f: [f(s) if s else None for s in sides]
    picture = thumbnail(file)
    if picture is not None and shown and not shown[0][2]:
        out.append(office.Observation("picture of slide 1", "", 0, *see(lambda s: picture_difference(s, picture)), PICTURE_SLACK))
    page = 0
    for part, tree, hidden in shown:
        if hidden:
            continue
        texts = [SlideText(s, page) if s else None for s in sides]
        page += 1
        find = lambda wanted, f: [None if t is None or (at := t.find(wanted)) is None else round(f(*at), 2) for t in texts]
        number = re.search(r"\d+", part)[0]
        for sp in tree.iter(q("p:sp")):
            box = _box(sp)
            if box is None:
                continue
            text = shape_text(sp.find(q("p:txBody")))
            place = "slide %s: %s" % (number, text[:30])
            # What the lines take, from the top of the first to the bottom of the last.
            ours, theirs = find(text, lambda a, b: b[0] - a[0] + a[1] + (LINE - 1) * b[1])
            if ours is not None:
                out.append(office.Observation("height of a box", place, round(box[1], 2), ours, theirs, TEXT_SLACK))
        for frame in tree.iter(q("p:graphicFrame")):
            tops = []
            for text, top in _table(frame):
                y = find(text, lambda a, b: a[0] - a[1])
                if y[0] is not None:
                    tops.append((text, top, y))
            if len(tops) < 2 or tops[0][1] == tops[-1][1]:
                continue
            (first, top, y), (last, end, z) = tops[0], tops[-1]
            ours, theirs = (None if a is None or b is None else round(b - a, 2) for a, b in zip(y, z))
            out.append(office.Observation("height of table rows", "slide %s: %s to %s" % (number, first[:30], last[:30]), round(end - top, 2), ours, theirs, TEXT_SLACK))
    for s in sides:
        if s:
            s.close()
    return out


def montage(files, path, columns=2):
    """Writes a picture with the saved picture, our page and LibreOffice's side by side for each file."""
    w, h = 384, 288
    rows = -(-len(files) // columns)
    sheet = Image.new("RGB", (columns * (3 * w + 12), rows * (h + 6)), (90, 90, 90))
    for k, f in enumerate(files):
        x, y = k % columns * (3 * w + 12), k // columns * (h + 6)
        views = [thumbnail(f)]
        for p in (f.pdf, f.reference):
            pdf = office.read_pdf(p)
            views.append(pdf.raster(0, 2 * w / pdf.size(0)[0]).array() if pdf else None)
            if pdf:
                pdf.close()
        for n, v in enumerate(views):
            if v is not None:
                view = Image.fromarray(v)
                view = view.resize((w, round(view.height * w / view.width)), Image.LANCZOS)
                sheet.paste(view.crop((0, 0, w, min(h, view.height))), (x + n * w + 2 * n, y))
    sheet.save(path)
