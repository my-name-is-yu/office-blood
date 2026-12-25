#!/usr/bin/env python3
"""Learns the widths of characters in fonts that are not here, from PDFs that Office exported and that embed those fonts.

usage: font_advances.py read PDF... >> widths.jsonl
       font_advances.py write widths.jsonl font/advances_data.blood

A PDF lists the advance of every character that it uses. `read` takes them down font by font, `write` joins what several files say and
writes the tables of `office.font`. It needs `pypdf`.
"""
import collections
import io
import json
import re
import sys
import unicodedata

SIGNS = [0x2013, 0x2014, 0x2018, 0x2019, 0x201C, 0x201D, 0x2022, 0x2026, 0xB7, 0xD7, 0xB0, 0xA9, 0xAE, 0x2122, 0x20AC, 0xA7]
# Fonts that come with free ones of the same widths need no table. Caladea is no such font for Cambria: its digits are 0.47 wide, not 0.554.
# Cambria Math names glyphs of formulas by the letters they stand for, so it takes the table of Cambria.
SAME = {"arial", "timesnewroman", "couriernew", "calibri", "cambriamath", "helvetica", "times", "courier", "symbol", "liberationsans"}
# How PDFs spell families whose names differ from those in documents.
NAMES = {"microsoftyaheiregular": "microsoftyahei", "微软雅黑": "microsoftyahei", "宋体": "simsun", "黑体": "simhei", "仿宋": "fangsong", "楷体": "kaiti",
         "mspゴシック": "mspgothic", "msゴシック": "msgothic", "ms明朝": "msmincho", "msp明朝": "mspmincho", "游ゴシック": "yugothic",
         "游明朝": "yumincho", "メイリオ": "meiryo", "等线": "dengxian", "pmingliuextb": "pmingliu", "新細明體": "pmingliu", "標楷體": "dfkaisb",
         "dfkaishusbestdbf": "dfkaisb", "microsoftjhengheiregular": "microsoftjhenghei", "microsoftjhengheiuiregular": "microsoftjhengheiui",
         "centuryschoolbook": "centuryschoolbook", "trebuchetms": "trebuchetms"}
# Fonts of single organisations.
SKIP = re.compile("bawue|artifakt|cidfont")
LEAST = 24  # characters of ASCII that must be known


def fold(name):
    return "".join(c for c in unicodedata.normalize("NFKC", name).lower() if c.isalnum() and not (ord(c) > 127 and c.isspace()))


def family(name):
    """(key, bold, italic) of a font name in a PDF; None for names that say nothing."""
    name = re.sub(r"^/?([A-Z]{6}\+)?", "", name)
    if re.match(r"CIDFont|TT\d|F\d|T\d|\d", name):
        return None
    # Quartz names an instance of a variable font by its weight and width in 1/65536: `AptosNarrow-2bc0000-578000` is bold.
    cut = re.fullmatch(r"(\w+)-([0-9a-f]{6,7})-[0-9a-f]{5,7}", name)
    if cut:
        name = cut[1] + ("-Bold" if int(cut[2], 16) >> 16 >= 600 else "")
    name = re.sub(r"(?<=JhengHei)(?=Bold|Regular)|(?<=JhengHeiUI)(?=Bold|Regular)", "-", name)
    style = re.search(r"(?:[-,]|PS-)(\w+)$", name)
    words = style[1].lower() if style else ""
    bold, italic = "bold" in words and "semi" not in words, "italic" in words or "oblique" in words
    rest = re.sub(r"((?<!semi)bold|italic|oblique|regular|mt$)", "", words)
    base = name[:style.start()] if style and rest != words or words in ("", "regular") and style else name
    key = re.sub(r"psmt$|(?<=roman)ps$|(?<=new)ps$", "", fold(base))
    if rest and style and rest != words:
        key += rest
    key = re.sub(r"regular$", "", key) if key not in NAMES else key
    key = re.sub(r"^arialmt$", "arial", key)
    return NAMES.get(key, key), bold, italic


def read(data):
    """[(font name, {character: width})] of the fonts in a PDF of Office; none for other programs."""
    import pypdf
    pdf = pypdf.PdfReader(io.BytesIO(data))
    made = " ".join(str((pdf.metadata or {}).get(k, "")) for k in ("/Producer", "/Creator"))
    if not re.search("Microsoft|Word|Excel|PowerPoint", made):
        return []
    out, seen = [], set()
    for page in pdf.pages[:60]:
        try:
            fonts = page["/Resources"]["/Font"].values()
        except (KeyError, TypeError):
            continue
        for f in fonts:
            mark = getattr(f, "idnum", id(f))
            if mark in seen:
                continue
            seen.add(mark)
            f = f.get_object()
            try:
                widths = composite(f) if f["/Subtype"] == "/Type0" else simple(f)
            except (KeyError, ValueError, TypeError, IndexError):
                continue
            if widths:
                out.append((str(f["/BaseFont"]), widths))
    return out


def simple(f):
    if "/Encoding" not in f and "/ToUnicode" in f and "/Widths" in f:   # as Quartz writes them
        first, widths = int(f["/FirstChar"]), f["/Widths"]
        return {chr(int(u, 16)): float(widths[c - first]) for c, u in unicode_pairs(f) if len(u) == 4 and 0 <= c - first < len(widths)}
    if f.get("/Encoding") != "/WinAnsiEncoding" or "/FontFile2" not in f["/FontDescriptor"]:
        return {}
    out = {}
    for k, v in enumerate(f["/Widths"]):
        code = int(f["/FirstChar"]) + k
        if float(v) > 0 and code != 0xA0:
            out[bytes([code]).decode("cp1252", "replace")] = float(v)
    return out


def glyph_widths(f):
    """({glyph: width}, [(glyph, UTF-16 in hex)]) of a composite font."""
    d = f["/DescendantFonts"][0].get_object()
    widths, w, i = {}, [x.get_object() if hasattr(x, "get_object") else x for x in d.get("/W", [])], 0
    while i < len(w):
        if isinstance(w[i + 1], list):
            widths.update({int(w[i]) + k: float(v) for k, v in enumerate(w[i + 1])})
            i += 2
        else:
            widths.update({c: float(w[i + 2]) for c in range(int(w[i]), min(int(w[i + 1]), 65535) + 1)})
            i += 3
    return widths, unicode_pairs(f)


def unicode_pairs(f):
    """[(code or glyph, UTF-16 in hex)] of a font."""
    code = f["/ToUnicode"].get_data().decode("latin-1")
    pairs = [(int(a, 16), u) for b in re.findall(r"beginbfchar(.*?)endbfchar", code, re.S) for a, u in re.findall(r"<(\w+)>\s*<(\w+)>", b)]
    for b in re.findall(r"beginbfrange(.*?)endbfrange", code, re.S):
        for a, z, u in re.findall(r"<(\w+)>\s*<(\w+)>\s*<(\w+)>", b):
            pairs += [(int(a, 16) + k, "%0*X" % (len(u), int(u, 16) + k)) for k in range(min(int(z, 16) - int(a, 16), 65535) + 1)]
        for a, _, many in re.findall(r"<(\w+)>\s*<(\w+)>\s*\[(.*?)\]", b, re.S):
            pairs += [(int(a, 16) + k, u) for k, u in enumerate(re.findall(r"<(\w+)>", many))]
    return pairs


def composite(f):
    widths, pairs = glyph_widths(f)
    missing = float(f["/DescendantFonts"][0].get_object().get("/DW", 1000))
    return {chr(int(u, 16)): widths.get(gid, missing) for gid, u in pairs if len(u) == 4}


def join(lines):
    """{(key, bold, italic): {character: width}}: the width that most files give."""
    votes = collections.defaultdict(lambda: collections.defaultdict(collections.Counter))
    for line in lines:
        r = json.loads(line)
        k = family(r["font"])
        if k:
            for c, w in r["w"].items():
                votes[k][c][round(w)] += 1
    return {k: {c: v.most_common(1)[0][0] for c, v in t.items()} for k, t in votes.items()}


def row(values, per=24):
    parts = [", ".join(map(str, values[i:i + per])) for i in range(0, len(values), per)]
    return "[\n        " + ",\n        ".join(parts) + ",\n    ]"


def write(tables, path):
    latin, kana = [], []
    for (key, bold, italic), t in sorted(tables.items()):
        if key in SAME or SKIP.search(key) or not re.fullmatch(r"[a-z0-9]+", key):
            continue
        digits = {t[c] for c in "0123456789" if c in t}
        if len(digits) == 1:    # the digits of nearly all fonts are of one width
            for c in "0123456789":
                t.setdefault(c, next(iter(digits)))
        wide = {t[c] for c in "０１２３４５６７８９" if c in t}
        if len(wide) == 1:
            for c in "０１２３４５６７８９":
                t.setdefault(c, next(iter(wide)))
        ascii_ = [t.get(chr(c), 0) for c in range(32, 127)]
        head = '.{ key: "%s", bold: %s, italic: %s, ' % (key, str(bold).lower(), str(italic).lower())
        if sum(w > 0 for w in ascii_) >= LEAST and sum(chr(c) in t for c in range(97, 123)) >= 12:
            latin.append("    %sascii: %s, signs: %s },\n" % (head, row(ascii_), [t.get(chr(c), 0) for c in SIGNS]))
        full = [t.get(chr(c), 0) for c in range(0x3000, 0x3100)]
        if not italic and sum(0 < w < 990 for w in full) >= 20:
            kana.append('    .{ key: "%s", bold: %s, kana: %s, forms: %s },\n' % (key, str(bold).lower(), row(full), row([t.get(chr(c), 0) for c in range(0xFF00, 0xFFF0)])))
    with open(path, "w", encoding="utf-8") as f:
        f.write("/// Written by tools/font_advances.py from PDFs that Office exported. Do not edit.\nnamespace office.font\n\n")
        f.write("const ADVANCES: [Advances; %d] = [\n%s]\n" % (len(latin), "".join(latin)))
        f.write("const KANA_ADVANCES: [KanaAdvances; %d] = [\n%s]\n" % (len(kana), "".join(kana)))
    print(len(latin), "Latin and", len(kana), "kana tables")


def main():
    if len(sys.argv) >= 3 and sys.argv[1] == "read":
        for path in sys.argv[2:]:
            with open(path, "rb") as f:
                for name, widths in read(f.read()):
                    print(json.dumps({"font": name, "w": widths}, ensure_ascii=False))
    elif len(sys.argv) == 4 and sys.argv[1] == "write":
        with open(sys.argv[2], encoding="utf-8") as f:
            write(join(f), sys.argv[3])
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
