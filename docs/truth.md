# What Office itself drew and saved

Two kinds of evidence: PDFs that Office exported ("Pairs", the strongest there is), and values that Office computed and left in its files
(everything after that).

## Pairs

Public repositories hold Office files beside the PDF that Office exported from them. `tools/truth/find_pairs.py` finds them,
`tools/truth/pairs.jsonl` names those of the development half with repository, commit, hashes and licence, and `pairs.py` fetches them:

    python3 -I tools/truth/pairs.py fetch DIR            # DIR/ID.docx and DIR/ID.docx.pdf
    python3 -I tools/truth/pairs.py fonts DIR            # DIR/equal.txt: fonts that all have stand-ins of the same widths here
    S="python3 -I tools/score/score.py"
    $S run --src-dir DIR --candidate soffice --name lo
    $S run --src-dir DIR --list DIR/equal.txt --name pairs --baseline lo

The files are never added to this repository. They belong to others, mostly without any licence, and are only looked at.

**What counts as a pair**

- The PDF names Word, Excel or PowerPoint for Windows as its producer. Exports of Office for Mac, which Quartz writes, and those through
  Adobe PDFMaker, which lays out for the printer of Adobe, are kept apart (`dev-mac`, `dev-acrobat`), and so are
  workbooks that went through the PDF printer of Windows (`dev-print`).
- At least 96% of the words of the file are in the PDF, and the other way round, in the same order and amount.
- No paragraph of five words or more is missing from the PDF, and the digits of the file are there: a new version often changes only a title, a date or an amount.
- The file was not saved after the export, or within an hour and with 99% of the words. `hours_late` in the listing says how long after. The first pairs were taken
  up to a day late; those that draw alike were kept.
- No other program packed the file again later. Office gives all parts of a package the date 1980-01-01; converters write the real one. Two of five such pairs of
  the development half had nothing in its place.
- Presentations: a page of the same shape for each visible slide, which leaves out handouts and notes.
- Workbooks: Excel exports the selected sheets, mostly the one on top. Which ones they were shows in the words that only one sheet
  has; the others are hidden in our copy. Where that is not clear, the pair does not count.
- Not nearly the same text as another pair, and even less so in one repository, where papers lie in several versions.
- No comments or deleted text in the PDF: Word makes the page smaller to have room for them. No table of contents that the file does not hold: Word can fill it in when it opens
  the file. Pages of the size that the document asks for.
- Workbooks: the fractions in the cells are in the PDF as far as it shows digits, and the type has the size that the scale of the sheet gives. Who chooses "fit to a page" while
  printing and does not save leaves another scale in the file: this was so in 9% of the workbooks.
- At most three pairs of a format from one repository, and five workbooks. A hash of the name of the repository decides whether it belongs to the
  development half or to the private one, of which only aggregates are ever seen. Repositories found since the evening of 2026-12-25 go to development (two thirds) and to a
  second private set, `private2`.
- Repositories are found best by the messages of commits: "Delete report.docx" is what the web page of GitHub writes, and one in five such repositories has a file and a PDF of
  the same name. A PDF of another name is worth trying only where it shares a part of the name.

**Fonts.** Office drew with the real fonts. `pairs.py fonts` takes the widths of all characters from the PDF and measures the font that
stands in for each here. Only pairs in which 99.5% of the characters have the same width can be judged by their line breaks.

**Widths of fonts that are not here** come from some 5,000 PDFs of Office in public repositories, which need no source beside them; repositories of the private half
were left out. Tables made from four fifths of the documents have 92% of the characters in the last fifth right to a thousandth of the type size (6,000 fonts in
documents), 1% wrong and 7% not at all, mostly fonts that no other document has. What a style lacks is taken from another style of its family, times the ratio of the widths of
both: half of such guesses are exact. Kerning is only seen where a document asks for it: a font needs three documents that kern it, and a pair two that agree.
Text laid out for a printer moves nearly every letter by a little; such documents say nothing of kerning. Line heights in Word: `font/substitutes.blood` agrees with the distance
of lines in Word's PDFs for 20 families (2 to 250 documents each).

### Results against Office

2026-12-25. Files as in the scorer (`tools/score/README.md`), but the references are the PDFs of Office. Documents and workbooks: only pairs whose fonts all have stand-ins of the
same widths. The halves were split before anyone looked, and nobody has seen the private one; the work of the day went by the development half.

| | Files | Pages | Line breaks | Places | Text | Image difference, median |
|---|---|---|---|---|---|---|
| **DOCX**, development: ours | 91 | 98.9% | 96.7% | 85.7% | 100% | 0.015 |
| LibreOffice 24.2 | 91 | 84.6% | 58.2% | 25.3% | 97.8% | 0.163 |
| **DOCX**, private: ours | 83 | 91.6% | 81.9% | 59.0% | 98.8% | 0.026 |
| LibreOffice | 83 | 88.0% | 59.0% | 25.3% | 100% | 0.149 |
| **PPTX**, development: ours | 31 | 100% | 93.5% | 83.9% | 100% | 0.030 |
| LibreOffice | 31 | 100% | 32.3% | 12.9% | 100% | 0.122 |
| **PPTX**, private, any fonts: ours | 90 | 100% | 57.8% | 34.4% | 96.7% | 0.075 |
| LibreOffice | 90 | 100% | 24.4% | 1.1% | 85.6% | 0.181 |
| **XLSX**, development, Windows: ours | 20 | 80.0% | 85.0% | 35.0% | 95.0% | 0.301 |
| LibreOffice | 20 | 60.0% | 45.0% | 0% | 85.0% | 0.557 |
| **XLSX**, private, any fonts: ours | 29 | 75.9% | 79.3% | 24.1% | 96.6% | 0.418 |
| LibreOffice | 29 | 65.5% | 75.9% | 0% | 96.6% | 0.587 |

These figures were taken with the first check of the pairs. The stricter one took out 21 pairs of Office for Windows from the development half and 14 from the private one, among them 8 of
its 28 workbooks: page counts and scales of XLSX are better than the table says.

**Fresh pairs.** New pairs came in batches that were scored before anyone looked at a file, with all fonts, and stand for what a file that nobody has seen may expect.
Commits 04542cd (batches 1 and 2), 6d9174a (3 to 5) and 683c69c (6), files in the order PPTX / XLSX / DOCX:

| Batch | Files | Pages | Line breaks | Places |
|---|---|---|---|---|
| 1 | 14 / 14 / 32 | 100 / 64 / 91% | 43 / 57 / 84% | 14 / 7 / 34% |
| 2 | 27 / 5 / 52 | 100 / 80 / 87% | 67 / 80 / 52% | 30 / 20 / 27% |
| 3 | 36 / 8 / 73 | 100 / 63 / 93% | 83 / 50 / 63% | 61 / 0 / 44% |
| 4 | 21 / 5 / 68 | 100 / 60 / 90% | 81 / 20 / 63% | 57 / 0 / 38% |
| 5 | 25 / 6 / 59 | 100 / 50 / 88% | 84 / 17 / 53% | 40 / 17 / 36% |
| 6 | 13 / 31 / 21 | 100 / 71 / 91% | 69 / 61 / 81% | 31 / 16 / 43% |

Many of them are Japanese or Chinese, where rows of workbooks (Yu Gothic, MS PGothic, Yu Mincho) and the ends of lines are furthest off.

Four of the 20 workbooks were printed on Letter although no sheet asks for a paper, and we take A4; the scorer calls three of these lost pictures.

The set holds 948 documents, 473 presentations and 142 workbooks of Office for Windows, from 550, 307 and 92 repositories; 550, 288 and 94 of them are the development half. Besides there are 75
workbooks that went through the PDF printer, and 314 exports of Office for Mac and through Adobe. On the development half the image difference of one document of 121 files is clearly worse
than LibreOffice's.
The private half is behind the development half, most of all in line breaks: part of what was learnt fits the files that were looked at better than others.

Other projects keep test documents that they exported from Office, one question each: Ryujiyasu/oxi (Japanese spacing, fonts that Word does not know, rows at the foot of a page),
HeyPuter/everything (charts, tables, text boxes, kerning), Jordan-Hall/open365 (layout) and ibisjp/ibis-office (Excel). `find_pairs.py` takes a few of each repository only, but their many PDFs are the
quickest answer to a single question.

# What Office saved

`tools/truth/truth.py` compares our output, and LibreOffice's, with values that Office left in its files.

    blood build --release -o out/office-blood
    blood build --release office.tools.xlsx_dump.main -o out/xlsx_dump
    blood build --release office.tools.emf_scan.main -o out/emf_scan
    python3 -I tools/truth/truth.py                          # every check, two conversions at once
    python3 -I tools/truth/truth.py --ext docx --id tdf1610  # some files
    python3 -I tools/truth/truth.py --saved --fails pages    # list where ours differ, from the run before
    python3 -I tools/truth/truth.py --ext docx --src-dir DIR --ref-dir DIR   # other files that Office saved
    python3 -I tools/truth/test_truth.py

**Which files count.** Those of the development set whose properties name the Office program of the format, and which nobody
has packed again since: Office dates every entry of the package 1980-01-01 and puts `[Content_Types].xml` first. Files that
were edited by hand to reproduce a bug fail this, and their saved values with them.

**Fonts.** The real fonts are missing on this machine. Files whose fonts are all there, or have a stand-in of the same widths
(Calibri, Cambria, Arial, Times New Roman, Courier New), are counted apart. Judge by these.

## Results

2026-12-25, files whose fonts are here or have a stand-in of the same widths. A value that a side does not have counts as wrong.

| Check | Files | Values | Ours | LibreOffice |
|---|---|---|---|---|
| Word: `one page` | 461 | 461 | 99.6% | 98.0% |
| Word: `pages` | 91 | 91 | 97.8% | 84.6% |
| Word: `starts of all pages` | 35 | 35 | 85.7% | 54.3% |
| Word: `line of page 1`, down | 18 | 263 | 88.6% | 72.6% |
| PowerPoint: `picture of slide 1` | 227 | 227 | 89.9% | 71.4% |
| PowerPoint: `line of slide 1`, down | 51 | 114 | 95.6% | 81.6% |
| PowerPoint: `height of a box` | 18 | 30 | 86.7% | 50.0% |
| Excel: `value of a formula` | 47 | 2407 | 88.3% | not measured |
| Excel: `default row height` | 211 | 254 | 96.9% | not measured |

Still wrong: shapes and scenes in 3-D, some diagrams without a saved drawing (`smartart-children`, `-multidirectional`, `-rotation`,
`-autoTxRot`), text around the contour of a turned VML shape with a glow (`tdf143219ContourWrap_glow_rotate.docx`), two objects of which one must not be
overlapped (`tdf134114_allowOverlap.docx`), low rows with empty cells in slide tables (`tdf135843_insideH.pptx`), and formulas over other workbooks.

## Word

| Check | What Word saved |
|---|---|
| `one page`, `pages` | `Pages` in `docProps/app.xml` |
| `page start` | `w:lastRenderedPageBreak`: the character that came first on a page. The difference is counted in lines, positive when we put more on the page before. Starts after a page break of the document itself are left out |
| `starts of all pages` | The same for a file as a whole, since one wrong start moves those after it |
| `line of page 1` | `docProps/thumbnail.emf`: a metafile of the first page with every line of text at its place, to 0.75 pt. The strongest evidence there is: 43 files. The difference is where our line starts less where Word's does, in points |
| `page of a heading` | The results of `PAGEREF` fields. Weak: Word keeps them until somebody updates the fields |

- `Lines` and `Paragraphs` in `docProps/app.xml` are no layout: Word writes characters / 120 and a share of that.
- `w:lastRenderedPageBreak` also stands at the start of columns, and in every cell of a row that goes on to the next page.
  A file with as many marks as pages is left out.

### Learnt

From the metafiles, which our lines match to about half a point where the fonts are known:

- **The paragraph mark** counts for the height of a line only where it stands alone (or behind a picture). `tdf137655.docx` has lines of
  11 pt, also of a single hard space, with marks of 13.5 pt: the lines below are where they are without the marks, and 3.3 pt lower with
  them. `fdo71834.docx` (a mark of 24 pt behind text of 11 pt) puts a line more on page 1 for the same reason.
- **HTML paragraph spacing** (`w:beforeAutospacing`) falls away only between items of the same list (`w:numId`): between items of two
  lists there are 14 pt (`tdf106970.docx`).
- **Rows over two pages**: the space after the last paragraph of a cell has to fit on the page with its last line, or that line moves on
  (`floattable-split.docx`; in the 41 pages of tables in `tdf170672.docx` page starts drift by up to 18 lines with this rule and
  by 158 without it).
- **The last line of a page** has to fit without what line spacing in percent adds to it (`fdo71834.docx`, 115%: 0.1 pt of room; three page
  starts of `tdf170672.docx`, 110%). `tdf109137.docx`, 150%, speaks against it, but has a picture above whose place is uncertain.
- **Justified lines** (compatibility mode 15): Word takes one more word in, or its part before a hyphen, when the spaces keep three quarters of their width and
  would grow at least twice as much without it. This tells what Word did in 2217 of 2242 lines of 20 exported documents, the rule of
  LibreOffice in 2210. In mode 14 Word never narrows spaces (57 lines of one document).
- **Divided words** (`w:autoHyphenation`; 100 divisions in four documents of Word 2016 to 365): in justified text of mode 15 Word divides the next word when the spaces would
  become half as wide again without it (all at 1.50 or more, no word left whole above 1.47 that its dictionary divides), whatever `w:hyphenationZone` says. A part of a word comes in
  under the rule for whole words, and a longer part has to pass it against the shorter one. TeX's patterns allow 43 of 46 English and Russian divisions seen.
- **Widths of text** are those of the nominal size: 234 lines of Calibri 11 are 1.0013 times as wide as the sum of the advances, though the PDF gives the size
  as 11.04, a whole number of dots at 600 dpi. PowerPoint sets Calibri about 0.4% narrower: it kerns.
- **Lines are as far apart** in exports as we set them: in 60 pairs of font and size the distance agrees to 0.05 pt (Word writes multiples of 0.12 pt).
- **Floating tables** that are moved up, from their paragraph or into the top margin, gain no room: Word cuts them as if they began where the
  paragraph or the margin does (`tdf109053.docx`, 17 pt above the margin).

From PDFs that Word exported (`tools/truth` pairs), which our lines match to about 0.1 pt where the fonts are known:

- **A number or bullet** raises its line by what it has above the baseline and never lowers it: `Symbol` bullets do, those in `Courier New` and
  `Wingdings` do not. It stands lower with its line where the style of the paragraph has a `w:position`. Line spacing in percent does not multiply what it adds: Times New Roman 12 at 150% is 20.7 pt high, and 21.6 with such a bullet.
- **Superscripts and subscripts** stand a number of half points off the line: subscripts 0.1 sizes, superscripts 0.36 in Times New Roman (12 pt: 4.5), 0.35 in
  Calibri, 0.32 in Arial and 0.24 in Cambria and Garamond (25 documents of Word 2013 to 365). Word 2010 raises them by what the font says, 0.45 to 0.48.
- **Leaders** of tabs are letters of a whole number of printer dots, at multiples of that width from the left edge of the page.
- **A tab** goes to a stop 0.05 pt away; one whose default stop lies beyond the right edge begins the next line (two documents).
- **A paragraph below an object** that leaves no room beside it starts there with its space above it (3 documents), but not below a floating table (1). A second object that is in the way there moves only the line (1).
- **Space above at the top of a page**: a paragraph that asks for a new page itself keeps it up to Word 2010, less the space below the paragraph before (7 documents), and loses it since Word 2013 (4). Behind a page break it is
  always lost (280 pages of 43 documents). At the top of a section it counts, also of one that goes on below another whose last page break left nothing above it.
- **Column breaks** at the end of a paragraph leave its mark as an empty line in the next column; at the start they leave the space above to the text behind them (3 documents).
- **Space between neighbours of one style** (`w:contextualSpacing`): the first paragraph leaves out its space below, and of the second counts only what its space above has more.
- **Balanced columns** count the space below the last paragraph of each column, and what follows stands below the lowest of them. A section that asks for the next column takes it since Word 2013 too, between equal numbers of columns.
- **The line between bordered paragraphs** (`w:between`) has its space on both sides.
- **An empty paragraph that ends a section** takes no line, unless it stands behind a table and the next section goes on below, or holds the codes of a field.
- **Small capitals** made of small letters have four fifths of the size, to the nearest half point, in lines as high as for full letters (33 sizes).
- **Files without a style sheet** get that of new documents: Calibri 12, 8 pt below paragraphs, lines at 278/240, no margins in cells (4 documents); where punctuation is compressed, Yu Mincho 10.5 at single spacing (1). A style sheet without `w:pPrDefault` gets the same spacing if it lacks all defaults or a default style (14 test documents); five of WPS Office, which have both, do not in Word 2010 and 2019, but one does in Word 365.
- **A footnote that goes on** takes the whole of the next page if it needs it, and the text waits. On its own page it leaves room for the last line of its paragraph (1 document).
- **Folded sheets** (`w:bookFoldPrinting`, landscape): the right margin and the gutter are on the inner side of every page.
- **A line that holds only a picture** ends at the lower edge of the picture; the descent of the paragraph mark adds nothing.
- **A picture on its side** (turned by 90 or 270 degrees) has the room of the box around it as it lies in a line too (9 documents have such pictures; 5 of them were pages longer without this).
- **Headers and footers** stand on no document grid, also where their style does not say so (4 documents).
- **What spacing in percent adds** to such a line follows from the format of the run that holds the picture, not from the mark.
- **A line around text** (`w:bdr`) makes the line of text higher by its width at both sides.
- **Signs that a font lacks** (arrows, check marks, emoji) make lines as high as Segoe UI Symbol and Segoe UI Emoji ask, which Office takes them from.
- **East Asian lines** (`compressPunctuation`): punctuation that meets is always set close when `w:kern` is on. Other punctuation gives way only to
  bring more characters in: up to compatibility mode 14 when they need no more than what would stay empty without them (half of a character; hardly any of some
  1,500 lines go beyond), since Word 2013 up to three times as much (three quarters of a character: 101 lines against 1 between a half and 0.72 and
  none of 6 beyond, 5 documents), but only in runs with `w:kern`: without it the older measure stays (12 lines against more than half of a character,
  11 for less, 1 document of 77 pages). Where the line has spaces or gaps between scripts, it goes by how much of what each side can give would be used: about 1.5 to 1 (nine lines of ten). A line with
  spaces takes one more character in when they give no more than some 0.36 of what the line would lack: 102 lines of 116 below that, 16 of 70 above (5 documents). A full stop or comma comes in with the
  character before it as long as there is room to squeeze, and else hangs in the margin. After punctuation the gaps between ideographs and Latin letters give up to half of
  their width (0.125 of the type size; 4 documents), and since Word 2013 spaces a little.
- **Punctuation at line ends** since Word 2013 (compatibility mode 15) hangs and gives way in justified lines alone: none of some 60 exports with ragged Japanese
  or Chinese lines has a mark in the margin, though many have a line that ends early for one, and those with justified lines do. Up to mode 14 all lines do so (4 documents).
- **What hangs** besides full stops and commas: closing brackets (some 20 lines of 12 documents in compatibility modes 14 and 15), and question marks and colons (4 lines of 3), never the
  middle dot.
- **Justified lines** with ideographs: the gaps between ideographs and Latin letters or digits, and since Word 2013 spaces, widen first, by a quarter of the type size at most (from 0.25 to 0.50);
  only what is left goes evenly between all characters (some 700 lines of 24 Japanese and Chinese documents of every version).
- **In the cells of tables** no punctuation hangs in the margin (30 lines of one document in mode 14; LibreOffice has the same rule).
- **Punctuation of proportional fonts** (MS PGothic, MS PMincho, Meiryo UI, HGPGothicM) keeps its width: none of 157 marks that meet closes up, and 4 of 1,277 others
  give way (12 documents).
- **Marks that meet** close up in runs with `w:kern` also in files with `doNotCompress` (5 pairs of marks in 2 documents).
- **The character grid** (`linesAndChars`) adds `w:charSpace` whole to Chinese characters, and to kana and full-width signs in fonts that have them all equally wide, and half of
  it to everything else: Latin letters, digits, and the kana of MS PGothic, MS PMincho and HGPGothicM, also those that are as wide as the type size (2 documents, to 0.05 pt).
- **Missing fonts**: where `w:altName` says that Word put Cambria in the place of a font of the kind `roman`, Japanese letters are drawn in MS Mincho, with its lines (6 pages of one document).
- **Lines above notes** need all of their room on the document grid (one page of 24; the last line of a page without notes does not).
- **Rows over several pages** have the lines above and below them on each page, and both take room there (32 pages of one document).
- **A switch of the document defaults** (`<w:caps/>` in `w:docDefaults`) ends where a style has `w:val="0"`.
- **Floating tables** whose place would push the text they stand in off the page begin on the next page.
- **Cells with space between them** (`w:tblCellSpacing`): the edges of columns are in the middle of the space, the line around the table and those
  of each cell take room of their own, and all of it counts for how wide a column has to be (8 documents, to 0.1 pt).
- **Chinese characters that a Japanese font lacks** come from Microsoft YaHei, whose line makes theirs higher. Missing Arial Unicode MS is drawn as Arial.
- **Full stops and commas of Latin text** hang in the margin with `w:useFELayout` when the default language is East Asian.
- **A page break** alone in its line needs no room at the foot of a page after a paragraph from Word 2013 on (8 documents, 1 against), but before (3 documents) and after a table (1) it does and makes an empty page.
- **Borders** of `w:sz="1"`, which some libraries write, are 0.125 pt wide, though the standard begins at a quarter; rows are lower accordingly.
- **Widow control** does nothing in the cells of tables up to Word 2010 (compatibility mode 14: rows of two documents end with one line), and holds
  there too from Word 2013 on (rows of two others move for want of a second line).
  Not settled: in `test_segfault_while_save.docx` (mode 14) a row that begins with a paragraph of two lines was on the next page when Word saved it, where we
  leave one line behind (3 page starts); two exported documents of 47 and 26 pages say what we do.
- **The line above notes** stands in the paragraph of `w:separator`, whose spacing counts, 0.59 down its line (7 documents).
- **The last line of a page** needs no room for what the document grid puts below it, pictures neither (8 documents).
- **Equations** (some 400 in 14 documents) follow the `MATH` table of Cambria Math to a dot of 0.12 pt, and these rules of their own: scripts have whole half points
  (12 gives 8.5 and 7). Fractions inside a display equation keep the full size, with the shifts of running text; in running text they shrink. `m:limLoc="undOvr"` counts
  in display equations only. A sum with `m:grow` covers its operand. A subscript beside a letter with a subscript goes down from the baseline of that one. A thin space stands
  between a letter and a fraction, behind commas and full stops (a space typed there adds nothing), but not inside numbers. Brackets take the smallest size of the font that covers
  at least 81% of their contents.
- **Lines with equations** are as high as text in Cambria (0.95 and 0.222 sizes); what is higher gets the `MathLeading` of the font (0.1465 sizes) above it and nothing below.
- **Grids of tables**: where Word wrote the rows (`w:rsidR`, `w14:paraId`), the columns have the widths of `w:tblGrid` to the twip, also where `w:tcW` asks for others (24 documents, none against it but one whose table properties are out of order, so that Word did not write them).
- **Margins of cells** are 0 unless a style gives them: the usual 5.4 pt are those of the style Normal Table (62 probes, 2 documents). Text keeps half the width of
  the line at its side as least distance. The upper margin begins below the lines that the row itself has at its top, and lines of the row above alone run through it.
- **Indents of tables** up to Word 2010 count to the text of the first cell, by its own margins; from Word 2013 on to the line.
- **Cells over several columns** whose longest word needs more than the columns ask for in all: each column takes `M (w + m) / sum(w + m)`, with `w` what it asks for
  and `m` its longest word. Where they ask for enough, only the least widths go up towards what is asked for (some 40 tables of probes, to 0.1 pt).
- **Percentages** up to Word 2010 count the margins of the outer cells in, and a table grows by itself as far as the text of its last cell may line up with the margin.
- **Tables in cells** without fixed columns give way to the width that the cell asks for, down to their own words (4 probes).
- **Contextual spacing** also takes the space after the last paragraph of a cell away when the next cell begins in the same style (4 documents), but not in the last cell before a paragraph of that style (2 probes).
- **Least heights of rows** leave out both margins of the cells and the lines above (6 rows of a probe, documents with lines). A row of merged cells alone is as high as the empty
  paragraphs of those that go on (1 probe).
- **Borders of cells** that are `none` without colour, width and distance are not set: Word draws the line of the table there. `nil`, or `none` with a colour, takes it away (3 documents).
- **Rows that stay with the next** (`w:keepNext` in the first paragraph of the first cell) are not cut either, and the last of them goes with the paragraph behind the table.
- **Floating tables** with a place on the page over text that is there already: from Word 2013 on they begin on the next page when they are longer than this one; before, they
  stay, and are cut where they are as high as the text of a page (12 probes).
- **Objects that must not overlap** move to the right end of the first one, however large the distances are, and below it where the page ends before that. Tables keep their
  distances, and it is enough that one of the two is `never` (5 probes).
- **Automatic text** turns white on 002060 (2 documents) and stays black on 224466, FF0000 and 4472C4.
- **Theme fonts of Vietnamese** (`w:themeFontLang`) are those that the theme lists for `Viet`, also for Latin letters.

## PowerPoint

| Check | What PowerPoint saved |
|---|---|
| `picture of slide 1` | `docProps/thumbnail.jpeg`, 256 pixels wide, drawn with the real fonts. The number is the page image difference of the scorer; up to 0.12 counts as alike |
| `line of slide 1` | Where a line of 18 pt and more stands in that picture, found by shifting our drawing of it until it fits best. PowerPoint puts the letters of these pictures on whole pixels (2.8 to 3.8 pt), so only means tell more than 2 pt |
| `height of a box` | The height of a shape with `a:spAutoFit`, which PowerPoint fits to the text, less the insets |
| `height of table rows` | `a:tr/@h`: rows are saved as high as their text made them |

`--montage OUT.png --id A --id B` puts the saved picture, our page and LibreOffice's side by side. Look at it before
believing a number: some files were changed by a program after PowerPoint had saved them (`tdf104201.pptx`,
`tdf128684.pptx`, `arc-validiert.pptx`), and lines are never thinner than a pixel in these pictures.

### Learnt

- **Kerning**, 107 exported decks: `kern` holds as written. Where the text styles of the file say nothing of it there is none (6 decks of 7); where
  the file has no text styles at all, as LibreOffice writes it, PowerPoint kerns at every size (2 decks).
- **Marks of lists** in a font of their own are regular, however bold the text (207 of 213); numbers are as bold as the text (all 374).
- **Equations** are set from their markup, never from the picture saved beside it (18 decks). Their characters have the widths of Cambria Math, other ones
  in scripts; spacing in percent is taken off the top of their line.
- **Ink**: a point of a stroke is as wide as the brush times 0.25 + 1.5 of the pressure; markers are drawn at half strength.
- **A fill without a colour** (`<a:solidFill/>`) is black.
- **Embedded fonts**: of several for one style of a family the last counts, and one that is bold itself is not made bolder.
- **Gradients.** Of three and more colours, they change evenly in sRGB, as in LibreOffice: `tdf136754.pptx`, `tdf60316.pptx`,
  `Scene3d_pureImage.pptx`, `tdf93868.pptx`, `cool16183_Cycle3Colors.pptx`. Two colours, also there and back, are special: the colours are mixed in linear light, with the weight `3 w² - 2 w³` at the part `w` of the
  way. `tdf105739.pptx` is one gradient from FF0000 to 00B050 over the whole slide: at the tenths of its diagonal the
  weights are 0.03 0.12 0.23 0.35 0.51 0.66 0.80 0.90 0.97. `tdf109187.pptx` (turned shapes) and `tdf154858.pptx` (three
  stops, round) agree. With this rule the difference from the saved picture falls from 0.80 to 0.00, 0.16 to 0.03 and 0.43 to 0.02.
- **Lines** are drawn 1.2 type sizes apart, whatever the font. `TextFittingComparisonWithMSO_1.pptx` and `_3.pptx` hold large
  pictures (2 pixels to a point) of what PowerPoint draws: lines of 32 and 36 pt with spacing of 100%, 120% and 150% are 1.199 to 1.202
  sizes apart, and text of 14 to 36 pt that shrinks with `lnSpcReduction="20000"` and spacing of 90% about 0.70 of that, with 10% 0.80.
- **Shrunk text**, 60 exported decks: `lnSpcReduction` is subtracted from the spacing of the lines, and sizes are the product with `fontScale`, rounded to
  whole points. The space between paragraphs keeps its size, whatever the reduction. Given in percent it is a part of the 1.2 sizes of a line (300 gaps in 15 decks:
  1.194), and in points it is rounded to whole points (5.5 is 6, 6.41 is 6, 4.48 is 4).
- Boxes that PowerPoint fits to text count 1.2117 sizes for a line. Boxes fitted to one line of 12, 14, 18, 24, 54 pt are 14.61, 17.03, 21.88,
  29.15, 65.5 pt high inside, and 21.81 pt higher for each further line of 18 pt, in Calibri, Arial, Aptos, Cambria,
  Century Gothic, Segoe UI Light and DejaVu Sans Mono alike. LibreOffice takes the heights of the font.
- **The baseline** divides the line as it divides ascent and descent of the font: it is 0.945 sizes below the top in Calibri (54 pt:
  0.948, 96 pt: 0.94) and 0.98 in Arial.
- With line spacing in percent, the height grows and shrinks by it, and the baseline follows another rule, read off 24 decks that PowerPoint
  exported. Above 100% it stands at three quarters of the line, 0.9 sizes times the spacing below the top, in every font: Arial 110%
  0.991, Consolas 113% 1.019, Calibri 107% 0.964 and 150% 1.355, Corbel 200% 1.805. Below 100% what is taken away comes off above the
  text: Calibri 0.936 at 100% and 0.816 at 90%, Verdana 0.979 and 0.858.
- **Bold letters of families without a bold face** (MS Gothic, HG fonts, SimSun) are 0.12 pt farther apart in PDFs of PowerPoint, a dot of 600 to an inch, in every
  size from 19 to 40 pt (8 decks). Word does not do so.
- **Small kana and `ー`** do not begin a line of text whose language is Japanese (27 lines of 11 decks, none against). They do in Japanese text that is marked as English
  or not at all (9 lines of 7 decks), as programs write it, and with `strictFirstAndLastChars="0"` (2 decks).
- **Several fonts in a line**: the line stays 1.2 of its largest sizes high, and its baseline divides it as the highest ascent and the lowest descent of all its fonts, each brought
  to 1.2 first, divide their sum. SimSun alone 1.031 sizes, with Calibri 0.957, with Times New Roman 0.979 (eight decks, about 1000 words). The paragraph mark counts
  in the last line with its Latin font, which is why Chinese text alone in a line stands higher where the theme has Calibri.
- **Line spacing in points** is rounded to whole points like the space between paragraphs, and the baseline follows from it as from the same spacing in percent of the 1.2 sizes: three
  quarters down from 100% on (six decks: 31.49 pt gives lines of 31 pt with the baseline at 23.3).
- **Equations in PowerPoint** have the measures of those in Word (2,016 equations in 63 PDFs of both), but a round bracket there is higher than every bracket inside it, in the steps
  0.925, 1.208, 1.645 and 1.97 sizes; bars and braces are not (8 decks and documents, 100 brackets). An equation without other text in its paragraph is one of its own, with or without
  `m:oMathPara` (29 boxes of `33f0abdc88`). With `m:oMathPara` the space before the paragraph is left out (14 places in 3 decks), without it stays (4 in 3).
  In text a line may end behind a sign or comma of an equation, and not before it as in Word (14 of 16 places in 2 decks). 0.146 sizes stay free above one that is higher than a line there too (7 boxes in 5 decks).
- **Equations** ask for the line of Cambria at the size of their runs, 0.944 sizes to the baseline beside a mark in Calibri (about 60 first lines in 5 decks); only what is higher makes the line higher.
- **Fonts that nobody knows** become Arial in decks saved by PowerPoint 2010 and 2013 (3 decks), Calibri since 2016 (6), and SimSun where the presentation is Chinese (2). PowerPoint knows
  relatives of some names, such as Arial for Helvetica Neue and Segoe UI for Open Sans (`4c95db1124`), which other decks show in the real font.
- **Tables** start from `p:otherStyle` of the master, text boxes from `p:defaultTextStyle` of the presentation (`4c95db1124`: 22 and 32 pt), and shapes of diagrams from neither.
- **Below the last line** of a text stands only the descent of its fonts, a share of 1.2 sizes, however wide the lines are spaced, in percent or in points, which moves text in
  the middle or at the bottom of its box and makes rows of tables lower. That is what PowerPoint 2019, 2021, 2024 and 365 do (15 decks, 600 boxes within 0.02 sizes); 2013 and 2016
  keep the whole line (6 decks, two of them with the very master of one of the others). We follow the newer ones. Below equations the line stays whole in all.
  The descent also bounds the baseline: Meiryo at 105% stands at 0.908 sizes and not at 0.945. Yu Gothic and Yu Mincho stand at 0.921 (6 decks). A Latin font named "(Use Asian text font)", in any language, is the East Asian one (2 decks).
- **Line feeds inside an `a:t`** end paragraphs: spacing before and after stands at each (`443e54961a`; 18 more decks have them and agree). An empty run gives an empty paragraph
  its height where there is no `a:endParaRPr` (`cb1d97f41b`), and a paragraph without either goes on in the look of the one before (`cc04880315`).
- **Placeholders with `idx="4294967295"`** follow the master and not the layout (17 decks; `5553516548`, `eae3618a09` and `82d055d369` tell the two apart).
- **SVG pictures** are drawn as paths, text and pictures, and not from the bitmap beside them (11 of 13 decks; the two others hold bitmaps only).
- **Text in diagrams** is the exception: its lines have the height of the font, 1.035 sizes for Arial at 90% (`0b70897cde`, `cc4c59cdb4`), where a text box has 1.08.
  The gap between lines that the font asks for stands above the text, and spacing below 100% comes off there too: the first baseline of Arial at 90% is 0.823 sizes
  down (105 words within 0.1 pt), and that of Calibri 0.83 (32 lines in 13 slide pictures are 1.3 pt off, 1.6 with the
  baseline at four fifths of the line; the seven of `tdf125551.pptx` alone speak against it).
- The 1.2 sizes and the division of the line hold in all fonts seen in exports: Calibri 0.936, Arial 0.973, Times New Roman 0.966, Georgia 0.968,
  Consolas 0.945, Candara 0.938, Aptos 0.924, Segoe UI 0.972, SimSun 0.958, Microsoft YaHei 0.960 sizes from the top to the first baseline.
- A path gradient without `a:fillToRect` starts in the middle (`tdf154858.pptx`).

### Charts

`tools/check_thumbnails.py` compares first slides with their thumbnails pixel by pixel; `--charts` takes those with charts.
Exact coordinates come from ten charts in a presentation and one in a document that Office exported as PDF (type from 9 to 21.6 pt):

- The text of the title starts 7.5 pt below the top of the chart. A plot starts 6.5 pt below the title, 6.5 pt from the left, and ends 11 pt from the
  right and 6.4 pt above the bottom, labels included.
- Labels stand 0.92 type sizes beside an upright axis and 0.64 below a level one. Ticks add nothing.
- Entries of a legend are 13.3 pt and 0.28 type sizes apart; keys are 0.55 type sizes large, 0.26 before their text. When they need several rows, the
  columns are equally wide.
- The title of an axis stays when the axis is deleted.
- From a workbook that Excel printed (`374d5d572a`, `e8ac916b9c`): the months of a date axis count from its first date, and a year of days gets a label each month; times of one day are
  categories; trend lines that run on make the axis longer and count for the scale; each outer level of categories stands 0.64 type sizes below the one before.
- **Numbers below a chart** (13 charts without a unit of their own in the pairs): bars take the finer unit when 1.49 type sizes or more stay between two labels and not at 1.41;
  points at 2.66 and not at 2.2. The label beside the end of a bar begins 5.9 pt from it (3 decks). Its parts have the list separator of Windows between them, a comma in English.
- **Charts of other programs in PowerPoint** (4 decks of 3 programs): without a `c14:style` axes and grids are black and not grey; Excel keeps the grey. A title whose paragraph has
  no `a:defRPr` is in Arial at 18 pt, neither bold nor in the size of the chart.
- A pie leaves 15 pt and another 6% of the room free on each side (two pies, with labels at the inner edge).

## Excel

Excel's values are inputs of the conversion, so they are taken out of a copy of the file, and `out/xlsx_dump` tells what we
make of the rest. LibreOffice has no column of its own here.

| Check | What Excel saved |
|---|---|
| `value of a formula` | The value of a cell with a formula, as its format shows it. Left out: functions of time and chance, and `#NAME?` for functions newer than the Excel that saved the file |
| `height of a row` | `row/@ht` without `customHeight`: fitted to the content |
| `default row height` | `sheetFormatPr/@defaultRowHeight`, which follows from the font of the style Normal |
| `scale to fit pages` | `pageSetup/@scale` of sheets with `fitToPage`. Some are older than the content |

### Learnt

- **Row heights** are whole pixels of the screen on which Excel ran: multiples of 0.75 pt at 96 dpi, 0.6 at 120, 0.5 at 144
  and 0.375 at 192. The same workbook gives 15, 14.4, 14.5 and 14.25 pt for Calibri 11. The type size is rounded to pixels
  first, then ascent and descent each on their own; 2 pixels are added (3 from about 30 pixels on). Seen at 96 dpi: Calibri 11, 12,
  14, 18 give 20, 21, 25, 31 pixels; Arial 10 and Times New Roman 10 give 17; Consolas 12 gives 21.
- A row with two or three lines is two or three times as high as one with one line (30 and 45 pt with Calibri 11).
- Empty cells with a font of their own count for the height of their row (`tdf91332.xlsx`: 36.75 pt for empty Arial Black 24).
- **Pages** are laid out for a printer of 600 dots per inch, with measures of their own (from PDFs that Excel 2010 to 365 exported, by the places of borders,
  fills and text; `xlsx/measures.blood`). The widest digit of the standard font at `round(size * 600 / 72)` pixels per em, rounded to whole dots, is what widths count: 47 dots for Calibri 11
  and PMingLiU 12, 46 for Arial 10 and MS PGothic 11, 51 for Arial 11 and Yu Gothic 11, 38 for MS Mincho 9.
- **All rows shrink or grow by one factor**, custom heights too: the height of a row of the standard font on the printer over that on the screen of the author, then cut to whole dots.
  So PMingLiU 12 gives rows of 130 dots whether the screen made them 16.5, 16.2 or 17 pt. On the printer a row is as high as the line of the font and ten dots, in every font and size:
  em + 10 for MS Gothic, MS Mincho and their relatives (102 dots for 11 pt, 85 for 9 pt), 121 for Calibri 11, 154 for Yu Gothic 11, 155 for Yu Mincho 11, 145 for Meiryo 10.5, 119 for Century Gothic 11. The lines of most fonts are not
  exactly what their tables say, so common sizes are listed in dots. The same numbers are how far apart the lines of a cell are. The scale of the sheet multiplies the dots of a row afterwards, rounded again: 121 dots at 55% are 67.
  Sources: some 50 exported workbooks; a table of 16 fonts in 7 sizes that the project ibis-office measured in PDFs of Excel 365 (only the numbers were taken); and the scales that Excel saved for
  fitted sheets with a print area, which need no PDF: of 40 sheets in Calibri 11 from 16 workbooks 32 have exactly the scale that 47 and 121 dots give, and MS PGothic 11 and Yu Gothic 11 come out as 46 and 102, 51 and 152 to 154.
- **Segoe UI, Malgun Gothic, Arial Narrow**: rows of 11 pt have 138, 139 and 116 dots. Segoe UI stands for a missing Aptos Narrow in a Thai workbook, whose widths and heights all fit it.
- **Other printers**: a workbook whose `horizontalDpi` is 360 was exported at 360 dots per inch (2 of 2), and so were three of five that say 0. Those that say 300 or 1200 have pages of 600
  all the same. At 360 a row has 6 dots beside its line in place of 10. Five workbooks of one author, exported at 300 dots, do not say so.
- **Absent fonts**: when the machine of the author lacked the standard font, such as Aptos Narrow in Excel 2016, everything is in Arial, on the screen and in print. The widths and
  heights in the file tell: they fit the pixels of Arial and not those of the font (3 workbooks of one author).
- Yu Gothic 11 has rows of 154 dots with Excel 365 and 2019 and of 152 in one export of Excel 2016 and by scales that older versions saved; the font changed. We take 154.
- **Screens** scaled by 100, 125, 150, 175, 200, 225 and 250% all occur; heights are stored in steps of 0.05 pt (14.35 for 43 pixels at 225%). The rows of the standard font that Excel stored in hundreds of public
  workbooks agree with `xlsx/row_heights.blood` at every one of them for Calibri, Aptos Narrow, Arial, MS PGothic, Yu Gothic and Meiryo UI.
- **Manual breaks** of rows count on sheets that are fitted to the width only (`fitToHeight="0"`): 3 workbooks of 2 repositories.
- **Lines in shapes** with East Asian fonts are 1.3 sizes apart for MS PGothic, MS Mincho and HGPGothicM (8, 9 and 18 pt), as in Word.
- **Excel for Mac** counts in points: a digit of Arial 10, MS PGothic 11 or 12, Calibri 12 or Aptos Narrow 12 is 6 pt wide, and pages are scaled without rounding cells or letters. Version 16 prints rows of 15 and 16 pt
  as 14 and 15 (4 workbooks), those of 13 and 14 pt as they are (4), and earlier versions all as they are (5). All 13 workbooks that name it were also exported by it, so the program in the file decides.
- **A sheet without `pageMargins`** has those of a new one, 0.7 and 0.75 inches (one workbook with 11 sheets, made for the purpose).
- **Objects reach a pixel further than they are drawn**: for a chart that ends on the line between two cells, or 0.7 pixels before it, a page more is printed, with the line at its edge or nothing at all (3 exports of 2 repositories).
- **Default columns** have the base number of digits, a quarter of a digit on each side and a line, up to the next multiple of 8 pixels: 64, 80, 96 and 136 pixels at 100, 125, 150 and 200%.
- **Rows without `ht`** in files of Excel 2010 and later have the usual height of the sheet also where their text needs more. The version of the program tells such files, or `x14ac:dyDescent`, which newer versions leave out. Files written by hand that name the version have rows without `spans`, which Excel gives in all 137 files we have; Excel measures their rows when it opens them (4 pairs).
- Not settled: a sheet of 4256 dots was broken before its last column although 4260 have room (`0556fc5961`), so the line at its right edge seems to need room too; 13 dots left are enough.
- Text is set in sizes of whole dots at the scale of the sheet: 11 pt is 11.04, and 9.96 at 90%.
- Baselines: 11.57 pt below the top of the cell for Calibri 11 at the top, 3.3 pt above the bottom at the bottom.
- **Wrapped lines** (8 workbooks): a word stays on its line when 4.4 pt of the column remain, and moves on at 4.2 pt. This holds at 56, 75 and 100% alike when
  letters are measured at their natural widths; by the widths in print, which are rounded to dots, the two sides overlap. With an indent of 1 the limit lies between 6.4 and 9.7 pt (one workbook, 13 cells).
- **Numbers without a format** show as many digits in print as on the screen: the width of the column in pixels less 5, over the width of a digit in whole pixels. The point counts as a digit and a sign does not
  (70 numbers in 6 workbooks; by the widths in print no limit fits them all). All of them are in 11 pt or 10 pt; that the font of the cell counts, and not the standard one, is a guess.
- **The country of the author** shows in separators and dates of 13 exported workbooks: 15,00,000 and 17-09-2025 (India), 21,11111 and 16.03.2012 (Germany). Of the files, the heading of the sheets in
  `docProps/app.xml`, the name of the normal style, and the formats 5 to 8 and 41 to 44, which Excel saves with the currency of its country, tell it. Four workbooks of an Indian author with nothing but the format 14 do not.
  A workbook of a French Excel for Mac was printed with full stops as decimal points on Letter (`a2f19865c3`), so the language of the menus is no proof.
  All three workbooks in English with that format and A4 as paper have the day first, and the one with Letter has the month first.
- **Superscripts** stand 0.48 to 0.53 sizes above the line and push down the text of cells aligned at the top.
- **Cells with slanted sides** (`7062312c0f`, a workbook that tries 80 of them): of two neighbours the edge follows the right one if that leans, and is drawn once; tops go from edge to edge; the last one
  takes the next column into the range that is printed. The baseline of text in the middle begins `((ascent - descent) / 2 + descent cos a) / sin a` beside the middle of the cell. Merged cells do not lean.
- **Sparklines** keep 5 pt from the sides of their cell and 16% of its height from the top and the bottom (16 in one workbook, their dimensions to about 1 pt).
- **Text that spills** into the next cell hides the border between the two, as in three workbooks, also at the edge of the page. Text that the next cell cuts leaves its border. `centerContinuous` with `wrapText` wraps the text at the width of all the
  cells it is centred over (`49b1bee854`).
- **Slicers** (15 in four workbooks): 6.7 pt around the buttons and 2.1 pt between them, 3.4 pt below the heading, which is 7 pt higher than its text; a button is as high as `rowHeight` says, but no lower than its
  text and 1.5 pt; what does not fit into a button ends in three points; a last row that lacks a tenth brings no scroll bar. `SlicerStyleLight1` and `SlicerStyleDark1` were seen with all values selected only.
- **Pivot tables** with several fields in the rows (4 tables of `374d5d572a`) begin the labels of the outer field 10 pt further right than others, and those of the next one another 11.5 pt with an indent of 1.
- **Sheets fitted to pages** are drawn at whole percents (30 sheets of 13 workbooks). Excel for Windows draws the scale that it saves, to the percent, in 8 of 14 such
  sheets; the others were changed after the last look at their pages. Excel for Mac saves 100 and works the scale out when it exports. Excel 2013 and PDFMaker now and then
  enlarge the page instead (`d2499bf2e1`: A4 / 0.86 and text at full size).
- **Paper**: `pageSetup` without `paperSize` is Letter, as the standard says, in 19 of 21 exports. Sheets without any `pageSetup` take the paper of the printer of their author:
  that of the other sheets of the workbook where these say it. Otherwise what else is known of the author tells most: of 400 workbooks from public repositories that do say a paper, all with East Asian
  fonts say A4, those whose normal style has a name in another language nearly all, and of those in English with the margins of a new sheet two thirds say Letter; so do 4 of 5 exports.
  Machines whose printer holds the other of A4 and Letter print a sheet on that and scale it to fit (`Allow A4/Letter paper resizing`): 7 workbooks of 4 repositories, which no file tells.
