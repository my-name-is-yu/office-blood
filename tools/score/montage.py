"""Side-by-side pictures of a candidate and a reference."""
import os

import numpy as np
from PIL import Image, ImageDraw

import metrics
import pdfread
from raster import TILE

GAP = 12
WIDTH = 760             # of one page


def _pages(text, n):
    a, _, b = text.partition("-")
    return [i for i in range(int(a) - 1, int(b or a)) if 0 <= i < n]


def make(cand_path, ref_path, stem, pages, record):
    """Writes `stem`-p<N>.png for the pages asked for, or for the three worst. Returns the paths."""
    cand = pdfread.Document(cand_path) if os.path.isfile(cand_path) and not record.get("unreadable") else None
    ref = pdfread.Document(ref_path) if ref_path else None
    n = max(cand.n if cand else 0, ref.n if ref else 0)
    if n == 0:
        return []
    if pages:
        wanted = _pages(pages, n)
    else:
        known = sorted((record.get("compare") or {}).get("images", ()), key=lambda p: -p["difference"])
        wanted = sorted(p["page"] - 1 for p in known[:3]) or list(range(min(3, n)))
    os.makedirs(os.path.dirname(stem), exist_ok=True)
    out = []
    for i in wanted:
        scale = metrics.page_scale(*(d.size(i) for d in (ref, cand) if d and i < d.n))
        a = cand.raster(i, scale).array() if cand and i < cand.n else None
        b = ref.raster(i, scale).array() if ref and i < ref.n else None
        note = "page %d" % (i + 1)
        panels = [("candidate", a), ("reference", b)]
        if a is not None and b is not None:
            p = metrics.PageImages(a, b, scale)
            note += "  difference %.3f (fine %.3f, coarse %.3f)" % (p.difference, p.fine, p.coarse)
            panels.append(("difference", _heat(p, b)))
        path = "%s-p%d.png" % (stem, i + 1)
        _join(panels, "%s  %s" % (record["name"].split("/")[-1], note)).save(path, compress_level=3)
        out.append(path)
    return out


def _heat(p, ref):
    """The reference in pale grey, differences in red and boxes round missing (blue) and added (green) regions."""
    h, w = p.shape
    grey = np.full((h, w), 255, dtype=np.float32)
    g = ref.mean(axis=2)[:h, :w]
    grey[:g.shape[0], :g.shape[1]] = 200 + g * (55 / 255)
    k = np.zeros((h, w), dtype=np.float32)
    dh, dw = p.distance.shape
    k[p.top:p.top + dh, p.left:p.left + dw] = np.clip((p.distance.astype(np.float32) - 8) / 48, 0, 1)
    a = np.stack([grey * (1 - k) + 220 * k, grey * (1 - k), grey * (1 - k)], axis=2).astype(np.uint8)
    img = Image.fromarray(a)
    d, t = ImageDraw.Draw(img), TILE
    for regions, colour in ((p.missing, (0, 60, 230)), (p.added, (0, 150, 60))):
        for r0, c0, r1, c1 in regions:
            d.rectangle((c0 * t, r0 * t, c1 * t - 1, r1 * t - 1), outline=colour, width=2)
    return np.asarray(img)


def _join(panels, title):
    pictures = []
    for name, a in panels:
        img = Image.new("RGB", (WIDTH, WIDTH // 2), (225, 225, 225)) if a is None else Image.fromarray(a)
        if a is None:
            ImageDraw.Draw(img).text((20, 20), "no such page", fill=(120, 0, 0))
        k = min(1.0, WIDTH / img.width)
        if k < 1:
            img = img.resize((int(img.width * k), max(1, int(img.height * k))), Image.LANCZOS)
        pictures.append((name, img))
    top = 44
    sheet = Image.new("RGB", (GAP + sum(p.width + GAP for _, p in pictures), top + max(p.height for _, p in pictures) + GAP), (150, 150, 150))
    d = ImageDraw.Draw(sheet)
    d.text((GAP, 6), title.encode("ascii", "replace").decode(), fill=(0, 0, 0))
    x = GAP
    for name, img in pictures:
        d.text((x, 26), name, fill=(0, 0, 0))
        sheet.paste(img, (x, top))
        x += img.width + GAP
    return sheet
