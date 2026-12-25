"""Word files that ask for endless pagination, deep nesting or huge numbers."""
from hostile_package import *


def p(text="", props="", run=""):
    return f'<w:p><w:pPr>{props}</w:pPr><w:r><w:rPr>{run}</w:rPr><w:t xml:space="preserve">{text}</w:t></w:r></w:p>'


WORDS = "The quick brown fox jumps over the lazy dog. "
LONG = WORDS * 200


def cell(inside, props=""):
    return f"<w:tc><w:tcPr>{props}</w:tcPr>{inside}</w:tc>"


def table(rows, grid="<w:gridCol w:w=\"3000\"/>" * 3, props='<w:tblW w:w="0" w:type="auto"/>'):
    return f"<w:tbl><w:tblPr>{props}</w:tblPr><w:tblGrid>{grid}</w:tblGrid>{rows}</w:tbl>"


def row(cells, props=""):
    return f"<w:tr><w:trPr>{props}</w:trPr>{cells}</w:tr>"


def notes(kind, bodies):
    items = "".join(f'<w:{kind} w:id="{i + 1}">{b}</w:{kind}>' for i, b in enumerate(bodies))
    return {f"{kind}s.xml": (word_part(f"{kind}s", items), f"{kind}s", WORD + f"{kind}s+xml")}


def note(kind, i):
    return f'<w:p><w:r><w:t>text</w:t><w:{kind}Reference w:id="{i}"/></w:r></w:p>'


def anchor(w, h, wrap, inside, x=0, y=0, relative=("column", "paragraph"), attrs=""):
    return (f'<w:drawing><wp:anchor distT="0" distB="0" distL="0" distR="0" simplePos="0" relativeHeight="1" behindDoc="0" locked="0" layoutInCell="1" allowOverlap="1" {attrs}>'
            f'<wp:simplePos x="0" y="0"/><wp:positionH relativeFrom="{relative[0]}"><wp:posOffset>{x}</wp:posOffset></wp:positionH><wp:positionV relativeFrom="{relative[1]}">'
            f'<wp:posOffset>{y}</wp:posOffset></wp:positionV><wp:extent cx="{w}" cy="{h}"/>{wrap}<wp:docPr id="1" name="x"/><a:graphic>'
            f'<a:graphicData uri="http://schemas.microsoft.com/office/word/2010/wordprocessingShape">{inside}</a:graphicData></a:graphic></wp:anchor></w:drawing>')


def box(w, h, text=""):
    text = f"<wps:txbx><w:txbxContent>{text}</w:txbxContent></wps:txbx>" if text else ""
    return (f'<wps:wsp><wps:cNvSpPr/><wps:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="{w}" cy="{h}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom>'
            f'<a:solidFill><a:srgbClr val="FF0000"/></a:solidFill></wps:spPr>{text}<wps:bodyPr/></wps:wsp>')


SQUARE, TOPS = '<wp:wrapSquare wrapText="bothSides"/>', "<wp:wrapTopAndBottom/>"


def floating(w, h, wrap, **more):
    return f"<w:r>{anchor(w, h, wrap, box(w, h), **more)}</w:r>"


def nested(before, inner, after, depth):
    return before * depth + inner + after * depth


def styles(items):
    return {"styles.xml": (word_part("styles", items), "styles", WORD + "styles+xml")}


def page(w=11906, h=16838, margins=(1440, 1440, 1440, 1440, 720, 720), more="", links=""):
    t, r, b, l, head, foot = margins
    return f'<w:sectPr>{links}<w:pgSz w:w="{w}" w:h="{h}"/><w:pgMar w:top="{t}" w:right="{r}" w:bottom="{b}" w:left="{l}" w:header="{head}" w:footer="{foot}" w:gutter="0"/>{more}</w:sectPr>'


def headers(body, kind="header"):
    return {f"{kind}1.xml": (word_part("hdr" if kind == "header" else "ftr", body), kind, WORD + f"{kind}+xml")}


def field(code, inside=""):
    return f'<w:r><w:fldChar w:fldCharType="begin"/></w:r><w:r><w:instrText xml:space="preserve"> {code} </w:instrText></w:r>{inside}<w:r><w:fldChar w:fldCharType="separate"/></w:r><w:r><w:t>x</w:t></w:r><w:r><w:fldChar w:fldCharType="end"/></w:r>'


def nested_tables(depth):
    out = p("deep")
    for _ in range(depth):
        out = table(row(cell(out + p("after")))) + p()
    return out


def nested_boxes(depth):
    out = p("deep")
    for _ in range(depth):
        out = f"<w:p>{floating(3000000, 2000000, SQUARE)}<w:r>{anchor(3000000, 2000000, SQUARE, box(3000000, 2000000, out))}</w:r></w:p>"
    return out


def group(depth, wide=1):
    inner = box(900000, 900000)
    for _ in range(depth):
        inner = '<wpg:grpSp><wpg:cNvGrpSpPr/><wpg:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="900000" cy="900000"/><a:chOff x="0" y="0"/><a:chExt cx="1" cy="0"/></a:xfrm></wpg:grpSpPr>' + inner * wide + "</wpg:grpSp>"
    return inner


def vml(inside):
    return f"<w:p><w:r><w:pict>{inside}</w:pict></w:r></w:p>"


def math(depth, before, after, inner="<m:r><m:t>x</m:t></m:r>"):
    return f"<w:p><m:oMath>{before * depth}{inner}{after * depth}</m:oMath></w:p>"


def numbering(items):
    return {"numbering.xml": (word_part("numbering", items), "numbering", WORD + "numbering+xml")}


def cases():
    many = p(WORDS * 3)
    keep = "<w:keepNext/><w:keepLines/><w:widowControl/>"
    wide_rows = "".join(row(cell(p(LONG)) * 3, "<w:cantSplit/>") for _ in range(100))
    basic = {
        # Footnotes and endnotes.
        "notes-higher-than-page": lambda: docx(note("footnote", 1) * 3 + many, more=notes("footnote", [p(LONG) * 200] * 2)),
        "notes-in-notes": lambda: docx(note("footnote", 1), more=notes("footnote", [note("footnote", 1) + note("footnote", 2), note("footnote", 1) * 50])),
        "notes-by-the-thousand": lambda: docx("<w:p>" + '<w:r><w:t>a </w:t><w:footnoteReference w:id="1"/></w:r>' * 20000 + "</w:p>", more=notes("footnote", [p("note")])),
        "notes-in-tall-rows": lambda: docx(table(row(cell(note("footnote", 1) * 50) * 3, "<w:cantSplit/><w:tblHeader/>") * 200), more=notes("footnote", [p(LONG) * 3])),
        "notes-with-tables": lambda: docx(note("footnote", 1) * 20, more=notes("footnote", [table(wide_rows)])),
        "notes-in-columns": lambda: docx(note("footnote", 1) * 500, page(more='<w:cols w:num="45" w:space="0"/>'), more=notes("footnote", [p(LONG)])),
        "notes-kept-with-next": lambda: docx(note("footnote", 1).replace("<w:p>", f"<w:p><w:pPr>{keep}</w:pPr>") * 2000, more=notes("footnote", [p(WORDS * 30)])),
        "endnotes-in-endnotes": lambda: docx(note("endnote", 1) * 100, more=notes("endnote", [note("endnote", 1) * 100 + p(LONG)])),
        # Keeping together.
        "keep-everything": lambda: docx(p(WORDS * 4, keep) * 8000),
        "keep-tables": lambda: docx((table(row(cell(p("x", keep)) * 3, "<w:cantSplit/>") * 40) + p("", keep)) * 200),
        "keep-with-breaks": lambda: docx(p("x", keep + "<w:pageBreakBefore/>") * 1900),
        "keep-large-objects": lambda: docx(("<w:p><w:pPr>" + keep + "</w:pPr>" + floating(5000000, 9000000, TOPS) + "</w:p>") * 300),
        "one-paragraph": lambda: docx(p(LONG * 150, "<w:keepLines/>")),
        # Pages, headers and columns.
        "page-of-nothing": lambda: docx(many * 50, page(1, 1, (0, 0, 0, 0, 0, 0))),
        "page-without-room": lambda: docx(many * 200, page(margins=(8400, 5900, 8400, 5900, 720, 720))),
        "page-with-crossed-margins": lambda: docx(many * 200, page(margins=(20000, 20000, 20000, 20000, 30000, 30000))),
        "page-with-negative-margins": lambda: docx(many * 200, page(margins=(-30000, -30000, -30000, -30000, -30000, -30000))),
        "page-huge": lambda: docx(many, page(2147483647, 2147483647)),
        "page-narrow": lambda: docx(p(LONG * 3), page(w=2900)),
        "header-higher-than-page": lambda: docx(many * 100, page(links='<w:headerReference w:type="default" r:id="more1"/>'), more=headers(p(LONG) * 20)),
        "header-in-many-pages": lambda: docx(p("x", "<w:pageBreakBefore/>") * 1900, page(links='<w:headerReference w:type="default" r:id="more1"/>'), more=headers(table(row(cell(p(WORDS)) * 3) * 60))),
        "columns-many": lambda: docx(many * 200, page(more='<w:cols w:num="2147483647" w:space="720"/>')),
        "columns-listed": lambda: docx(many * 200, page(more='<w:cols w:num="5000" w:equalWidth="0">' + '<w:col w:w="1" w:space="1"/>' * 5000 + "</w:cols>")),
        "columns-balanced": lambda: docx((many * 40 + '<w:p><w:pPr><w:sectPr><w:type w:val="continuous"/><w:cols w:num="3"/></w:sectPr></w:pPr></w:p>') * 200),
        "sections-many": lambda: docx(('<w:p><w:pPr><w:sectPr><w:type w:val="oddPage"/></w:sectPr></w:pPr></w:p>') * 5000),
        "sections-continuous": lambda: docx(('<w:p><w:pPr><w:sectPr><w:type w:val="continuous"/><w:cols w:num="45"/></w:sectPr></w:pPr></w:p>') * 20000),
        "page-breaks": lambda: docx("<w:p>" + '<w:r><w:br w:type="page"/></w:r>' * 100000 + "</w:p>"),
        "column-breaks": lambda: docx("<w:p>" + '<w:r><w:br w:type="column"/></w:r>' * 100000 + "</w:p>", page(more='<w:cols w:num="40" w:space="0"/>')),
        "lines-empty": lambda: docx("<w:p/>" * 2000000),
        "line-breaks": lambda: docx("<w:p>" + "<w:r><w:br/></w:r>" * 1000000 + "</w:p>"),
        "line-grid": lambda: docx(many * 100, page(more='<w:docGrid w:type="linesAndChars" w:linePitch="2147483647" w:charSpace="-2147483648"/>')),
        "line-grid-fine": lambda: docx(many * 100, page(more='<w:docGrid w:type="linesAndChars" w:linePitch="1" w:charSpace="-40000"/>')),
        # Lines and paragraphs.
        "text-without-spaces": lambda: docx(p("a" * 3000000)),
        "text-of-tabs": lambda: docx("<w:p>" + "<w:r><w:tab/></w:r>" * 200000 + "</w:p>"),
        "text-with-tab-stops": lambda: docx("<w:p><w:pPr><w:tabs>" + "".join(f'<w:tab w:val="right" w:leader="dot" w:pos="{i}"/>' for i in range(20000)) + "</w:tabs></w:pPr>" + "<w:r><w:tab/><w:t>x</w:t></w:r>" * 5000 + "</w:p>"),
        "text-with-leaders": lambda: docx(('<w:p><w:pPr><w:tabs><w:tab w:val="left" w:leader="dot" w:pos="31000"/></w:tabs></w:pPr><w:r><w:rPr><w:sz w:val="2"/></w:rPr><w:tab/><w:t>x</w:t></w:r></w:p>') * 5000),
        "text-tiny": lambda: docx(p(LONG * 20, "", '<w:sz w:val="1"/>')),
        "text-giant": lambda: docx(p(LONG, "", '<w:sz w:val="3276"/>')),
        "text-of-no-size": lambda: docx(p(LONG * 20, '<w:spacing w:line="1" w:lineRule="exact"/>', '<w:sz w:val="0"/>')),
        "text-pulled-together": lambda: docx(p(LONG * 5, "", '<w:spacing w:val="-31680"/><w:w w:val="1"/>')),
        "text-spread": lambda: docx(p(LONG, "", '<w:spacing w:val="31680"/><w:w w:val="600"/>')),
        "indents-crossed": lambda: docx(p(LONG, '<w:ind w:left="31680" w:right="31680" w:firstLine="31680"/>') * 20),
        "indents-negative": lambda: docx(p(LONG, '<w:ind w:left="-31680" w:right="-31680" w:hanging="31680"/>') * 20),
        "spacing-huge": lambda: docx(p("x", '<w:spacing w:before="31680" w:after="31680" w:line="31680" w:lineRule="auto"/>') * 3000),
        "runs-many": lambda: docx("<w:p>" + "<w:r><w:rPr><w:b/></w:rPr><w:t>a</w:t></w:r><w:r><w:t>b </w:t></w:r>" * 200000 + "</w:p>"),
        "marks-stacked": lambda: docx(p("a" + "\u0301" * 200000)),
        "directions-nested": lambda: docx(p("\u202e\u202d" * 50000 + "\u05d0a" * 50000)),
        # Tables.
        "rows-higher-than-page": lambda: docx(table(wide_rows)),
        "rows-exact": lambda: docx(table(row(cell(p(LONG)) * 3, '<w:trHeight w:val="2147483647" w:hRule="exact"/>') * 100)),
        "rows-least": lambda: docx(table(row(cell(p("x")) * 3, '<w:trHeight w:val="31680" w:hRule="atLeast"/><w:cantSplit/>') * 500)),
        "rows-all-headers": lambda: docx(table(row(cell(p(WORDS)) * 3, "<w:tblHeader/>") * 3000)),
        "rows-tall-header": lambda: docx(table(row(cell(p(LONG)) * 3, "<w:tblHeader/>") + row(cell(p("x")) * 3) * 3000)),
        "rows-many": lambda: docx(table(row(cell(p("x")) * 3) * 60000)),
        "cells-many": lambda: docx(table(row(cell(p("x")) * 5000) * 20, grid='<w:gridCol w:w="1"/>' * 5000)),
        "cells-spanning": lambda: docx(table(row(cell(p(WORDS), '<w:gridSpan w:val="2147483647"/>') * 3, '<w:gridBefore w:val="2147483647"/><w:gridAfter w:val="2147483647"/>') * 50)),
        "cells-spanning-differently": lambda: docx(table("".join(row(cell(p("x"), f'<w:gridSpan w:val="{i % 61 + 1}"/>') * 30) for i in range(2000)))),
        "cells-merged-down": lambda: docx(table(row(cell(p(LONG), '<w:vMerge w:val="restart"/>') + cell(p("x"))) + row(cell(p(), "<w:vMerge/>") + cell(p("x"))) * 5000)),
        "cells-merged-tall": lambda: docx(table((row(cell(p(LONG) * 20, '<w:vMerge w:val="restart"/>') + cell(p("x")), "<w:cantSplit/>") + row(cell(p(), "<w:vMerge/>") + cell(p("x")), "<w:cantSplit/>")) * 30)),
        "cells-without-width": lambda: docx(table(row(cell(p(LONG), '<w:tcW w:w="0" w:type="dxa"/>') * 60) * 10, grid='<w:gridCol w:w="0"/>' * 60, props='<w:tblLayout w:type="fixed"/>')),
        "cells-with-margins": lambda: docx(table(row(cell(p(WORDS), '<w:tcMar><w:top w:w="31680" w:type="dxa"/><w:left w:w="31680" w:type="dxa"/><w:bottom w:w="31680" w:type="dxa"/><w:right w:w="31680" w:type="dxa"/></w:tcMar>') * 3) * 200)),
        "cells-turned": lambda: docx(table(row(cell(p(LONG), '<w:textDirection w:val="btLr"/>') * 3) * 100)),
        "tables-nested": lambda: docx(nested_tables(40)),
        "tables-nested-wide": lambda: docx(table(row(cell(table(row(cell(table(row(cell(p(WORDS)) * 6) * 6) + p()) * 6) * 6) + p()) * 6) * 6)),
        "tables-nested-too-deep": lambda: docx(nested_tables(600)),
        "tables-floating": lambda: docx((table(row(cell(p(WORDS)) * 3) * 30, props='<w:tblpPr w:leftFromText="180" w:rightFromText="180" w:vertAnchor="text" w:tblpY="16000"/><w:tblOverlap w:val="never"/>') + p("x")) * 300),
        "tables-floating-tall": lambda: docx((table(wide_rows, props='<w:tblpPr w:vertAnchor="page" w:tblpY="16000"/>') + p(LONG)) * 5),
        # Floating objects.
        "floats-fill-page": lambda: docx(("<w:p>" + floating(5800000, 20000000, SQUARE) + "<w:r><w:t>x</w:t></w:r></w:p>") * 300),
        "floats-by-the-thousand": lambda: docx("<w:p>" + "".join(floating(300000, 300000, SQUARE, x=i * 7919 % 5000000, y=i * 104729 % 8000000) for i in range(5000)) + f"<w:r><w:t>{LONG * 5}</w:t></w:r></w:p>"),
        "floats-leave-slits": lambda: docx(("<w:p>" + "".join(floating(20000, 9000000, SQUARE, x=i * 60000) for i in range(95)) + f"<w:r><w:t>{LONG}</w:t></w:r></w:p>") * 5),
        "floats-far-away": lambda: docx(("<w:p>" + floating(500000, 500000, TOPS, x=-2147483648, y=2147483647) + floating(9223372036854775807, 9223372036854775807, TOPS) + "<w:r><w:t>x</w:t></w:r></w:p>") * 100),
        "floats-below-page": lambda: docx(("<w:p>" + floating(5000000, 5000000, TOPS, y=8000000) + "<w:r><w:t>x</w:t></w:r></w:p>") * 1500),
        "floats-in-cells": lambda: docx(table(row(cell("<w:p>" + floating(3000000, 9000000, SQUARE) * 5 + f"<w:r><w:t>{WORDS * 9}</w:t></w:r></w:p>") * 3) * 60)),
        "floats-in-header": lambda: docx(many * 2000, page(links='<w:headerReference w:type="default" r:id="more1"/>'), more=headers("<w:p>" + floating(5000000, 20000000, SQUARE) * 3 + "</w:p>")),
        "floats-wrapped-tightly": lambda: docx(("<w:p><w:r>" + anchor(4000000, 4000000, '<wp:wrapTight wrapText="bothSides"><wp:wrapPolygon edited="0"><wp:start x="0" y="0"/>' + "".join(f'<wp:lineTo x="{i * 7919 % 21600}" y="{i * 104729 % 21600}"/>' for i in range(20000)) + "</wp:wrapPolygon></wp:wrapTight>", box(4000000, 4000000)) + f"</w:r><w:r><w:t>{LONG}</w:t></w:r></w:p>") * 3),
        "boxes-nested": lambda: docx(nested_boxes(30)),
        "boxes-nested-too-deep": lambda: docx(nested_boxes(400)),
        "boxes-in-a-chain": lambda: docx("<w:p>" + "".join(f'<w:r><w:pict><v:shape id="b{i}" type="#t" style="position:absolute;margin-left:1pt;width:90pt;height:90pt"><v:textbox style="mso-next-textbox:#b{i + 1}"><w:txbxContent>{p(WORDS) if i == 0 else ""}</w:txbxContent></v:textbox></v:shape></w:pict></w:r>' for i in range(3000)) + "</w:p>"),
        "boxes-in-a-ring": lambda: docx("<w:p>" + "".join(f'<w:r><w:pict><v:shape id="b{i}" type="#t" style="position:absolute;width:90pt;height:90pt"><v:textbox style="mso-next-textbox:#b{(i + 1) % 300}"><w:txbxContent>{p(LONG)}</w:txbxContent></v:textbox></v:shape></w:pict></w:r>' for i in range(300)) + "</w:p>"),
        "boxes-overfull": lambda: docx("<w:p><w:r>" + anchor(300000, 300000, SQUARE, box(300000, 300000, p(LONG) * 100)) + "</w:r></w:p>"),
        "groups-nested": lambda: docx("<w:p><w:r>" + anchor(900000, 900000, SQUARE, group(200)) + "</w:r></w:p>"),
        "groups-nested-too-deep": lambda: docx("<w:p><w:r>" + anchor(900000, 900000, SQUARE, group(3000)) + "</w:r></w:p>"),
        "groups-branching": lambda: docx("<w:p><w:r>" + anchor(900000, 900000, SQUARE, group(5, 8)) + "</w:r></w:p>"),
        "frames-many": lambda: docx("".join(p(WORDS, f'<w:framePr w:w="{i % 3000 + 1}" w:h="{i % 9000}" w:hSpace="9000" w:wrap="around" w:vAnchor="text" w:hAnchor="margin" w:y="{i % 16000}"/>') + p("x") for i in range(1000))),
        "frames-drop-caps": lambda: docx((p("D", '<w:framePr w:dropCap="drop" w:lines="2147483647" w:wrap="around" w:vAnchor="text" w:hAnchor="text"/>', '<w:sz w:val="3000"/>') + many) * 200),
        # VML.
        "vml-type-of-itself": lambda: docx(vml('<v:shapetype id="t" type="#t" path="m,l,21600r21600,l21600,xe"/><v:shape id="t" type="#t" style="width:100pt;height:100pt"/>')),
        "vml-groups": lambda: docx(vml(nested('<v:group style="width:100pt;height:100pt" coordsize="0,0">', '<v:rect style="width:10;height:10"/>', "</v:group>", 2000))),
        "vml-formulas": lambda: docx(vml('<v:shape style="width:100pt;height:100pt" coordsize="21600,21600" adj="1e300,-1e300" path="m@0,@1l@9999,@5000xe"><v:formulas>' + '<v:f eqn="val #0"/><v:f eqn="prod #1 @0 1"/>' + "".join(f'<v:f eqn="prod @{i} @{i + 1} 1"/>' for i in range(20000)) + "</v:formulas></v:shape>")),
        "vml-path": lambda: docx(vml('<v:shape style="width:100pt;height:100pt" coordsize="1,1" path="m,l' + "9223372036854775807,-1," * 200000 + 'xe"/>')),
        "vml-arcs": lambda: docx(vml('<v:arc style="width:100pt;height:100pt" startangle="1e300" endangle="-1e300"/><v:roundrect style="width:1e9pt;height:1e-9pt" arcsize="1e9"/>')),
        # Styles, numbering, fields, containers.
        "styles-in-a-circle": lambda: docx(p("x", '<w:pStyle w:val="s0"/>') * 100, more=styles("".join(f'<w:style w:type="paragraph" w:styleId="s{i}"><w:basedOn w:val="s{(i + 1) % 500}"/><w:next w:val="s{i}"/><w:link w:val="s{i}"/></w:style>' for i in range(500)))),
        "styles-in-a-chain": lambda: docx("".join(p("x", f'<w:pStyle w:val="s{i}"/>') for i in range(4000)), more=styles("".join(f'<w:style w:type="paragraph" w:styleId="s{i}"><w:basedOn w:val="s{i + 1}"/><w:pPr><w:spacing w:before="{i}"/></w:pPr></w:style>' for i in range(4000)))),
        "numbers-in-a-circle": lambda: docx(p("x", '<w:numPr><w:ilvl w:val="0"/><w:numId w:val="1"/></w:numPr>') * 100, more=styles('<w:style w:type="numbering" w:styleId="n"><w:pPr><w:numPr><w:numId w:val="1"/></w:numPr></w:pPr></w:style>') | numbering('<w:abstractNum w:abstractNumId="0"><w:numStyleLink w:val="n"/></w:abstractNum><w:num w:numId="1"><w:abstractNumId w:val="0"/></w:num>')),
        "numbers-huge": lambda: docx(p("x", '<w:numPr><w:ilvl w:val="0"/><w:numId w:val="1"/></w:numPr>') * 2000, more=numbering('<w:abstractNum w:abstractNumId="0"><w:lvl w:ilvl="0"><w:start w:val="2147483647"/><w:numFmt w:val="lowerLetter"/><w:lvlText w:val="' + "%1" * 100 + '"/></w:lvl></w:abstractNum><w:num w:numId="1"><w:abstractNumId w:val="0"/></w:num>')),
        "numbers-roman": lambda: docx(p("x", '<w:numPr><w:ilvl w:val="0"/><w:numId w:val="1"/></w:numPr>') * 2000, more=numbering('<w:abstractNum w:abstractNumId="0"><w:lvl w:ilvl="0"><w:start w:val="2147480000"/><w:numFmt w:val="upperRoman"/><w:lvlText w:val="%1"/></w:lvl></w:abstractNum><w:num w:numId="1"><w:abstractNumId w:val="0"/></w:num>')),
        "fields-nested": lambda: docx("<w:p>" + nested('<w:r><w:fldChar w:fldCharType="begin"/></w:r><w:r><w:instrText> IF 1 = 1 "</w:instrText></w:r>', "<w:r><w:t>x</w:t></w:r>", '<w:r><w:instrText>" "b"</w:instrText></w:r><w:r><w:fldChar w:fldCharType="end"/></w:r>', 5000) + "</w:p>"),
        "fields-of-pages": lambda: docx(("<w:p>" + field("NUMPAGES") + field("PAGE") + field("SECTIONPAGES") + "</w:p>") * 20000),
        "fields-repeating": lambda: docx(("<w:p>" + field("REF a") + field("= 9^9^9^9^9") + field("SYMBOL 65 \\s 999999") + field("QUOTE " + "x" * 10000) + "</w:p>") * 200),
        "eq-too-deep": lambda: docx("<w:p>" + field("EQ " + "\\f(" * 20000) + "</w:p>"),
        "eq-many-looks": lambda: docx("<w:p>" + field("EQ \\a(", '<w:r><w:instrText>x,</w:instrText></w:r><w:r><w:rPr><w:b/></w:rPr><w:instrText>y,</w:instrText></w:r>' * 100000) + "</w:p>"),
        "eq-many": lambda: docx(("<w:p>" + field("EQ \\o(\\s\\up 9(a),b)\\r(3,x)") + "</w:p>") * 20000),
        "styleref-of-characters": lambda: docx(("<w:p>" + '<w:r><w:rPr><w:rStyle w:val="c"/></w:rPr><w:t>x </w:t></w:r><w:r><w:t>y </w:t></w:r>' * 50 + "</w:p>") * 2000, page(links='<w:headerReference w:type="default" r:id="more1"/>'), more={**headers("<w:p>" + field('STYLEREF "c"') + field('STYLEREF "c" \\l') + "</w:p>"), **styles('<w:style w:type="character" w:styleId="c"><w:name w:val="c"/></w:style>')}),
        "styleref-of-numbers": lambda: docx('<w:p><w:pPr><w:pStyle w:val="h"/><w:numPr><w:ilvl w:val="8"/><w:numId w:val="1"/></w:numPr></w:pPr><w:r><w:t>x</w:t></w:r></w:p>' * 60000,
                                             page(links='<w:headerReference w:type="default" r:id="more1"/>'), more={**headers("<w:p>" + field('STYLEREF "h" \\n') * 200 + "</w:p>"), **numbering(
                                                 '<w:abstractNum w:abstractNumId="0"><w:lvl w:ilvl="8"><w:start w:val="1"/><w:numFmt w:val="decimal"/><w:lvlText w:val="%9."/></w:lvl></w:abstractNum>'
                                                 '<w:num w:numId="1"><w:abstractNumId w:val="0"/></w:num>'),
                                             "styles.xml": (word_part("styles", '<w:style w:type="paragraph" w:styleId="h"><w:name w:val="h"/></w:style>'), "styles", WORD + "styles+xml")}),
        "tables-floating-in-cells": lambda: docx(table(row(cell((table(row(cell(p(WORDS)) * 2) * 20, props='<w:tblpPr w:leftFromText="180" w:rightFromText="180" w:vertAnchor="text" w:tblpY="1"/>') + p("x")) * 20) * 2) * 20)),
        "chunk-of-tables": lambda: docx('<w:altChunk r:id="more1"/>', more={"a.html": ("<table><tr><td>" * 100000 + "x", "aFChunk", "text/html")}),
        "chunk-of-blanks": lambda: docx('<w:altChunk r:id="more1"/>', more={"a.html": ("<p>&amp;&#x;<b><li><!-- -->" * 300000, "aFChunk", "text/html")}),
        "chunk-of-lines": lambda: docx('<w:altChunk r:id="more1"/>', more={"a.txt": ("line\n" * 500000, "aFChunk", "text/plain")}),
        "containers-nested": lambda: docx(nested("<w:sdt><w:sdtContent>", p("x"), "</w:sdtContent></w:sdt>", 5000)),
        "containers-nested-inline": lambda: docx("<w:p>" + nested('<w:ins w:id="1"><w:smartTag><w:hyperlink>', "<w:r><w:t>x</w:t></w:r>", "</w:hyperlink></w:smartTag></w:ins>", 2000) + "</w:p>"),
        "alternatives-nested": lambda: docx("<w:p><w:r>" + nested('<mc:AlternateContent><mc:Choice Requires="wps"><w:t>a</w:t></mc:Choice><mc:Fallback>', "<w:t>x</w:t>", "</mc:Fallback></mc:AlternateContent>", 2000) + "</w:r></w:p>"),
        # Equations.
        "math-fractions": lambda: docx(math(100, "<m:f><m:num>", "</m:num><m:den><m:r><m:t>y</m:t></m:r></m:den></m:f>") * 20),
        "math-too-deep": lambda: docx(math(5000, "<m:rad><m:e>", "</m:e></m:rad>")),
        "math-matrix": lambda: docx(math(1, "", "", "<m:m>" + ("<m:mr>" + "<m:e><m:r><m:t>x</m:t></m:r></m:e>" * 300 + "</m:mr>") * 300 + "</m:m>")),
        "math-long": lambda: docx(math(1, "", "", "<m:r><m:t>x+</m:t></m:r>" * 100000)),
        "math-scripts": lambda: docx(math(200, "<m:sSup><m:e><m:r><m:t>x</m:t></m:r></m:e><m:sup>", "</m:sup></m:sSup>")),
        # Pictures.
        "picture-repeated": lambda: docx("<w:p>" + '<w:r><w:pict><v:shape style="width:400pt;height:500pt"><v:imagedata r:id="more1"/></v:shape></w:pict></w:r>' * 1000 + "</w:p>", more={"a.png": (png(4000, 4000), "image", "image/png")}),
        "picture-giant": lambda: docx(vml('<v:shape style="width:400pt;height:500pt"><v:imagedata r:id="more1"/></v:shape>'), more={"a.png": (png(60000, 60000), "image", "image/png")}),
    }
    return {"docx-" + k: ("docx", v) for k, v in basic.items()}
