#!/usr/bin/env python3
"""Writes scene/tiff_tests.blood: small TIFF files made by libtiff, with the pixels they should give.

usage: make_tiffs.py > scene/tiff_tests.blood
"""
import io

from PIL import Image

W, H = 21, 12
bw = Image.new("1", (W, H), 1)
for y in range(H):
    for x in range(W):
        if (x - 10) ** 2 + 3 * (y - 6) ** 2 < 70 and not 8 <= x + y % 3 < 12 or y == 11 and x < 3:
            bw.putpixel((x, y), 0)
rgb = Image.new("RGB", (W, H))
rgb.putdata([(x * 12, y * 20, x * y % 7 * 30) for y in range(H) for x in range(W)])
rgba = rgb.convert("RGBA")
rgba.putalpha(Image.linear_gradient("L").resize((W, H)))
CASES = [
    ("fax group 4", bw, dict(compression="group4")), ("fax group 3", bw, dict(compression="group3")),
    ("fax group 3 in two dimensions", bw, dict(compression="group3", tiffinfo={292: 1})), ("fax without line ends", bw, dict(compression="tiff_ccitt")),
    ("packed bits", bw, dict(compression="packbits")), ("LZW with differences in short strips", rgb, dict(compression="tiff_lzw", tiffinfo={317: 2}, strip_size=130)),
    ("deflated with alpha", rgba, dict(compression="tiff_adobe_deflate")), ("palette", rgb.quantize(8), dict()), ("CMYK", rgb.convert("CMYK"), dict(compression="tiff_lzw")),
]


def fnv(data):
    h = 0xCBF29CE484222325
    for b in data:
        h = (h ^ b) * 0x100000001B3 & 0xFFFFFFFFFFFFFFFF
    return h


print('''/// Written by tools/make_tiffs.py. Do not edit.
namespace office.scene

priv fn unhex(s: str) -> Vec<u8> {
    let out: Vec<u8> = []
    for i in 0..s.len() / 2 { out.push(tiff_digit(s.byte(i * 2)) << 4 | tiff_digit(s.byte(i * 2 + 1))) }
    out
}
priv fn tiff_digit(c: u8) -> u8 { if c >= 'a' { c - 'a' + 10 } else { c - '0' } }
/// The FNV-1a hash of the pixels.
priv fn tiff_hash(file: str) -> u64 {
    let store = ImageStore.new()
    let .Some(id) = store.add(unhex(file)) else { return 0 }
    let .Some(p) = store.decode(id) else { return 0 }
    let h: u64 = 0xCBF29CE484222325
    for b in p.pixels { h = (h ^ b.to_u64()).wrapping_mul(0x100000001B3) }
    h
}
''')
for name, picture, options in CASES:
    f = io.BytesIO()
    picture.save(f, "TIFF", **options)
    want = Image.open(io.BytesIO(f.getvalue())).convert("RGBA").tobytes()
    print(f'test "TIFF, {name}" {{\n    assert tiff_hash("{f.getvalue().hex()}") == 0x{fnv(want):016X}\n}}')
print('''
test "a damaged TIFF gives white or nothing" {
    let store = ImageStore.new()
    assert store.add(unhex("49492a0008000000")).is_none() && store.add(unhex("4d4d002affffffff")).is_none()
    // One white pixel whose strip lies outside the file.
    let file = "49492a000800000004000001030001000000010000000101030001000000010000001101040001000000ffffff00170104000100000001000000"
    let .Some(id) = store.add(unhex(file)) else { assert false; return }
    let .Some(p) = store.decode(id) else { assert false; return }
    assert p.pixels.view_of().eq([255u8, 255, 255, 255])
}''')
