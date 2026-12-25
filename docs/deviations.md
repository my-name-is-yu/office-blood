# Where the output follows Office and not LibreOffice

One line each: the area, what Office does, and what LibreOffice does instead.

- XLSX number formats: a negative number that rounds to zero keeps its sign (`-0.00`); LibreOffice drops it.
- XLSX dates: day 1 is 1900-01-01, day 60 is 1900-02-29 and negative dates fill the cell with `#`; LibreOffice counts from 1899-12-30.
- XLSX times: seconds are rounded; LibreOffice cuts them off.
- XLSX `General`: at most 11 characters; LibreOffice shows up to 15 digits where the column has room.
- PPTX placeholders: an empty placeholder with a fill or line shows them; LibreOffice leaves it out.
- PPTX prompts: the prompt text of a layout never shows on a slide; LibreOffice shows it for placeholders without a text body.
- PPTX hidden slides: left out, as `ExportAsFixedFormat` does by default, and as LibreOffice does; slide numbers count them.
- PPTX text outlines, text shadows and reflections of shapes are drawn; LibreOffice ignores most of them.
- PPTX ligatures: PowerPoint does not form them; LibreOffice does.
- PPTX lines: 1.2 type sizes apart in table cells too; LibreOffice means to do so and uses the font there.
- XLSX row heights: a height stored in the file counts even when it is not marked as custom; LibreOffice computes it again from its own font metrics, so its rows are up to 0.8 pt lower.
- XLSX default column width: 8 digits and 5 pixels, widened to a multiple of 8 pixels (64 pixels with Calibri 11); LibreOffice leaves out the last step, so its columns are 2 pt narrower.
- XLSX objects with "Print object" switched off are not printed; LibreOffice prints them.
- XLSX fit to pages: the stored scale is used when it agrees with the page count, as Excel saves what it came to.
- XLSX pivot tables: drawn from the saved cells with the pivot style laid over them; LibreOffice computes them again, renames their labels and draws no style.
- XLSX pattern fills are drawn as patterns; LibreOffice mixes one colour. Icon sets are drawn in the colours of Office.
- PPTX shrunk text: the scale that the file has stands as long as the text fits; LibreOffice works out its own. Two of its test files hold pictures of what PowerPoint draws, which ours match within a point.
- SmartArt without a saved drawing: laid out by the rules of its layout definition, as PowerPoint does; LibreOffice approximates several of them.
- Tables: heading and total rows go over the first and last column, corner styles count only where both are switched on, and rows grow with the text of empty cells; LibreOffice puts columns over rows.
- Tables: rows with turned text (`vert`, `vert270`) are only as high as the text needs, and its first line is at the top of the turned cell.
- Tables: borders that are fully transparent are not drawn; LibreOffice draws them opaque.
- Equations: characters are drawn from a stand-in for Cambria Math of the same widths, with larger brackets and signs from any font with a `MATH` table.
- XLSX tables: the table style is drawn (header, stripes, totals); the LibreOffice of the references shows only the cell formats.
- PPTX insets of vertical text belong to the sides of the shape, as the widths of boxes that PowerPoint saved show; LibreOffice turns them with the text.
- XLSX numbers that do not fit fill the cell with `#`; LibreOffice prints three.
- XLSX white cell fills do not make a page print; empty pages with them are left out.
