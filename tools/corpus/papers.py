"""Documents: contracts, minutes, reports, letters, forms and newsletters."""
import itertools

from docx import Document
from docx.enum.section import WD_ORIENT, WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL
from docx.enum.text import WD_ALIGN_PARAGRAPH as P, WD_BREAK, WD_TAB_ALIGNMENT, WD_TAB_LEADER
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.opc.packuri import PackURI
from docx.opc.part import Part
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Cm, Pt, RGBColor
from lxml import etree
from pptx.enum.chart import XL_CHART_TYPE as C

import media
from words import DEPARTMENTS, MONTHS, PARAGRAPHS, POINTS, PRODUCTS, REGIONS, TASKS, Words

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
BOX = '''<w:r xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"
 xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:wps="http://schemas.microsoft.com/office/word/2010/wordprocessingShape"
 xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006" xmlns:v="urn:schemas-microsoft-com:vml">
<mc:AlternateContent><mc:Choice Requires="wps"><w:drawing>
<wp:anchor distT="45720" distB="45720" distL="114300" distR="114300" simplePos="0" relativeHeight="{z}" behindDoc="{behind}" locked="0" layoutInCell="1" allowOverlap="1">
<wp:simplePos x="0" y="0"/><wp:positionH relativeFrom="{hrel}">{h}</wp:positionH><wp:positionV relativeFrom="{vrel}"><wp:posOffset>{y}</wp:posOffset></wp:positionV>
<wp:extent cx="{w}" cy="{hh}"/><wp:effectExtent l="0" t="0" r="0" b="0"/>{wrap}<wp:docPr id="{id}" name="Text box {id}"/><wp:cNvGraphicFramePr/>
<a:graphic><a:graphicData uri="http://schemas.microsoft.com/office/word/2010/wordprocessingShape"><wps:wsp><wps:cNvSpPr txBox="1"/>
<wps:spPr><a:xfrm{rot}><a:off x="0" y="0"/><a:ext cx="{w}" cy="{hh}"/></a:xfrm><a:prstGeom prst="{shape}"><a:avLst/></a:prstGeom>{fill}{line}</wps:spPr>
<wps:txbx><w:txbxContent>{text}</w:txbxContent></wps:txbx>
<wps:bodyPr rot="0" vert="{vert}" wrap="square" lIns="91440" tIns="45720" rIns="91440" bIns="45720" anchor="ctr"><a:noAutofit/></wps:bodyPr></wps:wsp></a:graphicData></a:graphic>
</wp:anchor></w:drawing></mc:Choice><mc:Fallback><w:pict/></mc:Fallback></mc:AlternateContent></w:r>'''
SQUARE, FRONT, TOPBOTTOM = '<wp:wrapSquare wrapText="bothSides"/>', "<wp:wrapNone/>", "<wp:wrapTopAndBottom/>"


def element(tag, **attributes):
    e = OxmlElement(tag)
    for k, v in attributes.items():
        e.set(qn("w:" + k), str(v))
    return e


class Paper:
    def __init__(self, lang, seed, mincho=False):
        self.w = Words(lang, "docx%s" % seed)
        self.d = Document()
        self.ids = itertools.count(100)
        self.notes = []
        self.serif = mincho
        ja = "ＭＳ 明朝" if mincho else "游ゴシック"
        latin = ("ＭＳ 明朝" if mincho else "游ゴシック") if self.w.ja else ("Times New Roman" if mincho else "Calibri")
        for name in ["Normal"] + ["Heading %d" % i for i in (1, 2, 3)] + ["Title"]:
            st = self.d.styles[name]
            heading = name != "Normal"
            st.font.name = latin if not heading or not self.w.ja else "游ゴシック"
            fonts = st.element.get_or_add_rPr().get_or_add_rFonts()
            for a in ("asciiTheme", "hAnsiTheme", "eastAsiaTheme", "cstheme"):
                fonts.attrib.pop(qn("w:" + a), None)
            fonts.set(qn("w:eastAsia"), "游ゴシック" if heading else ja)
        normal = self.d.styles["Normal"]
        normal.font.size = Pt(10.5)
        if self.w.ja:
            normal.paragraph_format.space_after = Pt(0)
            normal.paragraph_format.line_spacing = 1.0
            normal.element.get_or_add_pPr().append(element("w:jc", val="both"))
            lang_e = element("w:lang", val="en-US", eastAsia="ja-JP")
            normal.element.rPr.append(lang_e)
        s = self.d.sections[0]
        s.page_width, s.page_height = Cm(21), Cm(29.7)
        s.top_margin, s.bottom_margin, s.left_margin, s.right_margin = Cm(3 if self.w.ja else 2.5), Cm(2.5), Cm(2.7), Cm(2.7)
        if self.w.ja:
            s._sectPr.append(element("w:docGrid", type="lines", linePitch=360))

    def para(self, text="", align=None, size=None, bold=None, style=None, indent=None, first=None, to=None):
        p = (to or self.d).add_paragraph(style=style)
        if text:
            r = p.add_run(text)
            if size:
                r.font.size = Pt(size)
            r.bold = bold
        if align is not None:
            p.alignment = align
        if indent is not None:
            p.paragraph_format.left_indent = Cm(indent)
        if first is not None:
            p.paragraph_format.first_line_indent = Cm(first)
        return p

    def body(self, n, start=0):
        for i in range(n):
            t = PARAGRAPHS[self.w.lang][(start + i) % 5]
            p = self.para(t, first=0.37 if self.w.ja else None)
            if not self.w.ja:
                p.alignment = P.JUSTIFY if i % 2 else None

    def field(self, p, code, shown="1"):
        for kind in ("begin", None, "separate", "text", "end"):
            r = p.add_run()
            if kind is None:
                e = OxmlElement("w:instrText")
                e.set(qn("xml:space"), "preserve")
                e.text = " %s " % code
                r._r.append(e)
            elif kind == "text":
                r.text = shown
            else:
                r._r.append(element("w:fldChar", fldCharType=kind))

    def frame(self, title, first_differs=False, logo=False):
        """Header and footer with page numbers."""
        s = self.d.sections[0]
        s.different_first_page_header_footer = first_differs
        h = s.header.paragraphs[0]
        if logo:
            h.add_run().add_picture(media.logo(), height=Cm(0.7))
        h.add_run("\t%s\t%s" % (title, self.w.day()))
        h.runs[-1].font.size = Pt(9)
        borders = OxmlElement("w:pBdr")
        borders.append(element("w:bottom", val="single", sz=6, space=1, color="7F7F7F"))
        h._p.get_or_add_pPr().append(borders)
        tabs = h.paragraph_format.tab_stops
        tabs.add_tab_stop(Cm(7.8), WD_TAB_ALIGNMENT.CENTER)
        tabs.add_tab_stop(Cm(15.6), WD_TAB_ALIGNMENT.RIGHT)
        f = s.footer.paragraphs[0]
        f.alignment = P.CENTER
        f.add_run(self.w.t("- ", "Page "))
        self.field(f, "PAGE")
        f.add_run(self.w.t(" / ", " of "))
        self.field(f, "NUMPAGES", "3")
        f.add_run(self.w.t(" -", ""))

    def table(self, rows, widths, head=True, size=9.5, style="Table Grid"):
        t = self.d.add_table(len(rows), len(rows[0]), style=style)
        t.alignment, t.autofit = WD_TABLE_ALIGNMENT.CENTER, False
        for i, row in enumerate(rows):
            for j, v in enumerate(row):
                c = t.cell(i, j)
                c.width = Cm(widths[j])
                c.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
                p = c.paragraphs[0]
                r = p.add_run(str(v))
                r.font.size = Pt(size)
                p.paragraph_format.space_after = Pt(0)
                if head and i == 0:
                    r.bold = True
                    p.alignment = P.CENTER
                    self.shade(c, "D9E2F3")
                elif str(v)[:1] in "¥0123456789" and str(v).replace(",", "").strip("¥").isdigit():
                    p.alignment = P.RIGHT
        for j, x in enumerate(widths):
            t.columns[j].width = Cm(x)
        if head:
            t.rows[0]._tr.get_or_add_trPr().append(element("w:tblHeader"))
        for row in t.rows:
            row._tr.get_or_add_trPr().append(element("w:cantSplit"))
        return t

    def shade(self, cell, colour):
        cell._tc.get_or_add_tcPr().append(element("w:shd", val="clear", color="auto", fill=colour))

    def vertical(self, cell):
        cell._tc.get_or_add_tcPr().append(element("w:textDirection", val="tbRlV"))
        cell.paragraphs[0].alignment = P.CENTER

    def textbox(self, p, lines, x, y, w, h, wrap=SQUARE, behind=0, vert="horz", fill="FFF2CC", border="ED7D31", shape="rect", rot=0, size=10, hrel="column", vrel="paragraph", align=None, colour="000000"):
        """A floating text box anchored in `p`, in centimetres."""
        emu = lambda v: int(v * 360000)
        text = "".join('<w:p><w:pPr><w:spacing w:after="0"/>%s</w:pPr><w:r><w:rPr><w:rFonts w:eastAsia="游ゴシック"/><w:color w:val="%s"/><w:sz w:val="%d"/></w:rPr><w:t xml:space="preserve">%s</w:t></w:r></w:p>'
                       % ('<w:jc w:val="center"/>' if len(lines) == 1 else "", colour, size * 2, t) for t in lines)
        xml = BOX.format(z=251658240 + next(self.ids), behind=behind, hrel=hrel, vrel=vrel, h="<wp:align>%s</wp:align>" % align if align else "<wp:posOffset>%d</wp:posOffset>" % emu(x),
                         y=emu(y), w=emu(w), hh=emu(h), wrap=wrap, id=next(self.ids), rot=' rot="%d"' % (rot * 60000) if rot else "", shape=shape, vert=vert, text=text,
                         fill='<a:solidFill><a:srgbClr val="%s"/></a:solidFill>' % fill if fill else "<a:noFill/>",
                         line='<a:ln w="12700"><a:solidFill><a:srgbClr val="%s"/></a:solidFill></a:ln>' % border if border else "<a:ln><a:noFill/></a:ln>")
        p._p.append(parse_xml(xml))

    def float_picture(self, p, data, width, x, y, wrap=SQUARE, behind=0):
        """A picture that text flows around."""
        r = p.add_run()
        r.add_picture(data, width=Cm(width))
        drawing = r._r.find(qn("w:drawing"))
        inline = drawing[0]
        extent = inline.find(qn("wp:extent"))
        anchor = parse_xml('<wp:anchor %s distT="0" distB="0" distL="114300" distR="114300" simplePos="0" relativeHeight="%d" behindDoc="%d" locked="0" layoutInCell="1" allowOverlap="1">'
                           '<wp:simplePos x="0" y="0"/><wp:positionH relativeFrom="column"><wp:posOffset>%d</wp:posOffset></wp:positionH><wp:positionV relativeFrom="paragraph">'
                           '<wp:posOffset>%d</wp:posOffset></wp:positionV><wp:extent cx="%s" cy="%s"/><wp:effectExtent l="0" t="0" r="0" b="0"/>%s</wp:anchor>'
                           % (nsdecls("wp"), 251650000 + next(self.ids), behind, x * 360000, y * 360000, extent.get("cx"), extent.get("cy"), wrap))
        for e in list(inline):
            if e.tag not in (qn("wp:extent"), qn("wp:effectExtent")):
                anchor.append(e)
        drawing.replace(inline, anchor)

    def chart(self, xml, w=15, h=7.5):
        n = next(self.ids)
        part = Part(PackURI("/word/charts/chart%d.xml" % n), "application/vnd.openxmlformats-officedocument.drawingml.chart+xml", xml, self.d.part.package)
        rid = self.d.part.relate_to(part, RT.CHART)
        p = self.para(align=P.CENTER)
        p.add_run()._r.append(parse_xml(
            '<w:drawing %s xmlns:c="http://schemas.openxmlformats.org/drawingml/2006/chart"><wp:inline distT="0" distB="0" distL="0" distR="0"><wp:extent cx="%d" cy="%d"/>'
            '<wp:docPr id="%d" name="Chart %d"/><wp:cNvGraphicFramePr/><a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/chart"><c:chart r:id="%s"/>'
            '</a:graphicData></a:graphic></wp:inline></w:drawing>' % (nsdecls("w", "wp", "a", "r"), w * 360000, h * 360000, n, n, rid)))

    def combo(self):
        cats = self.w.all(MONTHS)
        xml = media.chart_xml(C.COLUMN_CLUSTERED, cats, [(self.w.t("売上高", "Revenue"), self.w.series(12, 100, 500))])
        root = etree.fromstring(xml.encode())
        area = root.find(".//{*}plotArea")
        media.add_line(area, cats, self.w.t("利益率", "Margin"), [round(v / 100, 4) for v in self.w.series(12, 4, 12)], "C")
        legend = etree.fromstring('<c:legend xmlns:c="http://schemas.openxmlformats.org/drawingml/2006/chart"><c:legendPos val="b"/><c:overlay val="0"/></c:legend>')
        for old in root.findall(".//{*}legend"):
            old.getparent().remove(old)
        area.addnext(legend)
        self.chart(self.workbook_free(root))

    def ring(self):
        v = self.w.series(5, 10, 40)
        root = etree.fromstring(media.chart_xml(C.DOUGHNUT, self.w.all(REGIONS)[:5], [(self.w.t("構成比", "Share"), [round(x / sum(v), 3) for x in v])], "0%").encode())
        self.chart(self.workbook_free(root), 11, 7)

    @staticmethod
    def workbook_free(root):
        """The chart part without its link to an embedded workbook, which is not made here."""
        for e in root.findall("{*}externalData"):
            root.remove(e)
        return etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)

    def footnote(self, p, text):
        self.notes.append(text)
        r = p.add_run()
        r.font.superscript = True
        r._r.append(element("w:footnoteReference", id=len(self.notes) + 1))

    def numbering(self, levels):
        """A multi-level list; returns its id. `levels` is a list of (format, text, indent in cm)."""
        root = self.d.part.numbering_part.element
        n = 50 + next(self.ids)
        a = element("w:abstractNum", abstractNumId=n)
        a.append(element("w:multiLevelType", val="multilevel"))
        for i, (fmt, text, indent) in enumerate(levels):
            l = element("w:lvl", ilvl=i)
            for tag, v in (("w:start", 1), ("w:numFmt", fmt), ("w:lvlText", text), ("w:lvlJc", "left")):
                l.append(element(tag, val=v))
            pr = OxmlElement("w:pPr")
            pr.append(element("w:ind", left=int(indent * 567), hanging=int(min(indent, 1.5) * 567)))
            l.append(pr)
            a.append(l)
        first = root.find(qn("w:num"))
        first.addprevious(a) if first is not None else root.append(a)
        num = element("w:num", numId=n)
        num.append(element("w:abstractNumId", val=n))
        root.append(num)
        return n

    def numbered(self, text, num, level=0, bold=None):
        p = self.para(text, bold=bold)
        pr = OxmlElement("w:numPr")
        pr.append(element("w:ilvl", val=level))
        pr.append(element("w:numId", val=num))
        p._p.get_or_add_pPr().append(pr)
        return p

    # ---- documents ----

    def contract(self):
        w = self.w
        self.frame(w.t("業務委託契約書", "Service agreement"))
        self.para(w.t("業務委託契約書", "Service Agreement"), P.CENTER, 16, True)
        self.para()
        self.para(w.t("%s（以下「甲」という。）と%s（以下「乙」という。）は、甲が乙に委託する業務に関し、次のとおり契約（以下「本契約」という。）を締結する。" % (w.client, w.company),
                      '%s ("the Client") and %s ("the Contractor") agree as follows on the services that the Client entrusts to the Contractor ("this Agreement").' % (w.client, w.company)), first=0.37 if w.ja else None)
        num = self.numbering([("decimal", w.t("第%1条", "Article %1"), 1.8), ("decimal", w.t("%2", "%1.%2"), 1.0), ("aiueoFullWidth" if w.ja else "lowerLetter", "(%3)", 2.0)])
        articles = w.t([("目的", ["甲は、別紙に定める業務（以下「本業務」という。）を乙に委託し、乙はこれを受託する。"]),
                        ("契約期間", ["本契約の有効期間は、%sから1年間とする。" % w.day(), "期間満了の1か月前までに、甲乙いずれからも書面による申出がないときは、同一の条件でさらに1年間更新するものとし、以後も同様とする。"]),
                        ("委託料", ["甲は乙に対し、本業務の対価として月額金850,000円（消費税別）を支払う。", "乙は毎月末日締めで請求書を発行し、甲は翌月末日までに乙の指定する銀行口座に振り込む。振込手数料は甲の負担とする。"]),
                        ("再委託", ["乙は、甲の書面による事前の承諾を得た場合に限り、本業務の一部を第三者に再委託することができる。"]),
                        ("秘密保持", ["甲及び乙は、本契約に関して知り得た相手方の秘密情報を、第三者に開示又は漏えいしてはならない。ただし、次の各号に該当するものは除く。", ">公知となっている情報", ">開示を受けた時点で既に保有していた情報", ">正当な権限を有する第三者から適法に取得した情報"]),
                        ("損害賠償", ["甲又は乙は、本契約に違反して相手方に損害を与えたときは、その損害を賠償する責任を負う。"]),
                        ("解除", ["甲又は乙は、相手方が次の各号の一に該当したときは、何らの催告なく直ちに本契約を解除することができる。", ">支払の停止があったとき", ">監督官庁より営業の取消し又は停止の処分を受けたとき"]),
                        ("反社会的勢力の排除", ["甲及び乙は、自己が暴力団その他の反社会的勢力に該当しないことを表明し、将来にわたっても該当しないことを確約する。"]),
                        ("管轄裁判所", ["本契約に関する一切の紛争は、東京地方裁判所を第一審の専属的合意管轄裁判所とする。"])],
                       [("Purpose", ["The Client entrusts the services described in the annex to the Contractor, who accepts them."]),
                        ("Term", ["This Agreement is valid for one year from %s." % w.day(), "Unless either party objects in writing one month before it ends, it is renewed for another year on the same terms."]),
                        ("Fees", ["The Client pays JPY 850,000 per month, excluding consumption tax.", "The Contractor issues an invoice at the end of each month. The Client pays it by the end of the following month and bears the bank charges."]),
                        ("Subcontracting", ["The Contractor may subcontract part of the services only with the prior written consent of the Client."]),
                        ("Confidentiality", ["Neither party discloses confidential information of the other to third parties, except information that", ">is publicly known,", ">was already held when it was received, or", ">was lawfully obtained from a third party."]),
                        ("Damages", ["A party that breaches this Agreement compensates the other for the damage it causes."]),
                        ("Termination", ["Either party may terminate this Agreement at once if the other", ">stops its payments, or", ">loses a license that it needs for its business."]),
                        ("Jurisdiction", ["The Tokyo District Court has exclusive jurisdiction in the first instance."])])
        for title, clauses in articles:
            p = self.numbered(w.t("（%s）" % title, title), num, 0, True)
            p.paragraph_format.keep_with_next = True
            p.paragraph_format.space_before = Pt(8)
            for c in clauses:
                self.numbered(c.lstrip(">"), num, 2 if c[0] == ">" else 1)
        self.para()
        self.para(w.t("本契約の成立を証するため、本書2通を作成し、甲乙記名押印の上、各1通を保有する。", "Two copies of this Agreement are signed, and each party keeps one."), first=0.37 if w.ja else None)
        self.para(w.day(), P.RIGHT)
        for side, name, who in ((w.t("甲", "Client"), w.client, w.people[0]), (w.t("乙", "Contractor"), w.company, w.people[1])):
            self.para("%s　%s" % (side, name) if w.ja else "%s: %s" % (side, name), indent=7)
            p = self.para(w.t("　　代表取締役　%s　　　　　印" % who, "President %s  ____________________" % who), indent=7)
            p.paragraph_format.space_after = Pt(12)

    def minutes(self):
        w = self.w
        self.frame(w.t("社外秘", "Confidential"), logo=True)
        self.para(w.t("第%d回　プロジェクト定例会議　議事録" % w.r.randrange(2, 20), "Minutes of the project meeting"), P.CENTER, 15, True)
        rows = [[w.t("日時", "Date"), w.day() + w.t("（火）　14:00～15:30", ", 14:00-15:30")], [w.t("場所", "Place"), w.t("本社8階 第2会議室／オンライン併用", "Room 2, 8th floor, and online")],
                [w.t("出席者", "Present"), w.t("、", ", ").join(w.people[:6]) + w.t("（敬称略）", "")], [w.t("欠席者", "Absent"), w.people[6]], [w.t("資料", "Papers"), w.t("①進捗報告書　②課題管理表　③見積書（改訂2版）", "(1) Progress report (2) Issue list (3) Quotation, 2nd edition")]]
        t = self.table(rows, [3, 12.6], head=False)
        for r in t.rows:
            self.shade(r.cells[0], "F2F2F2")
        for i, h in enumerate(w.t(["前回の宿題の確認", "進捗報告", "課題の検討", "その他"], ["Open items", "Progress", "Issues", "Other"])):
            self.para("%d. %s" % (i + 1, h), size=12, bold=True).paragraph_format.space_before = Pt(10)
            for x in w.pick(POINTS, 3):
                p = self.para(x, style="List Bullet")
                p.add_run(w.t("（%s）" % w.people[w.r.randrange(6)], " (%s)" % w.people[w.r.randrange(6)])).italic = not w.ja
        self.para(w.t("■ 決定事項・担当", "Decisions and actions"), size=12, bold=True).paragraph_format.space_before = Pt(10)
        self.table([w.t(["No.", "内容", "担当", "期限", "状況"], ["No.", "Action", "Owner", "Due", "State"])] + [[i + 1, x, w.people[i], w.day(7 * i + 7), w.r.choice(w.t(["未着手", "対応中", "完了"], ["open", "running", "done"]))] for i, x in enumerate(w.pick(POINTS, 6))],
                   [1.1, 7.2, 2.6, 3.0, 1.7])
        self.para()
        self.para(w.t("次回：%s　14:00～　於 本社第2会議室" % w.day(14), "Next meeting: %s, 14:00, room 2" % w.day(14)))
        self.para(w.t("以上", ""), P.RIGHT)

    def contents(self, entries):
        """A table of contents as Word saves it: a field whose result holds the entries."""
        for i, (level, text, page) in enumerate(entries):
            p = self.para()
            p.paragraph_format.left_indent = Cm(0.75 * (level - 1))
            p.paragraph_format.tab_stops.add_tab_stop(Cm(15.6), WD_TAB_ALIGNMENT.RIGHT, WD_TAB_LEADER.DOTS)
            if i == 0:
                p.add_run()._r.append(element("w:fldChar", fldCharType="begin"))
                e = OxmlElement("w:instrText")
                e.text = ' TOC \\o "1-2" \\h \\z \\u '
                p.add_run()._r.append(e)
                p.add_run()._r.append(element("w:fldChar", fldCharType="separate"))
            p.add_run(text + "\t%d" % page)
            if i == len(entries) - 1:
                p.add_run()._r.append(element("w:fldChar", fldCharType="end"))

    def report(self, landscape=False):
        w = self.w
        self.frame(w.t("2025年度上期 営業報告書", "Sales report, first half of 2025"), True)
        for _ in range(7):
            self.para()
        self.para(w.t("2025年度上期\n営業報告書", "Sales report\nFirst half of fiscal 2025"), P.CENTER, 26, True)
        for _ in range(10):
            self.para()
        self.para("%s\n%s\n%s" % (w.day(), w.company, w.pick(DEPARTMENTS, 1)[0]), P.CENTER, 14)
        self.d.add_page_break()
        heads = w.t([("はじめに", []), ("売上の状況", ["月別の推移", "地域別の構成"]), ("調査結果", ["調査の概要", "主な意見"]), ("まとめ", [])],
                    [("Introduction", []), ("Revenue", ["By month", "By region"]), ("Survey", ["Overview", "Main opinions"]), ("Conclusion", [])])
        self.para(w.t("目次", "Contents"), P.CENTER, 14, True)
        toc, page = [], 3
        for i, (h, subs) in enumerate(heads):
            toc.append((1, "%d. %s" % (i + 1, h), page))
            for j, x in enumerate(subs):
                toc.append((2, "%d.%d %s" % (i + 1, j + 1, x), page + (j > 0)))
            page += len(subs) > 0
        self.contents(toc)
        self.d.add_page_break()
        for i, (h, subs) in enumerate(heads):
            self.d.add_heading("%d. %s" % (i + 1, h), 1)
            self.body(2, i)
            if i == 0:
                p = self.para(w.t("対象期間は2025年4月から9月までとし、連結子会社を含む", "The period runs from April to September 2025 and includes subsidiaries"))
                self.footnote(p, w.t("持分法適用会社は含まない。", "Companies accounted for by the equity method are not included."))
                p.add_run(w.t("。為替は期中平均レートを用いた", ". Average exchange rates of the period are used"))
                self.footnote(p, w.t("1ドル＝148.2円、1ユーロ＝162.7円。", "USD 1 = JPY 148.2, EUR 1 = JPY 162.7."))
                p.add_run(w.t("。", "."))
            for j, x in enumerate(subs):
                self.d.add_heading("%d.%d %s" % (i + 1, j + 1, x), 2)
                self.body(1, i + j + 2)
                if (i, j) == (1, 0):
                    self.combo()
                    self.caption(w.t("図", "Figure "), w.t("売上高と利益率の推移", "Revenue and margin"))
                elif (i, j) == (1, 1):
                    self.ring()
                    self.caption(w.t("図", "Figure "), w.t("地域別の構成比", "Share by region"))
                    if landscape:
                        self.wide()
                elif (i, j) == (2, 0):
                    self.caption(w.t("表", "Table "), w.t("拠点別の回答数", "Answers by site"))
                    self.table([w.t(["拠点", "対象者", "回答数", "回答率"], ["Site", "Asked", "Answers", "Rate"])] + [[r, a, b, "%.1f%%" % (100 * b / a)] for r in w.all(REGIONS) for a in [w.r.randrange(20, 60)] for b in [w.r.randrange(15, a)]], [5, 3, 3, 3])
                else:
                    for x in w.pick(POINTS, 5):
                        self.para(x, style="List Number")

    def caption(self, kind, text):
        p = self.para(align=P.CENTER)
        p.add_run(kind)
        self.captions = getattr(self, "captions", {})
        self.captions[kind] = self.captions.get(kind, 0) + 1
        self.field(p, "SEQ %s \\* ARABIC" % kind.strip(), str(self.captions[kind]))
        p.add_run(self.w.t("　", ". ") + text)
        for r in p.runs:
            r.font.size, r.bold = Pt(9), True

    def wide(self):
        """A landscape section with a large table."""
        w = self.w
        s = self.d.add_section(WD_SECTION.NEW_PAGE)
        s.orientation, s.page_width, s.page_height = WD_ORIENT.LANDSCAPE, Cm(29.7), Cm(21)
        self.table([[w.t("部門", "Department")] + w.all(MONTHS)] + [[d] + ["{:,}".format(w.r.randrange(500, 9900)) for _ in range(12)] for d in w.all(DEPARTMENTS) * 2], [3.6] + [1.7] * 12, size=8, style="Light Grid Accent 1")
        s = self.d.add_section(WD_SECTION.NEW_PAGE)
        s.orientation, s.page_width, s.page_height = WD_ORIENT.PORTRAIT, Cm(21), Cm(29.7)

    def letter(self):
        w = self.w
        self.para(w.day(), P.RIGHT)
        self.para(w.client + w.t("\n総務部長　%s　様" % w.people[0], "\nAttn. %s" % w.people[0]))
        self.para("%s\n%s" % (w.company, w.people[1]), P.RIGHT)
        self.para()
        self.para(w.t("新製品発表会のご案内", "Invitation to our product launch"), P.CENTER, 14, True)
        self.para()
        for t in w.t(["拝啓　時下ますますご清栄のこととお慶び申し上げます。平素は格別のお引き立てを賜り、厚く御礼申し上げます。", "　さて、このたび弊社では、下記のとおり新製品の発表会を開催する運びとなりました。ご多用中とは存じますが、ぜひご来場くださいますようご案内申し上げます。"],
                     ["Dear Sir or Madam,", "We are pleased to invite you to the launch of our new products. We would be glad to welcome you in spite of your busy schedule."]):
            self.para(t)
        self.para(w.t("敬具", "Sincerely,"), P.RIGHT if w.ja else None)
        self.para(w.t("記", ""), P.CENTER)
        for a, b in w.t([("日　時", "%s　13時30分～16時（受付開始13時）" % w.day(20)), ("会　場", "架空国際会議場　3階　大ホール"), ("定　員", "120名（先着順）"), ("お申込み", "同封のはがき、またはメールにて")],
                        [("Date", w.day(20) + ", 13:30-16:00"), ("Place", "Kaku International Center, 3rd floor"), ("Seats", "120, first come, first served"), ("Reply", "By card or e-mail")]):
            p = self.para(indent=2)
            p.paragraph_format.tab_stops.add_tab_stop(Cm(5))
            p.add_run(a).bold = True
            p.add_run("\t" + b)
        self.para(w.t("以上", ""), P.RIGHT)
        self.para()
        cut = self.para("- - - - - - - - - - ✂ - - - - - - - - - -", P.CENTER)
        self.textbox(cut, [w.t("ご返信用", "Reply")], 0, 1.0, 3, 1.0, FRONT)
        self.para()
        self.para()
        self.table([[w.t("貴社名", "Company"), ""], [w.t("ご芳名", "Name"), ""], [w.t("ご出欠", "Reply"), w.t("ご出席　・　ご欠席", "Yes / No")]], [4, 11], head=False, size=11)

    def specification(self):
        w = self.w
        self.frame(w.t("システム仕様書", "System specification"), logo=True)
        self.d.add_heading(w.t("受発注システム 仕様書", "Order system specification"), 0)
        num = self.numbering([("decimal", "%1", 0.8), ("decimal", "%1.%2", 1.6), ("decimalEnclosedCircle" if w.ja else "lowerRoman", "%3" if w.ja else "(%3)", 2.6)])
        for i, h in enumerate(w.t(["目的", "機能一覧", "性能要件", "運用条件"], ["Purpose", "Functions", "Performance", "Operation"])):
            self.numbered(h, num, 0, True).paragraph_format.space_before = Pt(10)
            for x in w.pick(POINTS, 2):
                self.numbered(x, num, 1)
                for y in w.pick(TASKS, 2):
                    self.numbered(y, num, 2)
            if i == 1:
                rows = [w.t(["分類", "機能", "内容", "優先度"], ["Group", "Function", "Description", "Priority"])]
                groups = []
                for g in w.pick(DEPARTMENTS, 3):
                    groups.append((len(rows), len(rows) + 2))
                    for _ in range(3):
                        rows.append([g, w.r.choice(w.all(TASKS)), w.r.choice(w.all(POINTS)), w.r.choice("ABC")])
                t = self.table(rows, [2.2, 3.2, 8.4, 1.8])
                for a, b in groups:
                    for k in range(a + 1, b + 1):
                        t.cell(k, 0).text = ""
                    c = t.cell(a, 0).merge(t.cell(b, 0))
                    for extra in c.paragraphs[1:]:
                        extra._p.getparent().remove(extra._p)
                    self.vertical(c)
        p = self.para(w.t("注意：本書の内容は予告なく変更することがあります。", "Note: this document may change without notice."))
        borders = OxmlElement("w:pBdr")
        for side in ("top", "left", "bottom", "right"):
            borders.append(element("w:" + side, val="double", sz=6, space=4, color="C00000"))
        p._p.get_or_add_pPr().append(borders)
        self.para("SELECT id, name FROM orders WHERE shipped = 0;").runs[0].font.name = "Consolas"

    def newsletter(self):
        w = self.w
        p = self.para(w.t("社内報　みなとだより", "Harbor News"), size=26, bold=True)
        p.runs[0].font.color.rgb = RGBColor(0x1F, 0x4E, 0x79)
        self.textbox(p, [w.t("第%d号" % w.r.randrange(10, 90), "No. %d" % w.r.randrange(10, 90)), w.day()], 11.4, 0.1, 4.2, 1.4, SQUARE)
        s = self.d.add_section(WD_SECTION.CONTINUOUS)
        cols = s._sectPr.find(qn("w:cols"))
        if cols is None:
            cols = element("w:cols")
            s._sectPr.append(cols)
        for k, v in (("num", 2), ("space", 425), ("sep", 1)):
            cols.set(qn("w:" + k), str(v))
        self.d.add_heading(w.t("新しい物流センターが完成", "New logistics center opens"), 2)
        p = self.para(PARAGRAPHS[w.lang][2])
        self.float_picture(p, media.photo(w.r, 640, 480), 3.4, 0, 0.3)
        self.body(2, 3)
        self.d.add_heading(w.t("部門だより", "From the departments"), 2)
        p = self.para(PARAGRAPHS[w.lang][0])
        if w.ja:
            self.textbox(p, ["安全第一・整理整頓"], 5.6, 0.4, 1.3, 5.2, SQUARE, vert="eaVert", fill="E2EFDA", border="548235", size=13)
        self.body(3, 1)
        stamp = self.para()
        self.textbox(stamp, [w.t("回覧", "Circulate")], 0, 24.5, 2.4, 1.2, FRONT, shape="ellipse", fill=None, border="FF0000", hrel="margin", vrel="page", align="right", rot=-12, colour="FF0000")
        self.textbox(stamp, [w.t("社外秘", "INTERNAL")], 0, 11, 14, 4, FRONT, behind=1, fill=None, border=None, hrel="page", vrel="page", align="center", rot=-35, size=72, colour="E7E6E6")

    def form(self):
        w = self.w
        self.para(w.t("備品購入申請書", "Purchase request"), P.CENTER, 18, True)
        self.para(w.t("申請日：%s" % w.day(), "Date: %s" % w.day()), P.RIGHT)
        t = self.d.add_table(12, 6, style="Table Grid")
        t.autofit = False
        widths = [1.2, 3.0, 3.6, 2.6, 2.6, 2.6]
        for r in t.rows:
            r.height = Cm(0.95)
            for c, x in zip(r.cells, widths):
                c.width = Cm(x)
                c.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        def put(a, b, text, bold=False, shade=False, align=None):
            c = t.cell(*a).merge(t.cell(*b))
            c.paragraphs[0].text = ""
            for extra in c.paragraphs[1:]:
                extra._p.getparent().remove(extra._p)
            c.paragraphs[0].add_run(text).bold = bold
            if align is not None:
                c.paragraphs[0].alignment = align
            if shade:
                self.shade(c, "EDEDED")
            return c
        self.vertical(put((0, 0), (2, 0), w.t("申請者", "Applicant"), True, True))
        for i, (a, b) in enumerate(((w.t("部署", "Department"), w.pick(DEPARTMENTS, 1)[0]), (w.t("氏名", "Name"), w.people[0]), (w.t("内線", "Extension"), "%04d" % w.r.randrange(9999)))):
            put((i, 1), (i, 1), a, shade=True)
            put((i, 2), (i, 5), b)
        self.vertical(put((3, 0), (9, 0), w.t("申請内容", "Request"), True, True))
        for j, x in enumerate(w.t(["品名", "", "数量", "単価", "金額"], ["Item", "", "Qty", "Price", "Amount"])):
            if j != 1:
                put((3, 1 + j), (3, 2 if j == 0 else 1 + j), x, True, True, P.CENTER)
        total = 0
        for i, x in enumerate(w.pick(PRODUCTS, 5)):
            q, u = w.r.randrange(1, 9), w.r.randrange(10, 900) * 100
            total += q * u
            put((4 + i, 1), (4 + i, 2), x)
            for j, v in enumerate((str(q), "{:,}".format(u), "{:,}".format(q * u))):
                put((4 + i, 3 + j), (4 + i, 3 + j), v, align=P.RIGHT)
        put((9, 1), (9, 4), w.t("合計", "Total"), True, True, P.CENTER)
        put((9, 5), (9, 5), w.yen(total), True, align=P.RIGHT)
        put((10, 0), (10, 1), w.t("購入理由", "Reason"), True, True)
        put((10, 2), (10, 5), w.pick(POINTS, 1)[0])
        t.rows[10].height = Cm(3)
        put((11, 0), (11, 1), w.t("添付書類", "Attachments"), True, True)
        put((11, 2), (11, 5), w.t("☑ 見積書　☐ カタログ　☐ その他（　　　　　）", "☑ Quotation  ☐ Catalog  ☐ Other (          )"))
        self.para()
        a = self.d.add_table(2, 4, style="Table Grid")
        a.alignment = WD_TABLE_ALIGNMENT.RIGHT
        a.autofit = False
        for j, x in enumerate(w.t(["社長", "部長", "課長", "担当"], ["President", "Director", "Manager", "Staff"])):
            a.cell(0, j).text = x
            a.cell(0, j).paragraphs[0].alignment = P.CENTER
            a.cell(0, j).width = a.cell(1, j).width = Cm(2.2)
        a.rows[1].height = Cm(2)
        p = a.cell(1, 3).paragraphs[0]
        self.textbox(p, [w.people[0].split()[0]], 0.2, 0.2, 1.5, 1.5, FRONT, shape="ellipse", fill=None, border="FF0000", size=9, colour="FF0000")

    def manual(self):
        w = self.w
        self.frame(w.t("操作マニュアル", "Manual"))
        self.d.add_heading(w.t("ハンディ端末 操作マニュアル", "Handheld terminal manual"), 1)
        for i in range(4):
            self.d.add_heading(w.t("手順%d　" % (i + 1), "Step %d: " % (i + 1)) + w.all(TASKS)[i + 3], 2)
            p = self.para(PARAGRAPHS[w.lang][(i + 1) % 5])
            if i % 2:
                self.float_picture(p, media.photo(w.r, 640, 420), 6, 9.4, 0.2)
                self.body(1, i)
            else:
                self.para(align=P.CENTER).add_run().add_picture(media.photo(w.r, 640, 420), width=Cm(8))
                self.textbox(p, [w.t("ポイント", "Hint"), w.pick(POINTS, 1)[0]], 0.5, 3.2, 14.5, 1.8, TOPBOTTOM, shape="roundRect", fill="DEEAF6", border="2E75B6")
            for x in w.pick(POINTS, 3):
                self.para(x, style="List Bullet" if i % 2 else "List Bullet 2")

    def resume(self):
        w = self.w
        self.para(w.t("職務経歴書", "Curriculum vitae"), P.CENTER, 16, True)
        self.para(w.day() + "\n" + w.people[0], P.RIGHT)
        for h in w.t(["職務要約", "職務経歴", "資格・スキル", "自己PR"], ["Summary", "Experience", "Skills", "About me"]):
            p = self.para(h, size=12, bold=True)
            borders = OxmlElement("w:pBdr")
            borders.append(element("w:left", val="single", sz=36, space=4, color="2E75B6"))
            borders.append(element("w:bottom", val="single", sz=6, space=1, color="2E75B6"))
            p._p.get_or_add_pPr().append(borders)
            if h in ("職務経歴", "Experience"):
                self.table([w.t(["期間", "所属・業務内容"], ["Period", "Employer and work"])] + [["%d/4 - %d/3" % (y, y + 4), "%s\n%s\n%s" % (c, *w.pick(POINTS, 2))] for y, c in zip((2021, 2017, 2013), (w.company, w.client, w.t("株式会社架空製作所", "Kaku Works")))], [3.6, 12])
            else:
                for x in w.pick(POINTS, 3):
                    self.para(w.t("・", "- ") + x, indent=0.6, first=-0.4)

    def save(self, path):
        if self.notes:
            root = etree.fromstring(b'<w:footnotes xmlns:w="%s"/>' % W.encode())
            for i, kind in enumerate(("separator", "continuationSeparator")):
                root.append(etree.fromstring('<w:footnote xmlns:w="%s" w:type="%s" w:id="%d"><w:p><w:r><w:%s/></w:r></w:p></w:footnote>' % (W, kind, i, kind)))
            for i, t in enumerate(self.notes):
                root.append(etree.fromstring('<w:footnote xmlns:w="%s" w:id="%d"><w:p><w:r><w:rPr><w:vertAlign w:val="superscript"/></w:rPr><w:footnoteRef/></w:r><w:r><w:rPr><w:sz w:val="18"/></w:rPr>'
                                             '<w:t xml:space="preserve"> %s</w:t></w:r></w:p></w:footnote>' % (W, i + 2, t)))
            part = Part(PackURI("/word/footnotes.xml"), "application/vnd.openxmlformats-officedocument.wordprocessingml.footnotes+xml",
                        etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True), self.d.part.package)
            self.d.part.relate_to(part, RT.FOOTNOTES)
        for pr in self.d.element.body.iter(qn("w:pPr")):
            order(pr)
        for s in self.d.sections:
            for part in (s.header, s.footer):
                for pr in part._element.iter(qn("w:pPr")):
                    order(pr)
        for pr in self.d.element.body.iter(qn("w:tcPr")):
            order(pr, CELL)
        for pr in self.d.element.body.iter(qn("w:sectPr")):
            order(pr, SECTION)
        for style in self.d.styles:
            pr = style.element.find(qn("w:pPr"))
            if pr is not None:
                order(pr)
        self.d.save(path)


PARAGRAPH = "pStyle keepNext keepLines pageBreakBefore framePr widowControl numPr suppressLineNumbers pBdr shd tabs suppressAutoHyphens kinsoku wordWrap overflowPunct topLinePunct autoSpaceDE autoSpaceDN bidi adjustRightInd snapToGrid spacing ind contextualSpacing mirrorIndents suppressOverlap jc textDirection textAlignment textboxTightWrap outlineLvl divId cnfStyle rPr sectPr pPrChange".split()
CELL = "cnfStyle tcW gridSpan hMerge vMerge tcBorders shd noWrap tcMar textDirection tcFitText vAlign hideMark".split()
SECTION = "headerReference footerReference footnotePr endnotePr type pgSz pgMar paperSrc pgBorders lnNumType pgNumType cols formProt vAlign noEndnote titlePg textDirection bidi rtlGutter docGrid".split()


def order(pr, names=PARAGRAPH):
    """Puts the children in the order that the schema demands. Word refuses files that ignore it."""
    place = {n: i for i, n in enumerate(names)}
    pr[:] = sorted(pr, key=lambda e: place.get(etree.QName(e).localname, 99))


RECIPES = [("contract", "ja"), ("contract", "ja"), ("contract", "en"), ("minutes", "ja"), ("minutes", "ja"), ("minutes", "en"), ("minutes", "ja"), ("report", "ja"), ("report", "ja"),
           ("report", "en"), ("report", "ja"), ("report", "en"), ("letter", "ja"), ("letter", "ja"), ("letter", "en"), ("specification", "ja"), ("specification", "ja"),
           ("specification", "en"), ("newsletter", "ja"), ("newsletter", "ja"), ("newsletter", "en"), ("form", "ja"), ("form", "ja"), ("form", "en"), ("manual", "ja"),
           ("manual", "ja"), ("manual", "en"), ("resume", "ja"), ("resume", "en"), ("minutes", "ja")]


def make(directory):
    for i, (kind, lang) in enumerate(RECIPES):
        d = Paper(lang, i, kind in ("contract", "letter") or i % 7 == 3)
        if kind == "report":
            d.report(landscape=i % 2 == 0)
        else:
            getattr(d, kind)()
        path = "%s/%s-%s-%02d.docx" % (directory, kind, lang, i + 1)
        d.save(path)
        yield path
