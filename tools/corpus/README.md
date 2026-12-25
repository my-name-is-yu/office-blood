# Synthetic business files

    python3 -I tools/corpus/make.py --references
    python3 -I tools/score/score.py run --src-dir out/corpus --ref-dir out/corpus-ref --name corpus

This writes 30 files per format, about two thirds of them in Japanese and the rest in English, to `out/corpus`, which is not under version control.

**These files are synthetic.** Python libraries and raw XML made them, not Office, and every name and figure is invented.
They stand in for the real documents of the development and scoring sets in `SCOPE.md` until those exist. They contain
the features that business documents are expected to use, but they cannot show how often those occur, nor the
irregularities of files that people edited for years. A good score here is no acceptance. `--references` uses LibreOffice; export the files
from Office for references that are right.

| Format | Documents | What they exercise |
|---|---|---|
| PPTX | Proposals, sales reports, company profiles, comparisons, plans, training, KPI pages, greetings | Master and layout inheritance, 16:9 and 4:3, theme colours and fonts, autofit, tables with merged and vertical cells, connectors, gradients, shadows, groups, cropped pictures, vertical text, links; bar, line, area, pie, doughnut, scatter and combo charts |
| XLSX | Invoices, estimates, schedules, stock lists, sales reports, assignment tables, timesheets, budgets, expense claims | Merged cells, vertical headings, diagonal borders, number formats with Japanese text, saved formula results, conditional formats (rules, bars, scales, icons), tables, print areas, print titles, page breaks, fit to page, headers and footers, hidden rows and sheets, pictures, charts with a second axis |
| DOCX | Contracts, minutes, reports, letters, specifications, newsletters, forms, manuals, CVs | Multi-level numbering, table of contents, captions, footnotes, headers with page numbers, first page without header, landscape sections, columns, floating text boxes in front of and behind text, wrapped pictures, vertical cells, stamps, document grid, charts |

Parts that the libraries leave out but Office always writes are added: results of formulas, and the values inside charts.
The same code gives the same files, apart from differences between versions of the libraries.
