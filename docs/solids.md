# Solid shapes

How `dml/solid*.blood` draws `a:scene3d` and `a:sp3d`, and how that was found. The evidence is the slide pictures that PowerPoint
saved in LibreOffice's test files `Scene3d_*.pptx`, `n593612.pptx` and `bnc862510_5.pptx`: 256 pixels wide, with even faces whose
colours are right to one or two levels. Three faces measured there are in `solid_tests.blood`.

## Light

The colour of a face is, in plain sRGB and for red, green and blue alike,

    colour * (ambient + sum(lamp * max(0, n.l))) * diffuse + sum(lamp * shine * max(0, r.e) ^ power)

with the lamps of the rig and the material as [MS-OI29500] lists them (taken from LibreOffice's copy). A lamp `(Lx, Ly, Lz)` of that
list sends its rays along `(-Ly, -Lx, Lz)`, with x to the right, y down and z towards the reader. The rig is turned by `a:rot`, first by `rev`, then `lat`,
then `lon`, or else by `dir`. Predicted and measured colours of 17 faces under three rigs differ by 7 levels at most, mostly by 2.

- The rig stands still beside the shape, whatever the camera does. The old cameras (`legacy...`) turn it by their `rev` only.
- `e` points along the lines of sight. Oblique cameras look along their slant and not straight down.
- `dkEdge` darkens what is seen at a slant: measured 0.66 at 65 degrees and 0.83 at 45.
- The rig `soft` lights by half of the slant plus one half. That rests on a remark in LibreOffice's source.

## Shape

- The camera turns the shape by `lon`, `lat` and `rev`, in this order, about the middle of its front. Then comes the projection, and after it the turn of the shape itself (`xfrm`). Old cameras turn the shape first.
- Oblique cameras shift the depth by 30% of it, old ones by 50%, towards the side in their name.
- Sides take `extrusionClr`, else the colour of the line, else the colour of the front at its edge.
- A bevel lies inside the outline and rises towards the reader.

## Not known

- The outlines of the bevels other than `circle`, `angle` and `relaxedInset`: drawn round, with the warning `Shape3d`.
- Transparent materials, wireframes, contours and back bevels seen from the side: roughly drawn, with the same warning.
- The size of what cameras with perspective show rests on LibreOffice's measurements.
- What the sides of a picture with clear parts are: those of its frame here, with the same warning.
