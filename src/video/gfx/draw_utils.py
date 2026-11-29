"""draw_utils.py - Small helpers for building sprites."""
from __future__ import annotations

from PIL import Image


def blit(target: Image.Image, layer: Image.Image, x: int, y: int) -> None:
    """Alpha-composite an RGBA `layer` onto an RGBA picture at (x, y), clipping at the edges."""
    left, top = max(0, -x), max(0, -y)
    right, bottom = min(layer.width, target.width - x), min(layer.height, target.height - y)
    if right <= left or bottom <= top:
        return
    target.alpha_composite(layer.crop((left, top, right, bottom)), (x + left, y + top))