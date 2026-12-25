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

- `sw/source/filter/ww8/wrtww8.cxx`: Word's kinsoku sets for Japanese, Chinese and Korean
- `i18npool/source/localedata/data/{ja_JP,zh_CN,zh_TW,ko_KR}.xml`: forbidden and hanging characters
- `i18npool/source/breakiterator/breakiterator_cjk.cxx`: Hangul words, hanging punctuation
- `sw/source/core/text/{guess,porlay,itrform2}.cxx`: spaces at line ends, compression of punctuation, space between scripts

## dml colours, fills and themes

- `oox/source/drawingml/color.cxx`: names and order of colour transforms. Its arithmetic for tint and shade is not used
- `oox/source/drawingml/fillproperties.cxx`: defaults of gradients and picture fills
- `oox/source/drawingml/effectproperties.cxx`: shadow direction and size
