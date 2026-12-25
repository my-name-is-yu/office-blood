#!/usr/bin/env python3
"""Writes the synthetic business files to out/corpus/{pptx,xlsx,docx}. See README.md beside this file."""
import argparse
import io
import os
import re
import subprocess
import sys
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
ROOT = os.path.join(os.path.dirname(os.path.dirname(HERE)), "out")


def settle(data):
    """The package with fixed times, also in the workbooks inside it, so that the same code gives the same bytes."""
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as source, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for i in source.infolist():
            part = source.read(i)
            if i.filename.endswith(".xlsx"):
                part = settle(part)
            elif i.filename == "docProps/core.xml":
                part = re.sub(rb"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(\.\d+)?Z", b"2025-01-06T00:00:00Z", part)
            info = zipfile.ZipInfo(i.filename, (2025, 1, 6, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, part)
    return out.getvalue()


def references(made, folder):
    """Converts the files with LibreOffice, format by format."""
    with tempfile.TemporaryDirectory() as profile:
        for ext in sorted({p.rsplit(".", 1)[1] for p in made}):
            out = os.path.join(folder, ext)
            os.makedirs(out, exist_ok=True)
            subprocess.run(["soffice", "-env:UserInstallation=file://" + profile, "--headless", "--convert-to", "pdf", "--outdir", out]
                           + [p for p in made if p.endswith("." + ext)], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=600)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", default=os.path.join(ROOT, "corpus"))
    p.add_argument("--ext", default="pptx,xlsx,docx")
    p.add_argument("--references", action="store_true", help="also convert them with LibreOffice into OUT-ref")
    a = p.parse_args()
    made = []
    for ext in a.ext.split(","):
        import decks
        import papers
        import sheets
        folder = os.path.join(a.out, ext)
        os.makedirs(folder, exist_ok=True)
        for path in {"pptx": decks, "xlsx": sheets, "docx": papers}[ext].make(folder):
            with open(path, "rb") as f:
                data = settle(f.read())
            with open(path, "wb") as f:
                f.write(data)
            made.append(path)
    print("%d files -> %s" % (len(made), a.out))
    if a.references:
        references(made, a.out.rstrip("/") + "-ref")
        print("references -> %s-ref" % a.out.rstrip("/"))


if __name__ == "__main__":
    main()
