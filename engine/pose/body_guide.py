"""Render the COCO body subset with the 18-color OpenPose palette."""

from colorsys import hsv_to_rgb
import json
import math

import cv2
import numpy as np
from PIL import Image

from .from_points import landmarks
from .recipe import output_size

EDGES = [
    (1, 2),
    (1, 5),
    (2, 3),
    (3, 4),
    (5, 6),
    (6, 7),
    (1, 8),
    (8, 9),
    (9, 10),
    (1, 11),
    (11, 12),
    (12, 13),
    (1, 0),
]
PALETTE = [
    tuple(round(c * 255) for c in hsv_to_rgb(i / 18, 1.0, 1.0)) for i in range(14)
]


def draw_guide(folder, scene):
    width, height = output_size(scene)
    body = landmarks(json.loads((folder / "points.json").read_text()), scene)
    xy = [p * [width, height] if p is not None else None for p in body]
    canvas = np.zeros((height, width, 3), np.uint8)
    for (start, end), color in zip(EDGES, PALETTE):
        a, b = xy[start], xy[end]
        if a is None or b is None:
            continue
        dx, dy = a - b
        center = tuple(map(int, (a + b) * 0.5))
        half = int(math.hypot(dx, dy) / 2)
        angle = int(math.degrees(math.atan2(dy, dx)))
        shape = cv2.ellipse2Poly(center, (half, 4), angle, 0, 360, 1)
        cv2.fillConvexPoly(canvas, shape, tuple(int(0.6 * c) for c in color))
    for p, color in zip(xy, PALETTE):
        if p is not None:
            cv2.circle(canvas, tuple(map(int, p)), 4, color, -1)
    return Image.fromarray(canvas)
