# Sources

LibreOffice files consulted, by module.

## dml geometry

- `oox/source/drawingml/customshapes/presetShapeDefinitions.xml` and `oox/source/export/presetTextWarpDefinitions.xml`:
  compiled into `dml/presets.blood` by `tools/make_presets.py`
- `svx/source/customshapes/EnhancedCustomShape2d.cxx`: `arcTo` angles and limits, shading of path fill modes
- `oox/source/drawingml/customshapegeometry.cxx`: guide names and formula parsing
- `oox/source/drawingml/lineproperties.cxx`: sizes and shapes of line ends, preset dashes
- `svx/source/customshapes/EnhancedCustomShapeFontWork.cxx`: how text is fitted to warp lines

## opc

- `oox/source/vml/vmlinputstream.cxx`: what Office's VML needs before an XML parser takes it

## text

- Hyphenation patterns (`text/hyphens_data.blood`): `hyph-utf8/tex/generic/hyph-utf8/patterns/tex/hyph-*.tex` of https://github.com/hyphenation/tex-hyphen
  for twelve languages, and `ru_RU/hyph_ru_RU.dic` of https://github.com/LibreOffice/dictionaries (BSD licence), turned into a table by
  `tools/gen_hyphens.py`. The others are under the MIT licence, a BSD licence (Portuguese) or one that asks for
  no more than its notice (American English); their headers with authors and licences are in the comments of the file
- `sw/source/filter/ww8/wrtww8.cxx`: Word's kinsoku sets for Japanese, Chinese and Korean
- `i18npool/source/localedata/data/{ja_JP,zh_CN,zh_TW,ko_KR}.xml`: forbidden and hanging characters
- `i18npool/source/breakiterator/breakiterator_cjk.cxx`: Hangul words, hanging punctuation
- `sw/source/core/text/{guess,porlay,itrform2}.cxx`: spaces at line ends, compression of punctuation, space between scripts

## dml colours, fills and themes

- `oox/source/drawingml/color.cxx`: names and order of colour transforms. Its arithmetic for tint and shade is not used
- `oox/source/drawingml/fillproperties.cxx`: defaults of gradients and picture fills
- `oox/source/drawingml/effectproperties.cxx`: shadow direction and size

## font

- `officecfg/registry/data/org/openoffice/VCL.xcu` and `unotools/source/misc/fontdefs.cxx`: stand-ins for missing
  families and English names of localised ones, compiled into `font/substitutes_data.blood` by `tools/gen_font_data.py`
- `unotools/source/misc/fontcvt.cxx`: codes of Symbol, Wingdings and similar fonts in OpenSymbol, compiled into
  `font/symbols_data.blood` by the same script
- Widths and kerning of characters in fonts that are not here (`font/advances_data.blood`): the `/W` and `/Widths` arrays and the gaps in the
  text of some 5,000 public PDFs that Microsoft Office exported, never the font programs in them, read by `tools/font_advances.py`; the same for the characters of Cambria Math (`math/cambria_data.blood`), read by `tools/math_advances.py`
- Widths of characters in fonts that are not here (`font/advances_data.blood`): the `/W` and `/Widths` arrays of some 400 public PDFs that Microsoft
  Office exported, read by `tools/font_advances.py`; the measures of Cambria Math (`math/cambria_data.blood`: advances, boxes of the ink,
  sizes of brackets; and the distances in `font/math.blood`) from the parts of the font that such PDFs embed, read by `tools/math_advances.py`
- `vcl/source/font/fontmetric.cxx`: which of the line metrics in a font to trust

## pdf

- `drawinglayer/source/primitive2d/{GlowSoftEgdeShadowTools,glowprimitive2d,softedgeprimitive2d}.cxx`: how fine the masks
  of shadows, glows and soft edges have to be

## emf

- `emfio/source/reader/emfreader.cxx`, `mtftools.cxx`, `wmfreader.cxx`: mapping modes, when EMF+ replaces EMF records,
  metafiles hidden in WMF comments, headers that writers get wrong
- `drawinglayer/source/tools/emfphelperdata.cxx` and the `emfp*.cxx` files beside it: layouts of EMF+ objects, line caps,
  text placement, sources of images

## docx reader

- `i18npool/source/defaultnumberingprovider/defaultnumberingprovider.cxx`: letters of the Arabic, Hebrew, Thai, Russian and Hindi number formats
- `sw/source/core/layout/{flowfrm,calcmove}.cxx`: space between paragraphs across page breaks and cells
- `sw/source/core/text/{porlay,txttab}.cxx`: heights of lines with blanks, default tab stops
- `sw/source/writerfilter/dmapper/{DomainMapper_Impl,DomainMapper,DomainMapperTableHandler,TableManager,TDefTableHandler,SettingsTable}.cxx`: frames, table indents, compatibility settings
- `sw/source/writerfilter/dmapper/GraphicImport.cxx`: distances and wrap polygons of anchored objects
- `sw/source/core/layout/{tabfrm,fly,flycnt}.cxx`: row heights with margins and lines, which floating tables are cut
- `sw/source/core/objectpositioning/anchoredobjectposition.cxx`: objects at the edges of the page and in cells
- `oox/source/vml/vmlformatting.cxx`: units, gradients and washed out pictures
- `sw/qa/extras/{ooxmlexport,ooxmlimport,layout}`, `sw/qa/core/layout` and `sw/qa/writerfilter`: what Word does with their test documents
- `sw/source/writerfilter/dmapper/ConversionHelper.cxx`: names of number formats
- `sw/source/writerfilter/dmapper/{DomainMapperTableManager,GraphicHelpers}.cxx`: what a table look without all flags says, and the order of objects of VML and DrawingML

## dml tables

- `oox/source/drawingml/table/predefined-table-styles.cxx`: ids of the built-in table styles. Their looks follow the definitions
  that PowerPoint writes into its files
- `oox/source/drawingml/table/{tablecell,tableproperties}.cxx`: order of the parts of a style, merged cells

## numfmt

- `include/svl/zformat.hxx`, `svl/source/numbers/zformat.cxx`: which section takes a number and when its sign is dropped
- `sc/source/filter/oox/numberformatsbuffer.cxx`: built-in formats of East Asian Excel
- `i18npool/source/localedata/data/*.xml`: names of months and weekdays, compiled into `numfmt/names_data.blood` by
  `tools/gen_numfmt_names.py`

## math

Written from the OpenType `MATH` specification, the rules of TeX and ECMA-376. No LibreOffice file was used.

## chart

- `chart2/source/view/axes/ScaleAutomatism.cxx`: limits and steps of value axes, as Excel picks them
- `chart2/source/view/axes/{VCartesianAxis,VAxisProperties,Tickmarks}.cxx`: sizes of ticks, when labels break, turn or are left out
- `chart2/source/view/main/{ChartView,VTitle,VLegend,ShapeFactory}.cxx`: margins and order of titles, legend and plot area
- `chart2/source/view/charttypes/{BarChart,PieChart,VSeriesPlotter}.cxx`: places and widths of data labels
- `oox/source/drawingml/chart/objectformatter.cxx`: automatic colours, lines and text of the 48 chart styles
- `oox/source/drawingml/chart/{seriesconverter,typegroupconverter,axisconverter}.cxx`: what missing elements mean

## dml text and shapes, pptx

- `oox/source/drawingml/{textparagraph,textparagraphproperties,textparagraphpropertiescontext,textcharacterproperties,textrun,textfield}.cxx`: order of inheritance, bullets, links, fields
- `oox/inc/drawingml/textspacing.hxx`: spacing in per cent counts in type sizes
- `oox/source/ppt/{pptshape,pptshapecontext}.cxx`: which placeholder a shape follows, and even line heights
- `editeng/source/editeng/{impedit2,impedit3}.cxx`: height and baseline of lines with proportional and exact spacing, steps of shrinking text
- `svx/source/svdraw/svdotext.cxx`: when saved scales of shrunk text hold

## dml diagrams

- `oox/source/drawingml/diagram/{datamodel_oox,layoutatomvisitors,layoutnodecontext}.cxx`: what the parts of a data model and
  of a layout definition refer to. The layout itself follows ECMA-376 and the drawings that PowerPoint saves beside its diagrams;
  `tools/check_diagrams.py` compares the two

## xlsx styles, formats and sparklines

- `sc/source/filter/oox/stylesbuffer.cxx`: which colour a solid fill of a differential format has, and on which side turned text without an alignment stands
- `sc/source/filter/oox/condformatbuffer.cxx`: the cell that formulas of conditional formats are relative to
- `sc/source/core/data/defaulttablestyles.inc`: the built-in table styles, compiled into `xlsx/table_styles_data.blood` by
  `tools/gen_table_styles.py`
- `presetTableStyles.xml` of ECMA-376, as Apache POI 5.2.5 ships it (Apache licence 2.0): the built-in pivot styles, compiled into
  `xlsx/pivot_styles_data.blood` by `tools/gen_pivot_styles.py`
- `sc/source/ui/inc/SparklineRenderer.hxx`: which mark a point of a sparkline gets when several fit

## xlsx page layout

- `sc/source/filter/oox/{pagesettings,unitconverter,worksheethelper,worksheetfragment,sheetdatacontext}.cxx`: digit widths,
  page setup defaults, row heights of files from Excel
- `sc/source/ui/view/printfun.cxx`: how the scale for a number of pages is found. Which blank pages are printed follows Microsoft's article 277601 instead
- `sc/source/core/data/{patattr,table1}.cxx`: which formats of empty cells count for the range that is printed
- `filter/source/msfilter/util.cxx`: paper sizes by number, compiled into `xlsx/page_setup.blood`
- `test/fixtures/office-truth/2026-12-03-364-excel-row-pitch.tsv` of [ibis-office](https://github.com/ibisjp/ibis-office) (AGPL-3.0): heights of printed rows that its
  authors measured in PDFs of Excel, checked against the pairs of `docs/truth.md`. Only these numbers were used, no code

## Embedded fonts

- `src/lzcomp/{ahuff,lzcomp,liblzcomp}.c`, `src/ctf/parseCTF.c` and `src/triplet_encodings.c` of
  [libeot](https://github.com/umanwizard/libeot) (MPL-2.0): the MicroType Express format of fonts in presentations

## Solid shapes (`a:scene3d`, `a:sp3d`)

- `oox/source/drawingml/scene3dhelper.cxx` and the comments of `oox/qa/unit/testscene3d.cxx` of LibreOffice (MPL-2.0): the
  preset cameras as measured in Office, and the light rigs and materials of [MS-OI29500] that it copies
