"""Portable, frame-local brush strokes for depth images."""

import base64
import re

from PIL import Image, ImageDraw, ImageFilter


def decode(value, size):
    """Each four base64url characters hold two 12-bit integers.

    First pair is (diameter, feather + 128 * mode). Modes 0 and 1 are the
    original erase and restore operations. Mode 2 adds a (gray, 0) pair.
    Remaining pairs are (x, y) in output pixels, with origin at top left.
    """
    invalid = "深度笔迹无效或过长，请检查项目链接"
    if not value.startswith("1.") or len(value) > 5600 or value.count(".") > 128:
        raise ValueError(invalid)
    strokes = []
    for block in value[2:].split("."):
        if len(block) % 4 or not re.fullmatch(r"[A-Za-z0-9_-]{8,}", block):
            raise ValueError(invalid)
        data = base64.urlsafe_b64decode(block)
        pairs = [
            (a << 4 | b >> 4, (b & 15) << 8 | c)
            for a, b, c in zip(data[::3], data[1::3], data[2::3])
        ]
        (diameter, flags), points = pairs[0], pairs[1:]
        mode, feather = divmod(flags, 128)
        if not 4 <= diameter <= 640 or mode > 2 or feather > 100:
            raise ValueError(invalid)
        level = None if mode == 1 else 0
        if mode == 2:
            (level, reserved), points = points[0], points[1:]
            if not 1 <= level <= 255 or reserved or not points:
                raise ValueError(invalid)
        if any(x >= size[0] or y >= size[1] for x, y in points):
            raise ValueError(invalid)
        strokes.append((diameter, feather, level, points))
    return strokes


def overlay(size, strokes):
    """Composite the painted depths in stroke order, keeping the original below."""
    layer = Image.new("RGBA", size)
    for diameter, feather, level, points in strokes:
        # Draw only the touched rectangle, including the blur margin at image edges.
        xs, ys = zip(*points)
        pad = diameter // 2 + 2
        x0, y0 = min(xs) - pad, min(ys) - pad
        tile = Image.new("L", (max(xs) - x0 + pad + 1, max(ys) - y0 + pad + 1))
        draw = ImageDraw.Draw(tile)
        path = [(x - x0, y - y0) for x, y in points]
        # The edge fades over roughly six standard deviations. Keep the core opaque.
        sigma = diameter * feather / 1400
        r = round(diameter / 2 - 3 * sigma)
        if len(path) > 1:
            draw.line(path, fill=255, width=2 * r + 1, joint="curve")
        for x, y in (path[0], path[-1]):
            draw.ellipse((x - r, y - r, x + r, y + r), fill=255)
        if sigma:
            tile = tile.filter(ImageFilter.GaussianBlur(sigma))
        if level is None:
            # Restore removes coverage only. Darkening the ink too would leave a halo.
            region = layer.crop((x0, y0, x0 + tile.width, y0 + tile.height))
            alpha = region.getchannel("A")
            alpha.paste(0, mask=tile)
            region.putalpha(alpha)
            layer.paste(region, (x0, y0))
        else:
            ink = Image.new("RGBA", tile.size, (level, level, level, 255))
            ink.putalpha(tile)
            layer.alpha_composite(ink, (x0, y0))
    return layer.convert("LA")
