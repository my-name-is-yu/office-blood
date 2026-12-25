"""Keeps on disk what was worked out from files that do not change, for all worktrees together.

An entry is found by the content of the files it came from and by the code that made it, so nothing in here is ever out of date.
Entries are written under another name and then renamed: any number of processes may read and write at once, and the worst that
can happen is that two of them do the same work. A damaged entry counts as absent.
"""
import hashlib
import os
import pickle
import shutil
import sys
import tempfile
import time
import zlib

import numpy
import pypdfium2

import metrics
import pdfread
import sets
import source
from raster import Raster

HERE = os.path.dirname(os.path.abspath(__file__))
UNUSED_DAYS = 3         # after which the entries of another version of the scorer are deleted
# The code that each kind of entry depends on.
PARTS = {"source": ("source.py",), "reference": ("pdfread.py", "metrics.py", "raster.py", "cache.py")}
PARTS["result"] = PARTS["reference"] + PARTS["source"] + ("onefile.py", "causes.py", "thumbnail.py")


def default_dir(data=None):
    """$OFFICE_SCORE_CACHE, or `score-cache` beside the scoring data, or in `out` without any."""
    try:
        return os.environ.get("OFFICE_SCORE_CACHE") or os.path.join(sets.data_dir(data), "score-cache")
    except sets.SetError:
        return os.path.join(sets.REPO, "out", "score-cache")


def file_hash(path):
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def _versions():
    libraries = "%s %s %s %s" % (sys.version, numpy.__version__, pypdfium2.version.PYPDFIUM_INFO, pypdfium2.version.PDFIUM_INFO)
    out = {}
    for kind, files in PARTS.items():
        h = hashlib.sha256(libraries.encode())
        for name in files:
            h.update(file_hash(os.path.join(HERE, name)).encode())
        out[kind] = kind + "-" + h.hexdigest()[:16]
    return out


class Cache:
    """`directory` None keeps nothing."""

    def __init__(self, directory):
        self.directory = directory
        if not directory:
            return
        self.folders = {k: os.path.join(directory, v) for k, v in _versions().items()}
        for folder in self.folders.values():
            os.makedirs(folder, exist_ok=True)
            os.utime(folder)
        self._tidy()

    def _tidy(self):
        for name in os.listdir(self.directory):
            path = os.path.join(self.directory, name)
            if name.partition("-")[0] not in PARTS or path in self.folders.values():
                continue
            try:
                if time.time() - os.stat(path).st_mtime > UNUSED_DAYS * 86400:
                    shutil.rmtree(path, ignore_errors=True)
            except OSError:
                pass

    def _path(self, kind, key):
        name = hashlib.sha256("|".join(map(str, key)).encode()).hexdigest()
        return os.path.join(self.folders[kind], name[:2], name[2:40])

    def get(self, kind, *key):
        """The entry, or None."""
        if not self.directory:
            return None
        try:
            with open(self._path(kind, key), "rb") as f:
                return pickle.loads(zlib.decompress(f.read()))
        except Exception:
            return None

    def put(self, kind, value, *key):
        if not self.directory:
            return
        path = self._path(kind, key)
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            fd, part = tempfile.mkstemp(dir=os.path.dirname(path), prefix="part-")
            try:
                with os.fdopen(fd, "wb") as f:
                    f.write(zlib.compress(pickle.dumps(value, pickle.HIGHEST_PROTOCOL), 1))
                os.replace(part, path)
            except BaseException:
                os.remove(part)
                raise
        except OSError:
            pass            # A full disk makes the scorer slow, not wrong.


def read_source(cache, path, digest):
    """`source.read` and `source.is_foreign`: (Source or None, error or None, foreign)."""
    known = cache.get("source", digest)
    if known is None:
        try:
            found, error = source.read(path), None
        except source.Unreadable as e:
            found, error = None, str(e)
        known = found, error, source.is_foreign(path)
        cache.put("source", known, digest)
    return known


LISTS = {"page": numpy.int32, "x": numpy.float64, "y": numpy.float64, "size": numpy.float64, "gap": numpy.float64,
         "end": bool, "word": bool}


def _pack_text(t):
    return "".join(t.s), t.bad, t.lines, {k: numpy.array(getattr(t, k), dtype=d) for k, d in LISTS.items()}


def _unpack_text(v):
    t = pdfread.Text()
    s, t.bad, t.lines, columns = v
    t.s = list(s)
    for k, a in columns.items():
        setattr(t, k, a.tolist())
    t.shown = [True] * len(t.s)
    return t


def open_reference(cache, path, digest):
    """The reference PDF, from the cache if there is one."""
    return Reference(cache, path, digest) if cache.directory else pdfread.Document(path)


class Reference:
    """What `metrics.compare` asks of a `pdfread.Document`, answered from the cache. The PDF is only opened when a page is
    wanted at a scale other than that of the entry, as when the page of the candidate has another size."""

    def __init__(self, cache, path, digest):
        self.cache, self.path, self.digest = cache, path, digest
        self._open = None
        self.loose_fonts = set()
        self.known = cache.get("reference", digest)
        if self.known is None:
            self.known = self._read()
            cache.put("reference", self.known, digest)
        self.n = len(self.known["sizes"])

    def _document(self):
        if self._open is None:
            self._open = pdfread.Document(self.path)
        return self._open

    def _read(self):
        doc = self._document()
        sizes = [doc.size(i) for i in range(doc.n)]
        chosen = metrics.spread_pages(doc.n, metrics.IMAGE_PAGES)
        text = doc.text(range(min(doc.n, metrics.TEXT_PAGES)), chosen)
        spans = text.pages()
        pages = {i: self._page(doc, i, metrics.page_scale(sizes[i]), text, spans.get(i, range(0))) for i in chosen}
        return {"sizes": sizes, "text": _pack_text(text), "pages": pages}

    @staticmethod
    def _page(doc, i, scale, text, span):
        whole, bare = doc.mark_shown(i, scale, text, span)
        shown = numpy.packbits(numpy.array(text.shown[span.start:span.stop], dtype=bool))
        return scale, whole.pack(), None if bare is whole else bare.pack(), shown, doc.boxes(i)

    def close(self):
        if self._open is not None:
            self._open.close()

    def size(self, i):
        return self.known["sizes"][i]

    def text(self, pages, look_at=()):
        return _unpack_text(self.known["text"])

    def _at(self, i, scale):
        found = self.known["pages"].get(i)
        if found is None or found[0] != scale:
            found = self.cache.get("reference", self.digest, i, scale)
            if found is None:
                doc = self._document()
                text = doc.text([i] if i < metrics.TEXT_PAGES else [], (i,))
                found = self._page(doc, i, scale, text, range(len(text.s)))
                self.cache.put("reference", found, self.digest, i, scale)
        return found

    def mark_shown(self, i, scale, text, span):
        _, whole, bare, shown, _ = self._at(i, scale)
        text.shown[span.start:span.stop] = numpy.unpackbits(shown, count=len(span)).astype(bool).tolist()
        whole = Raster.unpack(whole)
        return whole, whole if bare is None else Raster.unpack(bare)

    def boxes(self, i):
        found = self.known["pages"].get(i)
        return found[4] if found else self._document().boxes(i)
