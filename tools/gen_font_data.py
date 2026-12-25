#!/usr/bin/env python3
"""Writes font/substitutes_data.blood and font/symbols_data.blood from the LibreOffice source.

usage: gen_font_data.py VCL.xcu fontdefs.cxx fontcvt.cxx OUTPUT_DIR
"""
import re
import sys
import unicodedata

HEADER = """/// Written by tools/gen_font_data.py from {source}. Do not edit.
namespace office.font

"""
STYLES = {"regular", "bold", "italic", "bolditalic"}


def text(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def fold(name):
    """The key that office.font.name_key gives."""
    out = []
    for c in unicodedata.normalize("NFKC", name).lower():
        if ord(c) < 128 and not c.isalnum() or c.isspace() or c == "\u30fb":
            continue
        out.append(c)
    return "".join(out)


def substitutes(xcu):
    part = xcu[xcu.index('oor:name="FontSubstitutions"') if 'oor:name="FontSubstitutions"' in xcu else 0:]
    rows = {}
    pattern = r'<node oor:name="([^"]+)" oor:op="replace">\s*<prop oor:name="SubstFonts">\s*<value>([^<]*)</value>'
    for name, value in re.findall(pattern, part):
        seen = []
        for s in value.split(";"):
            s = fold(s)
            if s and s != name and s not in seen:
                seen.append(s)
        rows[fold(name)] = " ".join(seen)
    return sorted(rows.items(), key=lambda r: r[0].encode())


def localised(cxx):
    rows = {}
    for name, english in re.findall(r'\{u"([^"]*)"_ustr, "([a-z0-9]+)"\}', cxx):
        name = re.sub(r"\\u([0-9A-Fa-f]{4})", lambda m: chr(int(m[1], 16)), name)
        rows.setdefault(fold(name), english)
    return sorted(rows.items(), key=lambda r: r[0].encode())


def table(cxx, name):
    body = re.search(r"const sal_Unicode " + name + r"\[224\] =\s*\{(.*?)\};", cxx, re.S)[1]
    body = re.sub(r"//.*", "", body)
    values = [int(v, 0) for v in re.findall(r"0[xX][0-9A-Fa-f]+|\b0\b", body)]
    assert len(values) == 224, (name, len(values))
    return values


def main():
    xcu, defs, cvt = (text(p) for p in sys.argv[1:4])
    out = sys.argv[4]
    with open(f"{out}/substitutes_data.blood", "w", encoding="utf-8") as f:
        f.write(HEADER.format(source="LibreOffice's VCL.xcu and fontdefs.cxx"))
        for title, name, rows in (
            ("Families and what LibreOffice puts in their place, best first; sorted.", "LISTED", substitutes(xcu)),
            ("Family names in other languages and the English ones; sorted.", "LOCALISED", localised(defs)),
        ):
            f.write(f"/// {title}\npriv const {name}: [(str, str); {len(rows)}] = [\n")
            for a, b in rows:
                f.write(f'    ("{a}", "{b}"),\n')
            f.write("]\n")
    with open(f"{out}/symbols_data.blood", "w", encoding="utf-8") as f:
        f.write(HEADER.format(source="LibreOffice's fontcvt.cxx"))
        for name, source in (
            ("STAR_WINGDINGS", "aWingDingsTab"), ("STAR_WINGDINGS2", "aWingDings2Tab"),
            ("STAR_WINGDINGS3", "aWingDings3Tab"), ("STAR_WEBDINGS", "aWebDingsTab"),
            ("STAR_SYMBOL", "aAdobeSymbolTab"), ("STAR_SORTS", "aMonotypeSortsTab"), ("STAR_EXTRA", "aMTExtraTab"),
        ):
            values = table(cvt, source)
            f.write(f"/// Codes 32 to 255 as characters of OpenSymbol; 0 where it has none.\nconst {name}: [u16; 224] = [\n")
            for i in range(0, 224, 16):
                f.write("    " + " ".join(f"{v:#06x}," for v in values[i:i + 16]) + "\n")
            f.write("]\n")


main()
