"""The programs that can be scored. Each turns one source file into a PDF and says how that went:
{"outcome", "wall", "cpu", "rss", "report", "stderr"}. `outcome` is ok, error (refused in an orderly way), crash or
timeout; `report` is the warnings report, or None when the program has none."""
import json
import math
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TIME_LIMIT = 60         # seconds, from SCOPE.md
GRACE = 5


class Launcher:
    def __init__(self):
        self.p = subprocess.Popen([sys.executable, "-I", "-S", os.path.join(HERE, "launch.py")],
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)

    def run(self, argv, timeout, cwd=None):
        self.p.stdin.write(json.dumps({"argv": argv, "timeout": timeout, "cwd": cwd}) + "\n")
        self.p.stdin.flush()
        return json.loads(self.p.stdout.readline())

    def close(self):
        self.p.stdin.close()
        self.p.wait()
        self.p.stdout.close()


def _load(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def is_pdf(path):
    try:
        with open(path, "rb") as f:
            return f.read(5) == b"%PDF-"
    except OSError:
        return False


class Blood:
    name = "office-blood"
    measured = True

    def __init__(self, binary, extra=(), limit=TIME_LIMIT):
        self.binary, self.extra, self.limit = os.path.abspath(binary), list(extra), limit
        self.launcher = Launcher()

    def convert(self, item, source, out, work):
        report = os.path.join(work, "warnings.json")
        for p in (out, report):
            if os.path.exists(p):
                os.remove(p)
        r = self.launcher.run([self.binary, *self.extra, "--time-limit", str(self.limit), "--warnings", report, source, out],
                              self.limit + GRACE, work)
        r["report"], r["limit"] = _load(report), self.limit
        r["outcome"] = self.judge(r, is_pdf(out))
        if r["outcome"] != "ok" and os.path.exists(out):
            os.remove(out)
        return r

    @staticmethod
    def judge(r, made):
        """Exit status 1 with an error in the report is an orderly refusal. Anything else without output is a crash."""
        if r["status"] == "timeout":
            return "timeout"
        if r["status"] == 0 and made:
            return "ok"
        if r["status"] == 1 and isinstance(r["report"], dict) and "error" in r["report"]:
            said = str(r["report"]["error"]).lower()
            return "timeout" if "time" in said and "limit" in said or (r.get("wall") or 0) >= r.get("limit", math.inf) else "error"
        return "crash"

    def png(self, source, work):
        """Converts to PNG. Returns {"outcome"} and "files", one for each page in order."""
        room = os.path.join(work, "png")
        shutil.rmtree(room, ignore_errors=True)
        os.makedirs(room)
        report = os.path.join(room, "warnings.json")
        r = self.launcher.run([self.binary, *self.extra, "--time-limit", str(self.limit), "--warnings", report, source,
                               os.path.join(room, "out.png")], self.limit + GRACE, work)
        r["report"], r["limit"] = _load(report), self.limit
        files = [os.path.join(room, f) for f in os.listdir(room) if f.startswith("out") and f.endswith(".png")]
        files.sort(key=lambda f: int("".join(filter(str.isdigit, os.path.basename(f))) or 0))
        return {"outcome": self.judge(r, bool(files)), "files": files}

    def batch(self, sources, out_dir, work):
        report = os.path.join(work, "batch.json")
        r = self.launcher.run([self.binary, *self.extra, "--warnings", report, "--batch", out_dir, *sources],
                              30 + 10 * len(sources), work)
        return r

    def size(self):
        return os.path.getsize(self.binary)

    def close(self):
        self.launcher.close()


class Soffice:
    name = "soffice"
    measured = True

    def __init__(self, binary="soffice", limit=TIME_LIMIT):
        self.binary, self.limit = binary, limit
        self.launcher = Launcher()

    def _argv(self, work, out_dir, sources):
        return [self.binary, "-env:UserInstallation=file://" + os.path.join(work, "profile"), "--headless",
                "--convert-to", "pdf", "--outdir", out_dir, *sources]

    def convert(self, item, source, out, work):
        # Under its own name, which a header may show, but with the extension of its format.
        stem = os.path.splitext(os.path.basename(source))[0]
        copy = os.path.join(work, stem + "." + item["ext"])
        shutil.copyfile(source, copy)
        made = os.path.join(work, stem + ".pdf")
        if os.path.exists(made):
            os.remove(made)
        r = self.launcher.run(self._argv(work, work, [copy]), self.limit, work)
        os.remove(copy)
        r["report"] = None
        if r["status"] == "timeout":
            r["outcome"] = "timeout"
        elif is_pdf(made):
            shutil.move(made, out)
            r["outcome"] = "ok"
        else:
            r["outcome"] = "error" if r["status"] in (0, 1) else "crash"
        return r

    def batch(self, sources, out_dir, work):
        return self.launcher.run(self._argv(work, out_dir, sources), 30 + 20 * len(sources), work)

    def size(self):
        return None

    def close(self):
        self.launcher.close()


class Folder:
    """PDFs made before, named <id>.pdf. Nothing about speed or memory is known."""
    name = "folder"
    measured = False

    def __init__(self, directory):
        self.directory = directory

    def convert(self, item, source, out, work):
        made = os.path.join(self.directory, item["id"] + ".pdf")
        ok = is_pdf(made)
        if ok and os.path.abspath(made) != os.path.abspath(out):
            shutil.copyfile(made, out)
        report = _load(os.path.join(self.directory, item["id"] + ".json"))
        return {"outcome": "ok" if ok else "error", "wall": None, "cpu": None, "rss": None, "report": report, "stderr": ""}

    def size(self):
        return None

    def close(self):
        pass


def make(cfg):
    if cfg["kind"] == "office-blood":
        return Blood(cfg["bin"], cfg.get("extra", ()), cfg.get("limit", TIME_LIMIT))
    if cfg["kind"] == "soffice":
        return Soffice(limit=cfg.get("limit", TIME_LIMIT))
    return Folder(cfg["dir"])
