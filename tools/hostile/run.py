"""Makes hostile Office files, each with one way of asking for endless work, and converts them to PDF and PNG.

    python3 -I tools/hostile/run.py PROGRAM WORK_DIR [NAME...] [--jobs N] [--all]

A NAME is a part of the name of a case, such as `docx-notes`. The result lists the cases that trap, take more than 60 s or
hold more than `--memory` MB, and with `--all` the others too. An error in the report of the program is a fine result: these
files ask for more than any program can give. The files and what they became stay in WORK_DIR.
"""
import argparse, importlib.util, os, resource, subprocess, sys, threading, time
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))


def load(name):
    spec = importlib.util.spec_from_file_location("hostile_" + name, os.path.join(HERE, name + ".py"))
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def limit():
    """No case takes the memory of other programs on the machine: it fails well before."""
    resource.setrlimit(resource.RLIMIT_AS, (3 << 30, 3 << 30))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))


def convert(program, source, out, seconds, extra):
    start = time.monotonic()
    p = subprocess.Popen([program, *extra, source, out], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, preexec_fn=limit)
    said = []
    reader = threading.Thread(target=lambda: said.append(p.stderr.read()))
    reader.start()
    timer = threading.Timer(seconds, p.kill)
    timer.start()
    _, status, used = os.wait4(p.pid, 0)
    timer.cancel()
    p.returncode = os.waitstatus_to_exitcode(status)
    reader.join()
    return p.returncode, time.monotonic() - start, used.ru_maxrss // 1024, said[0].decode(errors="replace").strip()


def make(name, path):
    """Writes the file of a case. A process of its own does this: the memory it takes would count for the program started after it."""
    with open(path, "wb") as f:
        f.write(all_cases()[name][1]())


def all_cases():
    load("package")
    out = {}
    for name in ["docx", "xlsx", "pptx", "charts", "packages"]:
        out.update(load(name).cases())
    return out


def main():
    if sys.argv[1:2] == ["--make"]:
        return make(*sys.argv[2:4])
    p = argparse.ArgumentParser()
    p.add_argument("program"), p.add_argument("work"), p.add_argument("names", nargs="*")
    p.add_argument("--jobs", type=int, default=2), p.add_argument("--all", action="store_true"), p.add_argument("--memory", type=int, default=1100)
    p.add_argument("--slow", type=float, default=62, help="list cases that take longer than this many seconds")
    a = p.parse_args()
    os.makedirs(a.work, exist_ok=True)
    cases = [(name, kind) for name, (kind, _) in all_cases().items() if not a.names or any(n in name for n in a.names)]

    def work(case):
        name, kind = case
        source = os.path.join(a.work, f"{name}.{kind}")
        subprocess.run([sys.executable, "-I", os.path.abspath(__file__), "--make", name, source], check=True)
        rows = []
        for out in ("pdf", "png"):
            status, took, peak, said = convert(a.program, source, os.path.join(a.work, f"{name}.{out}"), 90, ["--dpi", "48"] if out == "png" else [])
            bad = status not in (0, 1) or status == 1 and not said or peak > a.memory or took > a.slow
            rows.append((bad, f"{'BAD ' if bad else 'ok  '}{name:44} {out} status {status:3} {took:6.2f} s {peak:5} MB {said[:200]}"))
        return rows

    failed = 0
    with ThreadPoolExecutor(a.jobs) as pool:
        for rows in pool.map(work, cases):
            for bad, row in rows:
                failed += bad
                if bad or a.all:
                    print(row, flush=True)
    print(f"{len(cases)} files, {failed} bad conversions")
    return 1 if failed else 0


sys.exit(main())
