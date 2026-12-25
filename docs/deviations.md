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
- PPTX lines: 1.2 type sizes apart in table cells too; LibreOffice means to do so and uses the font there. Boxes that PowerPoint saved suggest 1.21, which waits for Office references.
