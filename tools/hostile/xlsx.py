"""Spreadsheets with cells, spans, formulas and objects out to the ends of the sheet and beyond."""
from hostile_package import *

LAST_ROW, LAST = 1048576, "XFD1048576"
BOX = "<xdr:spPr><a:prstGeom prst=\"rect\"><a:avLst/></a:prstGeom><a:solidFill><a:srgbClr val=\"4472C4\"/></a:solidFill></xdr:spPr>"


def data(rows):
    return f"<sheetData>{rows}</sheetData>"


def rows(count, columns=5, cell="<c><v>1</v></c>"):
    return data(("<row>" + cell * columns + "</row>") * count)


def formula_cells(count, formula):
    """`count` cells in column A without values; `formula(i)` gives the formula of row i, counted from 1."""
    return data("".join(f'<row r="{i}"><c r="A{i}"><f>{formula(i)}</f></c></row>' for i in range(1, count + 1)))


def text_cell(ref, text, style=0):
    return f'<c r="{ref}" s="{style}" t="inlineStr"><is><t>{text}</t></is></c>'


def book_styles(fonts="", fills="", borders="", xfs="", more=""):
    return (f'<fonts><font><sz val="11"/><name val="Calibri"/></font>{fonts}</fonts><fills><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill>{fills}</fills>'
            f"<borders><border/>{borders}</borders><cellXfs><xf/>{xfs}</cellXfs>{more}")


SOLID = '<fill><patternFill patternType="solid"><fgColor rgb="FFFFFF00"/></patternFill></fill>'
THIN = "<border>" + "".join(f'<{e} style="thin"><color auto="1"/></{e}>' for e in ("left", "right", "top", "bottom")) + "</border>"


def names(items):
    return "<definedNames>" + "".join(f'<definedName name="{n}"{a}>{f}</definedName>' for n, a, f in items) + "</definedNames>"


def print_names(area=None, titles=None):
    items = [("_xlnm.Print_Area", ' localSheetId="0"', area)] if area else []
    return names(items + ([("_xlnm.Print_Titles", ' localSheetId="0"', titles)] if titles else []))


def two_cells(a, b, inside, offsets=0):
    def end(tag, at):
        return f"<xdr:{tag}><xdr:col>{at[0]}</xdr:col><xdr:colOff>{offsets}</xdr:colOff><xdr:row>{at[1]}</xdr:row><xdr:rowOff>{offsets}</xdr:rowOff></xdr:{tag}>"
    return f'<xdr:twoCellAnchor>{end("from", a)}{end("to", b)}{inside}<xdr:clientData/></xdr:twoCellAnchor>'


def drawn(inside=BOX, text=""):
    text = f"<xdr:txBody><a:bodyPr/>{text}</xdr:txBody>" if text else ""
    return f'<xdr:sp><xdr:nvSpPr><xdr:cNvPr id="2" name="s"/><xdr:cNvSpPr/></xdr:nvSpPr>{inside}{text}</xdr:sp>'


def group(depth, inner):
    head = '<xdr:grpSp><xdr:nvGrpSpPr><xdr:cNvPr id="3" name="g"/><xdr:cNvGrpSpPr/></xdr:nvGrpSpPr><xdr:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="900000" cy="900000"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="1"/></a:xfrm></xdr:grpSpPr>'
    return head * depth + inner + "</xdr:grpSp>" * depth


def rule(area, body, count=1, dxf=' dxfId="0"', kind="expression", more=""):
    return "".join(f'<conditionalFormatting sqref="{area}"><cfRule type="{kind}"{dxf} priority="{i + 1}"{more}>{body}</cfRule></conditionalFormatting>' for i in range(count))


DXF = '<dxfs><dxf><fill><patternFill><bgColor rgb="FFFF0000"/></patternFill></fill></dxf></dxfs>'


def cases():
    ends = data(f'<row r="1"><c r="A1"><v>1</v></c></row><row r="{LAST_ROW}"><c r="{LAST}"><v>1</v></c></row>')
    lone = data('<row r="1"><c r="A1"><v>1</v></c></row>')
    filled = book_styles(fills=SOLID, borders=THIN, xfs='<xf fillId="2" applyFill="1" borderId="1" applyBorder="1"/>', more=DXF)
    whole = f"A1:{LAST}"
    basic = {
        # The size of the sheet.
        "cells-at-both-ends": lambda: xlsx(ends),
        "cells-at-both-ends-on-one-page": lambda: xlsx('<sheetPr><pageSetUpPr fitToPage="1"/></sheetPr>' + ends + '<pageSetup fitToWidth="1" fitToHeight="1"/>'),
        "cells-beyond-the-end": lambda: xlsx(data('<row r="4294967295"><c r="ZZZZZZ4294967295"><v>1</v></c></row><row r="18446744073709551615"><c r="A0"><v>1</v></c></row><row r="-1"><c r="A99999999999999999999"><v>1</v></c></row>')),
        "cells-falling": lambda: xlsx(data("".join(f'<row r="{i}"><c r="C{i}"><v>1</v></c><c r="A{i}"><v>1</v></c></row>' for i in range(20000, 0, -1)))),
        "cells-in-one-place": lambda: xlsx(data('<row r="1">' + '<c r="A1"><v>1</v></c>' * 300000 + "</row>")),
        "cells-many": lambda: xlsx(rows(60000, 50)),
        "cells-far-down-with-borders": lambda: xlsx(data("".join(f'<row r="{i * 10000 + 1}" s="1" customFormat="1"><c r="A{i * 10000 + 1}" s="1"/></row>' for i in range(104))), styles=filled),
        "rows-all-styled": lambda: xlsx(data(f'<row r="1" s="1" customFormat="1"/><row r="{LAST_ROW}" s="1" customFormat="1"><c r="A{LAST_ROW}" s="1"><v>1</v></c></row>'), styles=filled),
        "columns-all-styled": lambda: xlsx('<cols><col min="1" max="16384" width="9" style="1"/></cols>' + lone, styles=filled),
        "columns-overlapping": lambda: xlsx("<cols>" + '<col min="1" max="16384" width="255" style="1" customWidth="1"/>' * 50000 + "</cols>" + lone, styles=filled),
        "columns-backwards": lambda: xlsx('<cols><col min="4294967295" max="1" width="1e308"/><col min="0" max="18446744073709551615" width="-5"/></cols>' + rows(100, 100)),
        "columns-of-no-width": lambda: xlsx('<sheetFormatPr defaultRowHeight="0" zeroHeight="1" defaultColWidth="0"/>' + ends),
        "columns-wafer-thin": lambda: xlsx('<cols><col min="1" max="16384" width="0.1" customWidth="1"/></cols>' + data('<row r="1">' + text_cell("A1", "text " * 6000, 1) + '<c r="XFD1"><v>1</v></c></row>'), styles=book_styles(xfs='<xf applyAlignment="1"><alignment wrapText="1"/></xf>')),
        "rows-as-high-as-can-be": lambda: xlsx(data("".join(f'<row r="{i}" ht="1e308" customHeight="1"><c r="A{i}"><v>1</v></c></row>' for i in range(1, 3000)))),
        "rows-thin": lambda: xlsx('<sheetFormatPr defaultRowHeight="0.01" customHeight="1"/>' + ends),
        # Merged cells.
        "merged-whole-sheet": lambda: xlsx(lone + f'<mergeCells><mergeCell ref="{whole}"/></mergeCells>', styles=filled),
        "merged-over-each-other": lambda: xlsx(rows(200, 20) + "<mergeCells>" + "".join(f'<mergeCell ref="A{i % 200 + 1}:XFD{LAST_ROW - i}"/>' for i in range(30000)) + "</mergeCells>"),
        "merged-many": lambda: xlsx(rows(2000, 4) + "<mergeCells>" + "".join(f'<mergeCell ref="A{i}:B{i}"/><mergeCell ref="C{i}:D{i}"/>' for i in range(1, 60000)) + "</mergeCells>"),
        "merged-backwards": lambda: xlsx(rows(20) + '<mergeCells><mergeCell ref="Z100:A1"/><mergeCell ref="A1:"/><mergeCell ref=":"/><mergeCell ref="B2"/></mergeCells>'),
        # Pages.
        "pages-of-everything": lambda: xlsx(lone, book=print_names(f"S!$A$1:$XFD${LAST_ROW}")),
        "pages-of-many-areas": lambda: xlsx(rows(300), book=print_names(",".join(f"S!$A${i + 1}:$C${i + 2}" for i in range(20000)))),
        "pages-with-tall-titles": lambda: xlsx(rows(3000), book=print_names(titles=f"S!$A:$XFD,S!$1:${LAST_ROW}")),
        "pages-with-page-long-titles": lambda: xlsx(rows(5000), book=print_names(titles="S!$1:$45")),
        "pages-broken-everywhere": lambda: xlsx(rows(1500) + f'<rowBreaks count="{LAST_ROW}">' + "".join(f'<brk id="{i}" max="16383" man="1"/>' for i in range(1500)) + "</rowBreaks><colBreaks>" + "".join(f'<brk id="{i}" man="1"/>' for i in range(16384)) + "</colBreaks>"),
        "pages-without-room": lambda: xlsx(rows(500) + '<pageMargins left="100" right="100" top="100" bottom="100" header="100" footer="100"/>'),
        "pages-in-tiny-scale": lambda: xlsx(rows(50000, 40) + '<pageSetup scale="1"/>'),
        "pages-in-giant-scale": lambda: xlsx(rows(500, 40) + '<pageSetup scale="4294967295"/>'),
        "pages-fitted-to-none": lambda: xlsx('<sheetPr><pageSetUpPr fitToPage="1"/></sheetPr>' + rows(20000, 60) + '<pageSetup fitToWidth="0" fitToHeight="0"/>'),
        "pages-fitted-to-many": lambda: xlsx('<sheetPr><pageSetUpPr fitToPage="1"/></sheetPr>' + rows(20000, 60) + '<pageSetup fitToWidth="32767" fitToHeight="32767"/>'),
        "pages-on-tiny-paper": lambda: xlsx(rows(500) + '<pageSetup paperWidth="20pt" paperHeight="20pt"/>'),
        "headers-long": lambda: xlsx(rows(50) + "<headerFooter><oddHeader>&amp;L&amp;999" + "Text &amp;P &amp;N " * 20000 + "&amp;C" + "&amp;10x" * 5000 + "</oddHeader><oddFooter>" + "a\n" * 30000 + "</oddFooter></headerFooter>"),
        "headings-and-grid": lambda: xlsx(ends + '<printOptions headings="1" gridLines="1"/>'),
        # Text.
        "text-over-the-sheet": lambda: xlsx(data("".join('<row r="%d">%s<c r="XFD%d"><v>1</v></c></row>' % (i, text_cell(f"A{i}", "text " * 6000), i) for i in range(1, 40)))),
        "text-without-spaces": lambda: xlsx(data("".join('<row r="%d">%s</row>' % (i, text_cell(f"A{i}", "x" * 8000)) for i in range(1, 300)))),
        "text-wrapped": lambda: xlsx(data("".join('<row r="%d">%s</row>' % (i, text_cell(f"A{i}", "x " * 16000, 1)) for i in range(1, 200))), styles=book_styles(xfs='<xf applyAlignment="1"><alignment wrapText="1" vertical="justify" horizontal="justify"/></xf>')),
        "text-turned": lambda: xlsx(data("".join('<row r="%d">%s</row>' % (i, text_cell(f"A{i}", "text " * 200, i % 5 + 1)) for i in range(1, 500))), styles=book_styles(xfs="".join(f'<xf applyAlignment="1"><alignment textRotation="{r}" indent="{n}"/></xf>' for r, n in ((45, 250), (255, 0), (135, 4294967295), (4294967295, 1), (90, 0))))),
        "text-filling": lambda: xlsx('<cols><col min="1" max="1" width="255"/></cols>' + data('<row r="1" ht="409">' + text_cell("A1", ".", 1) + "</row>") + '<pageSetup scale="400"/>', styles=book_styles('<font><sz val="0.01"/></font>', xfs='<xf fontId="1" applyAlignment="1"><alignment horizontal="fill"/></xf>')),
        "text-across": lambda: xlsx(data('<row r="1">' + text_cell("A1", "x", 1) + "".join(f'<c r="{c}1" s="1"/>' for c in ("B", "C", "XFD")) + "</row>"), styles=book_styles(xfs='<xf applyAlignment="1"><alignment horizontal="centerContinuous"/></xf>')),
        "text-shrunk": lambda: xlsx(data('<row r="1">' + text_cell("A1", "x" * 32767, 1) + "</row>"), styles=book_styles(xfs='<xf applyAlignment="1"><alignment shrinkToFit="1"/></xf>')),
        "text-in-giant-type": lambda: xlsx(data("".join('<row r="%d">%s</row>' % (i, text_cell(f"A{i}", "x" * 200, 1)) for i in range(1, 300))), styles=book_styles('<font><sz val="1e300"/></font>', xfs='<xf fontId="1"/>')),
        "strings-indexed-wildly": lambda: xlsx(data("".join(f'<row r="{i + 1}"><c r="A{i + 1}" t="s" s="{i * 99999999999}"><v>{i * 99999999999}</v></c></row>' for i in range(200))), strings='<si><t>a</t></si>'),
        "number-formats-long": lambda: xlsx(rows(500, 3, '<c s="1"><v>-1.5e300</v></c>'), styles='<numFmts><numFmt numFmtId="200" formatCode="' + "0.0#?_x*y&quot;t&quot;" * 2000 + '"/></numFmts>' + book_styles(xfs='<xf numFmtId="200" applyNumberFormat="1"/>')),
        # Formulas without values.
        "formulas-in-a-chain": lambda: xlsx(formula_cells(100000, lambda i: f"A{i + 1}+1")),
        "formulas-in-a-circle": lambda: xlsx(formula_cells(5000, lambda i: f"SUM(A{i % 5000 + 1}:A{(i + 7) % 5000 + 1})")),
        "formulas-doubling": lambda: xlsx(formula_cells(300, lambda i: f"A{i + 1}+A{i + 1}+A{i + 2}*A{i + 2}" if i < 298 else "1")),
        "formulas-over-everything": lambda: xlsx(formula_cells(3000, lambda i: f"SUMPRODUCT((B:XFD=C:XFD)*1,--(B1:XFC{LAST_ROW}&lt;&gt;&quot;&quot;))")),
        "formulas-with-giant-arrays": lambda: xlsx(formula_cells(2000, lambda i: "SUM(MMULT(ROW(1:1048576),TRANSPOSE(ROW(1:1048576))))")),
        "formulas-repeating-text": lambda: xlsx(formula_cells(2000, lambda i: 'LEN(REPT(REPT(&quot;abc&quot;,32767),32767)&amp;SUBSTITUTE(REPT(&quot;a&quot;,32767),&quot;a&quot;,REPT(&quot;b&quot;,32767)))')),
        "formulas-of-arrays-over-each-other": lambda: xlsx(data("".join(f'<row r="{i}"><c r="A{i}"><f t="array" ref="A1:Z20000">ROW(A1:A20000)</f></c>' + "<c><v>1</v></c>" * 20 + "</row>" for i in range(1, 20001)))),
        "formulas-of-arrays-elsewhere": lambda: xlsx(data("".join(f'<row r="{i}"><c r="A{i}"><f t="array" ref="C{i + 5}:XFD1048576">ROW(A1:C3)</f></c></row>' for i in range(1, 300)))),
        "formulas-nested": lambda: xlsx(formula_cells(50, lambda i: "IF(1," * 5000 + "1" + ")" * 5000)),
        "formulas-of-signs": lambda: xlsx(formula_cells(20, lambda i: "-" * 200000 + "1")),
        "formulas-indirect": lambda: xlsx(formula_cells(3000, lambda i: f"INDIRECT(&quot;A&quot;&amp;{i})+OFFSET(A1,{i},0,1048576,16384)")),
        "formulas-with-names": lambda: xlsx(formula_cells(100, lambda i: "n0"), book=names([(f"n{i}", "", f"n{i + 1}+n{i + 1}") for i in range(200)] + [("n200", "", "1")])),
        "formulas-with-names-in-a-circle": lambda: xlsx(formula_cells(100, lambda i: "a"), book=names([("a", "", "b+1"), ("b", "", "a+1")])),
        "formulas-of-dates": lambda: xlsx(formula_cells(3000, lambda i: "NETWORKDAYS(1,2958465)+WORKDAY(1,2000000)+YEARFRAC(1,2958465,1)+COUPNUM(1,2958465,4,1)")),
        "formulas-that-search": lambda: xlsx(formula_cells(3000, lambda i: f'MATCH({i},B:B,0)+COUNTIF(B:XFD,&quot;*?*?*?*?*?*x&quot;)+VLOOKUP(1,B:XFD,3,0)')),
        "formulas-matching-wildcards": lambda: xlsx(data("".join(f'<row r="{i}"><c r="A{i}"><f>COUNTIF(B:B,&quot;{"*a" * 30}*b&quot;)</f></c>' + text_cell(f"B{i}", "a" * 3000) + "</row>" for i in range(1, 200)))),
        "formulas-of-lambdas": lambda: xlsx(formula_cells(100, lambda i: "LET(f,LAMBDA(f,x,f(f,x+1)+f(f,x+1)),f(f,1))")),
        "formulas-of-sequences": lambda: xlsx(formula_cells(300, lambda i: "SUM(SEQUENCE(1048576,16384))+SUM(SORT(SEQUENCE(1048576)))+COMBIN(1e9,5e8)+FACT(1e9)+MOD(1e300,3)")),
        "formulas-that-sum-by-key": lambda: xlsx(data("".join(f'<row r="{i}">' + text_cell(f"A{i}", f"k{i % 900}") + f'<c r="B{i}"><v>{i}</v></c><c r="C{i}"><f>SUMIF(A:A,A{i},B:B)+COUNTIFS(A:A,A{i},B:B,"&gt;{i}")</f></c><c r="D{i}"><f>SUMIFS(C:C,A:A,A{i})</f></c></row>' for i in range(1, 30001)))),
        # Conditional formats.
        "rules-over-everything": lambda: xlsx(ends + rule(whole, "<formula>COUNTIF(A:XFD,A1)&gt;1</formula>", 500), styles=filled),
        "rules-many": lambda: xlsx(rows(300, 30) + rule("A1:AD300", "<formula>SUM(A$1:A1)&gt;1</formula>", 2000), styles=filled),
        "rules-of-duplicates": lambda: xlsx(rows(20000, 10) + rule(whole, "", 100, kind="duplicateValues"), styles=filled),
        "rules-of-bars": lambda: xlsx(rows(2000, 20) + rule(whole, '<dataBar><cfvo type="percentile" val="1e300"/><cfvo type="formula" val="SUM(A:XFD)"/><color rgb="FF638EC6"/></dataBar>', 200, dxf="", kind="dataBar"), styles=filled),
        "rules-of-tops": lambda: xlsx(rows(5000, 20) + rule(whole, "", 300, kind="top10", more=' rank="4294967295" percent="1"'), styles=filled),
        "rules-of-ranges": lambda: xlsx(rows(200, 20) + rule(" ".join(f"A{i}:XFD{i}" for i in range(1, 20000)), "<formula>A1=1</formula>", 5), styles=filled),
        "pivots-over-everything": lambda: xlsx(rows(60000, 3), links=[("rIdP", "pivotTable", "../pivotTables/p.xml")], more={"xl/pivotTables/p.xml": (
            f'<pivotTableDefinition {S}><location ref="{whole}" firstDataRow="4294967295" firstDataCol="1" rowPageCount="99" colPageCount="99999999999"/><rowFields>' + '<field x="1"/>' * 5000
            + "</rowFields><rowItems>" + '<i t="default"><x/></i><i r="4294967295"><x/></i>' * 200000 + "</rowItems><colItems>" + '<i t="default"/>' * 20000 + "</colItems>"
            + '<pivotTableStyleInfo name="PivotStyleMedium9" showRowHeaders="1" showColHeaders="1" showRowStripes="1"/></pivotTableDefinition>', SHEET + "pivotTable+xml")}),
        # Objects.
        "objects-over-everything": lambda: xlsx(lone, drawing=two_cells((0, 0), (16383, LAST_ROW - 1), drawn())),
        "objects-beyond-the-end": lambda: xlsx(lone, drawing=two_cells((-5, -5), (2147483647, 2147483647), drawn(), 9223372036854775807)),
        "objects-far-down": lambda: xlsx(lone, drawing=two_cells((0, 1000000), (3, 1000010), drawn())),
        "objects-many": lambda: xlsx(rows(100), drawing="".join(two_cells((i % 10, i % 90), (i % 10 + 1, i % 90 + 2), drawn(text="<a:p><a:r><a:t>text</a:t></a:r></a:p>")) for i in range(20000))),
        "objects-in-groups": lambda: xlsx(lone, drawing=two_cells((0, 0), (5, 5), group(200, drawn()))),
        "objects-in-deep-groups": lambda: xlsx(lone, drawing=two_cells((0, 0), (5, 5), group(3000, drawn()))),
        "links-everywhere": lambda: xlsx(rows(1000, 20) + "<hyperlinks>" + f'<hyperlink ref="{whole}" location="S!A1"/>' * 5000 + "</hyperlinks>"),
        "sparklines-everywhere": lambda: xlsx(rows(100, 5) + '<extLst><ext uri="{05C60535-1F16-4fd2-B633-F4F36F0B64E0}"><x14:sparklineGroups><x14:sparklineGroup><x14:sparklines>' + "".join(f"<x14:sparkline><xm:f>S!A1:XFD{LAST_ROW}</xm:f><xm:sqref>A{i % 100 + 1}</xm:sqref></x14:sparkline>" for i in range(3000)) + "</x14:sparklines></x14:sparklineGroup></x14:sparklineGroups></ext></extLst>"),
        "sheets-many": lambda: many_sheets(3000),
        "comments-many": lambda: comments(20000),
        "tables-over-everything": lambda: xlsx(ends + '<tableParts>' + '<tablePart r:id="rIdT"/>' * 200 + "</tableParts>", links=[("rIdT", "table", "../tables/table1.xml")], more={"xl/tables/table1.xml": (f'<table {S} id="1" name="T" displayName="T" ref="{whole}" totalsRowCount="4294967295"><tableColumns count="1"><tableColumn id="1" name="a"/></tableColumns><tableStyleInfo name="TableStyleMedium9" showRowStripes="1" showColumnStripes="1"/></table>', SHEET + "table+xml")}),
    }
    return {"xlsx-" + k: ("xlsx", v) for k, v in basic.items()}


def many_sheets(count):
    """A workbook that names one sheet `count` times."""
    listed = "".join(f'<sheet name="S{i}" sheetId="{i + 1}" r:id="rId1"/>' for i in range(count))
    return package("xl/workbook.xml", {
        "xl/workbook.xml": (f"<workbook {S}><sheets>{listed}</sheets></workbook>", SHEET + "sheet.main+xml"), "xl/_rels/workbook.xml.rels": rels([("rId1", "worksheet", "worksheets/sheet1.xml")]),
        "xl/worksheets/sheet1.xml": (f"<worksheet {S}>{rows(500)}</worksheet>", SHEET + "worksheet+xml"),
    })


def comments(count):
    items = "".join(f'<comment ref="{"ABCDEFGH"[i % 8]}{i // 8 + 1}" authorId="0"><text><r><t>a comment that is longer</t></r></text></comment>' for i in range(count))
    return xlsx(rows(count // 8, 8) + '<pageSetup cellComments="atEnd"/>', links=[("rIdC", "comments", "../comments1.xml")],
                more={"xl/comments1.xml": (f"<comments {S}><authors><author>x</author></authors><commentList>{items}</commentList></comments>", SHEET + "comments+xml")})
