#!/usr/bin/env python3
"""Scores a converter against reference PDFs by the acceptance criteria in SCOPE.md. See README.md beside this file."""
import argparse
import collections
import json
import multiprocessing as mp
import multiprocessing.connection
import os
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import causes
import engines
import judge
import sets

REPO = sets.REPO
RUNS = os.path.join(REPO, "out", "score")
SCORING_LIMIT = 180     # seconds for reading and comparing the PDFs of one file, on top of the conversion
MIN_PRIVATE = 20        # files per format, below which an aggregate would describe single files


# ---- many files ----------------------------------------------------------------------------------------

def worker(conn, cfg, run_dir, keep):
    import cache
    import onefile
    work = tempfile.mkdtemp(prefix="score-")
    engine = engines.make(cfg)
    store = cache.Cache(cfg.get("cache"))
    try:
        while True:
            item = conn.recv()
            if item is None:
                break
            pdf = os.path.join(run_dir, "pdf", item["id"] + ".pdf") if keep else os.path.join(work, "out.pdf")
            try:
                if cfg.get("stable"):
                    rec = onefile.check_stable(item, engine, pdf, work, cfg["png"])
                else:
                    rec = onefile.score_file(item, engine, pdf, work, store, cfg.get("png", False))
            except Exception as e:
                import traceback
                rec = {"id": item["id"], "ext": item["ext"], "name": item["name"], "has_ref": item["ref"] is not None, "foreign": False,
                       "outcome": "ok", "wall": None, "cpu": None, "rss": None,
                       "unreadable": "the scorer failed: %s\n%s" % (e, traceback.format_exc(limit=-3))}
            conn.send(rec)
    except (EOFError, KeyboardInterrupt):
        pass
    finally:
        engine.close()
        shutil.rmtree(work, ignore_errors=True)


def run_all(items, cfg, run_dir, jobs, keep, progress):
    """Scores every item in `jobs` processes. A process that dies or hangs, as on a PDF that breaks the PDF library,
    costs only its own file."""
    ctx = mp.get_context("fork")
    # Long references first, so that no process is left with one of them at the end.
    todo = collections.deque(sorted(items, key=lambda i: -(os.path.getsize(i["ref"]) if i["ref"] else 0)))
    out, live = [], {}

    def start():
        ours, theirs = ctx.Pipe()
        p = ctx.Process(target=worker, args=(theirs, cfg, run_dir, keep), daemon=False)
        p.start()
        theirs.close()
        live[ours] = [p, None, 0.0]
        give(ours)

    def give(conn):
        slot = live[conn]
        if todo:
            slot[1] = todo.popleft()
            slot[2] = time.monotonic() + cfg.get("limit", engines.TIME_LIMIT) + engines.GRACE + SCORING_LIMIT
            conn.send(slot[1])
        else:
            slot[1] = None
            conn.send(None)
            slot[0].join()
            conn.close()
            del live[conn]

    def lost(conn, why):
        p, item, _ = live.pop(conn)
        if p.is_alive():
            p.kill()
        p.join()
        conn.close()
        out.append({"id": item["id"], "ext": item["ext"], "name": item["name"], "has_ref": item["ref"] is not None, "foreign": False,
                    "outcome": "ok", "wall": None, "cpu": None, "rss": None, "unreadable": why})
        if todo:
            start()

    for _ in range(min(jobs, len(items))):
        start()
    began = shown = time.monotonic()
    while live:
        for conn in multiprocessing.connection.wait(list(live), timeout=1.0):
            try:
                rec = conn.recv()
            except EOFError:
                lost(conn, "the scoring process died on this PDF")
                continue
            out.append(rec)
            give(conn)
        now = time.monotonic()
        for conn in [c for c, s in live.items() if s[1] is not None and now > s[2]]:
            lost(conn, "scoring this PDF took too long")
        if progress and now - shown > 10:
            shown = now
            print("%d of %d files, %.0fs" % (len(out), len(items), now - began), file=sys.stderr, flush=True)
    out.sort(key=lambda r: r["id"])
    return out


# ---- runs on disk --------------------------------------------------------------------------------------

def run_path(name):
    return name if os.sep in name else os.path.join(RUNS, name)


def dump(path, value):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".part", "w", encoding="utf-8") as f:
        json.dump(value, f, ensure_ascii=False, indent=1)
    os.replace(path + ".part", path)


def load_run(name):
    path = os.path.join(run_path(name), "run.json")
    if not os.path.isfile(path):
        sys.exit("score: no run " + name)
    with open(path, encoding="utf-8") as f:
        meta = json.load(f)
    if not meta["private"]:
        with open(os.path.join(run_path(name), "records.json"), encoding="utf-8") as f:
            meta["records"] = json.load(f)
    return meta


def refuse_private(meta, what):
    if meta["private"]:
        sys.exit("score: this run is of a private set: only aggregate numbers are kept, so there is no " + what)


def worst(records, engine, base, n):
    """(severity, record) of the `n` worst files."""
    ranked = sorted(((judge.severity(r, judge.items(r, engine, (base or {}).get(r["id"]))), r) for r in records),
                    key=lambda x: (-x[0], x[1]["id"]))
    return [x for x in ranked[:n] if x[0] > 0.05]


def print_worst(records, engine, base, n):
    for s, r in worst(records, engine, base, n):
        print("%5.2f %s %s  %s" % (s, r["id"], r["name"].split("/")[-1], "; ".join(judge.reasons(r, engine))))


def engine_config(a):
    if a.pdf_dir:
        return {"kind": "folder", "dir": os.path.abspath(a.pdf_dir)}
    if a.candidate == "soffice":
        return {"kind": "soffice", "limit": a.time_limit}
    binary = os.path.abspath(a.bin)
    if not os.access(binary, os.X_OK):
        sys.exit("score: no program at %s; build it with: blood build --release -o %s" % (binary, a.bin))
    extra = []
    for d in a.font_dir or ():
        extra += ["--font-dir", os.path.abspath(d)]
    # LibreOffice made the references of both sets with the settings of the United States; Excel shows numbers by those of its user.
    if not getattr(a, "src_dir", None) and "--locale" in subprocess.run([binary, "--help"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True).stdout:
        extra += ["--locale", "en-US"]
    return {"kind": "office-blood", "bin": binary, "extra": extra, "limit": a.time_limit}


def listed(path):
    """The ids in a file, or on the standard input for `-`: the first word of each line. Lines that start with # are left out."""
    with sys.stdin if path == "-" else open(path, encoding="utf-8") as f:
        return {line.split()[0] for line in f if line.strip() and not line.startswith("#")}


def pick(a):
    """The items to score and whether they are private."""
    items, private = sets.load(a.set, a.data, a.ref_dir, a.src_dir, a.private)
    if a.ext:
        wanted = set(a.ext.lower().split(","))
        items = [i for i in items if i["ext"] in wanted]
    if private and (a.id or a.list):
        sys.exit("score: single files of a private set cannot be scored")
    if a.id:
        items = [i for i in items if any(i["id"].startswith(x) or x in i["name"] for x in a.id)]
    if a.list:
        wanted = listed(a.list)
        items = [i for i in items if i["id"] in wanted]
        unknown = wanted - {i["id"] for i in items}
        if unknown:
            print("score: not in the set: " + " ".join(sorted(unknown)[:10]), file=sys.stderr)
    if a.sample:
        items = sets.sample(items, a.sample)
    if not items:
        sys.exit("score: no files match")
    if private:
        for ext, n in collections.Counter(i["ext"] for i in items).items():
            if n < MIN_PRIVATE:
                sys.exit("score: %d %s files of a private set are too few to stay anonymous; the least is %d" % (n, ext, MIN_PRIVATE))
    return items, private


def cmd_run(a):
    import cache
    items, private = pick(a)
    cfg = engine_config(a)
    if a.pdf_dir and private and not a.private:
        pass
    name = a.name or ("holdout" if private else a.set.replace(os.sep, "_")) + "-" + (a.candidate if not a.pdf_dir else "folder")
    run_dir = run_path(name)
    if os.path.isdir(run_dir):
        if not os.path.exists(os.path.join(run_dir, "run.json")) and os.listdir(run_dir):
            sys.exit("score: %s exists and is not a run" % run_dir)
        shutil.rmtree(run_dir)
    os.makedirs(os.path.join(run_dir, "pdf"))
    dump(os.path.join(run_dir, "run.json"), {"private": private, "engine": cfg["kind"], "finished": False})
    cfg["png"] = not a.no_png
    # Of a private set nothing stays on disk but the aggregates.
    cfg["cache"] = None if private or a.no_cache else os.path.abspath(a.cache or cache.default_dir(a.data))
    began = time.monotonic()
    records = run_all(items, cfg, run_dir, a.jobs, not private, not a.quiet)
    engine_name = "soffice" if a.pdf_dir and a.as_soffice else cfg["kind"] if cfg["kind"] != "folder" else "office-blood"
    base = None
    if a.baseline == "soffice":
        # Only in memory, so that item 6 can be judged on a private set as well.
        room = tempfile.mkdtemp(prefix="score-base-")
        base = {r["id"]: r for r in run_all(items, {"kind": "soffice", "limit": a.time_limit, "cache": cfg["cache"]}, room, a.jobs, False, not a.quiet)}
        shutil.rmtree(room, ignore_errors=True)
    elif a.baseline:
        meta = load_run(a.baseline)
        if not meta["finished"]:
            sys.exit("score: the baseline run did not finish")
        if not meta["private"]:
            base = {r["id"]: r for r in meta["records"]}
        else:
            print("note: a private baseline keeps no single files, so item 6 compares medians only", file=sys.stderr)
    probe = engines.make(cfg)
    size = probe.size()
    probe.close()
    speed = None
    speed_file = os.path.join(run_path(a.speed), "speed.json") if a.speed else None
    if speed_file:
        with open(speed_file, encoding="utf-8") as f:
            speed = json.load(f)
    summary = judge.aggregate(records, engine_name, base, size, speed)
    if a.baseline and base is None:
        for ext, d in summary["formats"].items():
            b = meta["summary"]["formats"].get(ext)
            if b:
                d["median_of_baseline"] = b["difference_median"]
    meta = {"private": private, "engine": engine_name, "set": a.set if not a.src_dir else "folder", "finished": True,
            "seconds": round(time.monotonic() - began, 1), "summary": summary, "time": time.strftime("%Y-%m-%d %H:%M:%S"),
            "candidate": cfg if not private else {"kind": cfg["kind"]}}
    if private:
        shutil.rmtree(os.path.join(run_dir, "pdf"))
    else:
        for r in records:
            r["items"] = judge.items(r, engine_name, (base or {}).get(r["id"]))
            dump(os.path.join(run_dir, "files", r["id"] + ".json"), r)
        refs = {i["id"]: [i["source"], i["ref"]] for i in items}
        dump(os.path.join(run_dir, "refs.json"), refs)
        dump(os.path.join(run_dir, "records.json"), records)
    dump(os.path.join(run_dir, "run.json"), meta)
    print(judge.table(summary))
    if private:
        print("\nprivate set: aggregate numbers only")
    else:
        kinds = collections.Counter(k for r in records for k in (r.get("report") or {}).get("kinds", ()))
        if kinds:
            print("\nwarnings, files: " + ", ".join("%s %d" % kv for kv in kinds.most_common(20)))
        errors = collections.Counter((r.get("error") or r.get("stderr") or r["outcome"]).strip().splitlines()[-1][:90]
                                     for r in records if r["outcome"] != "ok" and not r["foreign"])
        if errors:
            print("no output, files: " + "; ".join("%s (%d)" % kv for kv in errors.most_common(8)))
        print("\nworst files")
        print_worst(records, engine_name, base, a.worst)
    print("\n%d files in %.0fs -> %s" % (len(records), meta["seconds"], run_dir))


def cmd_report(a):
    meta = load_run(a.run)
    if meta["private"]:
        if a.causes or a.ids or a.fails or a.id or a.list or a.cause:
            refuse_private(meta, "list of files")
        print(judge.table(meta["summary"]))
        return
    rs = [r for r in meta["records"] if not a.ext or r["ext"] in a.ext.split(",")]
    if a.fails:
        rs = [r for r in rs if r["items"].get(a.fails) is False]
    if a.id:
        rs = _find({"records": rs}, a.id)
    if a.list:
        wanted = listed(a.list)
        rs = [r for r in rs if r["id"] in wanted]
    if a.cause:
        rs = [r for r in rs if any(a.cause in c for c in causes.classes(r))]
    if a.ids:
        for r in rs:
            print(r["id"], r["name"].split("/")[-1])
        return
    if not a.causes:
        print(judge.table(meta["summary"]))
        print("\nworst files")
        print_worst(rs, meta["engine"], None, a.worst)
        return
    print(causes.table(rs, sets.FORMATS))
    print("\nworst files")
    for s, r in worst(rs, meta["engine"], None, a.worst):
        print("%5.2f %s %s  %s" % (s, r["id"], r["name"].split("/")[-1], "; ".join(causes.classes(r)) or "; ".join(judge.reasons(r, meta["engine"]))))
        for line in causes.describe(r):
            print("        " + line)


def cmd_show(a):
    meta = load_run(a.run)
    refuse_private(meta, "single file")
    for r in _find(meta, a.id):
        r = dict(r)
        if r.get("report"):
            r["report"] = {**r["report"], "warnings": r["report"]["warnings"][:12]}
        print(json.dumps(r, ensure_ascii=False, indent=1))


def _find(meta, ids):
    out = [r for r in meta["records"] if any(r["id"].startswith(x) or x in r["name"] for x in ids)]
    if not out:
        sys.exit("score: no such file in the run")
    return out


def cmd_montage(a):
    import montage
    meta = load_run(a.run)
    refuse_private(meta, "montage")
    with open(os.path.join(run_path(a.run), "refs.json"), encoding="utf-8") as f:
        refs = json.load(f)
    for r in _find(meta, a.id)[:a.limit]:
        made = montage.make(os.path.join(run_path(a.run), "pdf", r["id"] + ".pdf"), refs[r["id"]][1],
                            os.path.join(run_path(a.run), "montage", r["id"]), a.pages, r)
        for p in made:
            print(p)


def cmd_compare(a):
    old, new = load_run(a.old), load_run(a.new)
    exts = [e for e in sets.FORMATS if e in old["summary"]["formats"] and e in new["summary"]["formats"]]
    print("%-22s" % "" + "".join("%-26s" % e for e in exts))
    for key, title in (("ok", "converted"), ("unstable", "crashes, hangs"), ("clean", "honestly clean"), ("pages", "page count"), ("lines", "line breaks"),
                       ("places", "places"), ("text", "text"), ("line_f1_mean", "mean line agreement"), ("within_mean", "mean share of places"),
                       ("difference_median", "image, median"), ("difference_mean", "image, mean"), ("wall_median", "seconds, median"), ("rss_median", "memory, median")):
        cells = []
        for e in exts:
            x, y = old["summary"]["formats"][e].get(key), new["summary"]["formats"][e].get(key)
            cells.append("-" if x is None or y is None else "%s -> %s" % tuple("%d" % v if isinstance(v, int) else "%.3f" % v for v in (x, y)))
        print("%-22s" % title + "".join("%-26s" % c for c in cells))
    if old["private"] or new["private"]:
        print("\nprivate set: aggregate numbers only")
        return
    before = {r["id"]: r for r in old["records"]}
    worse, better = [], []
    for r in new["records"]:
        p = before.get(r["id"])
        if not p:
            continue
        down, up = _changes(p, r, old["engine"], new["engine"])
        if down:
            worse.append((judge.severity(p, p["items"]) - judge.severity(r, r["items"]), r, down))
        elif up:
            better.append((judge.severity(p, p["items"]) - judge.severity(r, r["items"]), r, up))
    for title, found in (("regressions", sorted(worse, key=lambda x: x[0])), ("improvements", sorted(better, key=lambda x: -x[0]))):
        print("\n%s: %d files" % (title, len(found)))
        for _, r, what in found[:a.limit]:
            print("  %s %s  %s" % (r["id"], r["name"].split("/")[-1], "; ".join(what)))
    common = len(set(before) & {r["id"] for r in new["records"]})
    if common < max(len(before), len(new["records"])):
        print("\n%d files are in both runs; the tables above cover each run in full" % common)
    if worse and a.fail_on_regression:
        sys.exit(1)


def _changes(p, r, old_engine, new_engine):
    down, up = [], []
    if p["outcome"] != r["outcome"]:
        rank = {"ok": 0, "error": 1, "timeout": 2, "crash": 2}
        (down if rank[r["outcome"]] >= rank[p["outcome"]] else up).append("%s -> %s" % (p["outcome"], r["outcome"]))
        return down, up
    for k in ("clean", "pages", "lines", "places", "text"):
        x, y = p["items"].get(k), r["items"].get(k)
        if x is not None and y is not None and x != y:
            (up if y else down).append(k)
    c, d = p.get("compare"), r.get("compare")
    if c and d:
        for name, x, y, step in (("lines", c["lines"]["f1"], d["lines"]["f1"], 0.02), ("places", c["within"], d["within"], 0.05),
                                 ("image", -c["difference"], -d["difference"], 0.02)):
            if abs(y - x) >= step and not any(w.split()[0] == name for w in down + up):
                (up if y > x else down).append("%s %.2f -> %.2f" % (name, abs(x), abs(y)))
    if p.get("text") and r.get("text") and abs(p["text"]["recall"] - r["text"]["recall"]) >= 0.02 and "text" not in down + up:
        (up if r["text"]["recall"] > p["text"]["recall"] else down).append("text %.2f -> %.2f" % (p["text"]["recall"], r["text"]["recall"]))
    return down, up


def cmd_stable(a):
    """Item 1 alone, over the development and the holdout set together. Of the holdout set only the counts are shown."""
    cfg = {**engine_config(a), "stable": True, "png": not a.no_png}
    if cfg["kind"] != "office-blood":
        sys.exit("score: only the program itself can be checked")
    began = time.monotonic()
    groups = {name: sets.load(name, a.data)[0] for name in ("dev", "holdout")}
    held = {i["id"] for i in groups["holdout"]}
    if held & {i["id"] for i in groups["dev"]}:
        sys.exit("score: the two sets overlap")
    items = [i for g in groups.values() for i in g]
    room = tempfile.mkdtemp(prefix="score-stable-")
    try:
        records = run_all(items, cfg, room, a.jobs, False, not a.quiet)
    finally:
        shutil.rmtree(room, ignore_errors=True)
    print("%-22s" % "" + "".join("%-12s" % t for t in ("files", "converted", "refused", "crashed", "timed out", "over 1 GB", "item 1")))
    # Without a word from the scoring process nothing is known, which is no pass.
    passed = lambda r: judge.stable(r) and not r.get("unreadable")
    failed = 0
    for name in groups:
        for ext in sets.FORMATS:
            rs = [r for r in records if (r["id"] in held) == (name == "holdout") and r["ext"] == ext]
            bad = sum(not passed(r) for r in rs)
            failed += bad
            either = lambda what: sum(what in (r["outcome"], (r.get("png") or {}).get("outcome")) for r in rs)
            row = [len(rs), sum(r["outcome"] == "ok" for r in rs), sum(r["outcome"] == "error" for r in rs), either("crash"), either("timeout"),
                   sum((r["rss"] or 0) > 1024 for r in rs), "ok" if not bad else "%d FAIL" % bad]
            print("%-22s" % (name + " " + ext) + "".join("%-12s" % v for v in row))
    shown = [r for r in records if r["id"] not in held]
    for r in shown:
        if not passed(r):
            said = (r.get("unreadable") or r.get("stderr") or "").strip().splitlines()
            print("  %s %s  %s%s, %.0f MB, %.1fs  %s" % (r["id"], r["name"].split("/")[-1], r["outcome"], ", PNG " + r["png"]["outcome"] if r.get("png") else "",
                                                        r["rss"] or 0, r["wall"] or 0, said[-1][:160] if said else ""))
    for title, key, form in (("slowest", "wall", "%.1fs"), ("most memory", "rss", "%.0fMB")):
        top = sorted(shown, key=lambda r: -(r[key] or 0))[:5]
        print("%s: %s" % (title, ", ".join("%s %s %s" % (r["id"], r["name"].split("/")[-1], form % (r[key] or 0)) for r in top)))
    print("%d files in %.0fs, %d fail item 1" % (len(records), time.monotonic() - began, failed))
    if failed:
        sys.exit(1)


def cmd_speed(a):
    """Times single processes and a batch, one after another, for the program and for LibreOffice."""
    items, private = pick(a)
    cfg = engine_config(a)
    if cfg["kind"] == "folder":
        sys.exit("score: a folder of PDFs has no speed")
    work = tempfile.mkdtemp(prefix="speed-")
    out = {}
    programs = [("", engines.make(cfg))]
    if not a.no_baseline and cfg["kind"] != "soffice":
        programs.append(("base_", engines.make({"kind": "soffice"})))
    try:
        for ext in sets.FORMATS:
            some = [i for i in items if i["ext"] == ext and i["ref"]]
            some = sets.sample(some, a.count)
            if not some:
                continue
            d = out[ext] = {"files": len(some)}
            for prefix, engine in programs:
                room = os.path.join(work, prefix or "own")
                os.makedirs(os.path.join(room, "out"), exist_ok=True)
                walls, rss, good = [], [], []
                engine.convert(some[0], some[0]["source"], os.path.join(room, "one.pdf"), room)     # profile and file cache
                for i in some:
                    tries = [engine.convert(i, i["source"], os.path.join(room, "one.pdf"), room) for _ in range(a.repeat)]
                    r = min(tries, key=lambda r: (r["outcome"] != "ok", r["wall"]))
                    # Giving up is not fast: a file without output takes the whole time limit.
                    walls.append(r["wall"] if r["outcome"] == "ok" else max(r["wall"], a.time_limit))
                    rss.append(r["rss"])
                    if r["outcome"] == "ok":
                        good.append(i)
                d[prefix + "converted"] = len(good)
                d[prefix + "one"], d[prefix + "rss"] = judge.median(walls), judge.median(rss)
                if good:
                    copies = []
                    for k, i in enumerate(good):
                        c = os.path.join(room, "%03d.%s" % (k, ext))
                        shutil.copyfile(i["source"], c)
                        copies.append(c)
                    r = engine.batch(copies, os.path.join(room, "out"), room)
                    made = sum(engines.is_pdf(os.path.join(room, "out", "%03d.pdf" % k)) for k in range(len(good)))
                    d[prefix + "batch"], d[prefix + "batch_made"] = (r["wall"] + a.time_limit * (len(good) - made)) / len(good), made
                    d[prefix + "batch_rss"] = r["rss"]
                    shutil.rmtree(os.path.join(room, "out"))
                    for c in copies:
                        os.remove(c)
            f = lambda k, s="%.3fs": "-" if d.get(k) is None else s % d[k]
            print("%s  %d files  one process %s, LibreOffice %s  |  batch %s, LibreOffice %s  |  peak %s, batch %s, LibreOffice %s" % (
                ext, d["files"], f("one"), f("base_one"), f("batch"), f("base_batch"), f("rss", "%.0fMB"), f("batch_rss", "%.0fMB"), f("base_rss", "%.0fMB")), flush=True)
    finally:
        for _, engine in programs:
            engine.close()
        shutil.rmtree(work, ignore_errors=True)
    size = programs[0][1].size()
    if size:
        print("executable %.1fMB" % (size / 1e6))
    path = os.path.join(run_path(a.name or "speed"), "speed.json")
    dump(path, out)
    print("-> " + path)


def main(argv=None):
    p = argparse.ArgumentParser(prog="score", description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)

    def choosing(s):
        s.add_argument("--set", default="dev", help="dev, holdout, or a manifest file (default dev)")
        s.add_argument("--data", help="directory with ref/ and lo/")
        s.add_argument("--src-dir", help="score the Office files in this directory instead of a set")
        s.add_argument("--ref-dir", help="directory with the reference PDFs, such as those exported by Office")
        s.add_argument("--private", action="store_true", help="treat the set as private: aggregate numbers only")
        s.add_argument("--ext", help="formats, such as pptx or pptx,docx")
        s.add_argument("--id", action="append", help="files whose id starts with this or whose name contains it")
        s.add_argument("--list", metavar="FILE", help="files with the ids in FILE, one a line; - reads the standard input")
        s.add_argument("--sample", type=int, metavar="N", help="N files, the same ones each time")
        s.add_argument("--candidate", choices=("office-blood", "soffice"), default="office-blood")
        s.add_argument("--bin", default=os.path.join(REPO, "out", "office-blood"))
        s.add_argument("--pdf-dir", help="score the PDFs <id>.pdf in this directory")
        s.add_argument("--font-dir", action="append", help="passed on to the program")
        s.add_argument("--time-limit", type=int, default=engines.TIME_LIMIT)
        s.add_argument("--name", help="name of the run, or a path for it")

    s = sub.add_parser("run", help="convert and score a set")
    choosing(s)
    s.add_argument("--jobs", type=int, default=4)
    s.add_argument("--baseline", help="for item 6: a run of LibreOffice against the same references, or `soffice` to make one now, which a private set needs")
    s.add_argument("--cache", metavar="DIR", help="where work done before is kept for all worktrees (default $OFFICE_SCORE_CACHE, or score-cache beside the data)")
    s.add_argument("--no-cache", action="store_true", help="work everything out again")
    s.add_argument("--no-png", action="store_true", help="skip the check that PNG output looks like the PDF")
    s.add_argument("--speed", help="a run made by the speed command, for items 8 and 9")
    s.add_argument("--as-soffice", action="store_true", help="with --pdf-dir: the PDFs come from LibreOffice")
    s.add_argument("--worst", type=int, default=20)
    s.add_argument("--quiet", action="store_true")
    s.set_defaults(fn=cmd_run)
    s = sub.add_parser("stable", help="item 1 only, over all files of both sets: crashes, hangs and memory")
    s.add_argument("--data", help="directory with ref/ and lo/")
    s.add_argument("--bin", default=os.path.join(REPO, "out", "office-blood"))
    s.add_argument("--font-dir", action="append", help="passed on to the program")
    s.add_argument("--time-limit", type=int, default=engines.TIME_LIMIT)
    s.add_argument("--jobs", type=int, default=4)
    s.add_argument("--no-png", action="store_true", help="skip the conversion to PNG")
    s.add_argument("--quiet", action="store_true")
    s.set_defaults(fn=cmd_stable, pdf_dir=None, candidate="office-blood")
    s = sub.add_parser("speed", help="time the program and LibreOffice on an otherwise idle machine")
    choosing(s)
    s.add_argument("--count", type=int, default=15, help="files per format")
    s.add_argument("--repeat", type=int, default=1, help="take the best of so many")
    s.add_argument("--no-baseline", action="store_true")
    s.set_defaults(fn=cmd_speed)
    s = sub.add_parser("report", help="print a run again")
    s.add_argument("run")
    s.add_argument("--ext")
    s.add_argument("--fails", choices=("stable", "clean", "pages", "lines", "places", "text"), help="only files that fail this item")
    s.add_argument("--worst", type=int, default=40)
    s.add_argument("--causes", action="store_true", help="count the classes of failure, and say of each file where it first differs and by how much")
    s.add_argument("--cause", metavar="TEXT", help="only files with a class of failure that contains this")
    s.add_argument("--id", action="append", help="only files whose id starts with this or whose name contains it")
    s.add_argument("--list", metavar="FILE", help="only the ids in FILE")
    s.add_argument("--ids", action="store_true", help="print nothing but ids and names, for --list")
    s.set_defaults(fn=cmd_report)
    s = sub.add_parser("show", help="everything known about a file")
    s.add_argument("run")
    s.add_argument("id", nargs="+")
    s.set_defaults(fn=cmd_show)
    s = sub.add_parser("montage", help="PNG with the output, the reference and the difference side by side")
    s.add_argument("run")
    s.add_argument("id", nargs="+")
    s.add_argument("--pages", help="such as 1 or 1-3; by default the three worst")
    s.add_argument("--limit", type=int, default=10, help="files")
    s.set_defaults(fn=cmd_montage)
    s = sub.add_parser("compare", help="what changed between two runs")
    s.add_argument("old")
    s.add_argument("new")
    s.add_argument("--limit", type=int, default=40)
    s.add_argument("--fail-on-regression", action="store_true")
    s.set_defaults(fn=cmd_compare)
    a = p.parse_args(argv)
    try:
        a.fn(a)
    except sets.SetError as e:
        sys.exit("score: " + str(e))


if __name__ == "__main__":
    main()
