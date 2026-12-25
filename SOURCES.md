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
