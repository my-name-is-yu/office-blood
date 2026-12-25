#!/usr/bin/env python3
"""Writes text/unicode_data.blood: the Unicode properties that office.text reads.

Usage: gen_unicode.py [UNICORE_DIR] > text/unicode_data.blood

The Unicode Character Database comes from the copy that Perl carries (`unicore`, Unicode 15.0 in Perl 5.38);
decompositions come from Python's unicodedata. The kinsoku sets are Word's, as listed in its options dialog and in
LibreOffice's sw/source/filter/ww8/wrtww8.cxx.
"""
import glob
import sys
import unicodedata

UNICORE = sys.argv[1] if len(sys.argv) > 1 else glob.glob("/usr/share/perl/5.*/unicore")[0]
MAX = 0x110000


def table(name, missing):
    out = [missing] * MAX
    body = open(f"{UNICORE}/To/{name}.pl").read().split("<<'END';\n")[1].split("\nEND")[0]
    for line in body.split("\n"):
        lo, hi, value = line.split("\t")
        lo = int(lo, 16)
        hi = int(hi, 16) if hi else lo
        for c in range(lo, hi + 1):
            out[c] = value
    return out


def members(name):
    """An inversion list: a count, then the starts of the ranges in and out in turn."""
    body = open(f"{UNICORE}/lib/{name}/Y.pl").read().split("<<'END';\n")[1].split("\nEND")[0].split("\n")
    edges = [int(x) for x in body[1:]]
    if len(edges) % 2:
        edges.append(MAX)
    out = set()
    for a, b in zip(edges[::2], edges[1::2]):
        out.update(range(a, b))
    return out


LB = "XX AL AI BA BB B2 BK CB CJ CL CM CP CR EB EM EX GL H2 H3 HL HY ID IN IS JL JT JV LF NL NS NU OP PO PR QU RI SA SG SP SY WJ ZW ZWJ".split()
BIDI = "L R AL EN ES ET AN CS NSM BN B S WS ON LRE LRO RLE RLO PDF LRI RLI FSI PDI".split()
VO = {"Rotated": 0, "R": 0, "Transformed_Rotated": 1, "Tr": 1, "Transformed_Upright": 2, "Tu": 2, "Upright": 3, "U": 3}
JT = "U T C D L R".split()

lb, bc, vo, jt = table("Lb", "XX"), table("Bc", "L"), table("Vo", "R"), table("Jt", "U")
sc, ea, gc = table("Sc", "Unknown"), table("Ea", "N"), table("Gc", "Cn")
ignorable, pictographic, lower = members("DI"), members("ExtPict"), members("Lower")

# Scripts that need the font's own reordering and conjunct rules, which are not implemented.
SHAPED = set("""Devanagari Bengali Gurmukhi Gujarati Oriya Tamil Telugu Kannada Malayalam Sinhala Khmer Myanmar Tibetan
Balinese Javanese Tai_Tham Cham Sundanese Kaithi Brahmi Grantha Chakma Sharada Khojki Khudawadi Tirhuta Siddham Modi
Takri Newa Bhaiksuki Batak Buginese Lepcha Limbu Meetei_Mayek Rejang Saurashtra Syloti_Nagri New_Tai_Lue Tai_Le
Masaram_Gondi Gunjala_Gondi Dogra Kawi Zanabazar_Square Soyombo Mahajani Multani Marchen Makasar Dives_Akuru
Nandinagari Tagalog Hanunoo Buhid Tagbanwa Phags_Pa Mongolian Syriac Nko Mandaic Manichaean Psalter_Pahlavi Adlam
Hanifi_Rohingya Sogdian Old_Sogdian Chorasmian Old_Uyghur""".split())
COMPLEX = SHAPED | set("Arabic Hebrew Thaana Thai Lao Samaritan Tifinagh Tai_Viet".split()) - {"Tifinagh"}

# Characters of U+00A0..U+00FF that take the East Asian font when the run hints at it.
LATIN1_SHARED = {0xA1, 0xA4, 0xA7, 0xA8, 0xAA, 0xAD, 0xAF, 0xD7, 0xF7}
LATIN1_SHARED |= set(range(0xB0, 0xB5)) | set(range(0xB6, 0xBB)) | set(range(0xBC, 0xC0))


def slot(c):
    """0 latin, 1 East Asian, 2 East Asian when hinted, 3 complex: ECMA-376 part 1, 17.3.2.26."""
    if 0x1100 <= c <= 0x11FF or 0x2E80 <= c <= 0xA4CF or 0xA960 <= c <= 0xA97F or 0xAC00 <= c <= 0xD7FF:
        return 1
    if 0xF900 <= c <= 0xFAFF or 0xFE10 <= c <= 0xFE1F or 0xFE30 <= c <= 0xFE6F or 0xFF00 <= c <= 0xFFEF:
        return 1
    if 0x16FE0 <= c <= 0x18DFF or 0x1AFF0 <= c <= 0x1B2FF or 0x1F200 <= c <= 0x1F2FF or 0x20000 <= c <= 0x3FFFF:
        return 1
    if sc[c] in COMPLEX or bc[c] in ("R", "AL"):
        return 3
    if c in LATIN1_SHARED or 0x2B0 <= c <= 0x2FF or 0x370 <= c <= 0x4FF or 0x2000 <= c <= 0x2E7F:
        return 2
    if 0xE000 <= c <= 0xF8FF or 0xFB00 <= c <= 0xFB1C or 0x1F000 <= c <= 0x1FFFF:
        return 2
    return 0


def letter(c, s):
    """0 neither, 1 East Asian letter, 2 other letter, 3 digit: where automatic space goes."""
    if s == 1:
        return 1 if gc[c][0] in "LN" else 0
    if gc[c] == "Nd":
        return 3
    return 2 if gc[c][0] == "L" and s != 3 else 0


def chars(s):
    return {ord(c) for c in s}


def codes(s):
    return {int(x, 16) for x in s.split()}


JA_START = chars("!%),.:;?]}¢°’”‰′″℃、。々〉》」』】〕゛゜ゝゞ・ヽヾ！％），．：；？］｝｡｣､･ﾞﾟ￠")
JA_STRICT = chars("ぁぃぅぇぉっゃゅょゎァィゥェォッャュョヮヵヶーｧｨｩｪｫｬｭｮｯｰ")
JA_END = chars("$([\\{£¥‘“〈《「『【〔＄（［｛｢￡￥")
ZH_CN_START = codes("""21 29 2c 2e 3a 3b 3f 5d 7d a8 b7 2c7 2c9 2015 2016 2019 201d 2026 2236 3001 3002 3003 3005 3009
300b 300d 300f 3011 3015 3017 ff01 ff02 ff07 ff09 ff0c ff0e ff1a ff1b ff1f ff3d ff40 ff5c ff5d ff5e ffe0""")
ZH_CN_END = codes("28 5b 7b b7 2018 201c 3008 300a 300c 300e 3010 3014 3016 ff08 ff0e ff3b ff5b ffe1 ffe5")
KO_START = codes("""21 25 29 2c 2e 3a 3b 3f 5d 7d a2 b0 2019 201d 2032 2033 2103 3009 300b 300d 300f 3011 3015 ff01
ff05 ff09 ff0c ff0e ff1a ff1b ff1f ff3d ff5d ffe0""")
KO_END = codes("28 5b 5c 7b a3 a5 2018 201c 3008 300a 300c 300e 3010 3014 ff04 ff08 ff3b ff5b ffe6")
ZH_TW_START = codes("""21 29 2c 2e 3a 3b 3f 5d 7d a2 b7 2013 2014 2019 201d 2022 2025 2026 2027 2032 2574 3001 3002 3009
300b 300d 300f 3011 3015 301e fe30 fe31 fe33 fe34 fe36 fe38 fe3a fe3c fe3e fe40 fe42 fe44 fe4f fe50 fe51 fe52 fe54
fe55 fe56 fe57 fe5a fe5c fe5e ff01 ff09 ff0c ff0e ff1a ff1b ff1f ff5c ff5d ff64""")
ZH_TW_END = codes("""28 5b 7b a3 a5 2018 201c 2035 3008 300a 300c 300e 3010 3014 301d fe35 fe37 fe39 fe3b fe3d fe3f fe41
fe43 fe59 fe5b fe5d ff08 ff5b""")
KINSOKU = [JA_START, JA_STRICT, JA_END, ZH_CN_START, ZH_CN_END, ZH_TW_START, ZH_TW_END, KO_START, KO_END]
HANG = chars("、。，．､｡")
# Full-width punctuation with half an em of blank, on its left and on its right.
OPEN = codes("3008 300a 300c 300e 3010 3014 3016 3018 301a 301d ff08 ff3b ff5b")
CLOSE = codes("3001 3002 3009 300b 300d 300f 3011 3015 3017 3019 301b 301e 301f ff09 ff0c ff0e ff3d ff5d")


def record(c):
    s = slot(c)
    wide = ea[c] in ("W", "F", "H")
    v = LB.index(lb[c]) | BIDI.index(bc[c]) << 6 | VO[vo[c]] << 11 | JT.index(jt[c]) << 13
    v |= s << 16 | letter(c, s) << 18
    v |= (gc[c][0] == "M") << 20 | (c in ignorable) << 21 | (sc[c] in SHAPED) << 22 | (c in lower) << 23
    v |= (c in pictographic and gc[c] == "Cn") << 24 | wide << 25 | (gc[c] in ("Mn", "Mc")) << 26
    v |= (gc[c][0] == "S" or lb[c] in ("AI", "IN")) << 27
    for i, group in enumerate(KINSOKU):
        v |= (c in group) << (32 + i)
    v |= (c in HANG) << 41
    v |= (1 if c in OPEN else 2 if c in CLOSE else 0) << 42
    return v


BLOCK = 128
records, record_ids, blocks, block_ids, index = [], {}, [], {}, []
for start in range(0, MAX, BLOCK):
    ids = []
    for c in range(start, start + BLOCK):
        r = record(c)
        if r not in record_ids:
            record_ids[r] = len(records)
            records.append(r)
        ids.append(record_ids[r])
    ids = tuple(ids)
    if ids not in block_ids:
        block_ids[ids] = len(blocks)
        blocks.append(ids)
    index.append(block_ids[ids])
assert len(records) < 65536 and len(blocks) < 65536


def emit(name, kind, values, doc):
    print(f"/// {doc}")
    print(f"const {name}: [{kind}; {len(values)}] = [")
    line = "   "
    for v in values:
        item = f" {v},"
        if len(line) + len(item) > 118:
            print(line)
            line = "   "
        line += item
    print(line)
    print("]")


print("/// Data made by tools/gen_unicode.py from Unicode " + open(f"{UNICORE}/version").read().strip() + ". Do not edit.")
print("namespace office.text")
print()
for i, name in enumerate(LB):
    print(f"const LB_{name}: u8 = {i}")
for i, name in enumerate(BIDI):
    print(f"const BIDI_{name}: u8 = {i}")
print()
emit("PROPERTY_INDEX", "u16", index, f"The block of each {BLOCK} code points.")
emit("PROPERTY_BLOCKS", "u16", [i for b in blocks for i in b], "The record of each code point of each block.")
emit("PROPERTY_RECORDS", "u64", records, "Fields as `CharInfo` reads them.")

mirror = []
for c, v in enumerate(table("Bmg", "")):
    if v:
        mirror += [c, int(v, 16)]
emit("MIRRORED", "u32", mirror, "Pairs of a character and its mirror image, in order.")
kinds, partners = table("Bpt", "n"), table("Bpb", "")
brackets = []
for c in range(MAX):
    if kinds[c] != "n":
        brackets += [c, int(partners[c], 16) | (kinds[c] == "O") << 31]
emit("BRACKETS", "u32", brackets, "Pairs of a bracket and its partner, in order; the top bit marks an opening one.")

pairs = []
for c in range(MAX):
    d = unicodedata.decomposition(chr(c))
    if d and d[0] != "<" and d.count(" ") == 1 and unicodedata.normalize("NFC", chr(c)) == chr(c) and c < 0x10000:
        a, b = (int(x, 16) for x in d.split())
        pairs.append((a, b, c))
pairs.sort()
emit("COMPOSED", "u64", [a << 32 | b << 16 | c for a, b, c in pairs if b < 0x10000 and a < 0x10000],
     "Base, mark and the composed character, 16 bits each from bit 32 down, in order.")

forms = {}
ligatures = []
for c in list(range(0xFB50, 0xFE00)) + list(range(0xFE70, 0xFEFF)):
    d = unicodedata.decomposition(chr(c)).split()
    if len(d) == 2 and d[0] in ("<isolated>", "<final>", "<initial>", "<medial>"):
        at = ["<isolated>", "<final>", "<initial>", "<medial>"].index(d[0])
        forms.setdefault(int(d[1], 16), [0, 0, 0, 0])[at] = c
    if 0xFEF5 <= c <= 0xFEFC and d[0] == "<isolated>":
        ligatures.append((int(d[2], 16), c))
flat = []
for c in sorted(forms):
    flat += [c] + forms[c]
emit("ARABIC_FORMS", "u16", flat, "A letter and its isolated, final, initial and medial forms, 0 where it has none.")
emit("LAM_ALEF", "u16", [x for p in sorted(ligatures) for x in p], "An alef and its isolated ligature with lam; the final one follows it.")
