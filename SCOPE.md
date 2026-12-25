# Rewriting LibreOffice's Office to PDF/PNG conversion in Blood

## Goal

Replace headless LibreOffice with an engine written in Blood for PPTX / XLSX / DOCX to PDF / PNG.

- **LibreOffice sets the scope.** Everything LibreOffice can draw to PDF from these three formats is part of the rewrite. "After v1" below is an order of work, not an exclusion.
- **Microsoft Office sets the correct result.** The reference is the PDF that Office exports. LibreOffice's own deviations are not reproduced.
- **Done** means that the acceptance criteria are met and LibreOffice can be removed from the conversion path.
- This is not a line-by-line port. The relevant directories alone hold about 1.95 million lines of C++, including editing UI and other code that conversion does not need. LibreOffice's source is read to learn behaviour that the specifications leave out.

## Acceptance criteria

**The denominator is always every file in the scoring set.** Files that give a warning, an error or a timeout stay in it, and a file with no output fails every item.

| # | Item | Criterion |
|---|---|---|
| 1 | Crashes and infinite loops | 0, including on LibreOffice's 3,492 test files |
| 2 | Converted without warnings | At least 90% |
| 3 | Page count matches | At least 95% |
| 4 | Line breaks | At least 90% of files have 98% or better agreement |
| 5 | Text and shape positions | At least 90% of files have 95% or more of their elements within 2 pt |
| 6 | Page image difference | Median no worse than LibreOffice's, and at most 10% of files clearly worse than LibreOffice |
| 7 | Text extracted from the PDF | Matches the source document in at least 98% of files |
| 8 | Speed, one process per file | Median at most 1/10 of LibreOffice's |
| 9 | Speed, batch | At most 1/2 of LibreOffice's time per file |
| 10 | Peak memory | Median at most 100 MB |
| 11 | Executable size | At most 20 MB, without fonts |

- Each format must meet the criteria by itself. Averages across formats are not used.
- LibreOffice is scored the same way on items 2 to 6, and the results are reported side by side.
- **Warnings are scored too.** The scorer detects the features in each file independently. If an unsupported feature gave no warning, the file fails item 2.
- The numbers are provisional. They are reviewed once, after stage 1 has been measured, and are not lowered after that.

### Fonts

| Environment | Scoring |
|---|---|
| A. The document's fonts are installed | All items |
| B. Linux without fonts such as Yu Gothic or Calibri | The same criteria for items 1, 2 and 7. Items 3 and 6 must be at least as good as LibreOffice |

For B, the engine has a table of substitute fonts with similar character widths.

### Limits

100 MB of input, 1 GB after decompression, 2,000 pages, 60 seconds and 1 GB of memory. Beyond these, the engine returns an error and does not crash.

### Tracked changes

Documents are drawn with all changes accepted and without comments. Reference PDFs are exported with the same settings.

## Test files

| Set | Size | Use |
|---|---|---|
| Development | 30 per format | May be inspected during implementation |
| Scoring (private) | 50 per format | Decides acceptance. **Agents that write the engine never see the files, only the score for each item** |
| LibreOffice's test files | 3,492 (2,317 DOCX, 608 PPTX, 567 XLSX) | Crashes and warning rate |

The development and scoring sets come with PDFs exported by Office. They are mainly Japanese documents close to real work.

## Scope

Percentages are frequencies in LibreOffice's test files. Those files lean towards bug reproductions and do not show how common a feature is in real documents.

### v1

| | Content |
|---|---|
| All formats | Japanese and English; horizontal text; vertical text in tables and text boxes; images; **basic EMF/WMF records** (DOCX 6.7%, PPTX 4.8%, XLSX 2.3%); OLE preview images; theme colours; font substitution; links |
| Charts | Bar, line, pie, **doughnut**, area, scatter, **combo (bar and line, secondary axis)** |
| PPTX | Master and layout inheritance, shapes, groups, tables, text autofit, gradients, shadows, SmartArt (14.5%, using the saved drawing) |
| XLSX | Saved cell values, number formats, borders, merged cells, conditional formatting, **headers and footers** (24.7%), print areas, scaling, page breaks, print titles, pivot tables (12.3%, drawn from the saved cells) |
| DOCX | Styles, numbering, tables, headers and footers, columns, footnotes, saved tables of contents, **text boxes** (15.1%), **floating objects in front of or behind text** (15.5%), **page number and other fields** (8.8%), square wrapping |

### After v1 (measurements decide what is needed before LibreOffice can be removed)

- Equations (DOCX 2.1%), wrapping along an outline (DOCX 1.9%), right-to-left text (DOCX 1.8%, PPTX 1.0%)
- 3D effects on shapes (PPTX 5.3%), 3D charts, radar, stock and bubble charts
- SmartArt without a saved drawing, sparklines, whole DOCX pages in vertical text
- Formulas without a saved value (one XLSX file)

### Out of scope

- Input: ODF, RTF, CSV, HTML, the legacy doc/xls/ppt formats, and encrypted files
- Output: everything except PDF and PNG, including export to Office formats, and PDF/A
- Things that do not appear in a PDF: macros, animations, video playback

## Structure

    ZIP / XML -> per-format reader -> per-format layout -> display list -> PDF
                                           ^                            -> PNG
                                 fonts and text shaping (shared)

| Part | Approach |
|---|---|
| ZIP, XML, PNG/JPEG | Blood's `zip`, `xml` and `image` packages |
| Fills, strokes, linear gradients | The drawing functions in Blood's `svg` package, with dashes, radial gradients and arbitrary clips added |
| PDF output, fonts (glyf, CFF, TTC, subsetting), text shaping, OOXML, EMF/WMF | Written here |

Blood is pinned to 0.0.22. It is pre-alpha and has no backward compatibility before 1.0.

## Stages

| Stage | Done when |
|---|---|
| 0. Foundation | Paragraphs mixing Japanese and English are correct in PDF and PNG, and the PDF text is searchable. The scorer works and has scored LibreOffice |
| 1. PPTX | The criteria are met. The numbers are then reviewed once |
| 2. XLSX | The criteria are met |
| 3. DOCX | The criteria are met |
| 4. Replacement | Both engines run side by side, the differences are checked, and LibreOffice is removed |

**Stage 0 has a provisional deadline of two weeks from the start.** After that, HarfBuzz is brought in for text shaping so that work can go on. Until then, no C libraries are used.

## Licence and publication

- The repository is public. The scoring files and their PDFs are never added to it.
- LibreOffice's source is mainly under MPL 2.0. Code written from it may count as a derivative work, so this whole repository is under MPL 2.0 and records the files it consulted in `SOURCES.md`.

## Measurements

Environment: LibreOffice 24.2.7, Linux x86-64, 4 cores. 15 random files per format from the test files were converted to PDF, with the three formats running at the same time.

| | Converted | One process per file (median) | Batch (per file) |
|---|---|---|---|
| DOCX | 14 of 15 | 0.32 s | 0.06 s |
| PPTX | 14 of 15 | 0.35 s | 0.15 s |
| XLSX | 15 of 15 | 0.26 s | 0.14 s |

Peak memory was about 190 to 210 MB. Most of these files are small, so acceptance is measured again on the scoring set.

The test files come from LibreOffice/core at `3522c0c1d1b0`. Nine of them could not be opened as ZIP files.
