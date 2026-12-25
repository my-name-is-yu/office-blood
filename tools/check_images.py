#!/usr/bin/env python3
"""Draws one picture in every file format and compares the PNG and the PDF, drawn by PDFium, with what Pillow reads.

    python3 -I tools/check_images.py out/scene_draw WORK_DIR       SCENE_DRAW is the built tools/scene_draw.blood

The PDF of a CMYK JPEG may differ: it is passed through, and readers turn CMYK into RGB each in their own way.
"""
import os
import subprocess
import sys

import numpy as np
import pypdfium2
from PIL import Image, ImageDraw

W, H = 300, 200


def picture():
    y, x = np.mgrid[0:H, 0:W]
    im = Image.fromarray(np.stack([x * 255 / W, y * 255 / H, 128 + 127 * np.sin(x / 17) * np.cos(y / 13)], -1).astype(np.uint8))
    d = ImageDraw.Draw(im)
    d.rectangle([20, 20, 120, 90], fill=(255, 0, 0))
    d.ellipse([150, 60, 280, 180], fill=(255, 255, 255), outline=(0, 0, 0))
    d.text((30, 120), "Top left", fill=(0, 0, 0))
    clear = im.convert("RGBA")
    clear.putalpha(Image.fromarray(np.clip(x * 255 / W, 0, 255).astype(np.uint8)))
    return im, clear


def files(folder):
    im, clear = picture()
    grey, palette, few = im.convert("L"), im.quantize(256), im.quantize(16)
    bits, cmyk = grey.point(lambda v: 255 * (v > 110)).convert("1"), im.convert("CMYK")
    deep = Image.fromarray(np.asarray(grey).astype(np.uint16) * 257)
    all_ = [("rgb.png", im, {}), ("rgba.png", clear, {}), ("grey.png", grey, {}), ("la.png", clear.convert("LA"), {}), ("palette.png", palette, {}),
            ("four.png", few, {"bits": 4}), ("hole.png", palette, {"transparency": 3}), ("key.png", im, {"transparency": (255, 0, 0)}),
            ("bits.png", bits, {}), ("deep.png", deep, {}), ("plain.jpg", im, {"quality": 90}), ("steps.jpg", im, {"quality": 90, "progressive": True}),
            ("fine.jpg", im, {"subsampling": 0}), ("wide.jpg", im, {"subsampling": 1}), ("grey.jpg", grey, {}), ("cmyk.jpg", cmyk, {}),
            ("a.gif", palette, {}), ("hole.gif", palette, {"transparency": 3}), ("a.bmp", im, {}), ("palette.bmp", palette, {}), ("a.webp", im, {"lossless": True})]
    for turn in (2, 3, 5, 6, 8):
        exif = Image.Exif()
        exif[274] = turn
        all_.append((f"turn{turn}.jpg", im, {"exif": exif}))
    for c in ("raw", "tiff_lzw", "tiff_deflate", "tiff_adobe_deflate", "packbits"):
        all_ += [(f"{kind}-{c}.tif", p, {"compression": c}) for kind, p in
                 [("rgb", im), ("grey", grey), ("rgba", clear), ("la", clear.convert("LA")), ("palette", palette), ("cmyk", cmyk), ("bits", bits), ("deep", deep)]]
    all_ += [(f"rgb-jpeg.tif", im, {"compression": "jpeg"}), ("differences.tif", im, {"compression": "tiff_lzw", "tiffinfo": {317: 2}, "strip_size": 2000}),
             ("fax3.tif", bits, {"compression": "group3"}), ("fax32.tif", bits, {"compression": "group3", "tiffinfo": {292: 1}}),
             ("fax4.tif", bits, {"compression": "group4", "strip_size": 1000}), ("fax2.tif", bits, {"compression": "tiff_ccitt"})]
    for name, p, options in all_:
        path = os.path.join(folder, name)
        p.save(path, **options)
        yield name, path


def main():
    program, folder = sys.argv[1], os.path.abspath(sys.argv[2])
    os.makedirs(folder, exist_ok=True)
    made = list(files(folder))
    for name, path in made:
        with open(path + ".scene", "w") as f:
            f.write(f"size 225 150\nimage {path} 225 0 0 150 0 0 0 0 1 1 1\n")
    subprocess.run([program, "96"] + [p + ".scene" for _, p in made], check=True, timeout=100)
    bad = 0
    for name, path in made:
        read = Image.open(path)
        read = (Image.fromarray((np.asarray(read) >> 8).astype(np.uint8)) if read.mode.startswith("I") else read).convert("RGBA")
        a = np.asarray(read, float)
        want = a[..., :3] * a[..., 3:] / 255 + 255 - a[..., 3:]
        png = np.asarray(Image.open(path + ".scene.png").convert("RGB"), float)
        pdf = np.asarray(pypdfium2.PdfDocument(path + ".scene.pdf")[0].render(scale=96 / 72).to_pil().convert("RGB"), float)
        far = [abs(p[1:-1, 1:-1] - want[1:-1, 1:-1]).mean() for p in (png, pdf)]
        if far[0] > 1 or far[1] > 1 and name != "cmyk.jpg":
            bad += 1
            print(f"{name}: PNG {far[0]:.2f}, PDF {far[1]:.2f} of 255 away on average")
    print(f"{bad} of {len(made)} files differ")
    return 1 if bad else 0


sys.exit(main())
