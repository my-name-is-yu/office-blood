"""Reads the source document without the engine: the text a reader should see, and the features it uses."""
import collections
import posixpath
import re
import warnings
import zipfile

from lxml import etree

NS = {
    "w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "p": "http://schemas.openxmlformats.org/presentationml/2006/main",
    "x": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "c": "http://schemas.openxmlformats.org/drawingml/2006/chart",
    "m": "http://schemas.openxmlformats.org/officeDocument/2006/math",
    "mc": "http://schemas.openxmlformats.org/markup-compatibility/2006",
    "wp": "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing",
    "wps": "http://schemas.microsoft.com/office/word/2010/wordprocessingShape",
    "xdr": "http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing",
    "dsp": "http://schemas.microsoft.com/office/drawing/2008/diagram",
    "v": "urn:schemas-microsoft-com:vml",
}
# ISO/IEC 29500 Strict names of the same vocabularies.
STRICT = {
    b"http://purl.oclc.org/ooxml/wordprocessingml/main": NS["w"].encode(),
    b"http://purl.oclc.org/ooxml/drawingml/main": NS["a"].encode(),
    b"http://purl.oclc.org/ooxml/presentationml/main": NS["p"].encode(),
    b"http://purl.oclc.org/ooxml/spreadsheetml/main": NS["x"].encode(),
    b"http://purl.oclc.org/ooxml/officeDocument/relationships": NS["r"].encode(),
    b"http://purl.oclc.org/ooxml/drawingml/chart": NS["c"].encode(),
    b"http://purl.oclc.org/ooxml/officeDocument/math": NS["m"].encode(),
    b"http://purl.oclc.org/ooxml/drawingml/wordprocessingDrawing": NS["wp"].encode(),
    b"http://purl.oclc.org/ooxml/drawingml/spreadsheetDrawing": NS["xdr"].encode(),
}
MAX_PART = 64 << 20
warnings.filterwarnings("ignore", module="zipfile")
warnings.filterwarnings("ignore", message="Overlapped entries")


def q(name):
    p, _, n = name.partition(":")
    return "{%s}%s" % (NS[p], n)


W_T, W_P, W_R, W_TAB, W_BR, W_CR = map(q, ("w:t", "w:p", "w:r", "w:tab", "w:br", "w:cr"))
W_VAL = q("w:val")
R_ID = q("r:id")


def on(e, attribute=None):
    """Whether an on/off element is present and not switched off."""
    if e is None:
        return False
    return e.get(attribute or W_VAL, "1") not in ("0", "false", "off")


class Unreadable(Exception):
    """The file is not a package this reader can open, such as a damaged ZIP or an encrypted file."""


class Package:
    def __init__(self, path):
        try:
            self.zip = zipfile.ZipFile(path)
        except Exception as e:
            raise Unreadable(str(e)) from None
        # Some programs write names with backslashes, which Office reads.
        self.names = {n.replace("\\", "/").lstrip("/").lower(): n for n in self.zip.namelist()}
        self.trees = {}

    def has(self, name):
        return name.lower() in self.names

    def data(self, name):
        real = self.names.get(name.lower())
        if real is None:
            return None
        try:
            if self.zip.getinfo(real).file_size > MAX_PART:
                return None
            return self.zip.read(real)
        except Exception:
            return None

    def tree(self, name):
        """The root element of a part with fallback branches of alternate content taken out, or None."""
        if name in self.trees:
            return self.trees[name]
        root, data = None, self.data(name)
        if data:
            if b"purl.oclc.org" in data:
                for k, v in STRICT.items():
                    data = data.replace(k, v)
            try:
                root = etree.fromstring(data, etree.XMLParser(resolve_entities=False, no_network=True, huge_tree=True, recover=True))
            except Exception:
                root = None
            if root is not None:
                for e in list(root.iter(q("mc:Fallback"))):
                    parent = e.getparent()
                    if parent is not None and parent.find(q("mc:Choice")) is not None:
                        parent.remove(e)
        self.trees[name] = root
        return root

    def rels(self, name):
        """Relationships of a part: id -> (last word of the type, target part or address, whether external)."""
        d, b = posixpath.split(name)
        data = self.data(posixpath.join(d, "_rels", b + ".rels"))
        out = {}
        if not data:
            return out
        try:
            root = etree.fromstring(data, etree.XMLParser(resolve_entities=False, no_network=True, recover=True))
        except Exception:
            return out
        for e in (root if root is not None else ()):
            if not isinstance(e.tag, str):
                continue
            target, ext = e.get("Target") or "", e.get("TargetMode") == "External"
            if not ext:
                target = target.lstrip("/") if target.startswith("/") else posixpath.normpath(posixpath.join(d, target))
            out[e.get("Id")] = ((e.get("Type") or "").rsplit("/", 1)[-1], target, ext)
        return out

    def related(self, name, kind):
        return [t for k, t, ext in self.rels(name).values() if k == kind and not ext]


class Source:
    """`required` texts must appear in the output (with repeats); `optional` texts may."""

    def __init__(self):
        self.format = None
        self.required, self.optional = [], []
        self.features = {}
        self.numbers = 0        # shown spreadsheet cells with a number, whose text depends on the format
        self.has_metafiles = False
        self.tracked = False    # tracked changes, which some references draw as marked-up text
        self.saved_pages = 0    # the page count that Word stored, 0 when another program wrote the file

    def note(self, feature, where):
        self.features.setdefault(feature, where)


def read(path):
    """Raises Unreadable."""
    pkg = Package(path)
    main = None
    for kind, target, _ in pkg.rels("").values():
        if kind == "officeDocument" and pkg.has(target):
            main = target
    if main is None:
        for guess in ("word/document.xml", "ppt/presentation.xml", "xl/workbook.xml"):
            if pkg.has(guess):
                main = guess
    root = pkg.tree(main) if main else None
    if root is None:
        raise Unreadable("no main part")
    s = Source()
    # The text of metafiles is real text in some outputs. What it says is not read here.
    s.has_metafiles = any(n.lower().endswith((".emf", ".wmf", ".emz", ".wmz")) for n in pkg.names)
    ns = etree.QName(root).namespace if isinstance(root.tag, str) else ""
    if ns == NS["w"]:
        s.format = "docx"
        s.saved_pages = _saved_pages(pkg)
        _docx(pkg, main, root, s)
    elif ns == NS["p"]:
        s.format = "pptx"
        _pptx(pkg, main, root, s)
    elif ns == NS["x"]:
        s.format = "xlsx"
        _xlsx(pkg, main, root, s)
    else:
        raise Unreadable("unknown main part")
    return s


def _saved_pages(pkg):
    app = pkg.data("docProps/app.xml").decode("utf-8", "replace") if pkg.data("docProps/app.xml") else ""
    found = {k: v.strip() for k, v in re.findall(r"<(?:\w+:)?(Application|Pages)>([^<]*)<", app)}
    return int(found.get("Pages", "")) if found.get("Application", "").startswith("Microsoft") and found.get("Pages", "").isdecimal() else 0


# ---- drawings shared by the formats ----------------------------------------------------------------------

BIDI = re.compile("[\u0590-\u08ff\ufb1d-\ufdff\ufe70-\ufefc]")
CHART_3D = ("bar3DChart", "line3DChart", "pie3DChart", "area3DChart", "surface3DChart")


def _chart(pkg, part, s):
    root = pkg.tree(part)
    if root is None:
        return
    for e in root.iter():
        if not isinstance(e.tag, str):
            continue
        n = etree.QName(e)
        if n.namespace != NS["c"]:
            continue
        if n.localname in CHART_3D:
            s.note("chart-3d", part)
        elif n.localname in ("radarChart", "stockChart", "bubbleChart", "ofPieChart"):
            s.note("chart-" + n.localname[:-5].lower(), part)
        elif n.localname in ("surfaceChart", "surface3DChart"):
            s.note("chart-surface", part)
        elif n.localname == "v" and e.text:
            s.optional.append(e.text)
    for e in root.iter(q("a:p")):
        s.optional.append(_a_paragraph(e))
    # What Office calls a series and a title that have no text of their own.
    if any(e.find(q("c:tx")) is None for e in root.iter(q("c:ser"))):
        s.optional.append("Series")
    if any(e.find(q("c:tx")) is None for e in root.iter(q("c:title"))):
        s.optional.append("Chart Title Axis Title")


def _chart_parts(pkg, part, s):
    for kind, target, ext in pkg.rels(part).values():
        if ext:
            continue
        if kind == "chart":
            _chart(pkg, target, s)
        elif kind == "chartEx":
            s.note("chart-extended", target)
            root = pkg.tree(target)
            if root is not None:
                s.optional.extend(t for t in root.itertext() if t.strip())


def _a_paragraph(p, fields=True):
    out = []
    for e in p.iter(q("a:t"), q("a:br"), q("a:fld")):
        if e.tag == q("a:t") and e.text:
            f = e.getparent()
            if f is not None and f.tag == q("a:fld") and not fields:
                continue
            out.append(e.text)
    return "".join(out)


EFFECTS_3D = ("extrusionH", "contourW", "z")


# Filters that a drawing shows as buttons: of pivot tables, of tables, and of dates.
SLICERS = (("slicer", b"office/drawing/2010/slicer"), ("table-slicer", b"office/drawing/2012/slicer"), ("timeline", b"office/drawing/2012/timeslicer"))


def _shape_features(root, part, s):
    for e in root.iter(q("a:sp3d")):
        if any(e.get(k) not in (None, "0") for k in EFFECTS_3D) or e.find(q("a:bevelT")) is not None or e.find(q("a:bevelB")) is not None:
            s.note("shape-3d", part)
    for e in root.iter(q("a:scene3d")):
        cam = e.find(q("a:camera"))
        rot = cam.find(q("a:rot")) if cam is not None else None
        if cam is not None and (cam.get("prst") not in (None, "orthographicFront") or
                                # A turn in the plane of the page, `rev`, is not 3-D.
                                rot is not None and any(rot.get(k) not in (None, "0") for k in ("lat", "lon"))):
            s.note("shape-3d", part)
    for e in root.iter(q("a:prstTxWarp")):
        if e.get("prst") not in (None, "textNoShape", "textPlain"):
            body = e.getparent().getparent() if e.getparent() is not None else None
            if body is not None and any(t.text and t.text.strip() for t in body.iter(q("a:t"), W_T)):
                s.note("text-warp", part)
    if next(root.iter(q("m:oMath")), None) is not None:
        s.note("math", part)


# ---- PPTX --------------------------------------------------------------------------------------------------

def _pptx(pkg, main, root, s):
    rels = pkg.rels(main)
    ids = root.find(q("p:sldIdLst"))
    for e in (ids if ids is not None else ()):
        rel = rels.get(e.get(R_ID)) if isinstance(e.tag, str) else None
        if not rel or rel[2]:
            continue
        slide = pkg.tree(rel[1])
        if slide is None or not on(slide, "show"):
            continue
        _slide(pkg, rel[1], slide, s, True)
        for layout in pkg.related(rel[1], "slideLayout"):
            tree = pkg.tree(layout)
            if tree is not None:
                _slide(pkg, layout, tree, s, False)
            for master in pkg.related(layout, "slideMaster"):
                mt = pkg.tree(master)
                if mt is not None:
                    _slide(pkg, master, mt, s, False)


def _hidden_shape(e):
    while e is not None:
        for nv in e:
            if isinstance(nv.tag, str) and etree.QName(nv).localname.startswith("nv"):
                c = nv.find(q("p:cNvPr"))
                if c is not None and c.get("hidden") in ("1", "true"):
                    return True
        e = e.getparent()
    return False


def _slide(pkg, part, root, s, own):
    """Text of a slide is required; that of layouts and masters only may appear, as they can be switched off."""
    bodies = [b for b in root.iter(q("p:txBody"), q("a:txBody"))]
    for b in bodies:
        shape = b.getparent()
        ph = shape.find(".//" + q("p:nvPr") + "/" + q("p:ph")) if shape.tag == q("p:sp") else None
        if not own and ph is not None:
            continue
        hidden = _hidden_shape(shape)
        if shape.tag == q("a:tc") and (shape.get("hMerge") in ("1", "true") or shape.get("vMerge") in ("1", "true")):
            hidden = True
        warp = b.find(q("a:bodyPr") + "/" + q("a:prstTxWarp"))
        if warp is not None and warp.get("prst") not in (None, "textNoShape", "textPlain"):
            hidden = True       # warped text may be drawn as outlines
        noted = False
        for p in b.iter(q("a:p")):
            text = _a_paragraph(p, fields=False)
            (s.required if own and not hidden else s.optional).append(text)
            for f in p.iter(q("a:fld")):
                s.optional.append("".join(t.text or "" for t in f.iter(q("a:t"))))
            if own and not noted and not hidden and BIDI.search(text):
                s.note("rtl", part)
                noted = True
    if own:
        _shape_features(root, part, s)
        rels = pkg.rels(part)
        drawings = [t for k, t, ext in rels.values() if k == "diagramDrawing" and pkg.has(t)]
        data = [t for k, t, ext in rels.values() if k == "diagramData"]
        for d in drawings:
            tree = pkg.tree(d)
            if tree is not None:
                s.optional.extend(_a_paragraph(p) for p in tree.iter(q("a:p")))
        if data and len(drawings) < len(data):
            s.note("smartart-not-stored", part)
            for d in data:
                tree = pkg.tree(d)
                if tree is not None:
                    s.optional.extend(_a_paragraph(p) for p in tree.iter(q("a:p")))
        _chart_parts(pkg, part, s)


# ---- DOCX --------------------------------------------------------------------------------------------------

SAVED_FIELDS = ("HYPERLINK", "TOC", "REF", "MERGEFIELD", "SEQ", "FORMTEXT", "PAGEREF", "CITATION", "BIBLIOGRAPHY", "ADDIN", "INDEX")


def _vanishing_styles(pkg, part):
    out = set()
    root = pkg.tree(part) if part else None
    if root is None:
        return out
    styles = {}
    for e in root.iter(q("w:style")):
        r = e.find(q("w:rPr"))
        v = r.find(q("w:vanish")) if r is not None else None
        based = e.find(q("w:basedOn"))
        styles[e.get(q("w:styleId"))] = (None if v is None else on(v), based.get(W_VAL) if based is not None else None)
    for k in styles:
        at, steps = k, 0
        while at in styles and steps < 50:
            v, base = styles[at]
            if v is not None:
                if v:
                    out.add(k)
                break
            at, steps = base, steps + 1
    return out


def _docx(pkg, main, root, s):
    rels = pkg.rels(main)
    vanish = _vanishing_styles(pkg, next(iter(pkg.related(main, "styles")), None))
    body = root.find(q("w:body"))
    if body is None:
        return
    _wml(pkg, main, body, s, vanish, True)
    sections = list(body.iter(q("w:sectPr")))
    sections = [x for x in sections if x.getparent() is None or x.getparent().tag != q("w:sectPrChange")]
    for k, sect in enumerate(sections):
        d = sect.find(q("w:textDirection"))
        if d is not None and d.get(W_VAL) in ("tbRl", "tbRlV", "tbV", "rl", "rlV", "vert"):
            s.note("vertical-body", main)
        for h in sect:
            if h.tag not in (q("w:headerReference"), q("w:footerReference")):
                continue
            rel = rels.get(h.get(R_ID))
            tree = pkg.tree(rel[1]) if rel and not rel[2] else None
            if tree is None:
                continue
            first = on(sect.find(q("w:titlePg")))
            must = k == 0 and h.get(q("w:type"), "default") == ("first" if first else "default")
            _wml(pkg, rel[1], tree, s, vanish, must)
    for kind, tag, ref in (("footnotes", "w:footnote", "w:footnoteReference"), ("endnotes", "w:endnote", "w:endnoteReference")):
        used = {e.get(q("w:id")) for e in body.iter(q(ref))}
        for part in pkg.related(main, kind):
            tree = pkg.tree(part)
            if tree is None:
                continue
            for note in tree.iter(q(tag)):
                if note.get(q("w:id")) in used:
                    _wml(pkg, part, note, s, vanish, True)


CHANGES = [q("w:" + n) for n in ("ins", "del", "moveFrom", "rPrChange", "pPrChange", "tblPrChange", "tcPrChange", "trPrChange", "cellIns", "cellDel")]


def _wml(pkg, part, root, s, vanish, required):
    if next(root.iter(*CHANGES), None) is not None:
        s.tracked = True
    dropped = (q("w:del"), q("w:moveFrom"), q("w:rPrChange"), q("w:pPrChange"), q("w:sectPrChange"), q("w:instrText"),
               q("w:delText"), q("w:rt"), q("w:sdtPr"), q("w:object"))
    fields = []         # the open complex fields: [instruction, whether in the result]
    lines = []

    def saved():
        for f in fields:
            if not f[1]:
                return False, True
            word = f[0].split()
            if not word or word[0].upper() not in SAVED_FIELDS:
                return False, False
        return True, False

    def walk(e, buf, hidden, simple):
        """Adds visible text to buf = [required pieces, optional pieces]."""
        for c in e:
            t = c.tag
            if not isinstance(t, str) or t in dropped:
                if t == q("w:object"):
                    boxes(c)
                continue
            if t == W_P:
                paragraph(c, hidden)
            elif t == W_T:
                if c.text:
                    must, skip = saved()
                    if not skip:
                        buf[0 if must and not simple and not hidden else 1].append(c.text)
            elif t in (W_TAB, W_BR, W_CR, q("w:ptab")):
                buf[0].append("\t")
            elif t == q("w:fldChar"):
                k = c.get(q("w:fldCharType"))
                if k == "begin":
                    fields.append(["", False])
                elif k == "separate" and fields:
                    fields[-1][1] = True
                elif k == "end" and fields:
                    fields.pop()
            elif t == W_R:
                pr = c.find(q("w:rPr"))
                v = pr.find(q("w:vanish")) if pr is not None else None
                st = pr.find(q("w:rStyle")) if pr is not None else None
                gone = on(v) if v is not None else hidden or (st is not None and st.get(W_VAL) in vanish)
                for i in c.iter(q("w:instrText")):
                    if fields and not fields[-1][1]:
                        fields[-1][0] += i.text or ""
                walk(c, buf, gone, simple)
            elif t == q("w:fldSimple"):
                word = (c.get(q("w:instr")) or "").split()
                walk(c, buf, hidden, simple or not word or word[0].upper() not in SAVED_FIELDS)
            elif t == q("m:oMath") or t == q("m:oMathPara"):
                s.note("math", part)
                s.optional.extend(x.text for x in c.iter(q("m:t")) if x.text)
            elif t == q("v:textpath"):
                s.optional.append(c.get("string") or "")
            elif t == q("wps:wsp") and warped(c):
                s.optional.extend(x.text for x in c.iter(W_T) if x.text)
            else:
                walk(c, buf, hidden, simple)

    def warped(e):
        return any(w.get("prst") not in (None, "textNoShape", "textPlain") for w in e.iter(q("a:prstTxWarp")))

    def boxes(e):
        for b in e.iter(q("w:txbxContent")):
            walk(b, [[], []], False, False)

    def paragraph(p, hidden):
        pr = p.find(q("w:pPr"))
        st = pr.find(q("w:pStyle")) if pr is not None else None
        buf = [[], []]
        walk(p, buf, hidden or (st is not None and st.get(W_VAL) in vanish), False)
        text = "".join(buf[0])
        lines.extend(x for x in text.split("\t") if x)
        s.optional.extend(buf[1])
        if text and BIDI.search(text):
            s.note("rtl", part)

    walk(root, [[], []], False, False)
    (s.required if required else s.optional).extend(lines)
    for e in root.iter(q("wp:wrapTight"), q("wp:wrapThrough")):
        poly = e.find(q("wp:wrapPolygon"))
        pts = set()
        for v in (poly if poly is not None else ()):
            if isinstance(v.tag, str):
                pts.add((v.get("x"), v.get("y")))
        xs, ys = {x for x, _ in pts}, {y for _, y in pts}
        if len(xs) > 2 or len(ys) > 2:
            s.note("wrap-contour", part)
    _shape_features(root, part, s)
    for kind, target, ext in pkg.rels(part).values():
        if kind == "diagramData" and not any(k == "diagramDrawing" and pkg.has(t) for k, t, _ in pkg.rels(part).values()):
            s.note("smartart-not-stored", part)
        if kind in ("diagramDrawing", "diagramData") and pkg.has(target):
            tree = pkg.tree(target)
            if tree is not None:
                s.optional.extend(_a_paragraph(p) for p in tree.iter(q("a:p")))
        if kind == "aFChunk":
            s.note("embedded-document", part)
    _chart_parts(pkg, part, s)


# ---- XLSX --------------------------------------------------------------------------------------------------

def _col(ref):
    n = 0
    for ch in ref:
        if ch.isalpha():
            n = n * 26 + ord(ch.upper()) - 64
        elif ch != "$":
            break
    return n


def _cell(ref):
    m = re.match(r"\$?([A-Za-z]+)\$?(\d+)$", ref)
    return (_col(m[1]), int(m[2])) if m else None


def _area(text):
    """The ranges of a print area as (col0, row0, col1, row1); None when it is not understood."""
    out = []
    for piece in re.findall(r"(?:'(?:[^']|'')*'|[^',!]+)!([^,]+)", text or ""):
        a, _, b = piece.replace("$", "").partition(":")
        b = b or a
        if a.isdigit() and b.isdigit():
            out.append((1, int(a), 16384, int(b)))
        elif a.isalpha() and b.isalpha():
            out.append((_col(a), 1, _col(b), 1 << 20))
        else:
            c, d = _cell(a), _cell(b)
            if not c or not d:
                return None
            out.append((*c, *d))
    return out or None


def _xlsx(pkg, main, root, s):
    rels = pkg.rels(main)
    strings = []
    for part in pkg.related(main, "sharedStrings"):
        tree = pkg.tree(part)
        for si in (tree if tree is not None else ()):
            if si.tag == q("x:si"):
                strings.append(_rich(si))
    # Errors that are saved as #VALUE! for older versions, with their own name in another part.
    if pkg.related(main, "rdRichValue"):
        s.optional.append("#SPILL! #CALC! #FIELD! #BLOCKED! #CONNECT!")
    hiding = _hiding_formats(pkg, main)
    areas = {}
    for e in root.iter(q("x:definedName")):
        if e.get("name") == "_xlnm.Print_Area" and e.get("localSheetId"):
            areas[e.get("localSheetId")] = _area(e.text)
    sheets = root.find(q("x:sheets"))
    for n, sh in enumerate(x for x in (sheets if sheets is not None else ()) if isinstance(x.tag, str)):
        rel = rels.get(sh.get(R_ID))
        if not rel or rel[2] or sh.get("state") in ("hidden", "veryHidden"):
            continue
        tree = pkg.tree(rel[1])
        if tree is not None:
            _sheet(pkg, rel[1], tree, s, strings, hiding, areas.get(str(n)), sh.get("name") or "")


def _rich(si):
    out = []
    for e in si.iter(q("x:t")):
        if e.getparent().tag != q("x:rPh") and e.text:
            out.append(re.sub(r"_x([0-9A-Fa-f]{4})_", lambda m: chr(int(m[1], 16)) if int(m[1], 16) < 0xD800 else "", e.text))
    return "".join(out)


def _hiding_formats(pkg, main):
    """For each cell format: whether its text section is unusual, so that strings may be hidden or changed."""
    out = {}
    for part in pkg.related(main, "styles"):
        tree = pkg.tree(part)
        if tree is None:
            continue
        codes = {e.get("numFmtId"): e.get("formatCode") or "" for e in tree.iter(q("x:numFmt"))}
        xfs = tree.find(q("x:cellXfs"))
        for i, xf in enumerate(x for x in (xfs if xfs is not None else ()) if isinstance(x.tag, str)):
            code = codes.get(xf.get("numFmtId"), "")
            out[str(i)] = (code.count(";") >= 3 and not code.rstrip().endswith("@"), xf.get("numFmtId") in (None, "0", "1", "49"))
    return out


def _sheet(pkg, part, root, s, strings, formats, area, name):
    cols = []
    for e in root.iter(q("x:col")):
        if e.get("hidden") in ("1", "true") or e.get("width") in ("0",):
            try:
                cols.append((int(e.get("min")), int(e.get("max"))))
            except (TypeError, ValueError):
                pass
    covered = []
    for e in root.iter(q("x:mergeCell")):
        a, _, b = (e.get("ref") or "").partition(":")
        c, d = _cell(a), _cell(b or a)
        if c and d:
            covered.append((*c, *d))
    covered = covered[:2000]
    cells = 0
    row_number = 0
    for row in root.iter(q("x:row")):
        try:
            row_number = int(row.get("r", row_number + 1))
        except ValueError:
            row_number += 1
        hidden_row = row.get("hidden") in ("1", "true") or row.get("ht") == "0"
        col = 0
        for c in row:
            if c.tag != q("x:c"):
                continue
            cells += 1
            if cells > 200_000:
                return
            col = _col(c.get("r") or "") or col + 1
            t = c.get("t")
            v = c.find(q("x:v"))
            f = c.find(q("x:f"))
            hides, plain = formats.get(c.get("s", "0"), (False, True))
            text = ""
            if t == "s" and v is not None:
                try:
                    text = strings[int(v.text)]
                except (TypeError, ValueError, IndexError):
                    text = ""
            elif t == "inlineStr":
                i = c.find(q("x:is"))
                text = _rich(i) if i is not None else ""
            elif t in ("str", "e") and v is not None:
                text = v.text or ""
            elif v is not None and v.text and plain and re.fullmatch(r"-?\d{1,6}", v.text) and t is None:
                text = v.text
            if f is not None and v is None and (f.text or "").strip():
                s.note("formula-without-value", part)
            shown = not (hidden_row or hides or any(a <= col <= b for a, b in cols))
            if area is not None:
                shown = shown and any(a <= col <= c1 and r0 <= row_number <= r1 for a, r0, c1, r1 in area)
            if shown and covered and any(a <= col <= c1 and r0 <= row_number <= r1 and (col, row_number) != (a, r0) for a, r0, c1, r1 in covered):
                shown = False
            if shown and t in (None, "n") and v is not None and (v.text or "").strip():
                s.numbers += 1
            if text:
                (s.required if shown and t != "e" and f is None else s.optional).append(text)
                if shown and BIDI.search(text):
                    s.note("rtl", part)
    # A wide sheet continues on further pages. Headers have codes that are resolved while printing.
    for e in root.iter(q("x:oddHeader"), q("x:oddFooter"), q("x:evenHeader"), q("x:evenFooter"), q("x:firstHeader"), q("x:firstFooter")):
        s.optional.append(re.sub(r'&(?:"[^"]*"|\d+|K[0-9A-Fa-f]{6}|[A-Z&])', " ", e.text or ""))
    s.optional.append(name)
    if any(isinstance(e.tag, str) and etree.QName(e).localname == "sparkline" for e in root.iter()):
        s.note("sparkline", part)
    for kind, target, ext in pkg.rels(part).values():
        if ext or not pkg.has(target):
            continue
        if kind == "drawing":
            tree = pkg.tree(target)
            if tree is not None:
                s.optional.extend(_a_paragraph(p) for p in tree.iter(q("a:p")))
                _shape_features(tree, target, s)
                for feature, uri in SLICERS:
                    if uri in (pkg.data(target) or b""):
                        s.note(feature, target)
            _chart_parts(pkg, target, s)
        elif kind == "vmlDrawing":
            tree = pkg.tree(target)
            if tree is not None:
                s.optional.extend(t for t in tree.itertext() if t.strip())


# ---- comparison with extracted text ------------------------------------------------------------------------



class _Index:
    """Finds texts in an extracted Text."""

    def __init__(self, text):
        self.text = text.string()
        self.lines = collections.Counter("".join(text.s[a:b]) for a, b in text.lines)
        self.chars = collections.Counter(self.text)
        self.bags = {1: self.chars}

    def bag(self, g):
        if g not in self.bags:
            self.bags[g] = collections.Counter(self.text[i:i + g] for i in range(len(self.text) - g + 1))
        return self.bags[g]

    def share(self, w, n, cut):
        """How much of `n` copies of `w` is there, from 0 to 1. With `cut` the first characters are enough."""
        if BIDI.search(w):      # extracted in visual order: only the characters can be compared
            return sum(min(n * v, self.chars[ch]) for ch, v in collections.Counter(w).items()) / (n * len(w))
        k = self.lines[w]
        if k < n:
            k = self.text.count(w) if n > 1 else int(w in self.text)
        if k >= n:
            return 1.0
        if cut and len(w) > 4 and (k or w[:4] in self.text):
            return 1.0
        g = min(4, len(w))
        grams = collections.Counter(w[i:i + g] for i in range(len(w) - g + 1))
        bag, total = self.bag(g), sum(grams.values())
        seen = sum(min(n * c, bag[x]) for x, c in grams.items()) / (n * total)
        # A line or page break inside a paragraph loses the runs that span it.
        if len(w) >= 12 and seen + min(9 / total, 0.25) >= 1.0:
            return 1.0
        return max(k / n, seen if seen >= 0.3 else 0.0)


_DECIMAL = re.compile(r"-?\d+\.\d+")


def _same_numbers(theirs, mine):
    """How many of the words `theirs` are in `mine`. `General` shows at most 11 characters in Excel and up to 15 digits in LibreOffice, so a decimal
    number also agrees with its value rounded to fewer places, four or more."""
    same = theirs & mine
    rest, seen = mine - same, sum(same.values())
    for w, n in (theirs - same).items():
        if not _DECIMAL.fullmatch(w):
            continue
        for places in range(len(w.partition(".")[2]) - 1, 3, -1):
            short = "%.*f" % (places, float(w))
            for v in {short, short.rstrip("0")}:
                k = min(n, rest[v])
                rest[v] -= k
                n -= k
                seen += k
    return seen


def compare_text(source, text, fold, reference=None):
    """Compares the required texts with extracted Text.

    `recall` is the share of required characters found: a paragraph counts fully when it is there in one piece, else
    by its runs of four characters. In a spreadsheet the beginning of a string is enough, since a neighbouring cell
    cuts it off. Text that the reference does not show either, such as text clipped by its shape, is not required;
    `unseen` is its share. `source_recall` is the recall without that allowance. `extra` is the share of extracted
    letters that occur neither in the source nor in the reference. `numbers` is the share of the spreadsheet cells with
    numbers whose text, as the reference writes it, is there. `bad_share` is the share of characters without a
    Unicode value."""
    mine, ref = _Index(text), _Index(reference) if reference is not None else None
    want = collections.Counter(f for f in map(fold, source.required) if f)
    cut = source.format == "xlsx"
    found = plain = 0.0
    total = whole = 0
    need, lost = collections.Counter(), []
    for w, n in want.items():
        size = n * len(w)
        whole += size
        # A reference that shows all of a string leaves no excuse for cutting it, but for a few characters at the end.
        whole_there = cut and ref is not None and ref.share(w, n, False) >= 0.98
        share = mine.share(w, n, cut and not whole_there)
        if whole_there and share >= 0.8:
            share = 1.0
        plain += share * size
        top = ref.share(w, n, cut) if ref else 1.0
        if top < 0.3:
            continue
        total += size
        share = min(1.0, share / top)
        found += share * size
        if share < 0.98:
            lost.append(((1 - share) * size, w[:60]))
        for ch, v in collections.Counter(w[:4] if cut else w).items():
            need[ch] += n * v
    if ref:
        need = need & ref.chars
    needed = sum(need.values())
    chars = sum(min(c, mine.chars[ch]) for ch, c in need.items()) / needed if needed else 1.0
    # Formatted numbers are only known from the reference. It may show more of them than there are cells, as in charts.
    numbers = 1.0
    if ref and source.numbers:
        # Codes such as Err:508 are LibreOffice's and never the value of a cell.
        theirs = collections.Counter(w for w in reference.words() if any(c.isdigit() for c in w) and not re.fullmatch(r"err:\d+", w))
        due = min(source.numbers, sum(theirs.values()))
        numbers = min(1.0, _same_numbers(theirs, collections.Counter(text.words())) / due) if due else 1.0
    known = set("".join(want)) | set("".join(map(fold, source.optional))) | (set(ref.chars) if ref else set())
    letters = sum(c for ch, c in mine.chars.items() if ch.isalpha())
    strange = sum(c for ch, c in mine.chars.items() if ch.isalpha() and ch not in known)
    return {
        "required": total, "unseen": round(1 - total / whole, 4) if whole else 0.0, "extracted": len(mine.text),
        "recall": round(min(found / total if total else 1.0, chars), 4),
        "source_recall": round(plain / whole, 4) if whole else 1.0,
        "numbers": round(numbers, 4),
        "extra": round(strange / letters, 4) if letters >= 5 and not source.has_metafiles else 0.0,
        "bad_share": round(text.bad / max(1, len(mine.text) + text.bad), 4),
        "lost": [w for _, w in sorted(lost, reverse=True)[:8]],
    }


def is_foreign(path):
    """Whether the file is not an Office Open XML package at all, whatever its name: ODF, RTF, a legacy or
    encrypted file, plain text. `SCOPE.md` leaves those out; the program must refuse them with an error."""
    try:
        with open(path, "rb") as f:
            if f.read(2) != b"PK":
                return True
        with zipfile.ZipFile(path) as z:
            names = {n.lower().lstrip("/") for n in z.namelist()}
        return "mimetype" in names and "[content_types].xml" not in names
    except Exception:
        return False
