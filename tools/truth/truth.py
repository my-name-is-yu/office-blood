"""Compares our output and LibreOffice's with values that Microsoft Office saved in its files. See docs/truth.md."""
import argparse
import collections
import json
import os
import statistics
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import office  # noqa: E402
import sheets  # noqa: E402
import slides  # noqa: E402
import words  # noqa: E402

CHECKS = {"docx": words.observe, "pptx": slides.observe, "xlsx": sheets.observe}


def gather(ext, ids, folders, binary, jobs):
    """Every observation of a format as a list of records, those of a file together."""
    files = office.pick(ext, ids, folders)
    office.convert(files, binary, jobs)
    out = []
    for f in files:
        missing = f.missing_fonts()
        for o in CHECKS[ext](f):
            out.append({"id": f.id, "source": os.path.basename(f.source), "missing": missing, "check": o.check, "place": o.place,
                        "truth": o.truth, "ours": o.ours, "theirs": o.theirs, "slack": o.slack,
                        "ok": o.agrees("ours"), "ref_ok": o.agrees("theirs")})
    return out


def table(records):
    """Prints one line for each check: how many values, and how many of them ours and LibreOffice's agree with."""
    print("%-28s %6s %6s %8s %8s %9s %9s %9s %9s" % ("check", "files", "values", "ours", "LO", "only ours", "only LO", "ours off", "LO off"))
    for title, some in (("fonts of the same widths", [r for r in records if r["missing"] == []]),
                        ("other fonts", [r for r in records if r["missing"]])):
        print("-- " + title)
        by = collections.defaultdict(list)
        for r in some:
            by[r["check"]].append(r)
        for check, rs in by.items():
            share = lambda k: "%.1f%%" % (100 * sum(r[k] for r in rs) / len(rs))
            known = any(r["theirs"] is not None for r in rs)
            print("%-28s %6d %6d %8s %8s %9d %9d %9s %9s" % (
                check, len({r["id"] for r in rs}), len(rs), share("ok"), share("ref_ok") if known else "-",
                sum(r["ok"] and not r["ref_ok"] for r in rs) if known else 0, sum(r["ref_ok"] and not r["ok"] for r in rs),
                _off(rs, "ours"), _off(rs, "theirs")))


def _off(rs, side):
    """The mean difference from the truth of the numbers of one side, each counted up to 20."""
    d = [r[side] - r["truth"] for r in rs if isinstance(r["truth"], (int, float)) and isinstance(r[side], (int, float))]
    return "%+.2f" % statistics.mean(max(-20, min(20, v)) for v in d) if d else "-"


def main():
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("--ext", choices=sorted(CHECKS), action="append")
    a.add_argument("--id", action="append", default=[], help="part of an id or path; may be given again")
    a.add_argument("--src-dir", type=os.path.abspath, help="take the files from this folder and not from the development set")
    a.add_argument("--ref-dir", type=os.path.abspath, help="the PDFs that LibreOffice makes of them, with the same names")
    a.add_argument("--bin", default=os.path.join(office.REPO, "out", "office-blood"))
    a.add_argument("--jobs", type=int, default=2)
    a.add_argument("--fails", metavar="CHECK", help="list the values of a check that ours do not agree with")
    a.add_argument("--list", action="store_true", help="list every value")
    a.add_argument("--saved", action="store_true", help="show the values of the run before instead of measuring again")
    a.add_argument("--montage", metavar="PNG", help="the saved pictures of slides named by --id, our pages and LibreOffice's side by side")
    a = a.parse_args()
    if a.montage:
        slides.montage(sorted(office.pick("pptx", a.id), key=lambda f: [i in f.id or i in f.source for i in a.id].index(True)), a.montage)
        return
    store = os.path.join(office.OUT, "observations.json")
    if a.saved:
        with open(store, encoding="utf-8") as f:
            records = json.load(f)
    else:
        records = []
        for ext in a.ext or CHECKS:
            records += gather(ext, a.id, (a.src_dir, a.ref_dir), os.path.abspath(a.bin), a.jobs)
        os.makedirs(office.OUT, exist_ok=True)
        with open(store, "w", encoding="utf-8") as f:
            json.dump(records, f, indent=0)
    for r in records:
        if a.list or a.fails == r["check"] and not r["ok"]:
            print("%s %s %-14s truth %s ours %s LO %s  %s%s" % (r["id"][:8], r["source"][:40], r["check"], r["truth"], r["ours"], r["theirs"],
                                                         r["place"], "  missing: " + ", ".join(r["missing"]) if r["missing"] else ""))
    table(records)


if __name__ == "__main__":
    main()
