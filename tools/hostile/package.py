"""The least packages of the three formats that hold what a case asks for."""
import io, struct, zipfile, zlib

W = ('xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
     'xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
     'xmlns:wps="http://schemas.microsoft.com/office/word/2010/wordprocessingShape" xmlns:wpg="http://schemas.microsoft.com/office/word/2010/wordprocessingGroup" '
     'xmlns:v="urn:schemas-microsoft-com:vml" xmlns:o="urn:schemas-microsoft-com:office:office" xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math" '
     'xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006" xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture"')
S = ('xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
     'xmlns:x14="http://schemas.microsoft.com/office/spreadsheetml/2009/9/main" xmlns:xm="http://schemas.microsoft.com/office/excel/2006/main"')
P = ('xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
     'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"')
XDR = ('xmlns:xdr="http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing" xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
       'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" xmlns:c="http://schemas.openxmlformats.org/drawingml/2006/chart"')
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/"
WORD = "application/vnd.openxmlformats-officedocument.wordprocessingml."
SHEET = "application/vnd.openxmlformats-officedocument.spreadsheetml."
SHOW = "application/vnd.openxmlformats-officedocument.presentationml."
DRAWING = "application/vnd.openxmlformats-officedocument.drawing+xml"
CHART = "application/vnd.openxmlformats-officedocument.drawingml.chart+xml"


def rels(items):
    """`items` are (id, kind, target)."""
    body = "".join(f'<Relationship Id="{i}" Type="{REL}{k}" Target="{t}"/>' for i, k, t in items)
    return f'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">{body}</Relationships>'


def package(main, parts):
    """`parts` maps a name to its data, or to its data and content type."""
    out = io.BytesIO()
    types = "".join(f'<Override PartName="/{n}" ContentType="{v[1]}"/>' for n, v in parts.items() if isinstance(v, tuple))
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=1) as z:
        z.writestr("[Content_Types].xml", '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" '
                   'ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>'
                   f'<Default Extension="png" ContentType="image/png"/>{types}</Types>')
        z.writestr("_rels/.rels", rels([("rId1", "officeDocument", main)]))
        for n, v in parts.items():
            z.writestr(n, v[0] if isinstance(v, tuple) else v)
    return out.getvalue()


SECTION = '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1440" w:right="1440" w:bottom="1440" w:left="1440" w:header="720" w:footer="720" w:gutter="0"/></w:sectPr>'


def docx(body, section=SECTION, more=None, links=()):
    """`more` maps names below `word/` to (data, kind of relationship, content type); their ids are `more1`, `more2` and so on."""
    parts, ids = {}, list(links)
    parts["word/document.xml"] = (f"<w:document {W}><w:body>{body}{section}</w:body></w:document>", WORD + "document.main+xml")
    for i, (name, (data, kind, content)) in enumerate((more or {}).items()):
        parts["word/" + name] = (data, content)
        ids.append((f"more{i + 1}", kind, name))
    parts["word/_rels/document.xml.rels"] = rels(ids)
    return package("word/document.xml", parts)


def word_part(tag, body):
    return f"<w:{tag} {W}>{body}</w:{tag}>"


def xlsx(sheet, book="", styles=None, strings=None, drawing=None, more=None, links=()):
    """`sheet` is what stands inside `worksheet`, `drawing` inside `xdr:wsDr`; `more` maps the names of further parts to data."""
    parts = {"xl/workbook.xml": (f'<workbook {S}><sheets><sheet name="S" sheetId="1" r:id="rId1"/></sheets>{book}</workbook>', SHEET + "sheet.main+xml")}
    ids = [("rId1", "worksheet", "worksheets/sheet1.xml")]
    if styles:
        parts["xl/styles.xml"] = (f"<styleSheet {S}>{styles}</styleSheet>", SHEET + "styles+xml")
        ids.append(("rId2", "styles", "styles.xml"))
    if strings:
        parts["xl/sharedStrings.xml"] = (f"<sst {S}>{strings}</sst>", SHEET + "sharedStrings+xml")
        ids.append(("rId3", "sharedStrings", "sharedStrings.xml"))
    own = list(links)
    if drawing is not None:
        parts["xl/drawings/drawing1.xml"] = (f"<xdr:wsDr {XDR}>{drawing}</xdr:wsDr>", DRAWING)
        own.append(("rIdD", "drawing", "../drawings/drawing1.xml"))
        sheet += '<drawing r:id="rIdD"/>'
    parts["xl/worksheets/sheet1.xml"] = (f"<worksheet {S}>{sheet}</worksheet>", SHEET + "worksheet+xml")
    parts["xl/_rels/workbook.xml.rels"] = rels(ids)
    parts["xl/worksheets/_rels/sheet1.xml.rels"] = rels(own)
    parts.update(more or {})
    return package("xl/workbook.xml", parts)


NO_GROUP = '<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr/>'


def pptx(shapes, size=(9144000, 6858000), more=None, links=(), layout="", master="", ids=1, wrap="{}"):
    """One slide with `shapes`; `ids` is how often the presentation lists it, and `wrap` what stands around the shape tree."""
    def tree(x):
        return f"<p:cSld><p:spTree>{NO_GROUP}{x}</p:spTree></p:cSld>"
    listed = "".join(f'<p:sldId id="{256 + i}" r:id="rId2"/>' for i in range(ids))
    colors = 'bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" accent3="accent3" accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink"'
    parts = {
        "ppt/presentation.xml": (f'<p:presentation {P}><p:sldMasterIdLst><p:sldMasterId id="1" r:id="rId1"/></p:sldMasterIdLst><p:sldIdLst>{listed}</p:sldIdLst><p:sldSz cx="{size[0]}" cy="{size[1]}"/></p:presentation>', SHOW + "presentation.main+xml"),
        "ppt/_rels/presentation.xml.rels": rels([("rId1", "slideMaster", "slideMasters/slideMaster1.xml"), ("rId2", "slide", "slides/slide1.xml")]),
        "ppt/slideMasters/slideMaster1.xml": (f'<p:sldMaster {P}>{tree(master)}<p:clrMap {colors}/></p:sldMaster>', SHOW + "slideMaster+xml"),
        "ppt/slideMasters/_rels/slideMaster1.xml.rels": rels([("rId1", "slideLayout", "../slideLayouts/slideLayout1.xml")]),
        "ppt/slideLayouts/slideLayout1.xml": (f"<p:sldLayout {P}>{tree(layout)}</p:sldLayout>", SHOW + "slideLayout+xml"),
        "ppt/slideLayouts/_rels/slideLayout1.xml.rels": rels([("rId1", "slideMaster", "../slideMasters/slideMaster1.xml")]),
        "ppt/slides/slide1.xml": (f"<p:sld {P}>{wrap.format(tree(shapes))}</p:sld>", SHOW + "slide+xml"),
        "ppt/slides/_rels/slide1.xml.rels": rels([("rId1", "slideLayout", "../slideLayouts/slideLayout1.xml"), *links]),
    }
    parts.update(more or {})
    return package("ppt/presentation.xml", parts)


def shape(inside='<a:prstGeom prst="rect"><a:avLst/></a:prstGeom><a:solidFill><a:srgbClr val="4472C4"/></a:solidFill>', text="", body="<a:bodyPr/>", box=(500000, 500000, 6000000, 4000000)):
    text = f"<p:txBody>{body}<a:lstStyle/>{text}</p:txBody>" if text else ""
    x, y, w, h = box
    return (f'<p:sp><p:nvSpPr><p:cNvPr id="2" name="s"/><p:cNvSpPr/><p:nvPr/></p:nvSpPr><p:spPr><a:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{w}" cy="{h}"/></a:xfrm>'
            f"{inside}</p:spPr>{text}</p:sp>")


def png(width, height, line=None):
    """A grey PNG; the rows are all alike, so even giant ones are small files."""
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    press = zlib.compressobj(9)
    row = b"\0" + (line or b"\x80" * width)
    data = b"".join(press.compress(row) for _ in range(height)) + press.flush()
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0)) + chunk(b"IDAT", data) + chunk(b"IEND", b"")
