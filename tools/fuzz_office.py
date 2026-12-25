"""Damages the XML inside Office files in ways that keep it well formed, converts them, and lists traps, hangs and large cases.

    python3 -I tools/fuzz_office.py PROGRAM LIST WORK_DIR FIRST COUNT [--jobs N] [--seconds S]

LIST has a path on each line. A case number always gives the same file; cases that failed stay in WORK_DIR.
"""
import argparse, os, random, re, subprocess, time, zipfile
from concurrent.futures import ThreadPoolExecutor

p = argparse.ArgumentParser()
p.add_argument("program"), p.add_argument("list"), p.add_argument("work"), p.add_argument("first", type=int), p.add_argument("count", type=int)
p.add_argument("--jobs", type=int, default=2), p.add_argument("--seconds", type=float, default=20)
a = p.parse_args()
files = [l for l in open(a.list, encoding="utf-8").read().splitlines() if l]
NUMBERS = ["0", "-1", "1", "2147483647", "-2147483648", "9223372036854775807", "-9223372036854775808", "1e308", "NaN", "0.0000001", "",
           "100000", "-100000", "21600000", "5400000", "4294967295", "99999999999", "x"]


def damage(text, r):
    for _ in range(r.randint(1, 12)):
        how = r.random()
        if how < 0.6:
            found = [m.span(1) for m in re.finditer(r'(?<!xmlns)="(-?\d[^"]*)"', text)]
            if not found:
                continue
            s, e = r.choice(found)
            text = text[:s] + r.choice(NUMBERS) + text[e:]
        elif how < 0.75:
            found = [m.span(1) for m in re.finditer(r' (?!xmlns)[\w:]+="([a-zA-Z]\w*)"', text)]
            if len(found) < 2:
                continue
            (s, e), (s2, e2) = r.choice(found), r.choice(found)
            text = text[:s] + text[s2:e2] + text[e:]
        else:
            # A whole element, removed or repeated.
            found = [m.span() for m in re.finditer(r"<([\w:]+)(?: [^<>]*)?(?:/>|>[^<]*</\1>)", text)]
            if not found:
                continue
            s, e = r.choice(found)
            text = text[:s] + text[s:e] * r.choice([0, 0, 2, 50, 3000]) + text[e:]
    return text


def case(i):
    r = random.Random(i)
    source = r.choice(files)
    out = os.path.join(a.work, f"{i}{os.path.splitext(source)[1]}")
    try:
        with zipfile.ZipFile(source) as z, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as o:
            names = z.namelist()
            parts = [n for n in names if n.endswith(".xml") and "Content_Types" not in n and "docProps" not in n]
            hit = set(r.sample(parts, min(len(parts), r.randint(1, 5))))
            for n in names:
                data = z.read(n)
                o.writestr(n, damage(data.decode("utf-8", "replace"), r) if n in hit else data)
    except (zipfile.BadZipFile, OSError, NotImplementedError, RuntimeError):
        return None
    pdf = out + ".pdf"
    with open(out + ".err", "w+b") as err:
        run = subprocess.Popen([a.program, out, pdf], stdout=subprocess.DEVNULL, stderr=err)
        end = time.monotonic() + a.seconds
        while True:
            pid, code, used = os.wait4(run.pid, os.WNOHANG)
            if pid:
                break
            if time.monotonic() > end:
                run.kill()
                os.wait4(run.pid, 0)
                break
            time.sleep(0.003)
        run.returncode = 0
        err.seek(0)
        said = err.read(300)
    status = os.waitstatus_to_exitcode(code) if pid else "hang"
    bad = None if status in (0, 1) and used.ru_maxrss < 900_000 else f"status {status} {used.ru_maxrss // 1000} MB {said!r}"
    os.remove(out + ".err")
    if os.path.exists(pdf):
        os.remove(pdf)
    if bad:
        return f"{i} {bad} {source}"
    os.remove(out)


os.makedirs(a.work, exist_ok=True)
with ThreadPoolExecutor(a.jobs) as pool:
    found = 0
    for line in pool.map(case, range(a.first, a.first + a.count)):
        if line:
            found += 1
            print(line, flush=True)
print("done", a.count, "cases,", found, "bad")
