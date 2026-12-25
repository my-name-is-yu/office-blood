"""Page rasters that know where the page is empty, so that work goes only into the part that is not."""
import zlib

import numpy as np

TILE = 16               # pixels


class Raster:
    """A page of `h` x `w` pixels. `planes` holds the rows and columns `box` (r0, c0, r1, c1) of it as K x H x W 8-bit
    values, K being 1 when red, green and blue are the same everywhere. Every pixel outside has the colour `ground`.
    The box starts at multiples of `TILE` and ends at them or at the edge of the page, and nothing within a tile of its
    sides is of another colour, unless that side is the edge of the page."""
    __slots__ = ("h", "w", "ground", "box", "planes")

    def __init__(self, h, w, ground, box, planes):
        self.h, self.w, self.ground, self.box, self.planes = h, w, ground, box, planes

    @property
    def shape(self):
        return self.h, self.w

    @staticmethod
    def of(a):
        """From an H x W x 3 array, red first."""
        a = np.asarray(a)
        h, w = a.shape[:2]
        wide = np.zeros((h, w, 4), dtype=np.uint8)
        for k in range(3):
            wide[:, :, 2 - k] = a[:, :, k]
        return Raster._cut(wide.view("<u4").reshape(h, w), h, w)

    @staticmethod
    def of_bgrx(a):
        """From an H x W x 4 array with blue first, as PDFium draws it. The fourth value is not looked at."""
        h, w = a.shape[:2]
        return Raster._cut(np.ascontiguousarray(a).view("<u4").reshape(h, w) & 0xFFFFFF, h, w)

    @staticmethod
    def _cut(packed, h, w):
        corners = [int(packed[r, c]) for r in (min(3, h - 1), max(0, h - 4)) for c in (min(3, w - 1), max(0, w - 4))]
        ground = max(corners, key=corners.count)
        inked = packed != ground
        rows = np.flatnonzero(inked.any(axis=1))
        if len(rows):
            r0, r1 = int(rows[0]), int(rows[-1]) + 1
            columns = np.flatnonzero(inked[r0:r1].any(axis=0))
            box = widen((r0, int(columns[0]), r1, int(columns[-1]) + 1), h, w)
        else:
            box = (0, 0, min(h, TILE), min(w, TILE))
        r0, c0, r1, c1 = box
        part = np.ascontiguousarray(packed[r0:r1, c0:c1], dtype="<u4").view(np.uint8).reshape(r1 - r0, c1 - c0, 4)
        planes = np.stack([part[:, :, k] for k in (2, 1, 0)])
        colour = (ground >> 16, ground >> 8 & 255, ground & 255)
        if len(set(colour)) == 1 and np.array_equal(planes[0], planes[1]) and np.array_equal(planes[0], planes[2]):
            planes = planes[:1].copy()
        return Raster(h, w, colour, box, planes)

    def part(self, box, k):
        """The pixels of a box that holds the own one, with `k` planes, at least as many as there are."""
        if box == self.box and k == len(self.planes):
            return self.planes
        r0, c0, r1, c1 = box
        out = np.empty((k, r1 - r0, c1 - c0), dtype=np.uint8)
        for i in range(k):
            out[i] = self.ground[i]
        a, b, c, d = self.box
        out[:, a - r0:c - r0, b - c0:d - c0] = self.planes
        return out

    def array(self):
        """The whole page as an H x W x 3 array, red first."""
        return self.part((0, 0, self.h, self.w), 3).transpose(1, 2, 0).copy()

    def pack(self):
        return self.h, self.w, self.ground, self.box, self.planes.shape, zlib.compress(self.planes.tobytes(), 1)

    @staticmethod
    def unpack(v):
        h, w, ground, box, shape, data = v
        return Raster(h, w, ground, box, np.frombuffer(zlib.decompress(data), dtype=np.uint8).reshape(shape))


def widen(box, h, w):
    """The box on whole tiles with two tiles more on each side, cut to the page."""
    r0, c0, r1, c1 = box
    return (max(0, r0 // TILE - 2) * TILE, max(0, c0 // TILE - 2) * TILE,
            min(h, (-(-r1 // TILE) + 2) * TILE), min(w, (-(-c1 // TILE) + 2) * TILE))


def common_box(rasters):
    """The smallest box that holds what is on any of these pages of one size."""
    first = rasters[0]
    if any(r.ground != first.ground for r in rasters):
        return 0, 0, first.h, first.w
    boxes = [r.box for r in rasters]
    return min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)
