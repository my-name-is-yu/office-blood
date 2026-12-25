#!/usr/bin/env python3
"""Learns the widths of characters in fonts that are not here, from PDFs that Office exported and that embed those fonts.

usage: font_advances.py read PDF... >> widths.jsonl
       font_advances.py check widths.jsonl...                  how much of one document in five the tables of the others know
       font_advances.py write widths.jsonl... font/advances_data.blood

A PDF lists the advance of every character that it uses. `read` takes them down font by font, `write` joins what several files say and
writes the tables of `office.font`. It needs `pypdf`.
"""
import collections
import functools
import hashlib
import io
import json
import os
import re
import statistics
import sys
import unicodedata
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import office_pdf  # noqa: E402

# Fonts that come with free ones of the same widths need no table. Caladea is no such font for Cambria: its digits are 0.47 wide, not 0.554.
# Cambria Math names glyphs of formulas by the letters they stand for, so it takes the table of Cambria.
SAME = {"arial", "timesnewroman", "couriernew", "calibri", "cambriamath", "helvetica", "times", "courier", "symbol", "liberationsans"}
# How PDFs spell families whose names differ from those in documents. Localised names come from the tables of `office.font` too.
NAMES = {"microsoftyaheiregular": "microsoftyahei", "pmingliuextb": "pmingliu", "dfkaishusbestdbf": "dfkaisb", "dfkaishusbestdwin7bf": "dfkaisb",
         "microsoftjhengheiregular": "microsoftjhenghei", "microsoftjhengheiuiregular": "microsoftjhengheiui", "symbolmt": "symbol", "cascadiacoderoman": "cascadiacode", "cascadiamonoroman": "cascadiamono", "goudyoldstylet": "goudyoldstyle",
         "helveticaltstdroman": "helveticaltstd", "bahnschriftregular": "bahnschrift", "dengxianregular": "dengxian", "comicsans": "comicsansms",
         "bookantiquaregular": "bookantiqua", "gillsans": "gillsansmt", "trebuchet": "trebuchetms"}
# Fonts of single organisations, and names that programs make up.
SKIP = re.compile("bawue|artifakt|cidfont|^font|^t[0-9]|^f[0-9]")
TEXT_PAGES = 30      # of which the text is read
KERNED = 3           # documents that must kern a font
LEAST = 24  # characters that must be known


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
    if not name.isascii():
        plain, comma, words = name.partition(",")
        name = misread(plain) + comma + words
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
    key = NAMES.get(key, key)
    if not key.isascii():
        key = localised().get(key, key)
    return key, bold, italic


def misread(name):
    """East Asian names whose bytes were taken for those of another code page: by Word on a Chinese Windows, or by the reader of the PDF."""
    for wrong, right in (("gbk", "cp932"), ("gbk", "cp949"), ("latin-1", "cp932"), ("latin-1", "cp950"), ("latin-1", "gbk"), ("latin-1", "cp949")):
        try:
            read_right = name.encode(wrong).decode(right)
        except UnicodeError:
            continue
        if fold(read_right) in localised():
            return read_right
    return name


@functools.cache
def localised():
    """{localised key: English key} of the tables of `office.font`."""
    out = {}
    room = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "font")
    for name, table in (("substitutes_data.blood", "LOCALISED"), ("substitutes.blood", "MORE_NAMES")):
        with open(os.path.join(room, name), encoding="utf-8") as f:
            part = f.read().split("const " + table, 1)[1].split("\n]", 1)[0]
        out.update(re.findall(r'\("([^"]+)", "([^"]+)"\)', part))
    return out


def read(data):
    """What a PDF of Office shows of its fonts, none for other programs: [{"program", "font": name, "w": {character: width}, "kern": {pair: [how often,
    space taken away]}, "lines": [[type size, distance of two lines, how often]]}]. All but `lines` is in thousandths of the type size."""
    import pypdf
    pdf = pypdf.PdfReader(io.BytesIO(data))
    made = " ".join(str((pdf.metadata or {}).get(k, "")) for k in ("/Producer", "/Creator"))
    if not re.search("Microsoft|Quartz", made) or not re.search("Word|Excel|PowerPoint", made):
        return []
    known, kern, lines = {}, collections.defaultdict(lambda: collections.defaultdict(list)), collections.defaultdict(collections.Counter)
    for page in pdf.pages[:60]:
        try:
            fonts = page["/Resources"]["/Font"]
            text = page.get_contents().get_data() if page.page_number < TEXT_PAGES else b""
        except (KeyError, TypeError, AttributeError):
            continue
        here = {}
        for name in fonts:
            mark = getattr(fonts.raw_get(name), "idnum", name)
            if mark not in known:
                try:
                    known[mark] = read_font(fonts[name].get_object())
                except (KeyError, ValueError, TypeError, IndexError, AttributeError):
                    known[mark] = None
            here[name[1:]] = known[mark]
        read_page(office_pdf.runs(text), here, kern, lines)
    out = {}
    for f in filter(None, known.values()):
        out.setdefault(f["name"], {}).update(f["w"])
    program = "Mac" if "Quartz" in made else re.search("Word|Excel|PowerPoint", made)[0]
    return [{"program": program, "font": n, "w": w, "kern": {p: [len(v), statistics.median_low(v)] for p, v in kern[n].items()},
             "lines": [[*k, v] for k, v in lines[n].items()]} for n, w in out.items() if w or lines[n]]


def read_font(f):
    """{"name", "wide": bytes of a code, "chars": {code: character}, "w": {character: width}}"""
    out = {"name": str(f["/BaseFont"]), "wide": 1, "w": {}}
    if f["/Subtype"] == "/Type0":
        out.update(wide=2, w=composite(f), chars={g: chr(int(u, 16)) for g, u in glyph_widths(f)[1] if len(u) == 4 and not 0xD800 <= int(u, 16) < 0xE000})
    else:
        told = {c: chr(int(u, 16)) for c, u in unicode_pairs(f) if len(u) == 4 and not 0xD800 <= int(u, 16) < 0xE000} if "/Encoding" not in f else {}
        out.update(w=simple(f), chars=told or {c: bytes([c]).decode("cp1252", "replace") for c in range(32, 256)})
    return out


def read_page(runs, fonts, kern, lines):
    at = {}
    for font, size, m, parts, spacing in runs:
        f = fonts.get(font)
        if not f or abs(m[1]) > 1e-6 or not size:
            continue
        codes = office_pdf.spaces(parts, f["wide"])
        text = "".join(f["chars"].get(c, "\0") for c, _ in codes)
        # What most characters have in common is letter spacing, not kerning. A short run does not tell.
        by = [round(x) for _, x in codes[:-1]]
        common = collections.Counter(by).most_common(1)[0][0] if len(by) > 6 else 0 if len(by) > 3 and not spacing and max(by) < 200 else None
        if common is not None:
            for k, x in enumerate(by):
                if all(" " <= c < "\u2100" for c in text[k:k + 2]):
                    kern[f["name"]][text[k:k + 2]].append(x - common)
        if text.strip():
            at.setdefault(round(m[5]), []).append((m[4], m[5], f["name"], round(size * m[3], 2), len(text)))
    rows = sorted(at.values(), key=lambda r: -r[0][1])
    for a, b in zip(rows, rows[1:]):
        # Two lines of one font and size with the same left edge.
        looks = {x[2:4] for x in a + b}
        if len(looks) == 1 and abs(min(a)[0] - min(b)[0]) < 0.5:
            name, size = looks.pop()
            lines[name][size, round(max(a, key=lambda x: x[4])[1] - max(b, key=lambda x: x[4])[1], 2)] += 1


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
    """The widths of the characters of a composite font. A glyph that `/W` leaves out has the usual width `/DW`, but some programs list the
    whole font in `/ToUnicode` and only what they use in `/W`: such a glyph counts in East Asian fonts alone, where it is a full square."""
    widths, pairs = glyph_widths(f)
    missing = float(f["/DescendantFonts"][0].get_object().get("/DW", 1000))
    square = len(pairs) < 4000 and any(gid not in widths and len(u) == 4 and 0x3000 <= int(u, 16) < 0xA000 for gid, u in pairs)
    out = {}
    for gid, u in pairs:
        cp = int(u, 16) if len(u) == 4 else 0
        if 0x20 <= cp < 0xD800 or 0xE000 <= cp < 0xFFF0:
            if gid in widths:
                out[chr(cp)] = widths[gid]
            elif square and cp >= 0xA1:
                out[chr(cp)] = missing
    return out


def family_among(name, names):
    """`family`, but `CourierNewBold` is a face of the family that `names` has."""
    k = family(name)
    end = k and re.search(r"^(.{4,}?)(bolditalic|bold|italic)$", k[0])
    return (end[1], k[1] or "bold" in end[2], k[2] or "italic" in end[2]) if end and end[1] in names else k


def join(records):
    """{(key, bold, italic): {character: width}}: the width that most documents give. Fonts of the name of another, or whose list of
    characters is wrong, differ from the rest in many characters and do not count."""
    names = {k[0] for k in (family(r["font"]) for r in records) if k} | SAME
    by = collections.defaultdict(list)
    for r in records:
        k = family_among(r["font"], names)
        t = {c: round(w) for c, w in r["w"].items() if 0 < w < 10000 and c != "\u00a0"}
        if k and t:
            by[k].append((t, r.get("weak", False)))
    # Records marked weak only fill gaps.
    out = {k: vote([t for t, weak in some if not weak] or [t for t, _ in some]) for k, some in by.items()}
    for k, some in by.items():
        for c, w in vote([t for t, _ in some]).items():
            out[k].setdefault(c, w)
    return out


def vote(some):
    first = most(some)
    known = collections.Counter(c for t in some for c in t)
    fit = []
    for t in some:
        both = [abs(w - first[c]) <= 2 for c, w in t.items() if known[c] > 1]
        if len(both) < 4 or sum(both) >= 0.9 * len(both):
            fit.append(t)
    return most(fit or some)


def most(some):
    votes = collections.defaultdict(collections.Counter)
    for t in some:
        for c, w in t.items():
            votes[c][w] += 1
    return {c: max(v.items(), key=lambda x: (x[1], x[0]))[0] for c, v in votes.items()}


# ---- what is not measured

# Letters with a sign that is no accent: they are wider than the letter below, or not always as wide.
APART = set("\u01a1\u01a0\u01b0\u01af\u010f\u0165\u013e\u013d")
# Signs that are as wide as each other; the wide space too, which is as narrow as commas in proportional Japanese fonts.
SLIPS = ((0x3000, 0x3001), (0x2013, 0x2212), (0x2018, 0x2019), (0x201C, 0x201D), (0x28, 0x29), (0x5B, 0x5D), (0x7B, 0x7D), (0x3C, 0x3E), (0x2B, 0x3D), (0xAB, 0xBB))


def base_letter(c):
    """The letter below the accents, or None."""
    d = unicodedata.normalize("NFD", c)
    return d[0] if len(d) > 1 and d[0].isalpha() and not any(x == "\u031b" for x in d) and c not in APART else None


def kind(c):
    return "upper" if c.isupper() else "lower" if c.islower() else "digit" if c.isdigit() else "other"


def complete(tables):
    """Adds what follows from the measured widths: digits are as wide as their like, and a style that lacks a
    character has it from another style of the family, times how much wider its characters of that kind are. Returns the tables and the
    characters that were added to each."""
    out, guessed = {}, {}
    for (key, bold, italic), measured in tables.items():
        t = dict(measured)
        for digits in ("0123456789", "\uff10\uff11\uff12\uff13\uff14\uff15\uff16\uff17\uff18\uff19"):
            if len({t[c] for c in digits if c in t}) == 1:
                wide = next(t[c] for c in digits if c in t)
                t.update({c: t.get(c, wide) for c in digits})
        for other_bold, other_italic in ((bold, not italic), (not bold, italic), (not bold, not italic)):
            other = tables.get((key, other_bold, other_italic), {})
            if len(other) < LEAST:
                continue
            same = [c for c in other if c in measured and ord(c) < 0x2000]
            ratio = {k: [measured[c] / other[c] for c in same if kind(c) == k] for k in ("upper", "lower", "digit", "other")}
            whole = [measured[c] / other[c] for c in same if c != " "]
            if len(whole) < 5:
                continue
            for c in other:
                if c not in t and ord(c) < 0x3000:
                    some = ratio[kind(c)]
                    t[c] = round(other[c] * statistics.median(some if len(some) > 3 else whole))
                elif c not in t:
                    t[c] = other[c]
        for a, b in SLIPS:
            a, b = chr(a), chr(b)
            if (a in t) != (b in t):
                t[a], t[b] = t.get(a) or t[b], t.get(b) or t[a]
        out[key, bold, italic], guessed[key, bold, italic] = t, set(t) - set(measured)
    return out, guessed


ACCENTED = ((0xC0, 0x24F), (0x1E00, 0x1EFF))


def is_accented(c):
    return any(a <= ord(c) <= z for a, z in ACCENTED)


def bases():
    """For the letters of `ACCENTED` those below, a space where there is none."""
    return ["".join((b if (b := base_letter(chr(c)) or " ").isascii() else " ") for c in range(a, z + 1)) for a, z in ACCENTED]


def kerning(records):
    """{(key, bold, italic): {pair: space taken away}} from the documents that kern the font."""
    names = {k[0] for k in (family(r["font"]) for r in records) if k} | SAME
    by = collections.defaultdict(list)
    for r in records:
        k = family_among(r["font"], names)
        # Excel puts every letter on a dot of the printer, which hides the kerning, and macOS kerns by itself.
        if k and r.get("kern") and r["program"] in ("Word", "PowerPoint"):
            pairs = {p: v for p, v in r["kern"].items() if max(p) < "\u2100"}
            if not is_uneven(pairs):
                by[k].append(pairs)
    out = {}
    for k, some in by.items():
        seen = collections.defaultdict(list)
        for t in some:
            for p, (_, space) in t.items():
                seen[p].append(space)
        # Pairs that some documents clearly kern tell which documents do.
        strong = {p: sorted(v)[len(v) * 4 // 5] for p, v in seen.items() if len(v) > 1 and " " not in p}
        strong = {p: v for p, v in strong.items() if v >= 18}
        kerned = []
        for t in some:
            parts = [t[p][1] / v for p, v in strong.items() if p in t]
            if len(parts) > 1 and statistics.median(parts) >= 0.6:
                kerned.append(t)
        if len(kerned) >= KERNED:
            pairs = agreed(kerned)
            # Real kerning mostly draws together: other gaps go both ways.
            if sum(v < 0 for v in pairs.values()) <= 0.4 * len(pairs):
                out[k] = pairs
    return out


def is_uneven(pairs):
    """Whether the text is set at widths rounded for a printer, which moves most letters and not only the pairs that are kerned; or too
    short to tell."""
    small = [space for p, (_, space) in pairs.items() if p.isalpha() and p.islower()]
    return len(small) < 15 or sum(abs(x) >= 6 for x in small) > 0.33 * len(small)


def agreed(kerned):
    """The pairs about whose kerning the documents agree. Justified and spaced text makes other gaps, each time different ones."""
    values = collections.defaultdict(list)
    for t in kerned:
        for p, v in t.items():
            values[p].append(v)
    out = {}
    for p, v in values.items():
        middle = statistics.median(x for n, x in v for _ in range(min(n, 3)))
        near = [n for n, x in v if abs(x - middle) <= 5]
        if " " in p and middle < 0:     # justified lines, not kerning
            continue
        if abs(middle) >= 7 and len(near) >= 0.6 * len(v) and (len(near) > 1 or sum(near) >= 4):
            out[p] = round(middle)
    return out


def is_square(c):
    """Han and Hangul, which the stand-ins have as wide."""
    return 0x3400 <= ord(c) <= 0x9FFF or 0xAC00 <= ord(c) <= 0xD7FF or 0xF900 <= ord(c) <= 0xFAFF


def wanted(tables):
    """The tables to write: families that have no stand-in of the same widths and of which enough is known."""
    out = {}
    for (key, bold, italic), t in tables.items():
        t = {c: w for c, w in t.items() if not is_square(c) and w < 4096 and not (is_accented(c) and t.get(base_letter(c)) == w)}
        if key in SAME or SKIP.search(key) or not re.fullmatch(r"[a-z0-9]+", key) or len(t) < (5 if "wingdings" in key else LEAST):
            continue
        out[key, bold, italic] = t
    return out


def rows(values, per):
    return "".join("    " + " ".join(values[i:i + per]) + "\n" for i in range(0, len(values), per))


def write(tables, kerns, path):
    fonts, runs, widths, pairs = [], [], [], []
    for (key, bold, italic), t in sorted(tables.items()):
        first, last = len(runs), None
        for cp in sorted(map(ord, t)):
            if last is None or cp - last > 6:       # a short gap costs less than a new run
                runs.append([cp, 0, len(widths)])
            else:
                widths += [0] * (cp - last - 1)
            widths.append(t[chr(cp)])
            runs[-1][1] = cp - runs[-1][0] + 1
            last = cp
        kern = [(ord(p[0]), ord(p[1]), -v) for p, v in sorted(kerns.get((key, bold, italic), {}).items())]
        fonts.append('    .{ key: "%s", bold: %s, italic: %s, from: %d, to: %d%s },\n' % (
            key, str(bold).lower(), str(italic).lower(), first, len(runs), ", kern_from: %d, kern_to: %d" % (len(pairs), len(pairs) + len(kern)) if kern else ""))
        pairs += kern
    with open(path, "w", encoding="utf-8") as f:
        below = bases()
        f.write("/// Written by tools/font_advances.py from PDFs that Office exported. Do not edit.\nnamespace office.font\n\n")
        f.write("/// The letters below the accents of U+%04X to U+%04X and U+%04X to U+%04X; a space where there is none.\n" % (*ACCENTED[0], *ACCENTED[1]))
        f.write('const ADVANCE_BASES: str = "%s"\nconst ADVANCE_BASES_MORE: str = "%s"\n' % tuple(below))
        f.write("/// Sorted by key.\nconst ADVANCES: [Advances; %d] = [\n%s]\n" % (len(fonts), "".join(fonts)))
        f.write("/// The first character, how many follow, and where their widths are.\nconst ADVANCE_RUNS: [(u32, u32, u32); %d] = [\n%s]\n"
                % (len(runs), rows(["(%d, %d, %d)," % tuple(r) for r in runs], 8)))
        f.write("/// In thousandths of the type size; 0 where nothing is known.\nconst ADVANCE_WIDTHS: [u16; %d] = [\n%s]\n"
                % (len(widths), rows(["%d," % w for w in widths], 28)))
        f.write("/// Two characters and how much farther apart than usual they stand, in thousandths; sorted for each font.\n")
        f.write("const KERN_PAIRS: [(u16, u16, i16); %d] = [\n%s]\n" % (len(pairs), rows(["(%d, %d, %d)," % p for p in pairs], 10)))
    print("%d styles of %d families, %d characters, %d pairs of %d styles" % (
        len(fonts), len({k[0] for k in tables}), sum(map(len, tables.values())), len(pairs), sum("kern_from" in x for x in fonts)))


def check(records):
    """Builds the tables from four of five documents and compares them with the others."""
    parts = [r for r in records if family(r["font"])]
    test = [r for r in parts if zlib.crc32(r.get("doc", "").encode()) % 5 == 0]
    tables, guessed = complete(join([r for r in parts if zlib.crc32(r.get("doc", "").encode()) % 5]))
    tables = wanted(tables)
    seen, names = collections.defaultdict(collections.Counter), {k[0] for k in tables} | SAME
    for r in test:
        k = family_among(r["font"], names)
        if k[0] in SAME or SKIP.search(k[0]):
            continue
        for c, w in r["w"].items():
            if w <= 0 or is_square(c):
                continue
            have = tables.get(k, {}).get(c) or tables.get(k, {}).get(base_letter(c))
            what = "no table" if k not in tables else "unknown" if have is None else ("exact" if abs(have - w) <= 1 else "other")
            seen[k][what + (" guess" if have is not None and c in guessed[k] else "")] += 1
    total = sum(seen.values(), collections.Counter())
    for k, n in sorted(seen.items(), key=lambda x: -sum(x[1].values()))[:60]:
        print(k[0] + (" bold" if k[1] else "") + (" italic" if k[2] else ""), dict(n))
    print("all", len(test), "fonts in documents:", ", ".join("%s %.1f%%" % (w, 100 * n / sum(total.values())) for w, n in total.most_common()))


def main():
    if len(sys.argv) >= 3 and sys.argv[1] == "read":
        for path in sys.argv[2:]:
            with open(path, "rb") as f:
                data = f.read()
            for record in read(data):
                print(json.dumps({"doc": hashlib.sha256(data).hexdigest()[:16], **record}, ensure_ascii=False))
    elif len(sys.argv) >= 3 and sys.argv[1] in ("write", "check"):
        records = []
        for path in sys.argv[2:]:
            if path.endswith(".jsonl"):
                with open(path, encoding="utf-8") as f:
                    records += map(json.loads, f)
        if sys.argv[1] == "write":
            write(wanted(complete(join(records))[0]), kerning(records), sys.argv[-1])
        else:
            check(records)
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
