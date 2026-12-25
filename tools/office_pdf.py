"""Reads the text that Office wrote into a PDF: runs of characters with their places and the space that kerning took. It needs `pypdf`."""
import re

NUMBER = rb"([-\d.]+)\s+"
STRING = rb"\((?:\\.|[^\\)])*\)|<[0-9A-Fa-f]*>"
TOKEN = re.compile(rb"\bq\b|\bQ\b|/(\S+)\s+([\d.]+)\s+Tf|" + NUMBER * 6 + rb"(Tm|cm)|([-\d.]+)\s+Tc|\[((?:" + STRING + rb"|[-\d.\s]+)*)\]\s*TJ|("
                   + STRING + rb")\s*Tj", re.S)
PART = re.compile(STRING + rb"|[-\d.]+", re.S)
ESCAPES = {b"n": b"\n", b"r": b"\r", b"t": b"\t", b"b": b"\b", b"f": b"\f"}


def literal(s):
    if s[:1] == b"<":
        return bytes.fromhex(s[1:-1].decode() + ("0" if len(s) % 2 else ""))
    return re.sub(rb"\\([0-7]{1,3}|.)", lambda m: bytes([int(m[1], 8) & 255]) if m[1][:1].isdigit() else ESCAPES.get(m[1], m[1]), s[1:-1], flags=re.S)


def times(outer, inner):
    a, b, c, d, e, f = inner
    p, q, r, s, t, u = outer
    return a * p + b * r, a * q + b * s, c * p + d * r, c * q + d * s, e * p + f * r + t, e * q + f * s + u


def runs(data):
    """[(font resource, type size, matrix, [[bytes, space after them in thousandths taken away]], space between letters)] of a content stream."""
    font, size, place, spacing, now, saved, out = None, 0.0, None, 0.0, (1, 0, 0, 1, 0, 0), [], []
    for m in TOKEN.finditer(data):
        if m[0] == b"q":
            saved.append((now, spacing, font, size))
        elif m[0] == b"Q":
            if saved:
                now, spacing, font, size = saved.pop()
        elif m[1]:
            font, size = m[1].decode("latin-1"), float(m[2])
        elif m[9] == b"Tm":
            place = tuple(float(m[k]) for k in range(3, 9))
        elif m[9]:
            now = times(now, tuple(float(m[k]) for k in range(3, 9)))
        elif m[10]:
            spacing = float(m[10])
        elif place and font:
            parts = []
            for p in PART.findall(m[11] if m[12] is None else m[12]):
                if p[:1] in b"(<":
                    parts.append([literal(p), 0.0])
                elif parts:
                    parts[-1][1] += float(p)
            out.append((font, size, times(now, place), parts, spacing))
    return out


def spaces(parts, wide):
    """[(code, space taken away after it)] of the parts of a run whose codes have `wide` bytes."""
    out = []
    for text, after in parts:
        codes = [int.from_bytes(text[k:k + wide], "big") for k in range(0, len(text), wide)]
        out += [(c, after if k == len(codes) - 1 else 0.0) for k, c in enumerate(codes)]
    return out
