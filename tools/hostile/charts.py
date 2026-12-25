"""Charts whose caches, axes and layouts claim far more than they hold, on one slide each."""
from hostile_package import *

HEAD = 'xmlns:c="http://schemas.openxmlformats.org/drawingml/2006/chart" xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"'
EXTENDED = 'xmlns:cx="http://schemas.microsoft.com/office/drawing/2014/chartex" xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"'
KINDS = {
    "bars": ("barChart", '<c:barDir val="col"/><c:grouping val="clustered"/>'), "bars-stacked": ("barChart", '<c:barDir val="bar"/><c:grouping val="percentStacked"/><c:overlap val="100"/>'),
    "bars-solid": ("bar3DChart", '<c:barDir val="col"/><c:grouping val="standard"/>'), "lines": ("lineChart", '<c:grouping val="standard"/><c:marker val="1"/>'),
    "lines-solid": ("line3DChart", '<c:grouping val="standard"/>'), "areas": ("areaChart", '<c:grouping val="stacked"/>'), "areas-solid": ("area3DChart", '<c:grouping val="standard"/>'),
    "pie": ("pieChart", '<c:varyColors val="1"/>'), "pie-solid": ("pie3DChart", '<c:varyColors val="1"/>'), "doughnut": ("doughnutChart", '<c:varyColors val="1"/>'),
    "pie-of-pie": ("ofPieChart", '<c:ofPieType val="pie"/><c:varyColors val="1"/>'), "radar": ("radarChart", '<c:radarStyle val="marker"/>'), "scatter": ("scatterChart", '<c:scatterStyle val="smoothMarker"/>'),
    "bubbles": ("bubbleChart", '<c:varyColors val="1"/>'), "stock": ("stockChart", ""), "surface": ("surfaceChart", ""), "surface-solid": ("surface3DChart", ""),
}


def cache(values, claimed=None, kind="num"):
    points = "".join(f'<c:pt idx="{i}"><c:v>{v}</c:v></c:pt>' for i, v in enumerate(values))
    return f'<c:{kind}Ref><c:f>S!A1:A9</c:f><c:{kind}Cache><c:formatCode>General</c:formatCode><c:ptCount val="{len(values) if claimed is None else claimed}"/>{points}</c:{kind}Cache></c:{kind}Ref>'


def series(index, kind, data, names=None, more=""):
    """`data` is a cache; charts with values along both axes take it for both."""
    if kind in ("scatter", "bubbles"):
        inside = f"<c:xVal>{data}</c:xVal><c:yVal>{data}</c:yVal>" + (f"<c:bubbleSize>{data}</c:bubbleSize>" if kind == "bubbles" else "")
    else:
        inside = (f"<c:cat>{names}</c:cat>" if names else "") + f"<c:val>{data}</c:val>"
    return f'<c:ser><c:idx val="{index}"/><c:order val="{index}"/>{more}{inside}</c:ser>'


def chart(kind, body, axes="", around="", scale="", plot=""):
    tag, head = KINDS[kind]
    first = "valAx" if kind in ("scatter", "bubbles") else "catAx"
    lines = (f'<c:{first}><c:axId val="1"/><c:scaling>{axes}</c:scaling><c:axPos val="b"/><c:crossAx val="2"/>{plot}</c:{first}><c:valAx><c:axId val="2"/><c:scaling>{scale}</c:scaling><c:axPos val="l"/><c:majorGridlines/><c:minorGridlines/>'
             f"<c:crossAx val=\"1\"/>{plot}</c:valAx>")
    return chart_file(f'<c:chartSpace {HEAD}><c:chart><c:plotArea><c:{tag}>{head}{body}<c:axId val="1"/><c:axId val="2"/></c:{tag}>{lines}</c:plotArea><c:legend><c:legendPos val="r"/></c:legend>{around}</c:chart></c:chartSpace>')


def chart_file(xml):
    shapes = ('<p:graphicFrame><p:nvGraphicFramePr><p:cNvPr id="4" name="c"/><p:cNvGraphicFramePr/><p:nvPr/></p:nvGraphicFramePr><p:xfrm><a:off x="0" y="0"/><a:ext cx="9000000" cy="6000000"/></p:xfrm><a:graphic>'
              '<a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/chart"><c:chart xmlns:c="http://schemas.openxmlformats.org/drawingml/2006/chart" r:id="rIdC"/></a:graphicData></a:graphic></p:graphicFrame>')
    if "cx:chartSpace" in xml:
        shapes = shapes.replace('uri="http://schemas.openxmlformats.org/drawingml/2006/chart"', 'uri="http://schemas.microsoft.com/office/drawing/2014/chartex"').replace("<c:chart xmlns:c=\"http://schemas.openxmlformats.org/drawingml/2006/chart\"", "<cx:chart xmlns:cx=\"http://schemas.microsoft.com/office/drawing/2014/chartex\"")
        link = ("rIdC", "../../../microsoft.com/office/2014/relationships/chartEx", "../charts/chart1.xml")
        kind = "application/vnd.ms-office.chartex+xml"
    else:
        link, kind = ("rIdC", "chart", "../charts/chart1.xml"), CHART
    data = pptx(shapes, links=[link], more={"ppt/charts/chart1.xml": (xml, kind)})
    return data


def extended(layout, points, props="", claimed=None):
    count = len(points) if claimed is None else claimed
    values = "".join(f'<cx:pt idx="{i}">{v}</cx:pt>' for i, v in enumerate(points))
    names = "".join(f'<cx:pt idx="{i}">n{i}</cx:pt>' for i in range(len(points)))
    size = "size" if layout in ("treemap", "sunburst") else "val"
    return chart_file(f'<cx:chartSpace {EXTENDED}><cx:chartData><cx:data id="0"><cx:strDim type="cat"><cx:lvl ptCount="{count}">{names}</cx:lvl></cx:strDim><cx:numDim type="{size}"><cx:lvl ptCount="{count}">{values}</cx:lvl></cx:numDim></cx:data></cx:chartData>'
                      f'<cx:chart><cx:plotArea><cx:plotAreaRegion><cx:series layoutId="{layout}"><cx:dataLabels><cx:visibility value="1"/></cx:dataLabels><cx:dataId val="0"/><cx:layoutPr>{props}</cx:layoutPr></cx:series></cx:plotAreaRegion>'
                      '<cx:axis id="0"><cx:catScaling/></cx:axis><cx:axis id="1"><cx:valScaling/></cx:axis></cx:plotArea><cx:legend/></cx:chart></cx:chartSpace>')


LABELS = '<c:dLbls><c:showLegendKey val="1"/><c:showVal val="1"/><c:showCatName val="1"/><c:showSerName val="1"/><c:showPercent val="1"/><c:showLeaderLines val="1"/></c:dLbls>'


def cases():
    out = {}
    wild = ["1e308", "-1e308", "1e-308", "NaN", "0", "1e300"]
    many = [str(i * 7919 % 1000) for i in range(100000)]

    def add(name, make):
        out["chart-" + name] = ("pptx", make)
    for kind in KINDS:
        add(f"{kind}-claiming-points", lambda kind=kind: chart(kind, "".join(series(i, kind, cache(["1", "2", "3"], 2147483647), cache(["a"], 2147483647, "str")) for i in range(5))))
        add(f"{kind}-of-wild-values", lambda kind=kind: chart(kind, "".join(series(i, kind, cache(wild), cache(wild), LABELS) for i in range(4))))
        add(f"{kind}-of-many-points", lambda kind=kind: chart(kind, "".join(series(i, kind, cache(many), None, LABELS if i == 0 else "") for i in range(3))))
        add(f"{kind}-of-many-series", lambda kind=kind: chart(kind, "".join(series(i, kind, cache(["1", "5", "2"]), None, LABELS) for i in range(3000))))
    fine = '<c:min val="0"/><c:max val="1e15"/>'
    for name, plot in (("steps-tiny", '<c:majorUnit val="1e-9"/><c:minorUnit val="1e-12"/>'), ("steps-negative", '<c:majorUnit val="-1"/><c:minorUnit val="0"/>'), ("skipping-nothing", '<c:tickLblSkip val="1"/><c:tickMarkSkip val="1"/>')):
        for kind in ("bars", "scatter"):
            add(f"{kind}-{name}", lambda kind=kind, plot=plot: chart(kind, series(0, kind, cache(["1", "5", "2"], 50000)), axes=fine, scale=fine, plot=plot))
    for name, scale in (("logarithms", '<c:logBase val="1.0000001"/><c:min val="-5"/><c:max val="1e308"/>'), ("logarithm-of-ten", '<c:logBase val="10"/><c:min val="1e-300"/><c:max val="1e300"/>'), ("ends-crossed", '<c:min val="1e308"/><c:max val="-1e308"/>'), ("ends-equal", '<c:min val="5"/><c:max val="5"/>')):
        for kind in ("bars", "scatter", "radar", "bars-solid"):
            add(f"{kind}-{name}", lambda kind=kind, scale=scale: chart(kind, series(0, kind, cache(["1", "5", "2"])), axes=scale, scale=scale))
    trend = '<c:trendline><c:trendlineType val="{}"/><c:order val="2147483647"/><c:period val="2147483647"/><c:forward val="1e300"/><c:backward val="1e300"/><c:dispEq val="1"/></c:trendline>'
    bars = '<c:errBars><c:errDir val="y"/><c:errBarType val="both"/><c:errValType val="percentage"/><c:val val="1e300"/></c:errBars>'
    for t in ("poly", "movingAvg", "exp", "log", "power", "linear"):
        add(f"trend-{t}", lambda t=t: chart("scatter", series(0, "scatter", cache(many[:20000]), None, trend.format(t) + bars) + series(1, "scatter", cache(wild), None, trend.format(t) + bars)))
    add("layout-wild", lambda: chart("bars", series(0, "bars", cache(["1", "5"])), around="".join(f'<c:layout><c:manualLayout><c:x val="{v}"/><c:y val="{v}"/><c:w val="{v}"/><c:h val="{v}"/></c:manualLayout></c:layout>' for v in ("1e300", "-1e300"))))
    add("view-wild", lambda: chart("bars-solid", series(0, "bars-solid", cache(["1", "5"])), around='<c:view3D><c:rotX val="2147483647"/><c:hPercent val="2147483647"/><c:rotY val="-2147483648"/><c:depthPercent val="2147483647"/><c:perspective val="255"/></c:view3D>'))
    add("levels-many", lambda: chart("bars", series(0, "bars", cache(["1"] * 300), "<c:multiLvlStrRef><c:multiLvlStrCache><c:ptCount val=\"2147483647\"/>" + ("<c:lvl>" + "".join(f'<c:pt idx="{i}"><c:v>name {i}</c:v></c:pt>' for i in range(3000)) + "</c:lvl>") * 200 + "</c:multiLvlStrCache></c:multiLvlStrRef>")))
    for layout in ("waterfall", "funnel", "boxWhisker", "treemap", "sunburst", "clusteredColumn"):
        add(f"{layout}-claiming-points", lambda layout=layout: extended(layout, ["1", "2", "3"], claimed=2147483647))
        add(f"{layout}-of-many-points", lambda layout=layout: extended(layout, many[:50000]))
        add(f"{layout}-of-wild-values", lambda layout=layout: extended(layout, wild))
    for binning in ('<cx:binSize val="1e-300"/>', '<cx:binCount val="2147483647"/>', '<cx:binSize val="-1"/>'):
        add("bins-" + binning.split("=")[1].strip('"/>'), lambda binning=binning: extended("clusteredColumn", ["1", "1000000"], f"<cx:binning>{binning}</cx:binning>"))
    return out
