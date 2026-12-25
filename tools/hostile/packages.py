"""Containers and XML that unpack, nest or repeat without end, and diagrams whose definitions do."""
from hostile_package import *
import io, struct, sys, warnings, zipfile

warnings.filterwarnings("ignore", "Duplicate name")

DIAGRAM = 'xmlns:dgm="http://schemas.openxmlformats.org/drawingml/2006/diagram" xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
MODEL = "application/vnd.openxmlformats-officedocument.drawingml.diagram"


def raw(entries):
    """A ZIP file whose entries can come in several pieces, so that giant ones need no memory here."""
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for name, pieces in entries:
            info = zipfile.ZipInfo(name)
            info.compress_type = zipfile.ZIP_DEFLATED
            with z.open(info, "w") as f:
                for piece in ([pieces] if isinstance(pieces, (str, bytes)) else pieces):
                    f.write(piece.encode() if isinstance(piece, str) else piece)
    return out.getvalue()


def word(pieces, more=()):
    types = ('<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
             f'<Override PartName="/word/document.xml" ContentType="{WORD}document.main+xml"/></Types>')
    return raw([("[Content_Types].xml", types), ("_rels/.rels", rels([("rId1", "officeDocument", "word/document.xml")])), ("word/document.xml", pieces), *more])


def body(inside):
    return f"<w:document {W}><w:body>{inside}</w:body></w:document>"


def lying(data, offset, value):
    """The file with the 32-bit number at `offset` of every central header changed."""
    out, at = bytearray(data), data.find(b"PK\1\2")
    while at >= 0:
        out[at + offset:at + offset + 4] = struct.pack("<I", value)
        at = data.find(b"PK\1\2", at + 4)
    return bytes(out)


def diagram(layout, points, relations):
    """One SmartArt with this layout definition, points and connections, and no saved drawing."""
    shapes = ('<p:graphicFrame><p:nvGraphicFramePr><p:cNvPr id="4" name="d"/><p:cNvGraphicFramePr/><p:nvPr/></p:nvGraphicFramePr><p:xfrm><a:off x="0" y="0"/><a:ext cx="9000000" cy="6000000"/></p:xfrm><a:graphic>'
              '<a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/diagram"><dgm:relIds xmlns:dgm="http://schemas.openxmlformats.org/drawingml/2006/diagram" r:dm="d1" r:lo="d2" r:qs="d3" r:cs="d4"/></a:graphicData></a:graphic></p:graphicFrame>')
    model = f"<dgm:dataModel {DIAGRAM}><dgm:ptLst>{points}</dgm:ptLst><dgm:cxnLst>{relations}</dgm:cxnLst></dgm:dataModel>"
    return pptx(shapes, links=[("d1", "diagramData", "../diagrams/data1.xml"), ("d2", "diagramLayout", "../diagrams/layout1.xml"), ("d3", "diagramQuickStyle", "../diagrams/q1.xml"), ("d4", "diagramColors", "../diagrams/c1.xml")], more={
        "ppt/diagrams/data1.xml": (model, MODEL + "Data+xml"), "ppt/diagrams/layout1.xml": (f'<dgm:layoutDef {DIAGRAM}>{layout}</dgm:layoutDef>', MODEL + "Layout+xml"),
        "ppt/diagrams/q1.xml": (f"<dgm:styleDef {DIAGRAM}/>", MODEL + "Style+xml"), "ppt/diagrams/c1.xml": (f"<dgm:colorsDef {DIAGRAM}/>", MODEL + "Colors+xml")})


def dgm_points(count):
    return '<dgm:pt modelId="0" type="doc"/>' + "".join(f'<dgm:pt modelId="{i}"><dgm:t><a:bodyPr/><a:p><a:r><a:t>point {i}</a:t></a:r></a:p></dgm:t></dgm:pt>' for i in range(1, count + 1))


def cases():
    text = "<w:p><w:r><w:t>text</w:t></w:r></w:p>"
    open_body, close_body = f"<w:document {W}><w:body>", "</w:body></w:document>"
    million = b" " * 1000000
    flat = [f'<dgm:cxn modelId="c{i}" srcId="0" destId="{i}" srcOrd="{i}"/>' for i in range(1, 301)]
    node = '<dgm:layoutNode name="n"><dgm:alg type="{}"/><dgm:shape type="rect"/><dgm:presOf axis="self"/>{}</dgm:layoutNode>'
    each = '<dgm:forEach name="{}" axis="{}" ptType="node" cnt="2147483647">{}</dgm:forEach>'
    basic = {
        "blanks-by-the-gigabyte": ("docx", lambda: word([open_body, *([million] * 1200), text, close_body])),
        "blanks-below-the-limit": ("docx", lambda: word([open_body, *([million] * 140), text, close_body])),
        "text-by-the-hundred-megabytes": ("docx", lambda: word([open_body, "<w:p><w:r><w:t>", *([b"word " * 200000] * 100), "</w:t></w:r></w:p>", close_body])),
        "slide-text-by-the-megabyte": ("pptx", lambda: pptx(shape(text="<a:p><a:r><a:t>" + "word " * 14000000 + "</a:t></a:r></a:p>"))),
        "cell-text-by-the-megabyte": ("xlsx", lambda: xlsx('<sheetData><row r="1"><c r="A1" t="inlineStr"><is><t>' + "word " * 14000000 + '</t></is></c><c r="A2" t="s"><v>0</v></c></row></sheetData>', strings="<si><t>" + "word " * 14000000 + "</t></si>")),
        "shape-text-by-the-megabyte": ("xlsx", lambda: xlsx("<sheetData/>", drawing='<xdr:twoCellAnchor><xdr:from><xdr:col>0</xdr:col><xdr:row>0</xdr:row></xdr:from><xdr:to><xdr:col>5</xdr:col><xdr:row>9</xdr:row></xdr:to><xdr:sp><xdr:nvSpPr><xdr:cNvPr id="2" name="s"/><xdr:cNvSpPr/></xdr:nvSpPr><xdr:spPr><a:prstGeom prst="rect"/></xdr:spPr><xdr:txBody><a:bodyPr/><a:p><a:r><a:t>' + "word " * 14000000 + "</a:t></a:r></a:p></xdr:txBody></xdr:sp><xdr:clientData/></xdr:twoCellAnchor>")),
        "table-text-by-the-megabyte": ("docx", lambda: docx('<w:tbl><w:tblPr/><w:tblGrid><w:gridCol w:w="1"/></w:tblGrid><w:tr><w:tc><w:p><w:r><w:t>' + "word " * 14000000 + "</w:t></w:r></w:p></w:tc></w:tr></w:tbl><w:p/>")),
        "header-text-by-the-megabyte": ("xlsx", lambda: xlsx("<sheetData><row><c><v>1</v></c></row></sheetData><headerFooter><oddHeader>" + "word " * 14000000 + "</oddHeader></headerFooter>")),
        "equation-text-by-the-megabyte": ("docx", lambda: docx("<w:p><m:oMath><m:r><m:t>" + "word" * 9000000 + "</m:t></m:r></m:oMath></w:p>")),
        "chart-title-by-the-megabyte": ("pptx", lambda: sys.modules["hostile_charts"].chart("bars", "", around="<c:title><c:tx><c:rich><a:p><a:r><a:t>" + "word " * 14000000 + "</a:t></a:r></a:p></c:rich></c:tx></c:title>")),
        "paragraphs-by-the-million": ("docx", lambda: word([open_body, *([text * 10000] * 300), close_body])),
        "other-parts-giant": ("docx", lambda: word(body(text), [(f"word/extra{i}.xml", [million] * 300) for i in range(5)])),
        "entities-doubling": ("docx", lambda: word("<!DOCTYPE x [<!ENTITY a0 \"ha\">" + "".join(f'<!ENTITY a{i} "&a{i - 1};&a{i - 1};">' for i in range(1, 60)) + "]>" + body("<w:p><w:r><w:t>&a59;</w:t></w:r></w:p>"))),
        "entity-of-a-file": ("docx", lambda: word('<!DOCTYPE x [<!ENTITY f SYSTEM "file:///etc/passwd">]>' + body("<w:p><w:r><w:t>&f;</w:t></w:r></w:p>"))),
        "elements-nested": ("docx", lambda: word(["<a>" * 3000000])),
        "elements-nested-in-the-body": ("docx", lambda: word([open_body, "<w:sdt><w:sdtContent>" * 500000, text, "</w:sdtContent></w:sdt>" * 500000, close_body])),
        "attributes-many": ("docx", lambda: word(body("<w:p " + " ".join(f'a{i}="{i}"' for i in range(500000)) + "/>" + text))),
        "attributes-alike": ("docx", lambda: word(body("<w:p " + 'a="1" ' * 300000 + "/>" + text))),
        "namespaces-many": ("docx", lambda: word(body("".join(f'<w:p xmlns:n{i}="u{i}"><n{i}:x/></w:p>' for i in range(100000)) + text))),
        "namespaces-nested": ("docx", lambda: word(body("".join(f'<w:sdt xmlns:n{i}="u{i}">' for i in range(250)) + text + "</w:sdt>" * 250))),
        "attribute-long": ("docx", lambda: word([open_body, '<w:p w:rsidR="', *([b"x" * 1000000] * 100), '"/>', text, close_body])),
        "comment-long": ("docx", lambda: word([open_body, "<!--", *([b"- " * 500000] * 100), "-->", text, close_body])),
        "parts-many": ("docx", lambda: word(body(text), [(f"word/p{i}.xml", "<x/>") for i in range(60000)])),
        "parts-alike": ("docx", lambda: word(body(text), [("word/document.xml", body(text)) for _ in range(2000)])),
        "relationships-many": ("docx", lambda: word(body(text), [("word/_rels/document.xml.rels", rels([(f"r{i}", "image", "../" * 50 + f"a{i}.png") for i in range(200000)]))])),
        "relationships-in-a-circle": ("docx", lambda: word(body(f'<w:altChunk r:id="r1"/><w:subDoc r:id="r1"/>{text}') , [("word/_rels/document.xml.rels", rels([("r1", "aFChunk", "document.xml"), ("r2", "header", "document.xml"), ("r3", "footnotes", "document.xml"), ("r4", "styles", "document.xml"), ("r5", "numbering", "document.xml"), ("r6", "theme", "document.xml"), ("r7", "settings", "document.xml")]))])),
        "sizes-lying-high": ("docx", lambda: lying(word(body(text)), 24, 0xFFFFFFF0)),
        "sizes-lying-low": ("docx", lambda: lying(word(body(text * 100000)), 24, 1)),
        "packed-sizes-lying": ("docx", lambda: lying(word(body(text * 1000)), 20, 0xFFFFFFF0)),
        "offsets-lying": ("docx", lambda: lying(word(body(text * 1000)), 42, 0xFFFFFFF0)),
        "archive-cut": ("docx", lambda: word(body(text * 50000))[:-4000]),
        # SmartArt without a saved drawing.
        "diagram-loops-nested": ("pptx", lambda: diagram(nest([each.format(f"f{i}", "des", "{}") for i in range(8)], node.format("lin", "")), dgm_points(60), "".join(f'<dgm:cxn modelId="c{i}" srcId="{i - 1}" destId="{i}"/>' for i in range(1, 60)))),
        "diagram-loop-of-itself": ("pptx", lambda: diagram(each.format("f", "ch", node.format("lin", '<dgm:forEach name="g" ref="f"/>')), dgm_points(300), "".join(flat))),
        "diagram-points-in-a-circle": ("pptx", lambda: diagram(each.format("f", "desOrSelf", node.format("hierChild", "")), dgm_points(50), "".join(f'<dgm:cxn modelId="c{i}" srcId="{i}" destId="{(i + 1) % 50}"/>' for i in range(50)))),
        "diagram-nodes-nested": ("pptx", lambda: diagram(nest([node.format("composite", "{}")] * 300, ""), dgm_points(5), "".join(flat[:5]))),
        "diagram-large": ("pptx", lambda: diagram(node.format("snake", each.format("f", "ch", node.format("tx", ""))), dgm_points(300), "".join(flat))),
    }
    for a in ("lin", "snake", "cycle", "pyra", "hierRoot", "hierChild", "composite", "sp", "tx", "conn"):
        basic[f"diagram-of-{a}-constraints"] = ("pptx", lambda a=a: diagram(node.format(a, "<dgm:constrLst>" + "".join(f'<dgm:constr type="{t}" for="{f}" forName="n" refType="{q}" fact="{v}"/>' for t, q in (("w", "h"), ("h", "w"), ("primFontSz", "w"), ("sibSp", "w"), ("diam", "w"), ("begPad", "w")) for f in ("self", "ch", "des") for v in ("1e300", "-1", "0")) + "</dgm:constrLst>" + each.format("f", "ch", node.format("tx", ""))), dgm_points(20), "".join(flat[:20])))
    return {"package-" + k: v for k, v in basic.items()}


def nest(outer, inner):
    for o in reversed(outer):
        inner = o.replace("{}", inner)
    return inner
