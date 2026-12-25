"""The picture of the first slide that PowerPoint saved in a file: what Office draws, where the reference only shows what LibreOffice
draws."""
import io
import re
import zipfile

import numpy as np
from PIL import Image

import metrics

ALIKE = 0.12            # difference of two pictures of a slide that still look alike at the size of a thumbnail
WORSE = 1.5             # how many times as far off the reference must be


def saved(path):
    """The picture as an array, or None when there is none or the file was changed after PowerPoint saved it: PowerPoint gives every
    entry of the package the date 1980-01-01 and puts the content types first."""
    try:
        with zipfile.ZipFile(path) as z:
            entries = z.infolist()
            if entries[0].filename != "[Content_Types].xml" or any(e.date_time[:3] != (1980, 1, 1) for e in entries):
                return None
            app = z.read("docProps/app.xml").decode("utf-8", "replace")
            if not re.search(r"<Application>Microsoft (Office|Macintosh) PowerPoint</", app):
                return None
            return np.asarray(Image.open(io.BytesIO(z.read("docProps/thumbnail.jpeg"))).convert("RGB"))
    except (KeyError, IndexError, OSError, ValueError, zipfile.BadZipFile, NotImplementedError):
        return None


def difference(pdf, picture):
    """How far the first page is from a picture of it: 0 alike, 1 unrelated."""
    scale = picture.shape[1] / pdf.size(0)[0]
    drawn = Image.fromarray(pdf.raster(0, scale * 4).array()).resize((picture.shape[1], picture.shape[0]), Image.LANCZOS)
    return round(metrics.PageImages(np.asarray(drawn), picture, scale).difference, 3)


def confirms(record):
    """Whether the picture shows the first slide as the output does and not as the reference does."""
    p = record.get("thumbnail")
    return bool(p) and p["output"] <= ALIKE and p["reference"] > WORSE * p["output"]
