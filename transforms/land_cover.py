"""Read the land cover grid: how much of a trail runs under trees.

Used by transforms/enrich_editorial_auto.py for the exposure label. The grid
comes from scrapers/nlcd_landcover.py.
"""

import json

from PIL import Image

from scrapers.nlcd_landcover import FRAME_PATH, GRID_PATH, mercator

# Annual NLCD classes that put a canopy over a trail: deciduous, evergreen
# and mixed forest, and woody wetlands (cedar and tamarack swamp).
TREE_CLASSES = {41, 42, 43, 90}

Image.MAX_IMAGE_PIXELS = None     # the grid is large on purpose


class LandCover:
    def __init__(self):
        if not GRID_PATH.exists() or not FRAME_PATH.exists():
            raise FileNotFoundError(f"{GRID_PATH} missing - run scrapers/nlcd_landcover.py first")
        self.frame = json.loads(FRAME_PATH.read_text())
        image = Image.open(GRID_PATH)
        if image.size != (self.frame["width"], self.frame["height"]):
            raise ValueError(f"{GRID_PATH} is {image.size}, not the size {FRAME_PATH} records")
        self.pixels = image.load()

    def class_at(self, lng: float, lat: float) -> int:
        x, y = mercator(lng, lat)
        col = int((x - self.frame["x_min"]) / self.frame["pixel_x"])
        row = int((self.frame["y_max"] - y) / self.frame["pixel_y"])
        if not (0 <= col < self.frame["width"] and 0 <= row < self.frame["height"]):
            raise ValueError(f"({lng}, {lat}) is outside the land cover grid - rerun scrapers/nlcd_landcover.py")
        return self.pixels[col, row]

    def tree_share(self, points: list) -> float:
        """Fraction of (lng, lat) points that fall on forest or wooded wetland."""
        if not points:
            raise ValueError("No sample points provided to LandCover.tree_share")
        return sum(self.class_at(lng, lat) in TREE_CLASSES for lng, lat in points) / len(points)
