"""The sets of files to score, and which of them are private."""
import hashlib
import json
import os

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
FORMATS = ("pptx", "xlsx", "docx")


class SetError(Exception):
    pass


def data_dir(given=None):
    """The directory that holds `ref/` and `lo/`: --data, $OFFICE_SCORE_DATA, out/score-data, or one above the worktree."""
    tries = [given] if given else [os.environ.get("OFFICE_SCORE_DATA"), os.path.join(REPO, "out", "score-data")]
    if not given:
        d = REPO
        while os.path.dirname(d) != d:
            d = os.path.dirname(d)
            tries.append(d)
    for d in tries:
        if d and os.path.isfile(os.path.join(d, "ref", "dev.json")):
            return d
    raise SetError("no scoring data found: pass --data DIR or set OFFICE_SCORE_DATA to the directory with ref/dev.json and lo/")


def accepted_dir(folder):
    """The directory of the references with tracked changes accepted, beside that of a set. `accept_changes.py` fills it."""
    return folder.rstrip(os.sep) + "-accepted"


def _inside(path, directory):
    a, b = os.path.realpath(path), os.path.realpath(directory)
    return a == b or a.startswith(b + os.sep)


def load(name, data, ref_dir=None, src_dir=None, private=False):
    """Returns (items, private). An item is {"id", "ext", "source", "ref"}, `ref` None when there is no reference, and has
    `accepted` when tracked changes are accepted in the reference."""
    items = []
    if src_dir:
        # The programs run in directories of their own.
        src_dir, ref_dir = os.path.abspath(src_dir), ref_dir and os.path.abspath(ref_dir)
        if not os.path.isdir(src_dir):
            raise SetError("no directory " + src_dir)
        for root, dirs, files in os.walk(src_dir):
            dirs.sort()
            for f in sorted(files):
                stem, ext = os.path.splitext(f)
                ext = ext[1:].lower()
                if ext not in FORMATS or f.startswith("~$"):
                    continue
                rel = os.path.relpath(os.path.join(root, stem), src_dir)
                ref = _reference(ref_dir or src_dir, rel, ext)
                items.append({"id": (rel + "-" + ext).replace(os.sep, "--"), "ext": ext, "source": os.path.join(root, f), "ref": ref, "name": f})
        private = private or os.path.exists(os.path.join(src_dir, "PRIVATE"))
    else:
        manifest = name if name.endswith(".json") else os.path.join(data_dir(data), "ref", name + ".json")
        if not os.path.isfile(manifest):
            raise SetError("no set called " + name)
        base = data_dir(data)
        with open(manifest, encoding="utf-8") as f:
            entries = json.load(f)
        folder = ref_dir or os.path.join(os.path.dirname(os.path.abspath(manifest)), os.path.splitext(os.path.basename(manifest))[0])
        for e in entries:
            ref, accepted = os.path.join(folder, e["id"] + ".pdf"), os.path.join(accepted_dir(folder), e["id"] + ".pdf")
            item = {"id": e["id"], "ext": e["ext"], "source": os.path.join(base, "lo", e["path"]),
                    "ref": ref if os.path.isfile(ref) else None, "name": e["path"]}
            if os.path.isfile(accepted):
                item.update(ref=accepted, accepted=True)
            items.append(item)
        private = private or "holdout" in os.path.basename(manifest)
    return items, private or _touches_holdout(items, data)


def _reference(folder, rel, ext):
    for candidate in (rel + "-" + ext + ".pdf", rel + "." + ext + ".pdf", rel + ".pdf"):
        p = os.path.join(folder, candidate)
        if os.path.isfile(p):
            return p
    return None


def _touches_holdout(items, data):
    """A set that has a holdout file in it is private however it was named."""
    try:
        base = data_dir(data)
        with open(os.path.join(base, "ref", "holdout.json"), encoding="utf-8") as f:
            held = json.load(f)
    except (SetError, OSError, ValueError):
        return False
    ids = {e["id"] for e in held}
    paths = {os.path.realpath(os.path.join(base, "lo", e["path"])) for e in held}
    folder = os.path.join(base, "ref", "holdout")
    return any(i["id"] in ids or os.path.realpath(i["source"]) in paths
               or (i["ref"] and (_inside(i["ref"], folder) or _inside(i["ref"], accepted_dir(folder)))) for i in items)


def sample(items, n):
    """`n` files, the same ones each time and spread over the formats in proportion."""
    return sorted(items, key=lambda i: hashlib.sha256(b"sample" + i["id"].encode()).digest())[:n]
