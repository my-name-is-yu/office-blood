"""Pairs of an Office file and the PDF that Office exported from it. See docs/truth.md.

    pairs.py fetch DIR            fetches the pairs of pairs.jsonl again, checks their hashes, and hides the sheets that were not exported;
                                  exports of a Mac, through Adobe and through the PDF printer go to DIR-mac, DIR-acrobat and DIR-print
    pairs.py fonts DIR            finds the pairs whose fonts all have a stand-in of the same widths here: DIR/equal.txt
"""
import argparse
import collections
import ctypes
import functools
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.parse
import zipfile

import pypdfium2
import pypdfium2.raw as pdfium
from PIL import ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
FORMATS = ("docx", "pptx", "xlsx")
LARGEST = 12_000_000        # bytes of a file that is fetched
PAGES = 60                  # pages whose fonts are looked at

# The family that stands in for a font: what `base/` of the program and LibreOffice both take. Whether its widths are the same is measured.
STAND_INS = {"arial": "Liberation Sans", "helvetica": "Liberation Sans", "timesnewroman": "Liberation Serif", "times": "Liberation Serif",
             "couriernew": "Liberation Mono", "courier": "Liberation Mono", "calibri": "Carlito", "cambria": "Caladea",
             "cambriamath": "Caladea", "msgothic": "IPAGothic", "mspgothic": "IPAPGothic"}
BULLETS = {"symbol", "wingdings", "wingdings2", "wingdings3", "webdings"}


def stems(folder):
    """The pairs in a directory: {id: (source, pdf)}. The id is the one the scorer gives them."""
    out = {}
    for name in sorted(os.listdir(folder)):
        stem, ext = os.path.splitext(name)
        pdf = os.path.join(folder, name + ".pdf")
        if ext[1:] in FORMATS and os.path.exists(pdf):
            out[stem + "-" + ext[1:]] = (os.path.join(folder, name), pdf)
    return out


# ---- fetching

def hide_sheets(source, target, hidden):
    """Copies a workbook with the sheets at these places in the workbook hidden. Excel exports the selected sheets only."""
    with zipfile.ZipFile(source) as z, zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as out:
        for entry in z.infolist():
            data = z.read(entry)
            if entry.filename == "xl/workbook.xml":
                data = _hide(data.decode("utf-8"), hidden).encode("utf-8")
            out.writestr(entry, data)


def _hide(text, hidden):
    count = -1

    def sheet(m):
        nonlocal count
        count += 1
        if count not in hidden:
            return m.group(0)
        return re.sub(r"(<(?:\w+:)?sheet)\b", r'\1 state="hidden"', re.sub(r'\s+state="\w+"', "", m.group(0)), count=1)

    text = re.sub(r"<(?:\w+:)?sheet\s[^>]*>", sheet, text)
    first = min(set(range(count + 1)) - set(hidden))
    text = re.sub(r'\s(activeTab|firstSheet)="\d+"', "", text)
    return re.sub(r"(<(?:\w+:)?workbookView)\b", r'\1 activeTab="%d"' % first, text)


def download(repo, commit, path, target):
    """Fetches a file of a public repository of GitHub, also one that is kept in its store for large files."""
    place = "%s/%s/%s" % (repo, commit, urllib.parse.quote(path.encode("utf-8", "surrogateescape")))
    for base in ("https://raw.githubusercontent.com/", "https://media.githubusercontent.com/media/"):
        done = subprocess.run(["curl", "-sf", "-A", "curl", "--max-time", "60", "--retry", "2", "--max-filesize", str(LARGEST),
                               "-o", target, base + place], capture_output=True)
        if done.returncode or not os.path.exists(target):
            return False
        with open(target, "rb") as f:
            if not f.read(30).startswith(b"version https://git-lfs"):
                return True
    return False


def file_hash(path):
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def fetch(listing, folder):
    bad = 0
    with open(listing, encoding="utf-8") as f:
        entries = [json.loads(line) for line in f if line.strip()]
    for e in entries:
        # `dev-mac` and the other kinds of export go beside the directory: DIR-mac.
        room = folder + e["set"].removeprefix("dev")
        os.makedirs(room, exist_ok=True)
        target = os.path.join(room, "%s.%s" % (e["id"], e["ext"]))
        if os.path.exists(target) and os.path.exists(target + ".pdf"):
            continue
        with tempfile.TemporaryDirectory(dir=room) as work:
            source, pdf = os.path.join(work, "source"), os.path.join(work, "pdf")
            ok = all(download(e["repo"], e["commit"], e[k], p) and file_hash(p) == e[k + "_sha256"] for k, p in (("source", source), ("pdf", pdf)))
            if not ok:
                bad += 1
                print("pairs: cannot fetch %s: %s %s" % (e["id"], e["repo"], e["source"]), file=sys.stderr)
                continue
            if e.get("hidden_sheets"):
                hide_sheets(source, source + ".hidden", e["hidden_sheets"])
                source += ".hidden"
            os.replace(source, target)
            os.replace(pdf, target + ".pdf")
    print("%d pairs, %d could not be fetched" % (len(entries), bad))
    return bad


# ---- fonts

def family(name):
    """`ABCDEF+TimesNewRomanPS-BoldMT` as ("timesnewroman", True, False): family, bold, italic."""
    name = re.sub(r"^[A-Z]{6}\+", "", name)
    base, _, style = name.replace(",", "-").partition("-")
    style = style.lower()
    if style and not re.search(r"bold|italic|oblique|regular|roman|mt|light|medium", style):
        base, style = base + style, ""
    if "light" in style:
        base += "Light"
    base = re.sub(r"(PSMT|PS|MT)$", "", base)
    return re.sub(r"[\W_]", "", base).lower(), "bold" in style, "italic" in style or "oblique" in style


@functools.cache
def installed():
    """The font files of this machine: {(family, bold, italic): path}, families spelt as `family` does."""
    out = {}
    listing = subprocess.run(["fc-list", "--format", "%{file}\t%{family}\t%{style}\n"], capture_output=True, text=True).stdout
    for line in sorted(listing.splitlines()):
        path, names, style = line.split("\t")
        style = style.lower()
        if re.search(r"light|thin|medium|semi|extra|black|condensed", style):
            continue
        for name in names.split(","):
            out.setdefault((re.sub(r"[\W_]", "", name).lower(), "bold" in style, "italic" in style or "oblique" in style), path)
    return out


@functools.cache
def stand_in(name):
    """The font here that takes the place of a font of a PDF, at 1000 units to the em, or None."""
    base, bold, italic = family(name)
    path = installed().get((re.sub(r"[\W_]", "", STAND_INS.get(base, base)).lower(), bold, italic))
    return ImageFont.truetype(path, 1000, layout_engine=ImageFont.Layout.BASIC) if path else None


@functools.cache
def _advance(name, char):
    font = stand_in(name)
    return font.getlength(char) if font else None


def used_widths(pdf):
    """How often the characters of each font are used, with their widths in the PDF: {(font, character, width): count}."""
    out = collections.Counter()
    document = pypdfium2.PdfDocument(pdf)
    names, widths, width = {}, {}, ctypes.c_float()
    for i in range(min(len(document), PAGES)):
        text = document[i].get_textpage()
        for k in range(text.count_chars()):
            char = chr(pdfium.FPDFText_GetUnicode(text, k))
            if char.isspace() or char < " " or pdfium.FPDFText_IsGenerated(text, k) == 1:
                continue
            font = pdfium.FPDFTextObj_GetFont(pdfium.FPDFText_GetTextObject(text, k))
            if not font:
                continue
            address = ctypes.cast(font, ctypes.c_void_p).value
            if address not in names:
                room = ctypes.create_string_buffer(200)
                pdfium.FPDFFont_GetBaseFontName(font, room, 200)
                names[address] = room.value.decode("utf-8", "replace")
            if (address, char) not in widths:
                ok = pdfium.FPDFFont_GetGlyphWidth(font, ord(char), 1000, width)
                widths[address, char] = round(width.value) if ok else 0
            out[names[address], char, widths[address, char]] += 1
    return out


def nameless(widths):
    """A name for a font that the PDF printer of Windows called `CIDFont+F1`: that of the font here with all of its widths, if there is one."""
    for base in sorted(set(STAND_INS) - {"times", "courier", "helvetica"}):
        for style in ("", "-Bold", "-Italic", "-BoldItalic"):
            if all(abs((_advance(base + style, char) or 0) - width) <= 2.5 for char, width in widths):
                return base + style
    return None


def other_widths(pdf):
    """The share of the characters of a PDF that are of another width here, and the fonts they are of."""
    used = {k: n for k, n in used_widths(pdf).items() if family(k[0])[0] not in BULLETS and k[2]}
    names = {}
    for name in {k[0] for k in used}:
        found = nameless([k[1:] for k in used if k[0] == name]) if name.startswith("CIDFont+") else None
        names[name] = found or name
    off = collections.Counter()
    for (name, char, width), n in used.items():
        here = _advance(names[name], char)
        if here is None or abs(here - width) > 2.5:
            off[family(name)[0]] += n
    return sum(off.values()) / max(1, sum(used.values())), [name for name, n in off.most_common() if n >= 5]


def fonts(folder):
    """Writes the ids of the pairs with equal widths to equal.txt and what was found to fonts.json. Prints counts only."""
    found = {}
    for name, (_, pdf) in stems(folder).items():
        try:
            share, names = other_widths(pdf)
        except pypdfium2.PdfiumError:
            continue
        found[name] = {"other_share": round(share, 4), "other": names}
    equal = [k for k, v in found.items() if v["other_share"] <= 0.005]
    with open(os.path.join(folder, "fonts.json"), "w", encoding="utf-8") as f:
        json.dump(found, f, indent=0)
    with open(os.path.join(folder, "equal.txt"), "w", encoding="utf-8") as f:
        f.writelines(k + "\n" for k in equal)
    for ext in FORMATS:
        print("%s: %d pairs, %d with fonts of equal widths" % (ext, sum(k.endswith(ext) for k in found), sum(k.endswith(ext) for k in equal)))


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    s = a.add_subparsers(dest="command", required=True)
    p = s.add_parser("fetch")
    p.add_argument("folder")
    p.add_argument("--list", default=os.path.join(HERE, "pairs.jsonl"))
    s.add_parser("fonts").add_argument("folder")
    a = a.parse_args()
    if a.command == "fetch":
        sys.exit(1 if fetch(a.list, a.folder.rstrip("/")) else 0)
    fonts(a.folder)


if __name__ == "__main__":
    main()
