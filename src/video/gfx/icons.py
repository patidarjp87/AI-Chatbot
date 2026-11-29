"""icons.py - Small vector-style icons drawn with Pillow (smooth edges, cached).

The check and cross draw themselves: `step` runs from 0 to ICON_STEPS, so a "line drawing"
animation is just a step that rises with time. Sprites are cached by (kind, size, colour, step).
"""
from __future__ import annotations

import math
from functools import lru_cache

from PIL import Image, ImageDraw

ICON_STEPS = 12
KINDS = ("check", "cross", "check_badge", "cross_badge", "warning")

_CHECK = [(0.24, 0.55), (0.43, 0.73), (0.78, 0.31)]
_CROSS = [[(0.30, 0.30), (0.70, 0.70)], [(0.70, 0.30), (0.30, 0.70)]]
_TRIANGLE = [(0.50, 0.10), (0.94, 0.86), (0.06, 0.86), (0.50, 0.10)]


def _stroke(draw: ImageDraw.ImageDraw, points, width: int, color) -> None:
    """A thick line through the points, with round ends and joints."""
    for a, b in zip(points, points[1:]):
        draw.line([a, b], fill=color, width=width)
    radius = width / 2
    for x, y in points:
        draw.ellipse([x - radius, y - radius, x + radius, y + radius], fill=color)


def _partial(points, fraction: float):
    """The first `fraction` (0..1) of a path made of straight segments."""
    lengths = [math.dist(a, b) for a, b in zip(points, points[1:])]
    remaining = sum(lengths) * max(0.0, min(1.0, fraction))
    path = [points[0]]
    for (a, b), length in zip(zip(points, points[1:]), lengths):
        if remaining >= length:
            path.append(b)
            remaining -= length
        else:
            f = remaining / length if length else 0.0
            path.append((a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f))
            break
    return path


@lru_cache(maxsize=512)
def icon_sprite(kind: str, size: int, color: tuple, step: int = ICON_STEPS, supersample: int = 4) -> Image.Image:
    """An RGBA icon picture of size x size pixels."""
    if kind not in KINDS:
        raise ValueError(f"Unknown icon '{kind}'. Available: {', '.join(KINDS)}")
    size = max(4, int(size))
    big = size * supersample
    image = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    ink = (*color, 255)
    fraction = max(0, min(ICON_STEPS, step)) / ICON_STEPS
    width = max(2, round(big * 0.11))
    badge = kind.endswith("_badge")
    base = kind.replace("_badge", "")

    def place(point):
        """Map a point of the unit square to pixels (badges draw the mark smaller, inside the ring)."""
        x, y = point
        if badge:
            x, y = 0.5 + (x - 0.5) * 0.62, 0.5 + (y - 0.5) * 0.62
        return (x * big, y * big)

    if badge:
        ring = max(2, round(big * 0.045))
        draw.ellipse([ring, ring, big - ring - 1, big - ring - 1], fill=(*color, 46), outline=ink, width=ring)
        width = max(2, round(big * 0.08))

    if base == "check" and fraction > 0:
        _stroke(draw, _partial([place(p) for p in _CHECK], fraction), width, ink)
    elif base == "cross":
        for stroke, part in zip(_CROSS, (min(1.0, fraction * 2), max(0.0, fraction * 2 - 1))):
            if part > 0:
                _stroke(draw, _partial([place(p) for p in stroke], part), width, ink)
    elif base == "warning" and fraction > 0:
        _stroke(draw, [(x * big, y * big) for x, y in _TRIANGLE], width, ink)
        _stroke(draw, [(0.5 * big, 0.38 * big), (0.5 * big, 0.60 * big)], width, ink)
        dot_x, dot_y, dot_r = 0.5 * big, 0.73 * big, width * 0.62
        draw.ellipse([dot_x - dot_r, dot_y - dot_r, dot_x + dot_r, dot_y + dot_r], fill=ink)

    return image.resize((size, size), Image.Resampling.LANCZOS)