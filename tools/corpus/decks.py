"""Slide decks: proposals, reports, plans and training material."""
import copy

from lxml import etree
from pptx import Presentation
from pptx.chart.data import CategoryChartData, XyChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE as C, XL_LEGEND_POSITION, XL_LABEL_POSITION
from pptx.enum.dml import MSO_THEME_COLOR
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE as M
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Cm, Emu, Pt

import media
from words import DEPARTMENTS, MONTHS, POINTS, PRODUCTS, REGIONS, TASKS, Words

A = "http://schemas.openxmlformats.org/drawingml/2006/main"
PALETTES = [("1F4E79", "2E75B6", "ED7D31", "A5A5A5", "FFC000", "70AD47"), ("3B3838", "C00000", "7F7F7F", "F4B183", "548235", "2F5597"),
            ("00594C", "00A19B", "F6A800", "8E8E93", "D1495B", "30638E")]


class Deck:
    def __init__(self, lang, seed, wide=True):
        self.w = Words(lang, "pptx%s" % seed)
        self.p = Presentation()
        self.p.slide_width, self.p.slide_height = (Cm(33.867), Cm(19.05)) if wide else (Cm(25.4), Cm(19.05))
        self.k = self.p.slide_width / Cm(33.867)
        self.colours = PALETTES[seed % len(PALETTES)]
        self._theme()
        self._layouts(wide)

    def _theme(self):
        master = self.p.slide_master.part
        part = next(r.target_part for r in master.rels.values() if r.reltype.endswith("/theme"))
        root = etree.fromstring(part.blob)
        scheme = root.find(".//{%s}clrScheme" % A)
        for n, hexa in zip(("dk2", "accent1", "accent2", "accent3", "accent4", "accent5", "accent6"), (self.colours[0],) + self.colours):
            e = scheme.find("{%s}%s" % (A, n))
            e.clear()
            etree.SubElement(e, "{%s}srgbClr" % A).set("val", hexa)
        for kind in ("majorFont", "minorFont"):
            f = root.find(".//{%s}%s" % (A, kind))
            f.find("{%s}latin" % A).set("typeface", "Yu Gothic" if self.w.ja else "Calibri")
            f.find("{%s}ea" % A).set("typeface", "Yu Gothic")
            for old in f.findall("{%s}font" % A):
                if old.get("script") == "Jpan":
                    old.set("typeface", "游ゴシック")
        part._blob = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)

    def _layouts(self, wide):
        """Fits the 4:3 template to the slide and puts a band, a line and a logo on the master."""
        k = self.p.slide_width / Cm(25.4)
        holders = list(self.p.slide_master.placeholders)
        for layout in self.p.slide_layouts:
            holders += list(layout.placeholders)
        for s in holders:
            if s._element.spPr.find(qn("a:xfrm")) is not None:
                s.left, s.width = int(s.left * k), int(s.width * k)
        for s in self.p.slide_master.placeholders:
            if s.placeholder_format.type is not None and "TITLE" in str(s.placeholder_format.type):
                s.top, s.height = Cm(0.7), Cm(1.9)
                body = s._element.txBody.find(qn("a:bodyPr"))
                body.set("anchor", "ctr")
        style = self.p.slide_master._element.find(qn("p:txStyles"))
        title = style.find(qn("p:titleStyle")).find(qn("a:lvl1pPr"))
        title.set("algn", "l")
        r = title.find(qn("a:defRPr"))
        r.set("sz", "2800")
        r.set("b", "1")
        fill = r.find(qn("a:solidFill"))
        fill[0].set("val", "tx2")
        tree = self.p.slide_master.shapes._spTree
        tmp = self.p.slides.add_slide(self.p.slide_layouts[6])
        band = tmp.shapes.add_shape(M.RECTANGLE, 0, 0, Cm(0.6), Cm(2.9))
        self.fill(band, 1)
        rule = tmp.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Cm(1.2), Cm(2.8), self.p.slide_width - Cm(1.2), Cm(2.8))
        rule.line.color.theme_color = MSO_THEME_COLOR.ACCENT_1
        rule.line.width = Pt(1.5)
        for n, s in enumerate((band, rule)):
            e = copy.deepcopy(s._element)
            e.xpath(".//p:cNvPr")[0].set("id", str(900 + n))
            tree.insert(2 + n, e)
        ids = self.p.slides._sldIdLst
        self.p.part.drop_rel(ids[-1].rId)
        ids.remove(ids[-1])

    def fill(self, shape, accent, line=False):
        shape.fill.solid()
        shape.fill.fore_color.theme_color = MSO_THEME_COLOR.ACCENT_1 + accent - 1
        if not line:
            shape.line.fill.background()

    def slide(self, title, layout=5):
        s = self.p.slides.add_slide(self.p.slide_layouts[layout])
        if s.shapes.title is not None:
            s.shapes.title.text = title
        n = len(self.p.slides)
        for ph in s.slide_layout.placeholders:      # the date, footer and number of each slide
            kind = str(ph.placeholder_format.type)
            if n > 1 and any(x in kind for x in ("FOOTER", "SLIDE_NUMBER", "DATE")):
                e = copy.deepcopy(ph._element)
                s.shapes._spTree.append(e)
                e.xpath(".//p:cNvPr")[0].set("id", str(800 + ph.placeholder_format.idx))
                if "FOOTER" in kind:
                    body = e.find(qn("p:txBody"))
                    for p in body.findall(qn("a:p")):
                        body.remove(p)
                    p = etree.SubElement(body, qn("a:p"))
                    etree.SubElement(etree.SubElement(p, qn("a:r")), qn("a:t")).text = "© 2025 " + self.w.company
        return s

    def text(self, s, x, y, w, h, text, size=14, bold=False, colour=None, align=None, anchor=MSO_ANCHOR.TOP):
        b = s.shapes.add_textbox(Cm(x * self.k), Cm(y), Cm(w * self.k), Cm(h))
        f = b.text_frame
        f.word_wrap, f.vertical_anchor = True, anchor
        for i, line in enumerate(text if isinstance(text, list) else [text]):
            p = f.paragraphs[0] if i == 0 else f.add_paragraph()
            r = p.add_run()
            r.text = line
            r.font.size, r.font.bold = Pt(size), bold
            if colour:
                r.font.color.rgb = RGBColor.from_string(colour)
            if align:
                p.alignment = align
        return b

    def shape(self, s, kind, x, y, w, h, text="", accent=1, size=14, line=False):
        b = s.shapes.add_shape(kind, Cm(x * self.k), Cm(y), Cm(w * self.k), Cm(h))
        self.fill(b, accent, line)
        f = b.text_frame
        f.word_wrap = True
        f.text = text
        for p in f.paragraphs:
            p.alignment = PP_ALIGN.CENTER
            for r in p.runs:
                r.font.size = Pt(size)
                r.font.color.rgb = RGBColor(255, 255, 255)
        return b

    # ---- slides ----

    def cover(self, title, sub):
        s = self.slide(title, 0)
        s.placeholders[1].text = "%s\n%s\n%s" % (sub, self.w.day(), self.w.company)
        s.shapes.add_picture(media.logo(tuple(int(self.colours[0][i:i + 2], 16) for i in (0, 2, 4))), Cm(1.5), Cm(1.0), height=Cm(1.6))

    def agenda(self):
        s = self.slide(self.w.t("目次", "Agenda"), 1)
        f = s.placeholders[1].text_frame
        for i, x in enumerate(self.w.t(["背景と課題", "ご提案の概要", "スケジュール", "体制と費用", "今後の進め方"], ["Background and issues", "Proposal", "Schedule", "Team and cost", "Next steps"])):
            p = f.paragraphs[0] if i == 0 else f.add_paragraph()
            p.text = x
            if i in (0, 1):
                q = f.add_paragraph()
                q.text, q.level = self.w.t("現状の整理", "Where we are") if i == 0 else self.w.t("期待できる効果", "Expected results"), 1

    def bullets(self, title, n=5, dense=False):
        s = self.slide(title, 1)
        f = s.placeholders[1].text_frame
        for i, x in enumerate(self.w.pick(POINTS, 8) * (2 if dense else 1)):
            if i >= n:
                break
            p = f.paragraphs[0] if i == 0 else f.add_paragraph()
            p.text = x
            p.level = 0 if i % 3 == 0 else 1 if i % 3 == 1 else 2
        if dense:       # as PowerPoint stores shrunk text
            body = f._txBody.find(qn("a:bodyPr"))
            for c in list(body):
                body.remove(c)
            fit = etree.SubElement(body, qn("a:normAutofit"))
            fit.set("fontScale", "62500")
            fit.set("lnSpcReduction", "20000")

    def columns(self):
        s = self.slide(self.w.t("ご提案の3つのポイント", "Three points of the proposal"))
        heads = self.w.t(["業務の標準化", "データの一元化", "運用の自動化"], ["Standard processes", "One set of data", "Automatic operation"])
        for i, h in enumerate(heads):
            x = 1.4 + i * 10.5
            b = self.shape(s, M.ROUNDED_RECTANGLE, x, 3.6, 9.8, 1.6, h, 1 + i, 18)
            b.shadow.inherit = False
            self._shadow(b)
            self.shape(s, M.RECTANGLE, x, 5.6, 9.8, 10.4, "", 4, line=False).fill.fore_color.brightness = 0.8
            self.text(s, x + 0.3, 5.9, 9.2, 9.8, self.w.pick(POINTS, 3), 13)
            self.shape(s, M.OVAL, x + 0.3, 14.0, 1.6, 1.6, str(i + 1), 1 + i, 18)

    def _shadow(self, shape):
        pr = shape._element.spPr
        for old in pr.findall(qn("a:effectLst")):
            pr.remove(old)
        fx = etree.SubElement(pr, qn("a:effectLst"))
        sh = etree.SubElement(fx, qn("a:outerShdw"), blurRad="76200", dist="50800", dir="2700000", algn="tl", rotWithShape="0")
        c = etree.SubElement(sh, qn("a:prstClr"), val="black")
        etree.SubElement(c, qn("a:alpha"), val="40000")

    def flow(self):
        s = self.slide(self.w.t("業務の流れ", "Process flow"))
        steps = self.w.t(["受注", "在庫確認", "出荷指示", "配送", "請求"], ["Order", "Stock check", "Shipping order", "Delivery", "Invoice"])
        for i, x in enumerate(steps):
            b = self.shape(s, M.PENTAGON if i == 0 else M.CHEVRON, 1.4 + i * 6.2, 4.0, 6.6, 2.2, x, 1, 15)
            b.fill.gradient()
            b.fill.gradient_angle = 90
            for stop, name in zip(b.fill.gradient_stops, (MSO_THEME_COLOR.ACCENT_1, MSO_THEME_COLOR.ACCENT_2)):
                stop.color.theme_color = name
        boxes = []
        for i, x in enumerate(self.w.pick(DEPARTMENTS, 3)):
            boxes.append(self.shape(s, M.FLOWCHART_PROCESS, 3 + i * 10.5, 8.4, 6.5, 2.0, x, 2, 14, True))
        d = self.shape(s, M.FLOWCHART_DECISION, 12.6, 12.4, 8.5, 3.8, self.w.t("在庫あり？", "In stock?"), 3, 13)
        for i in range(2):
            c = s.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, 0, 0, 0, 0)
            c.begin_connect(boxes[i], 3)
            c.end_connect(boxes[i + 1], 1)
            self._arrow(c)
        for i, site in ((0, 1), (2, 3)):
            c = s.shapes.add_connector(MSO_CONNECTOR.ELBOW, 0, 0, 0, 0)
            c.begin_connect(boxes[i], 2)
            c.end_connect(d, site)
            self._arrow(c)
            c.line.dash_style = 4
        self.text(s, 7, 12.4, 4, 1, "Yes", 12)
        self.text(s, 22, 12.4, 4, 1, "No", 12)

    def _arrow(self, c):
        c.line.width = Pt(2)
        c.line.color.rgb = RGBColor(0x59, 0x59, 0x59)
        ln = c.line._get_or_add_ln()
        etree.SubElement(ln, qn("a:tailEnd"), type="triangle", w="med", len="med")

    def organisation(self):
        s = self.slide(self.w.t("プロジェクト体制", "Project team"))
        top = self.shape(s, M.RECTANGLE, 12.4, 3.6, 9, 2, self.w.t("プロジェクト責任者\n", "Sponsor\n") + self.w.people[0], 1, 13)
        mid = self.shape(s, M.RECTANGLE, 12.4, 7.2, 9, 2, self.w.t("プロジェクトマネージャー\n", "Project manager\n") + self.w.people[1], 2, 13)
        links = [(top, mid)]
        for i, d in enumerate(self.w.pick(DEPARTMENTS, 4)):
            b = self.shape(s, M.RECTANGLE, 1.6 + i * 7.9, 11.6, 7, 2.6, "%s\n%s" % (d, self.w.people[2 + i]), 3, 13)
            links.append((mid, b))
        for a, b in links:
            c = s.shapes.add_connector(MSO_CONNECTOR.ELBOW, 0, 0, 0, 0)
            c.begin_connect(a, 2)
            c.end_connect(b, 0)
            c.line.width = Pt(1.5)

    def table(self, s, rows, x, y, widths, height=1.0, size=12):
        t = s.shapes.add_table(len(rows), len(rows[0]), Cm(x * self.k), Cm(y), Cm(sum(widths) * self.k), Cm(height * len(rows))).table
        for i, w in enumerate(widths):
            t.columns[i].width = Cm(w * self.k)
        for i, row in enumerate(rows):
            t.rows[i].height = Cm(height)
            for j, v in enumerate(row):
                c = t.cell(i, j)
                c.text = str(v)
                c.vertical_anchor = MSO_ANCHOR.MIDDLE
                c.margin_top = c.margin_bottom = Cm(0.08)
                for p in c.text_frame.paragraphs:
                    p.alignment = PP_ALIGN.RIGHT if i and str(v)[:1] in "¥0123456789-+" and str(v) else PP_ALIGN.CENTER if i == 0 else PP_ALIGN.LEFT
                    for r in p.runs:
                        r.font.size = Pt(size)
        return t

    def cost(self):
        s = self.slide(self.w.t("概算費用", "Estimated cost"))
        rows, total = [self.w.t(["項目", "数量", "単価", "金額"], ["Item", "Qty", "Unit price", "Amount"])], 0
        for x in self.w.pick(PRODUCTS, 6):
            q, u = self.w.r.randrange(1, 12), self.w.r.randrange(8, 480) * 1000
            total += q * u
            rows.append([x, q, self.w.yen(u), self.w.yen(q * u)])
        rows.append([self.w.t("合計（税抜）", "Total, excluding tax"), "", "", self.w.yen(total)])
        t = self.table(s, rows, 1.6, 3.7, [15, 3.5, 6, 6], 1.25, 14)
        t.last_row = True
        t.cell(len(rows) - 1, 0).merge(t.cell(len(rows) - 1, 2))
        self.text(s, 1.6, 14.4, 30, 2, self.w.t("※ 金額は概算です。正式なお見積りは要件確定後に提出します。", "* Rough figures. A formal quotation follows once the requirements are fixed."), 11, colour="7F7F7F")

    def comparison(self):
        s = self.slide(self.w.t("方式の比較", "Comparison of options"))
        rows = [[self.w.t("評価項目", "Criterion"), "", "A", "B", "C"]]
        for g, names in self.w.t([("費用", ["初期費用", "年間費用"]), ("運用", ["操作性", "保守", "拡張性"])], [("Cost", ["Initial", "Yearly"]), ("Use", ["Usability", "Support", "Growth"])]):
            for i, n in enumerate(names):
                rows.append([g if i == 0 else "", n] + [self.w.r.choice(["◎", "○", "△", "×"]) for _ in range(3)])
        t = self.table(s, rows, 2, 3.8, [2.6, 8, 6.4, 6.4, 6.4], 1.6, 16)
        t.cell(0, 0).merge(t.cell(0, 1))
        for a, b in ((1, 2), (3, 5)):
            t.cell(a, 0).merge(t.cell(b, 0))
            c = t.cell(a, 0)
            c._tc.get_or_add_tcPr().set("vert", "eaVert")
            c.fill.solid()
            c.fill.fore_color.theme_color = MSO_THEME_COLOR.ACCENT_2
            c.text_frame.paragraphs[0].alignment = PP_ALIGN.CENTER
        b = self.shape(s, M.RECTANGULAR_CALLOUT, 20, 14.2, 11.5, 2.4, self.w.t("総合評価により、B案を推奨します。", "Overall we recommend option B."), 3, 15)
        b.adjustments[0], b.adjustments[1] = -0.2, -0.75

    def gantt(self):
        s = self.slide(self.w.t("実施スケジュール", "Schedule"))
        tasks, months = self.w.all(TASKS)[:8], self.w.all(MONTHS)[:8]
        self.table(s, [[self.w.t("作業", "Task")] + months] + [[t] + [""] * 8 for t in tasks], 1.4, 3.6, [6.6] + [3.05] * 8, 1.35, 12)
        at = 0.0
        for i in range(len(tasks)):
            n = self.w.r.choice([1.0, 1.5, 2.0])
            at = min(at, 8 - n)
            self.shape(s, M.PENTAGON if i % 4 else M.RECTANGLE, 8.0 + at * 3.05 + 0.1, 3.6 + 1.35 * (i + 1) + 0.35, n * 3.05 - 0.2, 0.65, "", 1 + i % 3)
            at += n * 0.6
        self.shape(s, M.DIAMOND, 8.0 + 3.05 * 7.6, 15.9, 0.8, 0.8, "", 3)
        self.text(s, 24, 15.7, 8, 1, self.w.t("◆ 本番稼働", "Diamond: go-live"), 12)

    def vertical(self):
        s = self.slide(self.w.t("ご挨拶", "Message"))
        text = self.w.t(["拝啓　時下ますますご清栄のこととお慶び申し上げます。平素は格別のご高配を賜り、厚く御礼申し上げます。", "このたび当社は、創業50周年を迎えることとなりました。2025年度は「信頼と挑戦」を合言葉に、一層の努力を重ねてまいります。", "敬具"],
                        ["創業五十周年", "Since 1975, 信頼と挑戦"])
        b = self.text(s, 6, 3.8, 21, 12.5, text, 20)
        b.text_frame._txBody.find(qn("a:bodyPr")).set("vert", "eaVert")
        self.shape(s, M.VERTICAL_SCROLL, 28, 4, 3.6, 11, "", 2)
        c = self.text(s, 28.7, 5.2, 2.2, 8.6, self.w.t("社長挨拶", "社長挨拶"), 24, True, "FFFFFF")
        c.text_frame._txBody.find(qn("a:bodyPr")).set("vert", "eaVert")

    def pictures(self):
        s = self.slide(self.w.t("拠点のご紹介", "Our sites"))
        for i in range(3):
            pic = s.shapes.add_picture(media.photo(self.w.r), Cm((1.4 + i * 10.5) * self.k), Cm(3.8), Cm(9.8 * self.k), Cm(6.5))
            if i == 1:
                pic.crop_left, pic.crop_right = 0.15, 0.15
            pic.line.color.rgb = RGBColor(255, 255, 255)
            pic.line.width = Pt(3)
            self.text(s, 1.4 + i * 10.5, 10.6, 9.8, 1, self.w.all(REGIONS)[i + 1] + self.w.t("センター", " center"), 16, True, align=PP_ALIGN.CENTER)
            self.text(s, 1.4 + i * 10.5, 11.8, 9.8, 4, self.w.pick(POINTS, 1), 12)

    def add_chart(self, s, kind, cats, series, x, y, w, h, title=None, fmt="#,##0"):
        d = CategoryChartData(number_format=fmt)
        d.categories = cats
        for n, v in series:
            d.add_series(n, v)
        c = s.shapes.add_chart(kind, Cm(x * self.k), Cm(y), Cm(w * self.k), Cm(h), d).chart
        c.font.size = Pt(12)
        c.has_title = bool(title)
        if title:
            c.chart_title.text_frame.text = title
        c.has_legend = len(series) > 1 or kind in (C.PIE, C.DOUGHNUT)
        if c.has_legend:
            c.legend.position, c.legend.include_in_layout = XL_LEGEND_POSITION.BOTTOM, False
        return c

    def combo(self):
        s = self.slide(self.w.t("売上高と利益率の推移", "Revenue and margin"))
        cats = self.w.all(MONTHS)
        c = self.add_chart(s, C.COLUMN_CLUSTERED, cats, [(self.w.t("売上高（百万円）", "Revenue (JPY m)"), self.w.series(12, 120, 480))], 1.4, 3.4, 20.5, 13)
        media.add_line(c._chartSpace.find(".//" + qn("c:plotArea")), cats, self.w.t("営業利益率", "Operating margin"), [round(v / 100, 4) for v in self.w.series(12, 4, 12)], "C")
        c.has_legend = True
        c.legend.position, c.legend.include_in_layout = XL_LEGEND_POSITION.BOTTOM, False
        self.text(s, 22.6, 4.0, 10, 11, self.w.pick(POINTS, 4), 14)

    def doughnut(self):
        s = self.slide(self.w.t("売上構成", "Revenue mix"))
        v = self.w.series(5, 8, 40)
        c = self.add_chart(s, C.DOUGHNUT, self.w.all(REGIONS)[:5], [(self.w.t("構成比", "Share"), [x / sum(v) for x in v])], 1.4, 3.6, 15, 13, self.w.t("地域別", "By region"), "0%")
        p = c.plots[0]
        p.has_data_labels = True
        p.data_labels.show_percentage, p.data_labels.show_value = True, False
        d = self.add_chart(s, C.PIE, self.w.all(DEPARTMENTS)[:4], [(self.w.t("人員", "Staff"), [12, 34, 9, 7])], 17, 3.6, 15, 13, self.w.t("部門別人員", "Staff by department"))
        d.plots[0].has_data_labels = True
        d.plots[0].data_labels.position = XL_LABEL_POSITION.OUTSIDE_END

    def bars(self):
        s = self.slide(self.w.t("地域別の実績", "Results by region"))
        self.add_chart(s, C.BAR_STACKED, self.w.all(REGIONS), [(y, self.w.series(7, 20, 120)) for y in ("2023", "2024", "2025")], 1.4, 3.6, 15, 13)
        self.add_chart(s, C.LINE_MARKERS, self.w.all(MONTHS)[:6], [(r, self.w.series(6, 20, 120)) for r in self.w.all(REGIONS)[1:4]], 17, 3.6, 15, 6.4)
        self.add_chart(s, C.AREA_STACKED, self.w.all(MONTHS)[:6], [(r, self.w.series(6, 20, 120)) for r in self.w.all(REGIONS)[4:6]], 17, 10.2, 15, 6.4)

    def scatter(self):
        s = self.slide(self.w.t("規模と生産性の関係", "Size and productivity"))
        d = XyChartData()
        for name in self.w.t(["製造", "物流"], ["Manufacturing", "Logistics"]):
            x = d.add_series(name)
            for _ in range(14):
                v = self.w.r.uniform(10, 100)
                x.add_data_point(round(v, 1), round(v * 0.7 + self.w.r.uniform(0, 30), 1))
        c = s.shapes.add_chart(C.XY_SCATTER, Cm(1.4 * self.k), Cm(3.6), Cm(30 * self.k), Cm(13), d).chart
        c.has_legend = True
        c.value_axis.has_title = c.category_axis.has_title = True
        c.value_axis.axis_title.text_frame.text = self.w.t("生産性", "Productivity")
        c.category_axis.axis_title.text_frame.text = self.w.t("従業員数", "Employees")

    def dashboard(self):
        s = self.slide(self.w.t("主要指標（KPI）", "Key figures"))
        for i, (n, v, u) in enumerate(self.w.t([("売上高", "4,820", "百万円"), ("受注件数", "1,264", "件"), ("顧客満足度", "87.5", "％"), ("在庫回転", "9.3", "回")],
                                               [("Revenue", "4,820", "JPY m"), ("Orders", "1,264", ""), ("Satisfaction", "87.5", "%"), ("Stock turns", "9.3", "")])):
            x = 1.4 + 7.8 * i
            b = self.shape(s, M.ROUNDED_RECTANGLE, x, 3.6, 7.3, 4, "", 1 + i)
            b.adjustments[0] = 0.08
            self.text(s, x + 0.2, 3.8, 6.9, 1, n, 13, colour="FFFFFF")
            t = self.text(s, x + 0.2, 4.8, 6.9, 2.4, v, 36, True, "FFFFFF", PP_ALIGN.RIGHT)
            r = t.text_frame.paragraphs[0].add_run()
            r.text = " " + u
            r.font.size = Pt(12)
            r.font.color.rgb = RGBColor(255, 255, 255)
        self.add_chart(s, C.COLUMN_STACKED, self.w.all(MONTHS)[:6], [(d, self.w.series(6, 20, 90)) for d in self.w.all(DEPARTMENTS)[:3]], 1.4, 8.2, 15.3, 8.6)
        self.table(s, [[self.w.t("拠点", "Site"), self.w.t("計画", "Plan"), self.w.t("実績", "Actual"), self.w.t("差異", "Diff.")]]
                   + [[r, "%d" % a, "%d" % b, "%+d" % (b - a)] for r in self.w.all(REGIONS)[:6] for a, b in [(self.w.r.randrange(50, 200), self.w.r.randrange(50, 200))]], 17.4, 8.4, [5.6, 3.1, 3.1, 3.1], 1.1, 12)

    def closing(self):
        s = self.slide(self.w.t("今後の進め方", "Next steps"), 1)
        s.placeholders[1].text = "\n".join("%s  %s" % (self.w.day(7 * i), t) for i, t in enumerate(self.w.all(TASKS)[:4]))
        b = self.text(s, 1.4, 14.2, 30, 1.5, "", 12)
        r = b.text_frame.paragraphs[0].add_run()
        r.text = self.w.t("お問い合わせはこちら", "Contact us")
        r.hyperlink.address = "https://www.example.com/contact"
        g = s.shapes.add_group_shape()
        for i in range(3):
            e = g.shapes.add_shape(M.OVAL, Cm(27 * self.k + i * 1.2), Cm(13.5), Cm(1.8), Cm(1.8))
            self.fill(e, i + 1)
        g.rotation = 12


KINDS = {
    "proposal": (("提案書", "Proposal"), ["agenda", "bullets", "columns", "flow", "gantt", "cost", "organisation", "closing"]),
    "sales-report": (("営業報告", "Sales report"), ["combo", "bars", "doughnut", "bullets"]),
    "company": (("会社案内", "Company profile"), ["pictures", "vertical", "dashboard", "organisation"]),
    "comparison": (("方式検討資料", "Options review"), ["comparison", "scatter", "cost"]),
    "schedule": (("導入計画", "Rollout plan"), ["gantt", "flow", "organisation", "closing"]),
    "training": (("操作研修資料", "Training"), ["dense", "columns", "flow", "bullets"]),
    "kpi": (("月次報告", "Monthly report"), ["dashboard", "combo", "comparison"]),
    "greeting": (("創立記念", "Anniversary"), ["vertical", "pictures"]),
}
RECIPES = [("proposal", "ja"), ("proposal", "ja"), ("proposal", "en"), ("proposal", "ja"), ("sales-report", "ja"), ("sales-report", "ja"), ("sales-report", "en"), ("sales-report", "ja"),
           ("company", "ja"), ("company", "en"), ("company", "ja"), ("comparison", "ja"), ("comparison", "ja"), ("comparison", "en"), ("comparison", "ja"), ("schedule", "ja"),
           ("schedule", "ja"), ("schedule", "en"), ("training", "ja"), ("training", "ja"), ("training", "en"), ("kpi", "ja"), ("kpi", "ja"), ("kpi", "en"), ("kpi", "ja"),
           ("greeting", "ja"), ("greeting", "ja"), ("proposal", "en"), ("sales-report", "en"), ("schedule", "ja")]


def make(directory):
    for i, (kind, lang) in enumerate(RECIPES):
        (ja, en), slides = KINDS[kind]
        d = Deck(lang, i, wide=i % 5 != 3)
        d.cover(d.w.client + d.w.t(" 御中\n業務改善の", ": ") + d.w.t(ja, en), d.w.t(ja, en))
        for s in slides:
            if s == "bullets":
                d.bullets(d.w.t("背景と課題", "Background and issues"))
            elif s == "dense":
                d.bullets(d.w.t("操作上の注意", "Points to note"), 14, True)
            else:
                getattr(d, s)()
        path = "%s/%s-%s-%02d.pptx" % (directory, kind, lang, i + 1)
        d.p.save(path)
        yield path
