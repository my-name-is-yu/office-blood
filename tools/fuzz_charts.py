"""Damages the chart parts of real packages and draws them.

    blood build --release -o out/chart_draw office.tools.chart_draw.main
    python3 -I tools/fuzz_charts.py out/chart_draw WORK_DIR COUNT SEED FILE...

Numbers become extreme, elements disappear, move or repeat. Prints the packages that make the program trap, hang or
take long, and keeps them in WORK_DIR.
"""
import os, random, re, subprocess, sys, zipfile

VALUES = ["", "-1", "0", "1", "1e308", "-1e308", "1e-300", "NaN", "INF", "4294967295", "-2147483648", "9999999", "65535", "0.0000001", "2958466", "abc"]


def damage(text, r):
    for _ in range(r.randint(1, 6)):
        how = r.random()
        if how < 0.55:
            spots = list(re.finditer(r'(?<=")[-\w.%]*(?=")|(?<=<c:v>)[^<]*(?=</c:v>)|(?<=">)[^<]*(?=</cx:pt>)', text))
            if not spots:
                continue
            m = r.choice(spots)
            text = text[: m.start()] + r.choice(VALUES) + text[m.end():]
        else:
            spots = [m for m in re.finditer(r"<(cx?:\w+)(?: [^>]*)?(?:/>|>.*?</\1>)", text, re.S) if m.end() - m.start() < 20000]
            if not spots:
                continue
            m = r.choice(spots)
            if how < 0.75:
                text = text[: m.start()] + text[m.end():]
            else:
                at = r.choice(spots).start()
                text = text[:at] + m.group(0) * r.choice([1, 1, 2, 30]) + text[at:]
    return text


def main():
    program, work, count, seed, files = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), sys.argv[5:]
    os.makedirs(work, exist_ok=True)
    bad = 0
    for i in range(count):
        r = random.Random(seed + i)
        source = r.choice(files)
        path = os.path.join(work, f"fuzz_{seed + i}.pptx")
        with zipfile.ZipFile(source) as z, zipfile.ZipFile(path, "w") as out:
            for n in z.namelist():
                data = z.read(n)
                if re.search(r"chart(Ex)?\d*\.xml$", n):
                    data = damage(data.decode("utf8", "replace"), r).encode()
                out.writestr(n, data)
        try:
            p = subprocess.run([program, work, path], capture_output=True, text=True, timeout=20)
            took = re.search(r" (\d+) us", p.stderr)
            slow = took and int(took.group(1)) > 2_000_000
            fine = p.returncode in (0, 1) and not slow
            what = f"status {p.returncode} {p.stderr[-300:]}" if not fine else ""
        except subprocess.TimeoutExpired:
            fine, what = False, "timeout"
        pdf = path[:-5] + ".pdf"
        if os.path.exists(pdf):
            os.remove(pdf)
        if fine:
            os.remove(path)
        else:
            bad += 1
            print(path, os.path.basename(source), what, flush=True)
    print(f"{count} packages, {bad} bad")


main()
