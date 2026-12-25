"""Looks for public repositories that keep an Office file beside the PDF that Office exported from it. See docs/truth.md.

    find_pairs.py files WORK QUERIES     searches GitHub for Office files whose names have the words in QUERIES, one search a line
    find_pairs.py repos WORK QUERIES     searches GitHub for repositories instead: many more, with fewer hits
    find_pairs.py commits WORK QUERIES   searches the messages of commits: "Delete report.xlsx" is what the web page of GitHub writes
    find_pairs.py trees WORK             lists the files of what was found, and the names that exist in both forms; runs until stopped
    find_pairs.py collect WORK PAIRS     fetches, checks and keeps pairs in PAIRS/dev and PAIRS/private2; runs until stopped
    find_pairs.py tidy PAIRS             takes out files that were found twice; run it when nothing else runs
    find_pairs.py sources PAIRS          writes tools/truth/pairs.jsonl from the development half, with the licences

All steps go on where they were stopped, and may run at the same time. Everything fetched is untrusted. A repository belongs to
one half as a whole. Of the private halves nothing but numbers is printed. WORK/skip.txt may name repositories to leave out, and
WORK/hashes.txt the SHA-256 of files that are not wanted again.
"""
import collections
import hashlib
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pairs  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
KEPT, TRIED = 3, 12             # files of a format from one repository
WORKBOOKS = 5                   # the same as KEPT for workbooks, which are scarce
CLASSES = {"office": "", "mac": "-mac", "acrobat": "-acrobat", "print": "-print"}
FOLDERS = [half + end for half in ("dev", "private", "private2") for end in CLASSES.values()]
LICENCES = (("GNU AFFERO", "AGPL"), ("GNU LESSER", "LGPL"), ("GNU GENERAL PUBLIC", "GPL"), ("Apache License", "Apache-2.0"),
            ("Mozilla Public", "MPL-2.0"), ("Permission is hereby granted, free of charge", "MIT"), ("unlicense", "Unlicense"),
            ("Redistribution and use in source", "BSD"), ("CC0", "CC0"), ("Attribution-NonCommercial-ShareAlike", "CC-BY-NC-SA"),
            ("Attribution-NonCommercial-NoDerivat", "CC-BY-NC-ND"), ("Attribution-NonCommercial", "CC-BY-NC"),
            ("Attribution-ShareAlike", "CC-BY-SA"), ("Attribution-NoDerivat", "CC-BY-ND"), ("Creative Commons", "CC-BY"))
# Papers about a person are not pointed at in public.
PERSONAL = re.compile(r"(?i)resume|r\xe9sum\xe9|curriculum.?vitae|(?<![a-z])cv(?![a-z])|cover.?letter|lebenslauf|\u5c65\u6b74|\u7b80\u5386|\u8077\u52d9\u7d4c\u6b74")
lock = threading.Lock()
checks = threading.Semaphore(6)     # they take processor time, everything else waits for the network


def read(path):
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.endswith("\n")]


def append(path, value):
    with lock, open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(value) + "\n")


def in_threads(count, todo, work):
    def run(number):
        while True:
            work(number, todo.get()[-1])
    for number in range(count):
        threading.Thread(target=run, args=(number,), daemon=True).start()


def listed(path):
    if not os.path.exists(path):
        return set()
    with open(path, encoding="utf-8") as f:
        return set(f.read().split())


# ---- searching

PLACES = {"files": "code", "repos": "repositories", "commits": "commits"}


def ask(path):
    """An answer of the API of GitHub, or None. Waits when there were too many questions."""
    for wait in (30, 60, 90, 90, 90, 90, 0):
        done = subprocess.run(["gh", "api", path], capture_output=True, text=True)
        if done.returncode == 0:
            return json.loads(done.stdout)
        if not re.search("rate limit|try again|HTTP 429", done.stderr, re.I) or not wait:
            return None
        told = re.search(r"try again in ([\d.]+)s", done.stderr)
        time.sleep(min(90, float(told[1]) + 1) if told else wait)


def search(work, listing, kind):
    """Adds the names of repositories to repos.jsonl. GitHub allows 10 searches of code and 30 of other things a minute."""
    asked = {q["query"] for q in read(os.path.join(work, "queries.jsonl"))}
    seen = {r["repo"] for r in read(os.path.join(work, "repos.jsonl"))} | listed(os.path.join(work, "skip.txt"))
    with open(listing, encoding="utf-8") as f:
        queries = [line.strip() for line in f if line.strip()]
    for query in queries:
        if kind + query in asked:
            continue
        before, answered = len(seen), False
        for page in range(1, 11):
            began = time.monotonic()
            found = ask("search/%s?q=%s&per_page=100&page=%d" % (PLACES[kind], urllib.parse.quote(query), page))
            if not found:
                break
            answered = True
            for item in found["items"]:
                name = (item.get("repository") or item)["full_name"]
                if name not in seen:
                    seen.add(name)
                    append(os.path.join(work, "repos.jsonl"), {"repo": name, "kind": kind, "query": query})
            time.sleep(max(0, (6.3 if kind == "files" else 2.2) - (time.monotonic() - began)))
            if page * 100 >= found["total_count"]:
                break
        if answered:
            append(os.path.join(work, "queries.jsonl"), {"query": kind + query, "new": len(seen) - before})
        print(query, len(seen) - before, flush=True)


# ---- names that exist in both forms

def plain(path):
    """The name of a file without what may differ between both forms of it."""
    stem, ext = os.path.splitext(os.path.basename(path).lower())
    if ext == ".pdf":
        stem = re.sub(r"[._ -]?(docx?|pptx?|xlsx?)$", "", stem)
    return re.sub(r"[\s_.-]+", "", stem)


def match_names(files):
    """[(source, its hash, pdf, its hash)] for files given as (path, hash): beside each other, in sister directories, or alone of their name.
    Where that finds nothing, PDFs beside the file count that share a part of its name, since PDFs of workbooks are often named after a sheet
    or a date. It is much the same as nothing: of 520 lists of files without a PDF of the same name 10 gave a pair, of 243 of workbooks one."""
    named, beside = collections.defaultdict(list), collections.defaultdict(list)
    for path, digest in files:
        if path.lower().endswith(".pdf"):
            named[plain(path)].append((path, digest))
            beside[os.path.dirname(path)].append((path, digest))
    out = []
    for path, digest in files:
        name = plain(path)
        if not path.lower().endswith(tuple("." + e for e in pairs.FORMATS)) or os.path.basename(path).startswith("~$") or len(name) < 2:
            continue
        room, some = os.path.dirname(path), named.get(name, [])
        same = [p for p in some if os.path.dirname(p[0]) == room]
        near = [p for p in some if room and os.path.dirname(os.path.dirname(p[0])) == os.path.dirname(room)]
        found = (same or near or (some if len(some) == 1 else []))[:1]
        if not found and len(name) > 2 and len(beside[room]) <= 200:
            other = [(plain(p[0]), p) for p in beside[room]]
            found = [p for n, p in sorted(other, key=lambda o: abs(len(o[0]) - len(name))) if len(n) > 2 and (n in name or name in n)][:3]
        for pdf, pdf_digest in found:
            out.append((path, digest, pdf, pdf_digest))
    return out


def same_name(names):
    return plain(names[0]) == plain(names[2])


def list_files(repo):
    """The commit at the head of a repository and its files. Fetches the names only."""
    with tempfile.TemporaryDirectory() as room:
        def git(*args):
            return subprocess.run(["git", *args], capture_output=True, timeout=60, env=dict(os.environ, GIT_TERMINAL_PROMPT="0"))
        if git("clone", "-q", "--bare", "--depth", "1", "--filter=blob:none", "https://github.com/" + repo, room).returncode:
            return None, []
        commit = git("-C", room, "rev-parse", "HEAD").stdout.decode().strip()
        names = git("-C", room, "ls-tree", "-r", "-z", "HEAD").stdout.decode("utf-8", "surrogateescape")
    files = []
    for line in names.split("\0"):
        kind, _, path = line.partition("\t")
        if kind.split()[1:2] == ["blob"]:
            files.append((path, kind.split()[2]))
    return commit, files


def trees(work):
    out = os.path.join(work, "trees.jsonl")
    known = {t["repo"] for t in read(out)} | listed(os.path.join(work, "skip.txt"))
    todo = queue.PriorityQueue()

    def one(_, repo):
        try:
            commit, files = list_files(repo)
        except (subprocess.TimeoutExpired, OSError):
            commit, files = None, []
        append(out, {"repo": repo, "commit": commit, "pairs": match_names(files)})
    in_threads(48, todo, one)
    while True:
        # The first repositories of every query come before the second ones, so that no query holds up the others.
        turns = collections.Counter()
        for n, r in enumerate(read(os.path.join(work, "repos.jsonl"))):
            turns[r["query"]] += 1
            if r["repo"] not in known:
                known.add(r["repo"])
                todo.put((turns[r["query"]], n, r["repo"]))
        print("%d repositories to list" % todo.qsize(), flush=True)
        time.sleep(30)


# ---- keeping what fits

def check(*args):
    """What pair_check.py says, None when it fails, takes too long or too much memory."""
    try:
        with checks:
            done = subprocess.run(["bash", "-c", 'ulimit -v 2500000; exec python3 -I "$@"', "check", os.path.join(HERE, "pair_check.py"), *args],
                                  capture_output=True, timeout=60, env=dict(os.environ, OPENBLAS_NUM_THREADS="1"))
        return json.loads(done.stdout)
    except (subprocess.TimeoutExpired, ValueError):
        return None


def names_office(data):
    """Whether a PDF names one of the programs where it says what made it: most PDFs are sorted out by this, without reading them."""
    said = []
    for m in re.finditer(rb"/(?:Producer|Creator)\s*(?:\(((?:\\.|[^\\)])*)\)|<([0-9A-Fa-f\s]*)>)|<(?:pdf:Producer|xmp:CreatorTool)>([^<]*)", data, re.S):
        value = m[1] or m[3] or b""
        if m[2]:
            digits = re.sub(rb"\s", b"", m[2]).decode()
            value = bytes.fromhex(digits + "0" * (len(digits) % 2))
        said.append(value.replace(b"\0", b""))
    # Without any such words they are in a compressed object, and the whole file is searched instead.
    return any(word in text for text in said or [data.replace(b"\0", b"")] for word in (b"Microsoft", b"PDFMaker", b"Quartz")) or not said and b"/ObjStm" in data


def half(repo):
    """Where the pairs of a repository go. The first 611 pairs were split evenly into `dev` and `private` by another hash."""
    return "private2" if hashlib.sha256(b"split2" + repo.lower().encode()).digest()[0] % 3 == 0 else "dev"


def alike(a, b):
    """The likeness of two texts, 0 to 1, from their `marks`."""
    both = set(sorted(set(a) | set(b))[:128])
    return len(both & set(a) & set(b)) / len(both) if min(len(a), len(b)) >= 8 else float(a == b)


def keep(out, repo, commit, ext, names, room, used, others, texts):
    """Fetches one pair and puts it in its half. Says what became of it. `used` holds the hashes of what is there already, `others` the
    marks in git of PDFs that no program of Office made, and `texts` the marks of the texts."""
    path, _, pdf_path, pdf_mark = names
    source, pdf = os.path.join(room, "source"), os.path.join(room, "pdf")
    if pdf_mark in others:
        return "PDF of another program"
    if not pairs.download(repo, commit, pdf_path, pdf):
        return "not fetched"
    with open(pdf, "rb") as f:
        made = names_office(f.read()) and check("origin", pdf)
    if not made or not made["class"]:
        others.add(pdf_mark)
        return "PDF of another program"
    if (made["ext"] or "xlsx") != ext:
        return "PDF of another format"
    if not pairs.download(repo, commit, path, source):
        return "not fetched"
    found = check("match", source, pdf)
    if not found or not found["ok"]:
        return found and found["why"] or "unreadable"
    marks = {pairs.file_hash(source), pairs.file_hash(pdf)}
    with lock:
        if marks & used or any(alike(found["marks"], t["marks"]) > (0.3 if t.get("repo") == repo else 0.7) for t in texts):
            return "known"
        used.update(marks)
        texts.append({"repo": repo, "marks": found["marks"]})
    folder = os.path.join(out, half(repo) + CLASSES[made["class"]])
    name = hashlib.sha256((repo + "\0" + path).encode("utf-8", "surrogateescape")).hexdigest()[:10]
    entry = {"id": name, "ext": ext, "repo": repo, "commit": commit, "source": path, "pdf": pdf_path, "source_sha256": pairs.file_hash(source),
             "pdf_sha256": pairs.file_hash(pdf), "hidden_sheets": found.get("hidden_sheets", []), "producer": made["producer"],
             "hours_late": found.get("hours_late")}
    if entry["hidden_sheets"]:
        pairs.hide_sheets(source, source + ".hidden", entry["hidden_sheets"])
        source += ".hidden"
    target = os.path.join(folder, name + "." + ext)
    shutil.move(source, target)
    shutil.move(pdf, target + ".pdf")
    append(os.path.join(folder, "sources.jsonl"), entry)
    append(os.path.join(out, "marks.jsonl"), {"id": name, "repo": repo, "marks": found["marks"]})
    return "kept"


def tidy(out):
    """Keeps one entry for each pair, and one pair for each source and each PDF, whatever half or class they are in."""
    used, dropped = set(), 0
    for folder in FOLDERS:
        entries = {e["id"]: e for e in read(os.path.join(out, folder, "sources.jsonl"))}
        kept = []
        for e in entries.values():
            marks = {e["source_sha256"], e["pdf_sha256"]}
            if marks & used:
                dropped += 1
                for end in ("", ".pdf"):
                    os.remove(os.path.join(out, folder, e["id"] + "." + e["ext"] + end))
            else:
                used |= marks
                kept.append(e)
        if entries:
            with open(os.path.join(out, folder, "sources.jsonl"), "w", encoding="utf-8") as f:
                f.writelines(json.dumps(e) + "\n" for e in kept)
    print("%d pairs taken out" % dropped)


def collect(work, out, most):
    for folder in FOLDERS:
        os.makedirs(os.path.join(out, folder), exist_ok=True)
        if folder.startswith("private"):
            open(os.path.join(out, folder, "PRIVATE"), "w").close()
    log = os.path.join(work, "collected.jsonl")
    done = {(r["repo"], r["ext"]) for r in read(log)}
    todo, have, tried, others = queue.PriorityQueue(), collections.Counter(), set(), set()
    used = listed(os.path.join(work, "hashes.txt")) | {e[k] for f in FOLDERS for e in read(os.path.join(out, f, "sources.jsonl"))
                                                      for k in ("source_sha256", "pdf_sha256")}

    texts = read(os.path.join(out, "marks.jsonl"))

    def one(_, job):
        repo, commit, ext, some = job
        if have[ext] >= most:
            return
        results, done_with = collections.Counter(), set()
        for names in sorted(some, key=lambda p: (not same_name(p), hashlib.sha256(p[1].encode()).digest()))[:TRIED * 2 if ext == "xlsx" else TRIED]:
            with lock:
                known = (names[1], names[3]) in tried or names[1] in done_with or names[3] in done_with
                tried.add((names[1], names[3]))
            if not known:
                with tempfile.TemporaryDirectory(dir=work) as room:
                    result = keep(out, repo, commit, ext, names, room, used, others, texts)
                results[result] += 1
                if result == "kept":
                    done_with.update((names[1], names[3]))
            # A repository whose first PDFs all come from other programs is left early.
            if results["kept"] >= (WORKBOOKS if ext == "xlsx" else KEPT) or results["PDF of another program"] + results["not fetched"] >= 5 and not results["kept"]:
                break
        append(log, {"repo": repo, "ext": ext, "results": results})
    in_threads(24, todo, one)
    n = 0
    while True:
        for t in read(os.path.join(work, "trees.jsonl")):
            by = collections.defaultdict(list)
            for p in t["pairs"]:
                by[p[0].rsplit(".", 1)[1].lower()].append(p)
            for ext, some in by.items():
                if (t["repo"], ext) not in done:
                    done.add((t["repo"], ext))
                    n += 1
                    todo.put((not any(map(same_name, some)), ext != "xlsx", n, (t["repo"], t["commit"], ext, some)))
        counts = collections.Counter((f, r["ext"]) for f in FOLDERS for r in read(os.path.join(out, f, "sources.jsonl")))
        for ext in pairs.FORMATS:
            have[ext] = counts["dev", ext] + counts["private2", ext]
        print("%d to look at; " % todo.qsize() + ", ".join("%s %s %d" % (*k, v) for k, v in sorted(counts.items())), flush=True)
        time.sleep(30)


# ---- the list for the repository

def licence(repo, commit, files):
    """The licence that a file at the root of the repository states, "other" for one that is not known, or "none"."""
    for path, _ in files:
        if re.match(r"(licen[cs]e|copying|unlicense)[^/]*$", path, re.I):
            with tempfile.TemporaryDirectory() as room:
                target = os.path.join(room, "licence")
                if not pairs.download(repo, commit, path, target):
                    return "other"
                with open(target, encoding="utf-8", errors="replace") as f:
                    text = " ".join(f.read(20000).split()).lower()
            return next((name for words, name in LICENCES if words.lower() in text), "other")
    return "none"


def sources(out):
    target = os.path.join(HERE, "pairs.jsonl")
    known = {(e["repo"], e["commit"]): e["licence"] for e in read(target)}
    lines, personal = [], 0
    entries = [dict(e, set=f) for f in FOLDERS if f.startswith("dev") for e in read(os.path.join(out, f, "sources.jsonl"))]
    for e in sorted(entries, key=lambda e: e["id"]):
        if PERSONAL.search(e["source"]):
            personal += 1
            continue
        key = e["repo"], e["commit"]
        if key not in known:
            known[key] = licence(*key, list_files(e["repo"])[1])
        lines.append(json.dumps(dict(e, licence=known[key])) + "\n")
    with open(target, "w", encoding="utf-8") as f:
        f.writelines(lines)
    print("%d pairs of %d repositories, %d personal papers left out" % (len(lines), len({json.loads(line)["repo"] for line in lines}), personal))


def main():
    command, folder, *more = sys.argv[1:] + [""] * (3 - len(sys.argv))
    if command in PLACES and more[0]:
        os.makedirs(folder, exist_ok=True)
        search(folder, more[0], command)
    elif command == "trees" and folder:
        trees(folder)
    elif command == "collect" and more[0]:
        collect(folder, more[0], int(more[1]) if len(more) > 1 else 400)
    elif command == "tidy" and folder:
        tidy(folder)
    elif command == "sources" and folder:
        sources(folder)
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
