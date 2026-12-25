"""Runs out/fuzz over a range of cases: starts it again after a trap, stops it when a case hangs, and lists what it found.

    python3 -I tools/fuzz.py TARGET LIST FIRST COUNT [--jobs N] [--hang SECONDS] [--memory GB] [--plain]

Each line of the result is `case kind detail`; `out/fuzz TARGET LIST CASE save FILE` writes the bytes of a case.
"""
import argparse, os, resource, selectors, subprocess, threading, time

p = argparse.ArgumentParser()
p.add_argument("target"), p.add_argument("list"), p.add_argument("first", type=int), p.add_argument("count", type=int)
p.add_argument("--jobs", type=int, default=2), p.add_argument("--hang", type=float, default=15)
p.add_argument("--memory", type=float, default=3), p.add_argument("--plain", action="store_true")
a = p.parse_args()
program = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "out", "fuzz")
lock = threading.Lock()
found, made = {}, []


def note(case, kind, detail):
    with lock:
        print(case, kind, detail, flush=True)
        found[kind] = found.get(kind, 0) + 1


def limit():
    size = int(a.memory * (1 << 30))
    resource.setrlimit(resource.RLIMIT_AS, (size, size))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))


def work(first, end):
    while first < end:
        count = "plain" if a.plain else str(end - first)
        r = subprocess.Popen([program, a.target, a.list, str(first), count], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             env={**os.environ, "BLOOD_THREADS": "2"}, preexec_fn=limit)
        threads_err = []
        t = threading.Thread(target=lambda: threads_err.append(r.stderr.read()))
        t.start()
        os.set_blocking(r.stdout.fileno(), False)
        s = selectors.DefaultSelector()
        s.register(r.stdout, selectors.EVENT_READ)
        case, tail, done, hung, last = first, b"", False, False, time.monotonic()
        while True:
            if not s.select(1.0):
                if time.monotonic() - last > a.hang:
                    hung = True
                    r.kill()
                    break
                continue
            data = os.read(r.stdout.fileno(), 65536)
            if not data:
                break
            last = time.monotonic()
            *lines, tail = (tail + data).split(b"\n")
            for line in lines:
                w = line.decode(errors="replace").split(" ", 1)
                if w[0] == "done":
                    done = True
                    with lock:
                        made.append(int(w[1]))
                elif len(w) == 1:
                    case = int(w[0])
                else:
                    note(w[0], "SLOW" if int(w[1].split()[0]) > 1500 else "LARGE", w[1])
        r.wait(), t.join()
        if done:
            return
        said = " / ".join(threads_err[0].decode(errors="replace").strip().split("\n")[:6])
        note(case, "HANG" if hung else "TRAP", f"status {r.returncode}: {said}")
        first = case + 1


if a.plain:
    a.count = sum(1 for x in open(a.list) if x.strip()) - a.first
share = a.count if a.plain else (a.count + a.jobs - 1) // a.jobs
threads = [threading.Thread(target=work, args=(b, min(b + share, a.first + a.count))) for b in range(a.first, a.first + a.count, share)]
start = time.monotonic()
for t in threads:
    t.start()
for t in threads:
    t.join()
print(f"{a.target}: {a.count} cases in {time.monotonic() - start:.0f} s, {sum(made)} parts or files came out, found {found}")
