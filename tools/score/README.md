# Scorer

Measures a converter against reference PDFs by the acceptance criteria in `SCOPE.md`. It runs the program as a black
box and shares no code with it. It needs Python 3.11 or later on Linux with `pypdfium2`, `numpy`, `lxml` and `Pillow`.

    blood build --release -o out/office-blood
    S="python3 -I tools/score/score.py"
    $S run                                   # every development file, 4 processes
    $S run --sample 100 --ext docx --name try
    $S run --id tdf106867                    # by id or part of the name
    $S report NAME --fails lines --ext pptx  # the files that fail an item
    $S report NAME --fails lines --causes    # what kinds of failure there are, and where each file first differs
    $S report NAME --cause "text wider" --ids > ids.txt; $S run --list ids.txt
    $S stable                                # item 1 over all files of both sets, in a minute or two
    $S show NAME ID                          # everything known about a file
    $S montage NAME ID                       # PNG: candidate, reference, difference
    $S compare OLD NEW                       # regressions and improvements
    $S speed                                 # items 8 and 9; run it on an idle machine
    python3 -I tools/score/test_score.py

Runs go to `out/score/NAME`: `run.json` (summary), `records.json`, `files/ID.json`, `pdf/`, `montage/`.

### What is kept between runs

What was read from a source, everything taken from a reference PDF, and the result for an output PDF stay in `score-cache` beside
the scoring data (`$OFFICE_SCORE_CACHE` or `--cache DIR` name another place), and all worktrees use them together. Entries are
found by the content of the files and of the scorer's own code, so they are never out of date; those that a scorer of other code left
are deleted when nobody has used them for three days. The program itself always runs. `--no-cache` works everything out again.
Nothing is kept of a private set.

### Causes

`report --causes` counts classes of failure over the chosen files, with the number of files for which a class is the first
one to look at, and prints for the worst files (`--worst N`)

- the difference in pages;
- the first line that ends elsewhere, in both programs. `earlier` and `later` are line breaks, `split` and `joined` are pieces on one
  baseline. `width` compares the width of the text that both lines share: other than 1 it is the font or the spacing, at 1 it is the
  room for the line;
- words, images and paths that are absent, on another page, or out of place, with the first of them and the median distance;
- a movement that at least 80% of those out of place share within 1 pt: a shift, or a scale with the shift of the origin.

Classes describe; they do not decide any verdict. `--cause TEXT` picks the files of a class, `--ids` prints ids for `run --list`.

## What to score

| Option | Meaning |
|---|---|
| `--set dev` / `--set holdout` | LibreOffice's test files, split by a hash of the path. The data directory is `--data`, `$OFFICE_SCORE_DATA`, `out/score-data`, or a parent of the worktree that holds `ref/dev.json` |
| `--src-dir DIR --ref-dir DIR` | Any Office files with PDFs of the same name (`a.pdf`, `a.docx.pdf` or `a-docx.pdf`), such as those that Office exports |
| `--candidate soffice` | Scores LibreOffice itself |
| `--pdf-dir DIR` | Scores PDFs made elsewhere, `ID.pdf`, with an optional report `ID.json` |
| `--id X`, `--list FILE`, `--ext`, `--sample N` | Part of a set. `FILE` has one id a line, `-` is the standard input |
| `--baseline RUN` | A run of LibreOffice against the same references. Item 6 has no verdict without it, nor when files are missing from it. `--baseline soffice` makes the run on the spot and keeps it in memory, which is how a private set gets a verdict |
| `--no-png` | Skips the second conversion, to PNG |
| `--speed RUN` | Takes items 8 and 9 from a run of the `speed` command |

**The LibreOffice references are not the correct result.** PDFs that Office exported are
in the pairs of `docs/truth.md`, for `--src-dir`; they are fewer, but right. Where
LibreOffice differs from Office, a correct converter loses points. They were made with the settings of the United States, so the program is
run with `--locale en-US` on both sets, while with `--src-dir` numbers and dates look as the workbook's author had them, as in PDFs of Excel. LibreOffice also draws tracked changes, while
`SCOPE.md` wants them accepted, in the references as well. `python3 tools/score/accept_changes.py --set SET` lets LibreOffice accept them
and exports those files again to `ref/SET-accepted`, which goes before `ref/SET`. Files without such a reference are marked
`(tracked changes)`, and text that is gone is not held against them.

`stable` converts every file of both sets to PDF and PNG and compares nothing. It lists the files of the development set that
crash, hang or take more than 1 GB, and only counts those of the holdout set.

**The holdout set is private.** Only aggregate numbers are printed or stored; there are no ids, names, PDFs or montages.
The same goes for any selection that contains a holdout file, for `--private`, and for a `--src-dir` with a
file called `PRIVATE` in it. At least 20 files per format are needed. This keeps honest users from looking by
accident; it is no protection against someone who opens the files directly.

## How each item is measured

The denominator is every file of the format. A file without output fails every item. Two exceptions are counted
in the table: files that are not Office Open XML at all (ODF, RTF or encrypted files with an Office extension), and
files so damaged that they have no reference, that the scorer cannot read them and that the program refuses, only have
to be refused without a crash; and items 3 to 6 leave out files that have no reference PDF.

| # | Measure |
|---|---|
| 1 | A crash is a signal, a trap (status 101), no output with status 0, or status 1 without an error in the report. More than 60 s or 1 GB of resident memory also fails |
| 2 | The report is there, clean, and believed. See below |
| 3 | Number of pages |
| 4 | Characters are grouped into lines by geometry, both texts are aligned, and F1 is taken over the line ends. A gap of 1.5 em ends a line, as between cells; gaps near that width count neither way. Text counts only where it is shown |
| 5 | Elements are words (or every tenth character in text without spaces), images, and visible paths of at least 6 pt. A word agrees when its origin is on the same page within 2 pt in x and y, it is shown, and its size is within 20%. A shape agrees when an object with the same four edges exists and shows something there, or when its outline and most of its area look the same, since programs cut drawings into objects differently |
| 6 | See below |
| 7 | The visible text is read from the XML. At least 98% of it must be in the PDF, at most 1% of the characters may lack a Unicode value, and at most 20% of the letters may be ones that occur nowhere in the source or the reference. The last check is left out for files with metafiles, whose text the scorer does not read. Text that the reference does not show either is not required, and in XLSX the first four characters of a string are enough where the reference cuts the string as well. Formatted numbers are taken from the reference: at least 90% of them, up to the number of cells with numbers, must be there. Excel shows at most 11 characters of a number without a format, so decimals may be rounded to four places or more |
| 8, 9 | Wall time, alone on the machine, best of `--repeat`. A file without output counts with the whole time limit. Without a measured baseline, the times in `SCOPE.md` are used |
| 10 | Peak resident memory of the process. Memory-mapped fonts count |

### Shown text

Both PDFs are drawn a second time with all text made invisible. A character whose place does not change is not shown,
whether it is invisible, transparent, clipped, covered, or of the colour of its background. Such text in the output counts
as missing if the reference shows it; such text in the reference is not asked for. This looks at the 24 pages of the page
image difference; on further pages all text counts as shown.

### When a clean report is not believed

A warning of level `Info` counts in full unless `features.json` lists its kind under `information`. A clean report fails item 2 when

- a feature outside v1 that `source.py` finds in the package has none of its warning kinds in `features.json`;
- 10% of the source text, 20% of the reference text (without tracked changes) or 10% of the formatted numbers are gone. Text that stands elsewhere
  on the pages is not gone, nor are messages that LibreOffice shows in place of content: `Err:508`, `#NAME?`, `###`, and the text for programs without
  the new kinds of charts;
- a page is blank or absent that has content in the reference, unless all it has is text that stands on another page, or
  the output has the page count that Word itself stored in the file, the reference has more, and no text of the source is gone;
- pictures are gone: solid areas or whole regions of the reference are paper in the output, and the output has fewer such
  pixels in total, so that they did not just move. Text is left out of this. A chart that is much smaller than it should be can
  be reported too;
- a font is not embedded: the page looks right only on machines that have it;
- the PNG output is absent, short of pages, or more than 0.2 away from the PDF of the same program on one of three pages.

What the reference has on the first slide of a presentation is no loss when PowerPoint does not draw it: where PowerPoint wrote the
file last and saved a picture of that slide, the picture decides if the output looks like it (difference up to 0.12) and the
reference is more than 1.5 times as far away.

### Page image difference

Both pages are drawn at 96 dpi and smoothed with a 3 x 3 box. A pixel differs by its distance from the range of values
around the same place in the other page, so shifts of about one pixel cost next to nothing. The page is cut into 16-pixel tiles.
*Fine* is the share of differing content per tile, averaged over the tiles with content; *coarse* compares mean
colours. The difference is 0.6 fine + 0.4 coarse, and a page that one side lacks counts 1. A file's value is the mean over
its pages; beyond 24 pages, 24 evenly spread ones are taken.

For orientation, on 40 reference pages moved against themselves: 0.5 pt gives a median of 0.012, 1.5 pt 0.20, 5 pt 0.41.

*Blank page*: the reference has content, the output has none. *Missing region*: at least 6 connected tiles with content in
the reference and nothing near them in the output. A box of another colour can be reported as one. "Clearly worse" in item 6 means 0.05 or
more above the baseline.

## Features and warnings

`features.json` says which features outside v1 each program draws. Set a value to `true` only in the change that draws the
feature. The other measures still see what the page looks like, so a false claim shows up in items 5 to 7.

## Known limits

- Speed in a `run` is taken with several processes at once and gives no verdict.
- Text drawn as outlines counts as missing. Warped text is exempt.
- A picture that is dropped where another object lies beneath it is seen by the page image difference only.
- Added objects lower item 6 and, if they are text, item 4. Item 5 does not see them.
- The program is given the real path of the source, so one that looks for the references there could cheat.
- Vertical text is recognised by the position of the characters, from three characters up.
- Right-to-left text is compared by its characters only, not their order.
