"""A chart's model, drawn with matplotlib (`docs/spec.md`, "Drawing")."""

from typing import Final

# docs/spec.md, "Drawing": raised by one whenever a change to this module or to its matplotlib
# settings changes what an image shows, so that every image is stale and is drawn again; the
# commit that raises it says why. `charts.py` reads it as `draw.DRAWING`, through the module.
DRAWING: Final = 1
