"""What the checks share: which files Office wrote last, the fonts they use, and the outputs that are compared."""
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, "tools", "score"))

import pdfread  # noqa: E402
import sets  # noqa: E402
import source  # noqa: E402

OUT = os.path.join(REPO, "out", "truth")
PROGRAMS = {"docx": ("Microsoft Office Word", "Microsoft Macintosh Word"),
            "pptx": ("Microsoft Office PowerPoint", "Microsoft Macintosh PowerPoint"),
            "xlsx": ("Microsoft Excel", "Microsoft Macintosh Excel")}

# A font that is missing here, and the one with the same widths that stands in for it.
SAME_WIDTHS = {("calibri", "carlito"), ("cambria", "caladea"), ("cambria math", "caladea"), ("arial", "liberation sans"),
               ("helvetica", "liberation sans"), ("times new roman", "liberation serif"), ("times", "liberation serif"),
               ("courier new", "liberation mono"), ("courier", "liberation mono")}

# Fonts of bullets, whose widths hardly ever move a line: the height of the line is taken from their own metrics.
BULLETS = ("symbol", "wingdings", "wingdings 2", "wingdings 3", "webdings")


class Observation:
    """One value that Office saved, beside the same value of our output and of LibreOffice's. A side that has no
    value for it is None. `slack` is the difference up to which two values agree."""

    def __init__(self, check, place, truth, ours, theirs, slack=0):
        self.check, self.place, self.truth, self.ours, self.theirs, self.slack = check, place, truth, ours, theirs, slack

    def agrees(self, side):
        v = self.ours if side == "ours" else self.theirs
        if v is None:
            return False
        if isinstance(self.truth, (int, float)):
            return abs(v - self.truth) <= self.slack
        return v == self.truth


class File:
    """A file of the development set that Office wrote last."""

    def __init__(self, item):
        self.id, self.ext, self.source, self.reference = item["id"], item["ext"], item["source"], item["ref"]
        self.package = source.Package(self.source)
        app = (self.package.data("docProps/app.xml") or b"").decode("utf-8", "replace")
        self.app = dict(re.findall(r"<(?:\w+:)?(\w+)>([^<]*)</", app))
        self.pdf = os.path.join(OUT, "pdf", self.id + ".pdf")

    @property
    def by_office(self):
        """Whether the program of this format wrote the package and nobody changed it since. Office gives every
        entry of the package the date 1980-01-01 and puts the content types first; whoever packs it again does not."""
        version = self.app.get("AppVersion", "")
        if self.app.get("Application") not in PROGRAMS[self.ext] or not re.fullmatch(r"1[2-6]\.\d{4}", version):
            return False
        entries = self.package.zip.infolist()
        return entries[0].filename == "[Content_Types].xml" and all(e.date_time[:3] == (1980, 1, 1) for e in entries)

    @property
    def version(self):
        return int(self.app["AppVersion"][:2])

    def missing_fonts(self):
        """Fonts that our conversion replaced by one of other widths, sorted. None when there is no output."""
        try:
            with open(self.pdf[:-4] + ".json", encoding="utf-8") as f:
                report = json.load(f)
        except (OSError, ValueError):
            return None
        out = set()
        for w in report.get("warnings", ()):
            if w["kind"] == "FontSubstituted":
                name, _, used = w["detail"].partition(": ")
                if (name.lower(), used.lower()) not in SAME_WIDTHS and name.lower() not in BULLETS:
                    out.add(name)
        return sorted(out)


def pick(ext, ids=(), folders=(None, None)):
    """The files of a format that Office wrote last, only those named in `ids` (by id or part of the path) if given. They come
    from the development set, or from a folder and one with the PDFs of LibreOffice."""
    items, _ = sets.load("dev", None if folders[0] else sets.data_dir(), folders[1], folders[0])
    out = []
    for item in items:
        if item["ext"] != ext or ids and not any(i in item["id"] or i in item["source"] for i in ids):
            continue
        try:
            f = File(item)
        except source.Unreadable:
            continue
        if f.by_office:
            out.append(f)
    return out


def convert(files, binary, jobs=2):
    """Converts the files whose output is missing or was made by another program than this one."""
    os.makedirs(os.path.join(OUT, "pdf"), exist_ok=True)
    seen = os.stat(binary)
    mark = "%s %d %d" % (os.path.realpath(binary), seen.st_mtime_ns, seen.st_size)
    running = []
    for f in files:
        stem = f.pdf[:-4]
        if os.path.exists(stem + ".json") and _text(stem + ".by") == mark:
            continue
        for p in (f.pdf, stem + ".json"):
            if os.path.exists(p):
                os.remove(p)
        if len(running) >= jobs:
            running.pop(0).wait()
        running.append(subprocess.Popen([binary, "--warnings", stem + ".json", f.source, f.pdf],
                                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
        with open(stem + ".by", "w", encoding="utf-8") as out:
            out.write(mark)
    for p in running:
        p.wait()


def _text(path):
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except OSError:
        return None


def read_pdf(path):
    """The open PDF, or None when there is none or it is broken."""
    if not path or not os.path.exists(path):
        return None
    try:
        return pdfread.Document(path)
    except Exception:
        return None
