"""Compares the PDF of tools/foundation.blood, drawn by PDFium, with its PNG, and looks for its text in the PDF.

    python3 -I tools/check_foundation.py out/foundation [--dpi 96] [--keep DIR]

Prints the differences and exits with 1 when a limit is passed.
"""
import argparse, os, subprocess, sys, tempfile
import numpy
import pypdfium2
from PIL import Image, ImageFilter

MEAN_LIMIT = 2.0  # of 255, over all channels
FINER = 4
BLOCK_LIMIT = 15.0  # the worst 16 by 16 block after a slight blur


def squeeze(text):
    return "".join(c for c in text if not c.isspace() and not 0xE000 <= ord(c) < 0xF900)


def main():
    a = argparse.ArgumentParser()
    a.add_argument("program")
    a.add_argument("--dpi", type=float, default=96.0)
    a.add_argument("--keep", help="keep the output and a picture of the difference here")
    a = a.parse_args()
    folder = a.keep or tempfile.mkdtemp()
    os.makedirs(folder, exist_ok=True)
    out = os.path.join(folder, "page")
    subprocess.run([a.program, out, str(a.dpi)], check=True, timeout=60)
    failed = False

    page = pypdfium2.PdfDocument(out + ".pdf")[0]
    ours = Image.open(out + ".png").convert("RGB")
    # Drawn large and shrunk, as PDFium widens thin lines to a pixel and puts glyphs on whole pixels.
    theirs = page.render(scale=a.dpi / 72.0 * FINER).to_pil().convert("RGB")
    if any(abs(p * FINER - q) > FINER for p, q in zip(ours.size, theirs.size)):
        print("sizes differ:", ours.size, theirs.size)
        return 1
    theirs = theirs.resize(ours.size, Image.Resampling.BOX)
    x = numpy.asarray(ours, dtype=float)
    y = numpy.asarray(theirs, dtype=float)
    mean = numpy.abs(x - y).mean()
    soft = [numpy.asarray(p.filter(ImageFilter.GaussianBlur(2)), dtype=float) for p in (ours, theirs)]
    d = numpy.abs(soft[0] - soft[1]).mean(axis=2)
    h, w = d.shape[0] // 16, d.shape[1] // 16
    blocks = d[: h * 16, : w * 16].reshape(h, 16, w, 16).mean(axis=(1, 3))
    row, column = numpy.unravel_index(blocks.argmax(), blocks.shape)
    k = 72.0 / a.dpi * 16
    print(f"mean difference {mean:.2f} of 255, worst block {blocks.max():.1f} at ({column * k:.0f}, {row * k:.0f}) pt")
    failed |= mean > MEAN_LIMIT or blocks.max() > BLOCK_LIMIT
    if a.keep:
        Image.fromarray((255 - numpy.minimum(numpy.abs(x - y) * 2, 255)).astype("uint8")).save(out + ".diff.png")

    found = squeeze(page.get_textpage().get_text_range())
    tool = subprocess.run(["pdftotext", "-raw", out + ".pdf", "-"], capture_output=True, text=True).stdout
    for name, text in (("pdfium", found), ("pdftotext", squeeze(tool))):
        wanted = [squeeze(line) for line in open(out + ".txt", encoding="utf-8")]
        missing = [line for line in wanted if line not in text]
        print(f"{name}: {len(wanted) - len(missing)} of {len(wanted)} paragraphs found")
        for line in missing:
            print("  missing:", line)
        failed |= bool(missing)
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
