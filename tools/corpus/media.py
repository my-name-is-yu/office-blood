"""Pictures and chart parts shared by the generators."""
import io

from PIL import Image, ImageDraw, ImageFilter


def logo(colour=(31, 78, 121)):
    """A small transparent PNG."""
    img = Image.new("RGBA", (360, 120), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.ellipse((6, 6, 114, 114), fill=(*colour, 255))
    d.polygon([(60, 24), (96, 92), (24, 92)], fill=(255, 255, 255, 230))
    for k in range(3):
        d.rounded_rectangle((136, 20 + 32 * k, 340 - 50 * k, 38 + 32 * k), 9, fill=(*colour, 255 - 60 * k))
    out = io.BytesIO()
    img.save(out, "PNG")
    out.seek(0)
    return out


def photo(r, w=960, h=640):
    """A JPEG that looks like a landscape photograph."""
    img = Image.new("RGB", (w, h))
    d = ImageDraw.Draw(img)
    top = (r.randrange(60, 130), r.randrange(130, 180), r.randrange(200, 240))
    for y in range(h):
        k = y / h
        d.line((0, y, w, y), fill=tuple(int(c + (245 - c) * k) for c in top))
    for layer in range(4):
        y, pts = h * (0.45 + 0.12 * layer), [(0, h)]
        for x in range(0, w + 60, 60):
            y += r.uniform(-28, 28)
            pts.append((x, min(h, max(h * 0.3, y))))
        pts.append((w, h))
        d.polygon(pts, fill=(60 + 10 * layer, 120 - 18 * layer, 90 - 12 * layer))
    d.ellipse((w * 0.7, h * 0.1, w * 0.7 + 90, h * 0.1 + 90), fill=(255, 244, 214))
    img = img.filter(ImageFilter.GaussianBlur(1.2))
    out = io.BytesIO()
    img.save(out, "JPEG", quality=88)
    out.seek(0)
    return out


def chart_xml(kind, categories, series, number_format="#,##0"):
    """A chart part made by python-pptx, as text. `series` is a list of (name, values)."""
    from pptx.chart.data import CategoryChartData
    from pptx.chart.xmlwriter import ChartXmlWriter
    data = CategoryChartData(number_format=number_format)
    data.categories = categories
    for name, values in series:
        data.add_series(name, values)
    return ChartXmlWriter(kind, data).xml


LINE = ('<c:lineChart xmlns:c="http://schemas.openxmlformats.org/drawingml/2006/chart" xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
        '<c:grouping val="standard"/><c:varyColors val="0"/>%s<c:marker val="1"/><c:axId val="50010"/><c:axId val="50020"/></c:lineChart>')
AXES = ('<c:catAx xmlns:c="http://schemas.openxmlformats.org/drawingml/2006/chart"><c:axId val="50010"/><c:scaling><c:orientation val="minMax"/></c:scaling>'
        '<c:delete val="1"/><c:axPos val="b"/><c:majorTickMark val="none"/><c:minorTickMark val="none"/><c:tickLblPos val="nextTo"/><c:crossAx val="50020"/></c:catAx>',
        '<c:valAx xmlns:c="http://schemas.openxmlformats.org/drawingml/2006/chart"><c:axId val="50020"/><c:scaling><c:orientation val="minMax"/></c:scaling>'
        '<c:delete val="0"/><c:axPos val="r"/><c:numFmt formatCode="0.0%" sourceLinked="0"/><c:majorTickMark val="out"/><c:minorTickMark val="none"/>'
        '<c:tickLblPos val="nextTo"/><c:crossAx val="50010"/><c:crosses val="max"/></c:valAx>')


def add_line(plot_area, categories, name, values, column="Z"):
    """Puts a line with an axis of its own on the right into the plot area of a bar chart, which makes it a combo chart."""
    from lxml import etree
    from xml.sax.saxutils import escape
    n = len(values)
    index = len(plot_area.findall(".//{*}ser"))
    points = lambda vs: "".join('<c:pt idx="%d"><c:v>%s</c:v></c:pt>' % (i, escape(str(v))) for i, v in enumerate(vs))
    ser = ('<c:ser><c:idx val="{i}"/><c:order val="{i}"/><c:tx><c:strRef><c:f>Sheet1!${c}$1</c:f><c:strCache><c:ptCount val="1"/><c:pt idx="0"><c:v>{name}</c:v></c:pt>'
           '</c:strCache></c:strRef></c:tx><c:spPr><a:ln w="28575"><a:solidFill><a:srgbClr val="ED7D31"/></a:solidFill></a:ln></c:spPr>'
           '<c:marker><c:symbol val="circle"/><c:size val="6"/><c:spPr><a:solidFill><a:srgbClr val="ED7D31"/></a:solidFill></c:spPr></c:marker>'
           '<c:cat><c:strRef><c:f>Sheet1!$A$2:$A${last}</c:f><c:strCache><c:ptCount val="{n}"/>{cats}</c:strCache></c:strRef></c:cat>'
           '<c:val><c:numRef><c:f>Sheet1!${c}$2:${c}${last}</c:f><c:numCache><c:formatCode>0.0%</c:formatCode><c:ptCount val="{n}"/>{vals}</c:numCache></c:numRef></c:val>'
           '<c:smooth val="0"/></c:ser>').format(i=index, c=column, name=escape(name), last=n + 1, n=n, cats=points(categories), vals=points(values))
    line = etree.fromstring(LINE % ser)
    bar = plot_area.find("{*}barChart")
    bar.addnext(line)
    last = plot_area.findall("{*}valAx")[-1]
    a, b = (etree.fromstring(x) for x in AXES)
    last.addnext(a)
    a.addnext(b)
