# Architecture

    zip/xml -> opc -> {pptx,xlsx,docx} read -> layout -> scene.Document -> pdf | raster+png
                            \-> dml (shapes, charts, emf) -^      ^
                                 font + text (shared) ------------/

One Blood package, `office`. One directory per module; the namespace is `office.<dir>`.
A module may use only modules listed before it (plus the Blood packages `zip xml image color`), with three exceptions: `pdf` takes the
masks of effects from `raster`, `emf` the pattern and line helpers of `dml`, and `svg` its colour names.

| Module | Owns |
|---|---|
| `base` | `Point Rect Matrix Color Path` geometry in points (f64, y down), `Error`, `Warnings` (typed kind + location, deduplicated), unit conversion (EMU, twip, half-point, px) |
| `scene` | The display list. Pages of ops: fill path, stroke path (dash, cap, join, arrow heads already expanded), glyph run, image, clip push/pop, layer push/pop (group alpha, soft shadow), link. Paint: solid, linear, radial/rect gradient, pattern/tile. Immutable once built. No format knowledge |
| `font` | SFNT/TTC parsing, cmap 4/12/14, hmtx/vmtx, glyf (composite) and CFF/CFF2 outlines, kern/GPOS pairs, GSUB (liga, calt basics, vert), OS/2 metrics, colour bitmaps for emoji (CBDT), font database (scan dirs, family/weight/style match, metric-compatible substitution table, per-character fallback), known advances of fonts that are not here, subsetting |
| `text` | Itemisation, shaping, UAX#14 line breaking adapted to Word with Japanese kinsoku, UAX#9 bidi, justification, vertical text. Gives measured clusters; owns no paragraph semantics or tab stops |
| `pdf` | Scene to PDF 1.7: compressed streams, Type0 fonts with subsets and ToUnicode, images (JPEG passthrough, SMask), shadings, transparency, links, metadata |
| `raster` | Scene page to RGBA at a DPI, then PNG |
| `opc` | ZIP container with limits, content types, relationships, a compact read-only XML tree with resolved namespaces, `mc:AlternateContent` choice |
| `math` | Office Math (`m:oMath`) and the formulas of `EQ` fields to a measured box that draws itself; the caller's `MathHost` reads run properties |
| `emf` | `render`: EMF, EMF+ and WMF pictures (also compressed) to a scene page. It takes the pattern and line helpers of `dml` |
| `svg` | SVG pictures to a scene page: shapes, text, bitmaps, gradients, clips and style sheets; `is_plain` tells whether anything is left out. It takes the colour names of `dml` |
| `dml` | DrawingML shared by all formats: theme, colours and transforms, fills, lines, effects, preset and custom geometry, text body, tables, pictures, groups, diagrams, solid shapes (`solid*.blood`, see `docs/solids.md`), ink |
| `numfmt` | Excel number formats: a format code, a number and a context to text with colour, fill characters and spaces of a given width. Dates of both systems. Used by `chart`, `formula` and `xlsx` |
| `chart` | Chart parts to scene ops |
| `formula` | Formulas: parser and evaluator over a `Source` of cells, names and tables. Conditional formats need it, and cells saved without a value |
| `pptx` `xlsx` `docx` | Reading and layout for one format |
| `cli` | `office-blood [options] IN OUT.pdf|OUT.png`, or `--batch DIR IN...`; `office-blood --help` lists the options |

## Rules

- No C libraries, no FFI, no subprocesses. Pure Blood.
- Never trap on input. Malformed or unknown input gives an `Error` or a warning. Bound recursion, loops and allocation. Limits are in `SCOPE.md`.
- Anything not drawn, or drawn approximately, adds a warning. Silence means "drawn as intended".
- Correctness target is Microsoft Office. Where the spec is silent, read the LibreOffice source for the behaviour, and record the source file in `SOURCES.md`.
- Never special-case a file name, a hash, or the text of a test file.
- Tests live beside code as `<dir>/<name>_tests.blood`. Fixtures are made by scripts in `tools/`, never copied from LibreOffice's test files.
- Names must be unique in a namespace even when private: prefix private helpers with the file stem.
- Doc comments say what a function returns and its limits. No comments narrating the work.

## Contracts

The doc comments in the source are the full contract; `blood map --sig DIR` prints the signatures. The shape of it:

    data -> opc.Package.open -> pptx|xlsx|docx.convert(package, main, mut fonts, options, mut warnings)
         -> scene.Document -> pdf.write(document, fonts, options, mut warnings)            -> bytes
                           -> raster.render(document, page, fonts, dpi, options, mut warnings) -> image.Image

`cli.convert(data, mut fonts, options, mut warnings)` does the first line for any format, told apart by content type.

**Ownership and threads**

- `font.Db` is filled first (`scan`, then `add` for fonts inside the document) and only read afterwards. Layout and
  writers take it as a plain read borrow and need no `Fs`. Font files are memory maps, which makes `Db` linear: the
  one owner (`cli.main`, or a test) calls `close`. `Face` is a view built on demand by `db.face(id)`; do not store it.
- `scene.Page` is immutable, stands alone and refers to nothing but `ImageId` and `FontId`. Writers may map over
  `document.pages` with `std.tasks.par_map_dynamic`. Give each task its own `Warnings` and `merge` them in page order,
  so that output does not depend on the number of threads.
- Layout owns one `scene.ImageStore` (it becomes `Document.images`) and any number of `scene.PageBuilder`s. The two
  are separate values, so a function can take both as `mut`.
- Keep one `text.Shaper` per thread: it remembers shaped words.
- Reuse scratch buffers: `Path.clear`, `text.Shaped`, `Vec<Glyph>`. `PageBuilder` copies out of what it is given.
- Content that comes back on many pages (masters, headers, metafiles) is built once as a `Page` and drawn with
  `PageBuilder.append` under the current transform. The same call puts layers built in another order on top of each other.

**Conventions**

- Points, x right, y down, everywhere but inside `font`, which counts in parts of the font size with y up.
  `Matrix.concat(outer, inner)` applies `inner` first. Positive angles turn clockwise on the page.
- `PageBuilder` applies the transform when a call is made; the finished page holds page coordinates only. Shadow
  offsets, blur and glow in a `Layer` are page points and are not transformed.
- Paints from `add_gradient`, `add_tile` and `add_pattern` belong to that one builder.
- Arrow heads, compound lines, underlines, highlights and borders are ordinary fills and strokes made by the caller.
- Colours are straight sRGB with alpha. Theme colours and their transforms are resolved in `dml`.
- `opc` names elements and attributes by the usual prefix (`a:ln`, `w:val`, `r:id`; `x:` for spreadsheets), whatever
  the file declares, and picks the `mc:AlternateContent` branch while parsing. Lookups on a missing node find nothing,
  so chains need no checks. Large sheets go through `opc.Reader`, not `Tree`.
- `Package.recovered` marks a ZIP file that had to be repaired. `Package.tree` fails on broken XML;
  `tree_or_empty` warns and gives what stands before the error.
- DrawingML looks: `dml.Theme.load` once per theme part, `theme.palette(map)` once per master or document, then
  `Look.from_style` and `Look.apply` for each shape. `Fill.paint` and `Effects.layer` need the box; pictures go through
  `PictureFill.draw`, with ids looked up in the theme part when `from_theme`. Word and Excel tints are not the
  DrawingML ones: use `word_tint`, `word_shade` and `excel_tint`.
- DrawingML objects: make one `dml.DrawingPart` for each part (a slide, its layout, a sheet's drawing; read-only) and one
  `dml.DrawingKit` for the conversion (images, warnings, shaped words). `dml.draw_tree` draws a shape tree and
  `dml.draw_object` one object, at its own place or at the one given. What a format adds (placeholder inheritance, graphic
  frames, WordprocessingML text) comes from its `impl dml.DrawingHost`; link targets inside the document go into `DrawingKit.places`. `dml.layout_text` sets a DrawingML text body
  anywhere else, such as in table cells and chart titles; `DrawingKit.lines` says by which rule lines are high: a `TextStyle` lists where inherited properties come from, the
  weakest first, and a `TextFrame` holds what `a:bodyPr` says.
- Line heights come from `font.Match.line`, the metrics of the font that was asked for, and not from the face used.
- A run of Latin text asks `font.Db.find_latin`, East Asian text `find`: they differ only for a missing font. What
  `Match` says about the family holds for the stand-in: `line`, `width_scale` for its advances, and
  `Match.character` to turn the codes of a missing symbol font into characters of the stand-in. `Face.substitute_with`
  takes a cache that belongs to one document and thread.
- `text.RunStyle.new` does these lookups for a run and warns about missing families. `Shaper.shape` applies `width_scale`
  and `Match.character` by itself. Highlights, underlines and strike-throughs are `Shaped.draw_highlights` before
  `Shaped.draw` and `Shaped.draw_lines` after it.
- `base.Error` ends a conversion; anything less is `Warnings`. `Warnings.set_location(part)` first, then `add` or
  `add_in(kind, place, detail)`. `Info` entries do not count against a clean conversion: a substituted font is one.
- `convert` of each format works on one thread; `pdf.write` and `raster.render_pngs` spread their pages over the pool of `std.tasks.Tasks`.
- Loops that the input controls call `options.limits.check_time()` about once per page, row or thousand steps, and
  recursion passes a depth to `check_depth`.
  `check_time` also fails when the conversion has taken more than 1 GB of memory; after a step that alone can take hundreds
  of megabytes, call `check_memory`. XML parts of more than 150 MB make no tree, and of more than 400 MB no `Reader`.

## DOCX

    read_model(package, main, mut fonts, options, mut warnings) -> (Model, Media)
    lay_out(package, model, media, fonts, options, mut warnings) -> scene.Document

`docx/model.blood` is the border between the two halves. The reader resolves everything that does not depend on where a line or
a page ends: styles with table styles and their conditional formats, toggle properties, theme fonts and colours, numbering
labels, fields other than those of `PageField`, content controls, tracked changes, which headers a section inherits, and the
positions of VML and DrawingML objects in the same `Drawing`. The layout never opens the package. It owns page fields, note
numbers, conflicts between the borders of neighbours, column widths and everything with a place.

- `ParaProps` and `RunProps` are interned: equal ones share an entry as far as that is cheap.
- A drawing is a list of parts. `Art` is drawn by `Media.draw_art` when the layout knows its size; `Text` has blocks of its own.
  A group becomes its parts, each with a matrix.
- `number_text` writes page numbers, labels and note marks alike.
- `w:altChunk` parts are turned into the elements of a document and read by the same reader (`docx/chunk.blood`).

## XLSX

Excel lays pages out for a printer of 600 dots per inch, not by the pixels that the file counts in. `Measures` (`xlsx/measures.blood`) knows both: what
the screen of the author made of widths and heights, and what the printer makes of them. `Grid` is in points of the page before scaling, cut to
whole dots at the scale of the sheet, so a new scale needs a new grid. What the rules rest on is in `docs/truth.md`.

## Effect masks

Blurred shadows, glows and soft edges are rasterised in one place, `raster`, so that PDF and PNG agree. `raster` exposes a function that takes a page, an op range, an effect and a scale in pixels per point, and returns the alpha mask (width, height, bytes) with the page rectangle it covers. The mask size is bounded. `pdf` embeds that mask as an image, so `pdf` may use `raster`.
