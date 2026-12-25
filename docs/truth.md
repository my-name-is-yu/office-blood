# What Office itself saved

`tools/truth` compares our output, and LibreOffice's, with values that Microsoft Office computed and left in its files.
It stands in for Office PDFs, which do not exist yet.

    blood build --release -o out/office-blood
    python3 -I tools/truth/truth.py                          # every check, two conversions at once
    python3 -I tools/truth/truth.py --ext docx --id tdf1610  # some files
    python3 -I tools/truth/truth.py --saved --fails pages    # list where ours differ, from the run before

**Which files count.** Those of the development set whose properties name the Office program of the format, and which nobody
has packed again since: Office dates every entry of the package 1980-01-01 and puts `[Content_Types].xml` first. Files that
were edited by hand to reproduce a bug fail this, and their saved values with them.

**Fonts.** The real fonts are missing on this machine. Files whose fonts are all there, or have a stand-in of the same widths
(Calibri, Cambria, Arial, Times New Roman, Courier New), are counted apart. Judge by these.

## Word

| Check | What Word saved |
|---|---|
| `one page`, `pages` | `Pages` in `docProps/app.xml` |
| `page start` | `w:lastRenderedPageBreak`: the character that came first on a page. The difference is counted in lines, positive when we put more on the page before. Starts after a page break of the document itself are left out |
| `starts of all pages` | The same for a file as a whole, since one wrong start moves those after it |
| `page of a heading` | The results of `PAGEREF` fields. Weak: Word keeps them until somebody updates the fields |

- `Lines` and `Paragraphs` in `docProps/app.xml` are no layout: Word writes characters / 120 and a share of that.
- `w:lastRenderedPageBreak` also stands at the start of columns, and in every cell of a row that goes on to the next page.
  A file with as many marks as pages is left out.
