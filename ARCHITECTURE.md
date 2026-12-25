# Architecture

    zip/xml -> opc -> {pptx,xlsx,docx} read -> layout -> scene.Document -> pdf | raster+png
                            \-> dml (shapes, charts, emf) -^      ^
                                 font + text (shared) ------------/

One Blood package, `office`. One directory per module; the namespace is `office.<dir>`.
A module may use only modules listed before it (plus the Blood packages `zip xml svg image color`).

| Module | Owns |
|---|---|
| `base` | `Point Rect Matrix Color Path` geometry in points (f64, y down), `Error`, `Warnings` (typed kind + location, deduplicated), unit conversion (EMU, twip, half-point, px) |
| `scene` | The display list. Pages of ops: fill path, stroke path (dash, cap, join, arrow heads already expanded), glyph run, image, clip push/pop, layer push/pop (group alpha, soft shadow), link. Paint: solid, linear, radial/rect gradient, pattern/tile. Immutable once built. No format knowledge |
| `font` | SFNT/TTC parsing, cmap 4/12/14, hmtx/vmtx, glyf (composite) and CFF/CFF2 outlines, kern/GPOS pairs, GSUB (liga, calt basics, vert), OS/2 metrics, colour bitmaps for emoji (CBDT), font database (scan dirs, family/weight/style match, metric-compatible substitution table, per-character fallback), subsetting |
| `text` | Itemisation, shaping, UAX#14 line breaking with Japanese kinsoku, bidi hooks, justification, tab stops, vertical text. Gives measured clusters; owns no paragraph semantics |
| `pdf` | Scene to PDF 1.7: compressed streams, Type0 fonts with subsets and ToUnicode, images (JPEG passthrough, SMask), shadings, transparency, links, metadata |
| `raster` | Scene page to RGBA at a DPI, then PNG |
| `opc` | ZIP container with limits, content types, relationships, a compact read-only XML tree with resolved namespaces, `mc:AlternateContent` choice |
| `dml` | DrawingML shared by all formats: theme, colours and transforms, fills, lines, effects, preset and custom geometry, text body, tables, pictures, groups |
| `chart` | Chart parts to scene ops |
| `emf` | EMF / EMF+ / WMF to scene ops |
| `pptx` `xlsx` `docx` | Reading and layout for one format |
| `cli` | `office-blood IN OUT.pdf|OUT.png [--page N] [--dpi N] [--font-dir DIR]... [--warnings FILE.json] [--batch DIR]` |

## Rules

- No C libraries, no FFI, no subprocesses. Pure Blood.
- Never trap on input. Malformed or unknown input gives an `Error` or a warning. Bound recursion, loops and allocation. Limits are in `SCOPE.md`.
- Anything not drawn, or drawn approximately, adds a warning. Silence means "drawn as intended".
- Correctness target is Microsoft Office. Where the spec is silent, read the LibreOffice source for the behaviour, and record the source file in `SOURCES.md`.
- Never special-case a file name, a hash, or the text of a test file.
- Tests live beside code as `<dir>/<name>_tests.blood`. Fixtures are made by scripts in `tools/`, never copied from LibreOffice's test files.
- Names must be unique in a namespace even when private: prefix private helpers with the file stem.
- Doc comments say what a function returns and its limits. No comments narrating the work.
