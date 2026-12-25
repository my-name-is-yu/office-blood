# office-blood

PPTX / XLSX / DOCX to PDF / PNG, written entirely in Blood 0.0.22. Scope and acceptance: `SCOPE.md`.
Module boundaries and rules: `ARCHITECTURE.md`. Read both before changing code.

- `blood guide`, `blood guide std`, `blood guide language`, `blood guide traps` for the language.
- Before committing: `blood check`, `blood test`, `blood lint`.
- After changing output: `python3 -I tools/score/score.py run`, and `compare` against the run before. See `tools/score/README.md`.
- Everything in this repository is in English: documents, code, identifiers, comments, test names, messages and commits. Text in other languages appears only as data, such as font names, Unicode tables and sample text in tests.

## Blood, as met here

- Names are written in full: `office.base.Rect`. Where the type is known, `.{ x: 1.0 }` and `.Solid(c)` do.
- A test title is a name in its namespace too: write a sentence, and no `Name.` at its start.
- `priv` on a `T.method` or on a type hides it from the other files of the module. Leave it bare to share it there.
- A cursor for `for` must hold `view Owner`, not a `[T]` slice, or the loop is refused (`cannot_mutate_immutable_borrow`).
- No source file may be called `package.blood`.
- `s[a..b]` of a `str` has type `str`: own it with `.clone()`. A `view str` is owned with `.to_owned()`.
- `font.Db` is linear: tests end with `db.close()`. Code that needs `std.tasks.Tasks` is tested inside
  `provide { std.tasks.PoolTasks } { .. }`.

- `blood-lint.json` allows the lints that are a matter of taste, or that only the Blood packages this one uses would have
  to fix. Keep `blood lint` without findings; `blood lint --dead` lists code of this package that nothing uses (lines with `office.`).

## Looking at output

- `out/foundation OUT` (built from `office.tools.foundation.main`) sets a page of styled Japanese and English text.
  `python3 -I tools/check_foundation.py out/foundation` compares its PDF, drawn by PDFium, with its PNG, and searches the
  PDF for its text. Run it after a change to `font`, `text`, `scene`, `pdf` or `raster`.

- `blood run office.tools.showcase.main -- OUT.pdf` draws every feature of the display list as a PDF and, by the
  rasteriser, as PNG files beside it. Extend it when the display list grows.
- `office.tools.emf_scan.main` draws metafiles one on a page, and lists their warnings.
- `python3 -I tools/check_scene.py out/scene_draw WORK_DIR` draws random scenes with `office.tools.scene_draw.main` and
  compares the PNG and the PDF with cairo and with the definitions in `scene/page.blood`. Run it after a change to
  `pdf` or `raster`, with a few hundred scenes and another `--seed`.

- `python3 -I tools/samples/check.py` converts eight ordinary files kept in the repository and compares pages, warnings and the place of
  every line with `tools/samples/expected.json`. After a change that is meant to move them, look at the pages and run it with `--write`.
- `tools/font_advances.py` learns the widths and the kerning of fonts that are not here from PDFs that Office exported (`font/advances_data.blood`), and `check` compares
  the tables with documents that were left out. Its records are not kept in the repository: `write` replaces the tables, so give it all records, old and new.

## Speed and memory

- `tools/score/score.py speed` compares with LibreOffice on ordinary files. `tools/make_large.py` makes large ones, where work that grows with the square of
  the content shows, and times them. Run it after a change to a loop over paragraphs, rows, cells or shapes.

## Hostile input

- `out/fuzz` (built with `--release` from `office.tools.fuzz.main`) damages real packages, XML parts, pictures, metafiles and
  fonts, makes metafiles up, and gives them to the readers and writers. `python3 -I tools/fuzz.py TARGET LIST FIRST COUNT`
  runs it, starts it again after a trap, and lists traps, hangs, slow cases and large ones. Run it after a change to a reader.
- A few bytes of a file can stand for any number of points, pixels or characters. Whatever a file can repeat needs a
  bound on its memory as well as `check_time`.
- The `document` target works on whole files: it keeps their XML well formed most of the time and borrows elements from the other files of
  the list, so give it a list of one format, and tens of thousands of cases.
- `python3 -I tools/hostile/run.py out/office-blood WORK_DIR` converts files made by hand, each with one way of asking for endless work, such
  as notes higher than a page or formulas over whole sheets. Add a case for every new kind of content. With `--slow 5` it also lists what
  takes long: time that grows with the square of the content shows there first.
- `tools/check_images.py` (picture formats, with Pillow) and `tools/check_shapes.py` (preset shapes, with a second
  evaluation of their definitions) work the same way.
