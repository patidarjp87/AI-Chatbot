"""shapes.py - Smooth rounded shapes for phone screens: panels, outlines and rings.

Each is drawn at a larger size and shrunk once, so the edges are smooth.
"""
from __future__ import annotations

from PIL import Image, ImageDraw

from src.video.gfx.theme import Theme


def panel_sprite(theme: Theme, w: int, h: int, radius: int, fill=None, border=None,
                 border_width: int = 2) -> Image.Image:
    """A rounded rectangle with an optional fill colour and an optional border colour."""
    ss = theme.supersample
    w, h = max(2, int(w)), max(2, int(h))
    radius = max(0, min(int(radius), w // 2, h // 2))
    big = Image.new("RGBA", (w * ss, h * ss), (0, 0, 0, 0))
    ImageDraw.Draw(big).rounded_rectangle(
        [0, 0, w * ss - 1, h * ss - 1], radius=radius * ss,
        fill=(*fill, 255) if fill is not None else None,
        outline=(*border, 255) if border is not None else None,
        width=max(1, int(border_width * ss)),
    )
    return big.resize((w, h), Image.Resampling.LANCZOS)


def outline_sprite(theme: Theme, w: int, h: int, radius: int, color, width: int) -> Image.Image:
    """Only the outline of a rounded rectangle (transparent inside)."""
    return panel_sprite(theme, w, h, radius, fill=None, border=color, border_width=width)


def ring_sprite(theme: Theme, diameter: int, color, width: int) -> Image.Image:
    """Only the outline of a circle (transparent inside)."""
    ss = theme.supersample
    d = max(4, int(diameter))
    big = Image.new("RGBA", (d * ss, d * ss), (0, 0, 0, 0))
    ImageDraw.Draw(big).ellipse([0, 0, d * ss - 1, d * ss - 1], outline=(*color, 255), width=max(1, int(width * ss)))
    return big.resize((d, d), Image.Resampling.LANCZOS)