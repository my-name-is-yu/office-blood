"""Presentations with endless inheritance, deep groups, wild geometry and effects, and texts that never fit."""
from hostile_package import *

EDGE = 9223372036854775807
SOLID = '<a:solidFill><a:srgbClr val="4472C4"/></a:solidFill>'
RECT = '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom>'


def para(text="text", props="", run=""):
    return f"<a:p><a:pPr {props}/><a:r><a:rPr {run}/><a:t>{text}</a:t></a:r></a:p>"


def group(depth, inner, space='<a:off x="0" y="0"/><a:ext cx="900000" cy="900000"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="1"/>', wide=1):
    head = f'<p:grpSp><p:nvGrpSpPr><p:cNvPr id="3" name="g"/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr><a:xfrm rot="1">{space}</a:xfrm></p:grpSpPr>'
    for _ in range(depth):
        inner = head + inner * wide + "</p:grpSp>"
    return inner


def table(rows, columns, cell="<a:tc><a:txBody><a:bodyPr/><a:p><a:r><a:t>x</a:t></a:r></a:p></a:txBody><a:tcPr/></a:tc>", width=100000, height=100000, props=""):
    grid = f'<a:gridCol w="{width}"/>' * columns
    body = (f'<a:tr h="{height}">' + cell * columns + "</a:tr>") * rows
    return ('<p:graphicFrame><p:nvGraphicFramePr><p:cNvPr id="4" name="t"/><p:cNvGraphicFramePr/><p:nvPr/></p:nvGraphicFramePr><p:xfrm><a:off x="0" y="0"/><a:ext cx="9000000" cy="5000000"/></p:xfrm>'
            f'<a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/table"><a:tbl><a:tblPr {props}/><a:tblGrid>{grid}</a:tblGrid>{body}</a:tbl></a:graphicData></a:graphic></p:graphicFrame>')


def drawn(path, guides="", size='w="100" h="100"', more=SOLID):
    return shape(f'<a:custGeom><a:gdLst>{guides}</a:gdLst><a:pathLst><a:path {size}>{path}</a:path></a:pathLst></a:custGeom>{more}')


def point(x, y):
    return f'<a:pt x="{x}" y="{y}"/>'


def line(width, more="", geometry=RECT):
    return shape(f'{geometry}<a:ln w="{width}">{SOLID}{more}</a:ln>')


def effects(inside, fill=SOLID):
    return shape(f"{RECT}{fill}<a:effectLst>{inside}</a:effectLst>")


def solid(depth, bevel, camera="isometricTopUp", geometry=RECT, box=(500000, 500000, 6000000, 4000000), more="", fill=SOLID, text=""):
    """A shape with a depth and a bevel in EMU, seen by a camera; `more` stands in `a:sp3d`."""
    return shape(f'{geometry}{fill}<a:scene3d><a:camera prst="{camera}" fov="10800000"/><a:lightRig rig="threePt" dir="t"/></a:scene3d>'
                 f'<a:sp3d extrusionH="{depth}" contourW="{bevel}"><a:bevelT w="{bevel}" h="{bevel}" prst="artDeco"/>{more}</a:sp3d>', text, box=box)


SOLID_LOOK = ('<a:scene3d><a:camera prst="isometricTopUp"/><a:lightRig rig="threePt" dir="t"/></a:scene3d>'
              '<a:sp3d extrusionH="300000"><a:bevelT w="100000" h="100000"/></a:sp3d>')


def ink(strokes, brush='<inkml:brushProperty name="width" value="0.05" units="cm"/><inkml:brushProperty name="fitToCurve" value="1"/>'):
    """A slide with the strokes of a pen in InkML."""
    part = ('<p:contentPart r:id="rIdI"><p:nvContentPartPr><p:cNvPr id="9" name="i"/><p:cNvContentPartPr/><p:nvPr/></p:nvContentPartPr>'
            '<p:xfrm><a:off x="0" y="0"/><a:ext cx="9000000" cy="6000000"/></p:xfrm></p:contentPart>')
    data = ('<inkml:ink xmlns:inkml="http://www.w3.org/2003/InkML"><inkml:definitions><inkml:context xml:id="c"><inkml:inkSource xml:id="s"><inkml:traceFormat>'
            '<inkml:channel name="X" type="integer"/><inkml:channel name="Y" type="integer"/><inkml:channel name="F" type="integer" max="1023"/></inkml:traceFormat></inkml:inkSource></inkml:context>'
            f'<inkml:brush xml:id="b">{brush}</inkml:brush></inkml:definitions>{strokes}</inkml:ink>')
    return pptx(part, links=[("rIdI", "customXml", "../ink/ink1.xml")], more={"ppt/ink/ink1.xml": (data, "application/inkml+xml")})


def stroke(points):
    return f'<inkml:trace contextRef="#c" brushRef="#b">{points}</inkml:trace>'


def picture(link, props="", box=(0, 0, 9000000, 6000000)):
    x, y, w, h = box
    return (f'<p:pic><p:nvPicPr><p:cNvPr id="5" name="p"/><p:cNvPicPr/><p:nvPr/></p:nvPicPr><p:blipFill><a:blip r:embed="{link}"/>{props}</p:blipFill>'
            f'<p:spPr><a:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{w}" cy="{h}"/></a:xfrm>{RECT}</p:spPr></p:pic>')


def with_picture(shapes, data):
    return pptx(shapes, links=[("rIdP", "image", "../media/a.png")], more={"ppt/media/a.png": data})


def presets(names, value):
    """Shapes of these presets whose adjustments all have one wild value."""
    guides = "".join(f'<a:gd name="{n}" fmla="val {value}"/>' for n in ["adj"] + [f"adj{i}" for i in range(1, 9)])
    return "".join(shape(f'<a:prstGeom prst="{n}"><a:avLst>{guides}</a:avLst></a:prstGeom>{SOLID}<a:ln w="30000">{SOLID}<a:tailEnd type="arrow"/></a:ln>', para()) for n in names)


PRESETS = ("star4 star12 star32 gear6 gear9 cloud wave doubleWave ribbon2 ellipseRibbon chord pie blockArc circularArrow leftCircularArrow swooshArrow uturnArrow curvedRightArrow bentArrow can cube bevel donut "
           "noSmoking sun moon heart lightningBolt wedgeRoundRectCallout cloudCallout borderCallout3 accentBorderCallout3 bracePair bracketPair leftBrace mathMultiply mathDivide funnel teardrop roundRect snip2DiagRect").split()


def cases():
    long = "word " * 5000
    basic = {
        "slides-listed-often": lambda: pptx(shape(text=para()), ids=30000),
        "slide-huge": lambda: pptx(shape(text=para()), size=(EDGE, EDGE)),
        "slide-of-nothing": lambda: pptx(shape(text=para()), size=(0, -5)),
        "slide-long": lambda: pptx(shape(text=para()), size=(51206400, 1)),
        "shapes-many": lambda: pptx(shape(text=para()) * 60000),
        "shapes-many-in-master": lambda: pptx("", master=shape(text=para()) * 3000, ids=500),
        "shapes-far-away": lambda: pptx("".join(shape(text=para(), box=b) for b in ((EDGE, EDGE, EDGE, EDGE), (-EDGE, -EDGE, EDGE, EDGE), (0, 0, EDGE, 1), (0, 0, 1, EDGE), (0, 0, -9000000, -9000000)))),
        "groups-nested": lambda: pptx(group(200, shape(text=para()))),
        "groups-nested-too-deep": lambda: pptx(group(5000, shape(text=para()))),
        "groups-growing": lambda: pptx(group(200, shape(text=para()), '<a:off x="0" y="0"/><a:ext cx="9000000" cy="9000000"/><a:chOff x="-9000000" y="5"/><a:chExt cx="1" cy="1"/>')),
        "groups-branching": lambda: pptx(group(5, shape(text=para()), wide=9)),
        "alternatives-nested": lambda: pptx("<mc:AlternateContent xmlns:mc=\"http://schemas.openxmlformats.org/markup-compatibility/2006\"><mc:Choice Requires=\"zz\"/><mc:Fallback>" * 3000 + shape() + "</mc:Fallback></mc:AlternateContent>" * 3000),
        # Relationships in a circle.
        "layout-of-itself": lambda: pptx(shape(text=para()), more={"ppt/slideLayouts/_rels/slideLayout1.xml.rels": rels([("rId1", "slideMaster", "../slideLayouts/slideLayout1.xml"), ("rId2", "slideLayout", "slideLayout1.xml")]), "ppt/slideMasters/_rels/slideMaster1.xml.rels": rels([("rId1", "slideMaster", "slideMaster1.xml"), ("rId2", "theme", "slideMaster1.xml")])}),
        "solids-many": lambda: pptx("".join(solid(300000, 80000, box=(i % 40 * 200000, i // 40 * 200000, 400000, 400000)) for i in range(1000))),
        "solids-large": lambda: pptx(solid(9000000, 2000000, "perspectiveLeft", box=(-90000000, -90000000, 900000000, 900000000)) * 30),
        "solids-endless": lambda: pptx("".join(solid(EDGE, EDGE, c, box=b) for c in ("isometricTopUp", "legacyPerspectiveTopRight", "orthographicFront") for b in ((0, 0, EDGE, EDGE), (0, 0, 1, EDGE), (0, 0, 0, 0)))),
        "solids-of-many-points": lambda: pptx("".join(drawn(f"<a:moveTo>{point(0, 0)}</a:moveTo>" + "".join(f'<a:lnTo>{point(i * 7919 % 100, i * 104729 % 100)}</a:lnTo>' for i in range(60000)), more=SOLID + SOLID_LOOK) for _ in range(5))),
        "solids-with-text": lambda: pptx(solid(300000, 80000, text=para(long[:4000], run='sz="1200"')) * 40),
        "ink-long": lambda: ink(stroke(",".join(f"{i * 7919 % 90000} {i * 104729 % 60000} {i % 1024}" for i in range(400000)))),
        "ink-many": lambda: ink("".join(stroke(f"{i % 9000} {i % 6000} 500, '3 '5 '1, \"1 \"1 \"1") for i in range(100000))),
        "ink-huge": lambda: ink(stroke("0 0 1023, 1e300 " + "9" * 400 + " -5, " + "'999999999999 '-999999999999 '1," * 50000), '<inkml:brushProperty name="width" value="1e300" units="in"/><inkml:brushProperty name="tip" value="rectangle"/>'),
        "slide-as-its-own-chart": lambda: pptx("".join(frame(k) for k in ("chart", "diagram", "ole")) * 20, links=[("rIdC", "chart", "slide1.xml"), ("rIdD", "diagramData", "slide1.xml")]),
        # Texts.
        "text-long": lambda: pptx(shape(text=para(long) * 200)),
        "text-shrinking": lambda: pptx(shape(text=para(long) * 40, body="<a:bodyPr><a:normAutofit/></a:bodyPr>") * 3),
        "text-shrunk-by-the-file": lambda: pptx(shape(text=para(long) * 5, body='<a:bodyPr><a:normAutofit fontScale="1" lnSpcReduction="2147483647"/></a:bodyPr>')),
        "text-growing": lambda: pptx(shape(text=para(long) * 40, body="<a:bodyPr><a:spAutoFit/></a:bodyPr>")),
        "text-in-columns": lambda: pptx(shape(text=para(long) * 10, body='<a:bodyPr numCol="2147483647" spcCol="2147483647"/>') + shape(text=para(long) * 10, body='<a:bodyPr numCol="16" spcCol="0"><a:normAutofit/></a:bodyPr>')),
        "text-in-a-slit": lambda: pptx(shape(text=para(long) * 10, box=(0, 0, 1, 1)) + shape(text=para(long) * 10, body='<a:bodyPr lIns="99999999999" rIns="99999999999" tIns="-99999999999"/>')),
        "text-giant": lambda: pptx(shape(text=para("words " * 200, run='sz="2147483647" spc="2147483647" baseline="2147483647"'))),
        "text-of-no-size": lambda: pptx(shape(text=para(long, run='sz="0"') * 10 + para(long, run='sz="1" spc="-2147483648"') * 10)),
        "text-paragraphs-many": lambda: pptx(shape(text=para() * 60000)),
        "text-runs-many": lambda: pptx(shape(text="<a:p>" + '<a:r><a:rPr b="1"/><a:t>a</a:t></a:r><a:r><a:t>b </a:t></a:r>' * 60000 + "</a:p>")),
        "text-spaced-wildly": lambda: pptx(shape(text=("<a:p><a:pPr marL=\"99999999999\" indent=\"-99999999999\"><a:lnSpc><a:spcPct val=\"2147483647\"/></a:lnSpc><a:spcBef><a:spcPts val=\"2147483647\"/></a:spcBef></a:pPr><a:r><a:t>x</a:t></a:r></a:p>") * 500)),
        "text-with-tabs": lambda: pptx(shape(text='<a:p><a:pPr defTabSz="1"><a:tabLst>' + "".join(f'<a:tab pos="{i * 100}" algn="r"/>' for i in range(5000)) + "</a:tabLst></a:pPr><a:r><a:t>" + "a\t" * 20000 + "</a:t></a:r></a:p>")),
        "text-numbered": lambda: pptx(shape(text='<a:p><a:pPr lvl="8"><a:buAutoNum type="romanUcPeriod" startAt="2147483647"/></a:pPr><a:r><a:t>x</a:t></a:r></a:p>' * 3000)),
        "text-warped": lambda: pptx("".join(shape(text=para("words " * 300), body=f'<a:bodyPr><a:prstTxWarp prst="{n}"><a:avLst><a:gd name="adj" fmla="val {v}"/></a:avLst></a:prstTxWarp></a:bodyPr>') for n in ("textArchUp", "textCircle", "textWave4", "textButton", "textCanUp") for v in (0, 21600000, EDGE))),
        "text-turned": lambda: pptx("".join(shape(text=para(long), body=f'<a:bodyPr vert="{v}" rot="{EDGE}"><a:normAutofit/></a:bodyPr>') for v in ("vert", "vert270", "eaVert", "wordArtVert", "mongolianVert"))),
        "text-marks": lambda: pptx(shape(text=para("a" + "\u0301" * 100000 + "\u202e\u2066" * 30000))),
        # Tables.
        "table-large": lambda: pptx(table(400, 400)),
        "table-spanning": lambda: pptx(table(50, 50, '<a:tc gridSpan="2147483647" rowSpan="2147483647"><a:txBody><a:bodyPr/><a:p><a:r><a:t>x</a:t></a:r></a:p></a:txBody></a:tc>')),
        "table-spanning-everywhere": lambda: pptx(table(300, 100, '<a:tc gridSpan="100" rowSpan="300" hMerge="1" vMerge="1"/>')),
        "table-of-no-width": lambda: pptx(table(30, 30, f'<a:tc><a:txBody><a:bodyPr/>{para(long[:3000])}</a:txBody><a:tcPr marL="99999999" marR="99999999" vert="vert"/></a:tc>', width=0, height=0)),
        "table-wild": lambda: pptx(table(30, 30, width=EDGE, height=-EDGE)),
        # Geometry.
        "path-long": lambda: pptx(drawn("<a:moveTo>" + point(0, 0) + "</a:moveTo>" + "".join(f"<a:lnTo>{point(i * 7919 % 100, i * 104729 % 101)}</a:lnTo>" for i in range(100000)))),
        "path-of-arcs": lambda: pptx(drawn("<a:moveTo>" + point(0, 0) + "</a:moveTo>" + f'<a:arcTo wR="50" hR="50" stAng="0" swAng="{EDGE}"/>' * 200 + '<a:arcTo wR="9007199254740991" hR="1" stAng="-21600000" swAng="21600000"/>' * 200, more=f'<a:ln w="1"><a:prstDash val="sysDot"/>{SOLID}</a:ln>')),
        "path-wild": lambda: pptx(drawn("".join(f"<a:moveTo>{point(EDGE, -EDGE)}</a:moveTo><a:cubicBezTo>{point(EDGE, 0)}{point(-EDGE, EDGE)}{point(5, 5)}</a:cubicBezTo><a:close/>" for _ in range(1000)), size='w="1" h="0"', more=SOLID + f'<a:ln w="99999999">{SOLID}</a:ln>')),
        "path-guides-doubling": lambda: pptx(drawn("<a:moveTo>" + point("g0", "g9999") + "</a:moveTo><a:lnTo>" + point("g9999", "w") + "</a:lnTo>", '<a:gd name="g0" fmla="val 7"/>' + "".join(f'<a:gd name="g{i}" fmla="*/ g{i - 1} g{i - 1} 1"/>' for i in range(1, 10000)))),
        "path-guides-in-a-circle": lambda: pptx(drawn("<a:moveTo>" + point("a", "b") + "</a:moveTo><a:lnTo>" + point("b", "a") + "</a:lnTo>", '<a:gd name="a" fmla="+- b 1 0"/><a:gd name="b" fmla="*/ a 2 0"/><a:gd name="a" fmla="tan b b"/>')),
        "presets-of-zero": lambda: pptx(presets(PRESETS, 0)),
        "presets-of-huge": lambda: pptx(presets(PRESETS, EDGE)),
        "presets-of-negative": lambda: pptx(presets(PRESETS, -2147483648)),
        "presets-in-thin-boxes": lambda: pptx("".join(shape(f'<a:prstGeom prst="{n}"><a:avLst/></a:prstGeom>{SOLID}<a:ln w="20000000">{SOLID}</a:ln>', para(), box=(0, 0, w, h)) for n in PRESETS for w, h in ((0, 5000000), (9000000, 1)))),
        # Lines, fills and effects.
        "dashes-fine": lambda: pptx(line(1, '<a:custDash><a:ds d="1" sp="1"/></a:custDash>') * 50 + line(127, '<a:prstDash val="sysDot"/>', drawn_circle()) * 50),
        "dashes-wild": lambda: pptx(line(50000, f'<a:custDash><a:ds d="0" sp="0"/><a:ds d="{EDGE}" sp="-5"/></a:custDash>') + line(50000, "<a:custDash>" + '<a:ds d="1000" sp="1000"/>' * 50000 + "</a:custDash>")),
        "lines-wide": lambda: pptx(line(EDGE) + line(20116800, '<a:miter lim="2147483647"/><a:headEnd type="arrow" w="lg" len="lg"/>', '<a:prstGeom prst="star32"><a:avLst/></a:prstGeom>') * 100),
        "gradient-of-many-stops": lambda: pptx(shape(RECT + "<a:gradFill><a:gsLst>" + "".join(f'<a:gs pos="{i}"><a:srgbClr val="{i * 7919 % 16777216:06X}"/></a:gs>' for i in range(100000)) + '</a:gsLst><a:lin ang="5400000"/></a:gradFill>') * 3),
        "gradient-of-paths": lambda: pptx(shape(RECT + '<a:gradFill><a:gsLst><a:gs pos="0"><a:srgbClr val="FF0000"/></a:gs><a:gs pos="100000"><a:srgbClr val="0000FF"/></a:gs></a:gsLst><a:path path="shape"><a:fillToRect l="2147483647" t="-2147483648" r="50000" b="50000"/></a:path><a:tileRect r="-2147483648" b="1"/></a:gradFill>') * 30),
        "colours-changed-often": lambda: pptx(shape(RECT + '<a:solidFill><a:srgbClr val="4472C4">' + '<a:lumMod val="99999"/><a:hueOff val="2147483647"/><a:satMod val="-5"/>' * 50000 + "</a:srgbClr></a:solidFill>")),
        "tiles-tiny": lambda: with_picture(shape(RECT + '<a:blipFill><a:blip r:embed="rIdP"/><a:tile tx="0" ty="0" sx="1" sy="1" flip="xy"/></a:blipFill>') * 20, png(3, 3)),
        "tiles-of-nothing": lambda: with_picture(shape(RECT + f'<a:blipFill><a:blip r:embed="rIdP"/><a:tile tx="{EDGE}" ty="-{EDGE}" sx="0" sy="-1"/></a:blipFill>') * 20, png(3, 3)),
        "patterns": lambda: pptx(shape(RECT + '<a:pattFill prst="dotGrid"><a:fgClr><a:srgbClr val="FF0000"/></a:fgClr><a:bgClr><a:srgbClr val="0000FF"/></a:bgClr></a:pattFill>', box=(-900000000, -900000000, 1800000000, 1800000000)) * 20),
        "shadows-wide": lambda: pptx(effects('<a:outerShdw blurRad="2147483647" dist="2147483647" dir="2147483647" sx="2147483647" sy="-2147483648" kx="5399999"><a:srgbClr val="000000"/></a:outerShdw><a:glow rad="27273042316900"><a:srgbClr val="FF0000"/></a:glow><a:softEdge rad="27273042316900"/><a:reflection blurRad="27273042316900" sy="-2147483648" kx="5400000"/>') * 20),
        "shadows-many": lambda: pptx(effects('<a:outerShdw blurRad="500000" dist="100000"><a:srgbClr val="000000"/></a:outerShdw><a:glow rad="300000"><a:srgbClr val="FF0000"/></a:glow><a:softEdge rad="200000"/><a:innerShdw blurRad="500000" dist="100000"><a:srgbClr val="000000"/></a:innerShdw>') * 200),
        # Pictures.
        "picture-cropped-wildly": lambda: with_picture(picture("rIdP", '<a:srcRect l="99999" t="99999" r="0" b="0"/><a:stretch><a:fillRect l="-2147483648" t="-2147483648"/></a:stretch>') + picture("rIdP", '<a:srcRect l="60000" r="60000" t="-2147483648" b="2147483647"/>'), png(500, 500)),
        "picture-giant": lambda: with_picture(picture("rIdP") * 50, png(20000, 20000)),
        "picture-magnified": lambda: with_picture(picture("rIdP", box=(-EDGE, -EDGE, EDGE, EDGE)) + picture("rIdP", box=(-9000000000, -9000000000, 18000000000, 18000000000)) * 20, png(2000, 2000)),
    }
    return {"pptx-" + k: ("pptx", v) for k, v in basic.items()}


def drawn_circle():
    return '<a:prstGeom prst="ellipse"><a:avLst/></a:prstGeom>'


def frame(kind):
    """A frame that points to the slide itself as its chart, its diagram or its embedded object."""
    inside = {
        "chart": '<a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/chart"><c:chart xmlns:c="http://schemas.openxmlformats.org/drawingml/2006/chart" r:id="rIdC"/></a:graphicData>',
        "diagram": '<a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/diagram"><dgm:relIds xmlns:dgm="http://schemas.openxmlformats.org/drawingml/2006/diagram" r:dm="rIdD" r:lo="rIdD" r:qs="rIdD" r:cs="rIdD"/></a:graphicData>',
        "ole": '<a:graphicData uri="http://schemas.openxmlformats.org/presentationml/2006/ole"><p:oleObj r:id="rIdC" progId="x"><p:embed/></p:oleObj></a:graphicData>',
    }[kind]
    return ('<p:graphicFrame><p:nvGraphicFramePr><p:cNvPr id="4" name="t"/><p:cNvGraphicFramePr/><p:nvPr/></p:nvGraphicFramePr><p:xfrm><a:off x="0" y="0"/><a:ext cx="9000000" cy="5000000"/></p:xfrm>'
            f"<a:graphic>{inside}</a:graphic></p:graphicFrame>")
