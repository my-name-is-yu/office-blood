"""Compares first slides with the thumbnails that PowerPoint saved in the same files.

    python3 -I tools/check_thumbnails.py out/office-blood [--charts] [--id ID]... [--montage OUT.png]

Prints how far our page and that of the LibreOffice reference are from the thumbnail: the mean difference of the pixels,
in percent, at the size of the thumbnail (often 256 pixels wide, so a pixel is 3 to 4 points). Thumbnails can be older
than the last change of a file, and a few show another language: judge single files by looking at the montage.
The data directory is $OFFICE_SCORE_DATA, as for the scorer; only the development files are read."""
import argparse
import io
import json
import os
import statistics
import subprocess
import tempfile
import zipfile

import numpy as np
import pypdfium2 as pdfium
from PIL import Image

THUMBNAIL = "docProps/thumbnail.jpeg"


def first_page(path, size):
    page = pdfium.PdfDocument(path)[0]
    return page.render(scale=4 * size[0] / page.get_width()).to_pil().convert("RGB").resize(size, Image.BOX)


def difference(a, b):
    """The difference where either picture has content; both are smoothed first."""
    x, y = (np.asarray(i.convert("L").reduce(2), dtype=float) for i in (a, b))
    busy = (abs(x - np.median(x)) > 8) | (abs(y - np.median(y)) > 8)
    return float(abs(x - y)[busy].mean() / 2.55) if busy.any() else 0.0


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("binary")
    parser.add_argument("--charts", action="store_true", help="only files with charts")
    parser.add_argument("--id", action="append", default=[], help="part of an id or path")
    parser.add_argument("--montage", help="a picture of thumbnail, ours and reference, side by side")
    args = parser.parse_args()
    data = os.environ["OFFICE_SCORE_DATA"]
    with open(os.path.join(data, "ref", "dev.json"), encoding="utf-8") as f:
        files = [e for e in json.load(f) if e["ext"] == "pptx"]
    rows, pictures = [], []
    with tempfile.TemporaryDirectory() as work:
        for entry in files:
            if args.id and not any(i in entry["id"] or i in entry["path"] for i in args.id):
                continue
            source = os.path.join(data, "lo", entry["path"])
            reference = os.path.join(data, "ref", "dev", entry["id"] + ".pdf")
            try:
                package = zipfile.ZipFile(source)
                thumbnail = Image.open(io.BytesIO(package.read(THUMBNAIL))).convert("RGB")
            except (OSError, KeyError, zipfile.BadZipFile):
                continue
            if args.charts and not any("/charts/" in n or "/chartEx/" in n for n in package.namelist()):
                continue
            ours = os.path.join(work, "a.pdf")
            subprocess.run([args.binary, source, ours], capture_output=True, timeout=90, check=False)
            if not (os.path.exists(ours) and os.path.exists(reference)):
                continue
            pages = [first_page(p, thumbnail.size) for p in (ours, reference)]
            os.remove(ours)
            rows.append((difference(thumbnail, pages[0]), difference(thumbnail, pages[1]), entry))
            pictures.append([thumbnail] + pages)
    for a, b, entry in sorted(rows, key=lambda r: r[1] - r[0]):
        print(f"{a:6.2f} {b:6.2f}  {entry['id'][:8]} {os.path.basename(entry['path'])}")
    if rows:
        ours, theirs = [r[0] for r in rows], [r[1] for r in rows]
        print(f"{len(rows)} files: median difference {statistics.median(ours):.2f} ours, {statistics.median(theirs):.2f} LibreOffice; "
              f"closer by more than 0.5: {sum(b - a > 0.5 for a, b, _ in rows)} ours, {sum(a - b > 0.5 for a, b, _ in rows)} LibreOffice")
    if args.montage and pictures:
        width = max(sum(p.width + 4 for p in row) for row in pictures)
        sheet = Image.new("RGB", (width, sum(row[0].height + 4 for row in pictures)), (90, 90, 150))
        y = 0
        for row in pictures:
            x = 0
            for p in row:
                sheet.paste(p, (x, y))
                x += p.width + 4
            y += row[0].height + 4
        sheet.save(args.montage)


if __name__ == "__main__":
    main()
