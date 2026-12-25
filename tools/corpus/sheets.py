"""Workbooks: invoices, estimates, schedules, ledgers and reports with charts.

openpyxl writes no results of formulas and no values inside charts, which Excel always does. Both are added here, so that a
reader finds the same as in a file saved by Excel.
"""
import datetime
import io
import re
import zipfile

from openpyxl import Workbook
from openpyxl.chart import AreaChart, BarChart, DoughnutChart, LineChart, PieChart, Reference, ScatterChart, Series
from openpyxl.chart.data_source import NumData, NumVal, StrData, StrVal
from openpyxl.chart.label import DataLabelList
from openpyxl.comments import Comment
from openpyxl.drawing.image import Image
from openpyxl.formatting.rule import CellIsRule, ColorScaleRule, DataBarRule, FormulaRule, IconSetRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter as L, range_boundaries
from openpyxl.worksheet.pagebreak import Break
from openpyxl.worksheet.table import Table, TableStyleInfo

import media
from words import DEPARTMENTS, MONTHS, PRODUCTS, REGIONS, TASKS, Words

THIN, MEDIUM, HAIR, DOUBLE = (Side(style=s, color=c) for s, c in (("thin", "FF7F7F7F"), ("medium", "FF000000"), ("hair", "FF7F7F7F"), ("double", "FF000000")))
BOX = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
CENTER, RIGHT = Alignment(horizontal="center", vertical="center", wrap_text=True), Alignment(horizontal="right", vertical="center")
WRAP, STACK = Alignment(vertical="center", wrap_text=True), Alignment(horizontal="center", vertical="center", text_rotation=255)


class Book:
    def __init__(self, lang, seed):
        self.w = Words(lang, "xlsx%s" % seed)
        self.b = Workbook()
        self.b.remove(self.b.active)
        self.font = self.w.t("游ゴシック", "Calibri")
        style = self.b._named_styles["Normal"]
        style.font = Font(name=self.font, size=11)
        self.head = PatternFill("solid", fgColor=self.w.r.choice(["FFDDEBF7", "FFE2EFDA", "FFFFF2CC", "FF1F4E79"]))
        self.head_font = Font(name=self.font, size=11, bold=True, color="FFFFFFFF" if self.head.fgColor.rgb == "FF1F4E79" else "FF000000")
        self.values = {}

    def sheet(self, name, widths=(), landscape=False, grid=False):
        s = self.b.create_sheet(name)
        for i, w in enumerate(widths):
            s.column_dimensions[L(i + 1)].width = w
        s.page_setup.paperSize = 9
        s.page_setup.orientation = "landscape" if landscape else "portrait"
        s.sheet_view.showGridLines = grid
        s.page_margins.left = s.page_margins.right = 0.5
        return s

    def put(self, s, ref, v, fmt=None, bold=False, size=11, align=None, border=None, fill=None, colour="FF000000", result=None, underline=None):
        c = s[ref]
        c.value = v
        if result is not None:
            self.values[(s.title, ref)] = result
        c.font = Font(name=self.font, size=size, bold=bold, color=colour, underline=underline)
        if fmt:
            c.number_format = fmt
        if align:
            c.alignment = align
        if border:
            c.border = border
        if fill:
            c.fill = fill
        return c

    def heading(self, s, row, names, col=1):
        for i, n in enumerate(names):
            c = self.put(s, L(col + i) + str(row), n, align=CENTER, border=BOX, fill=self.head)
            c.font = self.head_font

    def merge(self, s, area, v, **k):
        a, b, c, d = range_boundaries(area)
        border = k.pop("border", None)
        if border:
            for row in s.iter_rows(b, d, a, c):
                for x in row:
                    x.border = border
        self.put(s, area.split(":")[0], v, border=border, **k)
        s.merge_cells(area)

    def value(self, s, ref):
        return self.values.get((s.title, ref), s[ref].value)

    def footer(self, s, name):
        s.oddHeader.left.text = self.w.company
        s.oddHeader.right.text = self.w.t("印刷日：&D", "Printed &D")
        s.oddHeader.center.text = '&"%s,Bold"&12%s' % (self.font, name)
        s.oddFooter.center.text = self.w.t("&P / &N ページ", "Page &P of &N")
        s.oddFooter.right.text = "&F - &A"
        s.oddFooter.right.size = 8

    # ---- sheets ----

    def items(self, s, top, n, rows):
        """Priced lines with formulas. Returns the sum."""
        total = 0
        self.heading(s, top, self.w.t(["No.", "品名・仕様", "数量", "単位", "単価", "金額"], ["No.", "Description", "Qty", "Unit", "Unit price", "Amount"]))
        names = self.w.pick(PRODUCTS, n)
        for i in range(rows):
            r = top + 1 + i
            for c in "ABCDEF":
                s[c + str(r)].border = BOX
            s.row_dimensions[r].height = 21
            if i < n:
                q, u = self.w.r.randrange(1, 40), self.w.r.randrange(5, 900) * 100
                total += q * u
                self.put(s, "A%d" % r, i + 1, align=CENTER, border=BOX)
                self.put(s, "B%d" % r, names[i], align=WRAP, border=BOX)
                self.put(s, "C%d" % r, q, "#,##0", border=BOX)
                self.put(s, "D%d" % r, self.w.t(self.w.r.choice(["台", "式", "個", "箱"]), "pc"), align=CENTER, border=BOX)
                self.put(s, "E%d" % r, u, "#,##0", border=BOX)
                self.put(s, "F%d" % r, "=C%d*E%d" % (r, r), "#,##0", border=BOX, result=q * u)
        return total

    def invoice(self, estimate=False):
        w = self.w
        name = w.t("御見積書" if estimate else "請求書", "QUOTATION" if estimate else "INVOICE")
        s = self.sheet(name, [5, 42, 8, 7, 13, 16])
        self.merge(s, "A1:F2", name, size=24, bold=True, align=CENTER)
        self.merge(s, "A4:B4", w.client + w.t("　御中", ""), size=14, bold=True)
        for c in "AB":
            s[c + "4"].border = Border(bottom=MEDIUM)
        self.put(s, "E4", w.t("発行日", "Date"), align=RIGHT)
        self.put(s, "F4", w.date, w.t('yyyy"年"m"月"d"日"', "mmm d, yyyy"), align=RIGHT)
        self.put(s, "E5", w.t("番号", "No."), align=RIGHT)
        self.put(s, "F5", "%s-%04d" % (w.date.strftime("%Y%m"), w.r.randrange(1, 999)), align=RIGHT)
        self.merge(s, "A6:C7", w.t("下記のとおり、%s申し上げます。" % ("お見積り" if estimate else "ご請求"), "We are pleased to submit the following:"), align=WRAP)
        for i, x in enumerate([w.company, w.t("〒100-0001 東京都千代田区架空町1-2-3", "1-2-3 Kakucho, Chiyoda-ku, Tokyo"), "TEL 03-0000-0000", w.t("登録番号 T0000000000000", "Reg. no. T0000000000000")]):
            self.put(s, "D%d" % (7 + i), x, size=10, bold=i == 0)
        s.add_image(self.image(media.logo(), 110, 37), "E11")
        rows = 14
        total = self.items(s, 14, w.r.randrange(6, 11), rows)
        end = 15 + rows
        for i, (t, f, v) in enumerate([(w.t("小計", "Subtotal"), "=SUM(F15:F%d)" % (end - 1), total), (w.t("消費税（10%）", "Consumption tax (10%)"), "=ROUNDDOWN(F%d*0.1,0)" % end, int(total * 0.1)),
                                       (w.t("合計", "Total"), "=F%d+F%d" % (end, end + 1), total + int(total * 0.1))]):
            self.merge(s, "D%d:E%d" % (end + i, end + i), t, align=CENTER, border=BOX, fill=self.head)
            s["D%d" % (end + i)].font = self.head_font
            self.put(s, "F%d" % (end + i), f, "#,##0", bold=i == 2, border=BOX, result=v)
        self.merge(s, "A11:A12", w.t("金額", "Total"), align=CENTER)
        self.merge(s, "B11:C12", "=F%d" % (end + 2), fmt=w.t('"¥"#,##0"-"', '"¥"#,##0'), size=18, bold=True, align=CENTER, result=total + int(total * 0.1))
        for c in "ABC":
            s[c + "12"].border = Border(bottom=DOUBLE)
        note = w.t("【備考】\n・お支払期限：発行日の翌月末日\n・振込手数料は貴社にてご負担をお願いいたします。\n・本書の有効期限は発行日より30日間です。", "Notes\n- Payment is due at the end of the following month.\n- Bank charges are borne by the payer.\n- Valid for 30 days from the date of issue.")
        self.merge(s, "A%d:F%d" % (end + 4, end + 8), note, align=Alignment(vertical="top", wrap_text=True), border=BOX, size=10)
        s.print_area = "A1:F%d" % (end + 8)
        s.page_setup.fitToWidth, s.page_setup.fitToHeight = 1, 1
        s.sheet_properties.pageSetUpPr.fitToPage = True
        s.print_options.horizontalCentered = True

    def fit(self, s):
        """One page wide, as most people set it before printing."""
        s.page_setup.fitToWidth, s.page_setup.fitToHeight = 1, 0
        s.sheet_properties.pageSetUpPr.fitToPage = True

    def image(self, data, w, h):
        i = Image(data)
        i.width, i.height = w, h
        return i

    def gantt(self):
        w = self.w
        days = 42
        s = self.sheet(w.t("工程表", "Schedule"), [4, 24, 12, 10, 10] + [2.6] * days, True)
        self.merge(s, "A1:H1", w.t("プロジェクト工程表", "Project schedule"), size=16, bold=True)
        start = w.date - datetime.timedelta(days=w.date.weekday())
        self.heading(s, 4, w.t(["No.", "作業項目", "担当", "開始", "終了"], ["No.", "Task", "Owner", "Start", "End"]))
        for d in range(days):
            c = L(6 + d)
            day = start + datetime.timedelta(days=d)
            if d % 7 == 0:
                self.merge(s, "%s3:%s3" % (c, L(12 + d)), day, fmt=w.t('m"月"d"日"～', "mmm d"), align=CENTER, border=BOX)
            self.put(s, c + "4", day, "d", size=8, align=CENTER, border=BOX, fill=PatternFill("solid", fgColor="FFD9D9D9") if d % 7 > 4 else None)
        at = 0
        for i, t in enumerate(w.all(TASKS)):
            r, n = 5 + i, w.r.randrange(3, 9)
            a = start + datetime.timedelta(days=at)
            for c, v, f in (("A", i + 1, None), ("B", t, None), ("C", w.people[i % 10], None), ("D", a, "m/d"), ("E", a + datetime.timedelta(days=n), "m/d")):
                self.put(s, c + str(r), v, f, border=BOX)
            for d in range(days):
                s[L(6 + d) + str(r)].border = Border(left=HAIR, right=HAIR, top=THIN, bottom=THIN)
            at = min(at + n - 1, days - 9)
        area = "F5:%s%d" % (L(5 + days), 4 + len(w.all(TASKS)))
        s.conditional_formatting.add(area, FormulaRule(formula=["AND(F$4>=$D5,F$4<=$E5)"], fill=PatternFill(bgColor="FF5B9BD5"), stopIfTrue=True))
        s.conditional_formatting.add(area, FormulaRule(formula=["WEEKDAY(F$4,2)>5"], fill=PatternFill(bgColor="FFEDEDED")))
        self.fit(s)
        s.freeze_panes = "F5"
        self.footer(s, w.t("工程表", "Schedule"))

    def ledger(self, n=130):
        w = self.w
        name = w.t("在庫一覧", "Stock list")
        s = self.sheet(name, [12, 38, 12, 11, 11, 13, 14], grid=True)
        self.put(s, "A1", name, size=14, bold=True)
        self.heading(s, 3, w.t(["商品コード", "商品名", "保管場所", "在庫数", "発注点", "単価", "最終入庫日"], ["Code", "Name", "Location", "Stock", "Reorder", "Price", "Last receipt"]))
        for i in range(n):
            r = 4 + i
            stock, order = w.r.randrange(-3, 400), w.r.randrange(10, 80)
            row = ["%s-%05d" % (w.r.choice("ABCD"), 100 + i * 7), w.r.choice(w.all(PRODUCTS)), "%s-%d-%d" % (w.r.choice("XYZ"), w.r.randrange(1, 9), w.r.randrange(1, 30)),
                   stock, order, w.r.randrange(10, 99999), w.date - datetime.timedelta(days=w.r.randrange(200))]
            for c, v, f in zip("ABCDEFG", row, (None, None, None, "#,##0;[Red]-#,##0", "#,##0", w.t('"¥"#,##0', "#,##0.00"), "yyyy/mm/dd")):
                self.put(s, c + str(r), v, f, border=BOX)
        s.conditional_formatting.add("D4:D%d" % (3 + n), FormulaRule(formula=["$D4<$E4"], fill=PatternFill(bgColor="FFFFC7CE"), font=Font(color="FF9C0006")))
        s.auto_filter.ref = "A3:G%d" % (3 + n)
        s.print_title_rows = "1:3"
        s.freeze_panes = "A4"
        for r in (20, 21):
            s.row_dimensions[r].hidden = True
        self.footer(s, name)
        s.row_breaks.append(Break(id=90))
        s["B4"].comment = Comment(w.t("棚卸で確認済み", "Checked at stocktaking"), "user")

    def table(self):
        w = self.w
        s = self.sheet(w.t("実績", "Results"), [16] + [10] * 13, True)
        self.put(s, "A1", w.t("部門別売上実績（単位：千円）", "Revenue by department (thousand yen)"), size=14, bold=True)
        months = w.all(MONTHS)
        for i, n in enumerate([w.t("部門", "Department")] + months + [w.t("合計", "Total")]):
            self.put(s, L(i + 1) + "3", n, bold=True, align=CENTER)
        deps, sums = w.all(DEPARTMENTS), [0] * 12
        for j, d in enumerate(deps):
            r = 4 + j
            self.put(s, "A%d" % r, d)
            v = [w.r.randrange(800, 9800) for _ in range(12)]
            sums = [a + b for a, b in zip(sums, v)]
            for i, x in enumerate(v):
                self.put(s, L(2 + i) + str(r), x, "#,##0")
            self.put(s, "N%d" % r, "=SUM(B%d:M%d)" % (r, r), "#,##0", bold=True, result=sum(v))
        t = Table(displayName="Results", ref="A3:N%d" % (3 + len(deps)))
        t.tableStyleInfo = TableStyleInfo(name="TableStyleMedium2", showRowStripes=True)
        s.add_table(t)
        r = 4 + len(deps)
        self.put(s, "A%d" % r, w.t("総計", "Grand total"), bold=True, border=Border(top=DOUBLE))
        for i, x in enumerate(sums + [sum(sums)]):
            c = L(2 + i)
            self.put(s, c + str(r), "=SUM(%s4:%s%d)" % (c, c, r - 1), "#,##0", bold=True, border=Border(top=DOUBLE), result=x)
        s.conditional_formatting.add("B4:M%d" % (r - 1), ColorScaleRule(start_type="min", start_color="FFF8696B", mid_type="percentile", mid_value=50, mid_color="FFFFEB84", end_type="max", end_color="FF63BE7B"))
        self.fit(s)
        self.footer(s, w.t("売上実績", "Revenue"))
        return s, deps

    def cache(self, s, chart):
        """Stores the cell values in the chart, as Excel does."""
        def cells(f):
            a, b, c, d = range_boundaries(f.split("!")[1].replace("$", ""))
            return [self.value(s, L(x) + str(y)) for y in range(b, d + 1) for x in range(a, c + 1)]
        for one in [chart] + list(chart._charts):
            for ser in one.ser:
                if ser.tx and ser.tx.strRef:
                    v = cells(ser.tx.strRef.f)
                    ser.tx.strRef.strCache = StrData(ptCount=len(v), pt=[StrVal(idx=i, v=str(x)) for i, x in enumerate(v)])
                if ser.cat is not None and ser.cat.numRef is not None:
                    from openpyxl.chart.data_source import AxDataSource, StrRef
                    f = ser.cat.numRef.f
                    v = cells(f)
                    ser.cat = AxDataSource(strRef=StrRef(f=f, strCache=StrData(ptCount=len(v), pt=[StrVal(idx=i, v=str(x)) for i, x in enumerate(v)])))
                for src in (ser.val, getattr(ser, "xVal", None), getattr(ser, "yVal", None)):
                    if src is not None and src.numRef is not None:
                        v = cells(src.numRef.f)
                        src.numRef.numCache = NumData(formatCode="General", ptCount=len(v), pt=[NumVal(idx=i, v=str(x)) for i, x in enumerate(v)])

    def add(self, s, chart, at, w=16, h=8, title=None):
        chart.width, chart.height, chart.title = w, h, title
        for k in ("x_axis", "y_axis"):
            if hasattr(chart, k) and getattr(chart, k) is not None:
                getattr(chart, k).delete = False
        self.cache(s, chart)
        s.add_chart(chart, at)

    def charts(self):
        w = self.w
        s = self.sheet(w.t("グラフ", "Charts"), [12, 14, 14, 12, 12, 12, 12])
        self.merge(s, "A1:G1", w.t("月次売上レポート", "Monthly revenue report"), size=16, bold=True, align=CENTER)
        self.heading(s, 3, w.t(["月", "売上高", "計画", "利益率"], ["Month", "Revenue", "Plan", "Margin"]))
        a, b, c = w.series(12, 200, 600), w.series(12, 200, 600), w.series(12, 4, 15)
        for i, m in enumerate(w.all(MONTHS)):
            for col, v, f in (("A", m, None), ("B", a[i], "#,##0.0"), ("C", b[i], "#,##0.0"), ("D", round(c[i] / 100, 4), "0.0%")):
                self.put(s, col + str(4 + i), v, f, border=BOX)
        s.conditional_formatting.add("B4:B15", DataBarRule(start_type="min", end_type="max", color="FF638EC6"))
        s.conditional_formatting.add("D4:D15", IconSetRule("3Arrows", "percent", [0, 33, 67]))
        cats = Reference(s, min_col=1, min_row=4, max_row=15)
        bar = BarChart()
        bar.add_data(Reference(s, min_col=2, max_col=3, min_row=3, max_row=15), titles_from_data=True)
        bar.set_categories(cats)
        bar.gapWidth = 60
        line = LineChart()
        line.add_data(Reference(s, min_col=4, min_row=3, max_row=15), titles_from_data=True)
        line.set_categories(cats)
        line.y_axis.axId, line.y_axis.crosses, line.y_axis.number_format = 200, "max", "0%"
        line.y_axis.delete, line.y_axis.majorGridlines = False, None
        line.ser[0].marker.symbol, line.ser[0].marker.size = "circle", 6
        line.ser[0].graphicalProperties.line.solidFill = "ED7D31"
        bar += line
        bar.legend.position = "b"
        self.add(s, bar, "A17", 17, 8.5, w.t("売上高と利益率", "Revenue and margin"))
        self.heading(s, 3, w.t(["地域", "売上高"], ["Region", "Revenue"]), 6)
        for i, r in enumerate(w.all(REGIONS)):
            self.put(s, "F%d" % (4 + i), r, border=BOX)
            self.put(s, "G%d" % (4 + i), w.r.randrange(100, 900), "#,##0", border=BOX)
        ring = DoughnutChart(holeSize=55)
        pie = PieChart()
        for c in (ring, pie):
            c.add_data(Reference(s, min_col=7, min_row=3, max_row=10), titles_from_data=True)
            c.set_categories(Reference(s, min_col=6, min_row=4, max_row=10))
            c.dataLabels = DataLabelList()
            c.dataLabels.showPercent = True
            c.dataLabels.showVal = c.dataLabels.showSerName = c.dataLabels.showCatName = c.dataLabels.showLegendKey = False
        self.add(s, ring, "A35", 8.4, 7.5, w.t("地域別構成比", "Share by region"))
        self.add(s, pie, "E35", 8.4, 7.5, w.t("地域別売上", "Revenue by region"))
        area = AreaChart(grouping="stacked")
        area.add_data(Reference(s, min_col=2, max_col=3, min_row=3, max_row=15), titles_from_data=True)
        area.set_categories(cats)
        self.add(s, area, "A52", 8.4, 7)
        dots = ScatterChart(scatterStyle="lineMarker")
        x = Series(Reference(s, min_col=3, min_row=4, max_row=15), Reference(s, min_col=2, min_row=4, max_row=15), title=w.t("計画と実績", "Plan and actual"))
        x.marker.symbol, x.graphicalProperties.line.noFill = "diamond", True
        dots.series.append(x)
        self.add(s, dots, "E52", 8.4, 7)
        self.footer(s, w.t("月次報告", "Monthly report"))

    def matrix(self):
        w = self.w
        s = self.sheet(w.t("担当表", "Assignments"), [5, 5, 26] + [5] * 12)
        self.merge(s, "A1:O1", w.t("業務分担表", "Assignments"), size=16, bold=True, align=CENTER)
        self.merge(s, "A3:C3", w.t("担当者\n業務", "Person\nTask"), align=Alignment(wrap_text=True, vertical="center"), border=Border(left=THIN, right=THIN, top=THIN, bottom=THIN, diagonal=THIN, diagonalDown=True))
        s.row_dimensions[3].height = 92
        for i in range(12):
            self.put(s, L(4 + i) + "3", w.all({"ja": w.people, "en": w.people})[i % 10] if i < 10 else w.t("予備", "Spare"), border=BOX, fill=self.head,
                     align=STACK if w.ja else Alignment(text_rotation=90, horizontal="center", vertical="center"))
            s[L(4 + i) + "3"].font = self.head_font
        r = 4
        for d in w.pick(DEPARTMENTS, 4):
            n = w.r.randrange(3, 6)
            self.merge(s, "A%d:A%d" % (r, r + n - 1), d, align=STACK if w.ja else Alignment(text_rotation=90, horizontal="center", vertical="center"), border=BOX, fill=self.head)
            s["A%d" % r].font = self.head_font
            for k in range(n):
                self.put(s, "B%d" % r, k + 1, align=CENTER, border=BOX)
                self.put(s, "C%d" % r, w.r.choice(w.all(TASKS)), border=BOX)
                s.row_dimensions[r].height = 24
                for i in range(12):
                    self.put(s, L(4 + i) + str(r), w.r.choice(["○", "◎", "", "", "△"]), align=CENTER, border=BOX)
                r += 1
        self.fit(s)
        self.footer(s, w.t("業務分担表", "Assignments"))

    def timesheet(self):
        w = self.w
        s = self.sheet(w.t("勤務表", "Timesheet"), [7, 5, 10, 10, 9, 10, 28])
        self.merge(s, "A1:G1", w.t("%d年%d月　勤務表" % (w.date.year, w.date.month), w.date.strftime("Timesheet %B %Y")), size=16, bold=True, align=CENTER)
        self.put(s, "A2", w.t("氏名：", "Name: ") + w.people[0])
        self.heading(s, 3, w.t(["日付", "曜", "出社", "退社", "休憩", "実働", "備考"], ["Date", "Day", "Start", "End", "Break", "Hours", "Remarks"]))
        first, total = w.date.replace(day=1), 0.0
        for i in range(28):
            d, r = first + datetime.timedelta(days=i), 4 + i
            work = d.weekday() < 5
            self.put(s, "A%d" % r, d, "m/d", border=BOX)
            self.put(s, "B%d" % r, w.t("月火水木金土日"[d.weekday()], "MTWTFSS"[d.weekday()]), align=CENTER, border=BOX, colour="FFFF0000" if d.weekday() == 6 else "FF0070C0" if d.weekday() == 5 else "FF000000")
            for c in "CDEFG":
                s[c + str(r)].border = BOX
            if work:
                a, b = 9 + w.r.choice([0, 0.25, -0.25]), 17.5 + w.r.choice([0, 0.5, 1.75, 2.25])
                total += b - a - 1
                for c, v in (("C", a), ("D", b), ("E", 1)):
                    self.put(s, c + str(r), datetime.time(int(v), int(v % 1 * 60)), "h:mm", border=BOX)
                self.put(s, "F%d" % r, "=D%d-C%d-E%d" % (r, r, r), "h:mm", border=BOX, result=(b - a - 1) / 24)
                if b > 19:
                    self.put(s, "G%d" % r, w.t("月次締めのため残業", "Overtime for closing"), size=9, border=BOX)
        self.merge(s, "A32:E32", w.t("合計", "Total"), align=CENTER, border=BOX, bold=True)
        self.put(s, "F32", "=SUM(F4:F31)", "[h]:mm", bold=True, border=BOX, result=total / 24)
        for i, x in enumerate(w.t(["承認", "確認", "本人"], ["Approved", "Checked", "Staff"])):
            self.put(s, L(4 + i) + "34", x, align=CENTER, border=BOX)
            self.merge(s, "%s35:%s37" % (L(4 + i), L(4 + i)), None, border=BOX)
        self.fit(s)

    def budget(self):
        w = self.w
        for q in range(3):
            s = self.sheet(w.t("第%d四半期" % (q + 1), "Q%d" % (q + 1)), [6, 24, 14, 14, 14, 11, 22])
            self.put(s, "A1", w.t("予算実績対比表", "Budget and actual"), size=14, bold=True)
            self.put(s, "G1", w.t("（単位：円）", "(JPY)"), align=RIGHT)
            self.heading(s, 3, w.t(["区分", "科目", "予算", "実績", "差異", "達成率", "コメント"], ["Kind", "Account", "Budget", "Actual", "Difference", "Rate", "Remarks"]))
            r = 4
            for kind, names in w.t([("収入", ["製品売上", "保守売上", "その他"]), ("支出", ["仕入", "人件費", "旅費交通費", "広告宣伝費", "減価償却費"])],
                                   [("Income", ["Products", "Support", "Other"]), ("Expenses", ["Purchases", "Personnel", "Travel", "Advertising", "Depreciation"])]):
                self.merge(s, "A%d:A%d" % (r, r + len(names) - 1), kind, align=STACK if w.ja else Alignment(text_rotation=90, horizontal="center", vertical="center"), border=BOX, fill=self.head)
                s["A%d" % r].font = self.head_font
                for n in names:
                    a = w.r.randrange(100, 9000) * 1000
                    b = int(a * w.r.uniform(0.8, 1.2))
                    self.put(s, "B%d" % r, n, border=BOX)
                    self.put(s, "C%d" % r, a, "#,##0", border=BOX)
                    self.put(s, "D%d" % r, b, "#,##0", border=BOX)
                    self.put(s, "E%d" % r, "=D%d-C%d" % (r, r), w.t('#,##0;"△"#,##0', "#,##0;[Red](#,##0)"), border=BOX, result=b - a)
                    self.put(s, "F%d" % r, "=IF(C%d=0,\"-\",D%d/C%d)" % (r, r, r), "0.0%", border=BOX, result=b / a)
                    self.put(s, "G%d" % r, w.t("為替変動による", "Exchange rates") if abs(b - a) > a * 0.12 else None, size=9, border=BOX, align=Alignment(shrink_to_fit=True, vertical="center"))
                    s.row_dimensions[r].height = 22
                    r += 1
            s.conditional_formatting.add("F4:F%d" % (r - 1), CellIsRule(operator="lessThan", formula=["0.9"], font=Font(color="FFFF0000", bold=True)))
            self.footer(s, w.t("予算実績", "Budget"))
            s.page_setup.scale = 90
        note = self.sheet(w.t("作業用", "Work"))
        self.put(note, "A1", w.t("このシートは印刷しない", "Not for printing"))
        note.sheet_state = "hidden"

    def expenses(self):
        w = self.w
        s = self.sheet(w.t("経費精算書", "Expense claim"), [11, 22, 22, 12, 12, 16])
        self.merge(s, "A1:F1", w.t("旅費・経費精算書", "Travel and expense claim"), size=18, bold=True, align=CENTER, border=Border(bottom=DOUBLE))
        for i, (a, b) in enumerate(((w.t("所属", "Dept."), w.pick(DEPARTMENTS, 1)[0]), (w.t("氏名", "Name"), w.people[0]), (w.t("用件", "Purpose"), w.t("展示会への出展および打合せ\n（大阪・京都）", "Trade fair and meetings\n(Osaka, Kyoto)")))):
            self.put(s, "A%d" % (3 + i), a, align=CENTER, border=BOX, fill=self.head).font = self.head_font
            self.merge(s, "B%d:F%d" % (3 + i, 3 + i), b, align=WRAP, border=BOX)
        s.row_dimensions[5].height = 36
        self.heading(s, 7, w.t(["日付", "内容", "区間・支払先", "交通費", "宿泊費", "備考"], ["Date", "Item", "Route / payee", "Transport", "Hotel", "Remarks"]))
        t = [0, 0]
        for i in range(9):
            r, v = 8 + i, [w.r.choice([0, 220, 1340, 13870]), w.r.choice([0, 0, 9800])]
            t = [t[0] + v[0], t[1] + v[1]]
            row = [w.date + datetime.timedelta(days=i // 3), w.t(w.r.choice(["電車", "新幹線", "宿泊", "タクシー"]), w.r.choice(["Train", "Express", "Hotel", "Taxi"])), w.t("東京 → 新大阪", "Tokyo - Shin-Osaka"), *v, w.t("領収書あり", "Receipt")]
            for c, x, f in zip("ABCDEF", row, ("m/d(aaa)" if w.ja else "m/d", None, None, "#,##0;-#,##0;-", "#,##0;-#,##0;-", None)):
                self.put(s, c + str(r), x, f, border=BOX)
        self.merge(s, "A17:C17", w.t("合計", "Total"), align=CENTER, border=BOX, bold=True)
        for c, x in zip("DE", t):
            self.put(s, c + "17", "=SUM(%s8:%s16)" % (c, c), "#,##0", bold=True, border=BOX, result=x)
        self.put(s, "F17", "=D17+E17", '"¥"#,##0', bold=True, border=BOX, result=sum(t))
        s.add_image(self.image(media.photo(w.r, 480, 320), 240, 160), "B20")
        self.put(s, "A19", w.t("添付写真", "Photo"))
        c = self.put(s, "E20", w.t("規程を見る", "See the rules"), colour="FF0563C1", underline="single")
        c.hyperlink = "https://www.example.com/rules"
        self.fit(s)

    def save(self, path):
        data = io.BytesIO()
        self.b.save(data)
        names = {("xl/worksheets/sheet%d.xml" % (i + 1)): s.title for i, s in enumerate(self.b.worksheets)}
        with zipfile.ZipFile(data) as src, zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as out:
            for item in src.infolist():
                body = src.read(item)
                if item.filename in names:
                    title = names[item.filename]

                    def fill(m):
                        v = self.values.get((title, m[2].decode()))
                        return m[0] if v is None else m[1] + b"<v>" + repr(v).encode() + b"</v>"
                    body = re.sub(rb'(<c r="([A-Z]+\d+)"[^>]*><f>[^<]*</f>)<v\s*/>', fill, body)
                    body = re.sub(rb'(<c r="([A-Z]+\d+)"[^>]*><f>[^<]*</f>)<v></v>', fill, body)
                out.writestr(item.filename, body)


KINDS = {"invoice": ["invoice"], "estimate": ["estimate"], "schedule": ["gantt"], "stock": ["ledger"], "sales": ["charts", "table"], "assignments": ["matrix"],
         "timesheet": ["timesheet"], "budget": ["budget"], "expenses": ["expenses"], "workbook": ["table", "charts", "matrix", "ledger"]}
RECIPES = [("invoice", "ja"), ("invoice", "ja"), ("invoice", "en"), ("invoice", "ja"), ("estimate", "ja"), ("estimate", "ja"), ("estimate", "en"), ("estimate", "ja"),
           ("schedule", "ja"), ("schedule", "ja"), ("schedule", "en"), ("stock", "ja"), ("stock", "en"), ("stock", "ja"), ("sales", "ja"), ("sales", "ja"), ("sales", "en"), ("sales", "ja"),
           ("assignments", "ja"), ("assignments", "ja"), ("assignments", "en"), ("timesheet", "ja"), ("timesheet", "en"), ("timesheet", "ja"), ("budget", "ja"), ("budget", "en"),
           ("budget", "ja"), ("expenses", "ja"), ("expenses", "en"), ("workbook", "ja")]


def make(directory):
    for i, (kind, lang) in enumerate(RECIPES):
        b = Book(lang, i)
        for s in KINDS[kind]:
            if s == "estimate":
                b.invoice(True)
            elif s == "ledger":
                b.ledger(60 + 50 * (i % 4))
            else:
                getattr(b, s)()
        path = "%s/%s-%s-%02d.xlsx" % (directory, kind, lang, i + 1)
        b.save(path)
        yield path
