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
LINE = 1.2117           # height of a line in type sizes; the baseline is about 0.95 below its top
ASCENT = 0.95
PICTURE_SLACK = 0.12    # difference of two pictures of a slide that still look alike at the size of a thumbnail
TEXT_SLACK = 2.5        # points
FINE = 8                # steps in a pixel of the saved picture when a line is looked for
REACH = 9.0             # points around the place of a line in which it is looked for
LIKENESS = 0.8          # correlation from which on a line counts as found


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


def _best_shift(fine, picture, box):
    """(correlation, steps right, steps down) by which the part `box` (x0, y0, x1, y1) of a picture looks most like `fine`,
    which has `FINE` steps to a pixel."""
    x0, y0, x1, y1 = box
    wanted = picture[y0:y1, x0:x1]
    wanted = wanted - wanted.mean()
    power = float((wanted * wanted).sum())
    reach = round(REACH * picture.shape[1] / 960 * FINE)

    def likeness(dx, dy):
        top, left = y0 * FINE - dy, x0 * FINE - dx
        part = fine[max(0, top):top + (y1 - y0) * FINE, max(0, left):left + (x1 - x0) * FINE]
        if part.shape != ((y1 - y0) * FINE, (x1 - x0) * FINE):
            return 0.0
        part = part.reshape(y1 - y0, FINE, x1 - x0, FINE).mean((1, 3))
        part = part - part.mean()
        both = (float((part * part).sum()) * power) ** 0.5
        return float((part * wanted).sum()) / both if both > 0 else 0.0

    rough = max((likeness(dx, dy), dx, dy) for dx in range(-reach, reach + 1, 4) for dy in range(-reach, reach + 1, 4))
    return max((likeness(dx, dy), dx, dy) for dx in range(rough[1] - 3, rough[1] + 4) for dy in range(rough[2] - 3, rough[2] + 4))


def line_places(pdf, picture):
    """Text of a line -> (points it stands too far right, points too far down) for the lines of 18 pt and more on the first
    page that are found in the saved picture, which PowerPoint drew with letters on whole pixels."""
    scale = picture.shape[1] / pdf.size(0)[0]
    fine = np.asarray(Image.fromarray(pdf.raster(0, scale * FINE).array()).convert("L")).astype(np.float32)
    gray = np.asarray(Image.fromarray(picture).convert("L")).astype(np.float32)
    text, out = pdf.text([0]), {}
    for a, b in text.lines:
        size = max(text.size[a:b])
        name = "".join(text.s[a:b])
        if size < 18 or b - a < 3 or name in out or max(text.y[a:b]) - min(text.y[a:b]) > 1:
            continue
        box = (max(0, int((min(text.x[a:b]) - 4) * scale)), max(0, int((text.y[a] - size) * scale - 1)),
               min(gray.shape[1], int((max(text.x[a:b]) + size) * scale + 2)), min(gray.shape[0], int((text.y[a] + size * 0.35) * scale + 2)))
        if box[2] - box[0] < 8 or box[3] - box[1] < 4:
            continue
        like, dx, dy = _best_shift(fine, gray, box)
        if like >= LIKENESS:
            out[name] = (-dx / FINE / scale, -dy / FINE / scale)
    return out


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
        places = see(lambda s: line_places(s, picture))
        for name, (x, y) in (places[0] or {}).items():
            theirs = (places[1] or {}).get(name)
            if theirs:
                out.append(office.Observation("line of slide 1, across", name[:30], 0, round(x, 1), round(theirs[0], 1), TEXT_SLACK))
                out.append(office.Observation("line of slide 1, down", name[:30], 0, round(y, 1), round(theirs[1], 1), TEXT_SLACK))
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
            ours, theirs = find(text, lambda a, b: b[0] - a[0] + ASCENT * a[1] + (LINE - ASCENT) * b[1])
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
