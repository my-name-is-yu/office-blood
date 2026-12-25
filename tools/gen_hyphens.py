#!/usr/bin/env python3
"""Writes text/hyphens_data.blood: the hyphenation patterns that office.text divides words by.

Usage: gen_hyphens.py DIR > text/hyphens_data.blood

DIR holds the files `hyph-TAG.tex` of https://github.com/hyphenation/tex-hyphen (hyph-utf8/tex/generic/hyph-utf8/patterns/tex), and for
Russian `hyph_ru_RU.dic` and `README_ru_RU.txt` of https://github.com/LibreOffice/dictionaries (ru_RU).
Only those with a licence that lets them be used under any terms are taken; their headers, which hold authors and licences, go
into the comments of the result.

A pattern such as `1a2bc` becomes an entry `abc12`: its letters, then a digit for every place between them, zeros at the end left out.
Entries are sorted by the bytes of their letters. A word of the list of exceptions is a pattern that no other can overrule.
"""
import re
import sys

LANGUAGES = [("AmericanEnglish", "en-us"), ("BritishEnglish", "en-gb"), ("German", "de-1996"), ("French", "fr"), ("Spanish", "es"),
             ("Portuguese", "pt"), ("Italian", "it"), ("Dutch", "nl"), ("Polish", "pl"), ("Danish", "da"), ("Slovak", "sk"), ("Slovenian", "sl"), ("Russian", "ru_RU")]
WIDTH = 150


def group(text, name):
    m = re.search(r"\\%s\{(.*?)\}" % name, text, re.S)
    return re.sub(r"%[^\n]*", "", m[1]).split() if m else []


def entry(letters, values):
    return letters + ("".join(map(str, values)).rstrip("0") or "0")


def read_dictionary(folder, tag):
    """Patterns in the format of the Hyphen library: one on a line, after the name of the encoding."""
    lines = open("%s/hyph_%s.dic" % (folder, tag), encoding="utf-8").read().split()
    notice = open("%s/README_%s.txt" % (folder, tag), encoding="utf-8").read().strip().split("\n")
    found = {}
    add_patterns(found, [p for p in lines[1:] if any(c.isdigit() for c in p)])
    return [" " + line.rstrip() for line in notice], 2, 2, ordered(found)


def ordered(found):
    return [found[k] for k in sorted(found, key=lambda s: s.encode())]


def add_patterns(found, patterns):
    for p in patterns:
        letters = re.sub(r"\d", "", p)
        values = [0] * (len(letters) + 1)
        at = 0
        for c in p:
            if c.isdigit():
                values[at] = int(c)
            else:
                at += 1
        found[letters] = entry(letters, values)


def read(path):
    text = open(path, encoding="utf-8").read()
    header = [line[1:].rstrip() for line in re.match(r"(?:%[^\n]*\n|\n)*", text)[0].split("\n") if line.startswith("%")]
    mins = re.search(r"typesetting:\s*\n%\s*left:\s+(\d+)\s*\n%\s*right:\s+(\d+)", text) or re.search(r"generation:\s*\n%\s*left:\s+(\d+)\s*\n%\s*right:\s+(\d+)", text)
    found = {}
    add_patterns(found, group(text, "patterns"))
    for w in group(text, "hyphenation"):
        parts = w.split("-")
        values, at = [8] * (len(w.replace("-", "")) + 3), 1
        for part in parts[:-1]:
            at += len(part)
            values[at] = 9
        letters = "." + "".join(parts) + "."
        found[letters] = entry(letters, values)
    return header, int(mins[1]), int(mins[2]), ordered(found)


def main():
    out = ["/// Written by tools/gen_hyphens.py from the patterns of the tex-hyphen project and of LibreOffice. Do not edit.", "namespace office.text", ""]
    shapes, ends, tables = [], [], []
    for name, tag in LANGUAGES:
        dictionary = "_" in tag
        header, left, right, entries = read_dictionary(sys.argv[1], tag) if dictionary else read("%s/hyph-%s.tex" % (sys.argv[1], tag))
        tables += ["", "// The notice for hyph_%s.dic:" % tag if dictionary else "// The header of hyph-%s.tex:" % tag, "//"] + [("//" + line).rstrip() for line in header]
        tables.append('const HYPHENS_%s: str = r#"' % name.upper())
        line = ""
        for e in entries:
            if line and len(line) + len(e) + 1 > WIDTH:
                tables.append(line)
                line = ""
            line += (" " if line else "") + e
        tables += [line, '"#']
        shapes.append("        .%s => HYPHENS_%s," % (name, name.upper()))
        ends.append("        .%s => (%d, %d)," % (name, left, right))
    out += ["/// The patterns of a language.", "fn hyphen_patterns(l: Hyphens) -> str {", "    match l {"] + shapes + ["    }", "}"]
    out += ["/// How many letters stay at least at the end of a line and go to the next one.",
            "fn hyphen_ends(l: Hyphens) -> (u64, u64) {", "    match l {"] + ends + ["    }", "}"]
    sys.stdout.write("\n".join(out + tables) + "\n")


main()
