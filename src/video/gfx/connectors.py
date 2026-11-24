"""connectors.py - Animated arrows between diagram nodes, and travelling dots ("packets").

A Connector shows a faint track, and a coloured line that draws itself from start to end with an
arrowhead at its tip. Each picture is cached (progress is rounded to 1/30).
"""
from __future__ import annotations

import math

from PIL import Image, ImageDraw, ImageFilter

from src.utils.drawing import blend
from src.video.gfx.easing import clamp01
from src.video.gfx.layers import circle_sprite, composite
from src.video.gfx.theme import Theme

STEPS = 30


def _line(draw, a, b, color, width) -> None:
    """A thick line with round ends."""
    draw.line([a, b], fill=color, width=max(1, round(width)))
    radius = width / 2
    for x, y in (a, b):
        draw.ellipse([x - radius, y - radius, x + radius, y + radius], fill=color)


class Connector:
    def __init__(self, theme: Theme, start: tuple[float, float], end: tuple[float, float], color, width: int | None = None):
        self.theme = theme
        self.start, self.end, self.color = start, end, tuple(color)
        self.width = width or max(4, theme.px(8))
        self.head = self.width * 2.8
        pad = int(self.head) + 4
        self.left = int(min(start[0], end[0])) - pad
        self.top = int(min(start[1], end[1])) - pad
        self.size = (int(abs(end[0] - start[0])) + 2 * pad + 2, int(abs(end[1] - start[1])) + 2 * pad + 2)
        self._cache: dict = {}

    def _sprite(self, step: int) -> Image.Image:
        if step in self._cache:
            return self._cache[step]
        th = self.theme
        ss = max(2, th.supersample)
        width, height = self.size
        image = Image.new("RGBA", (width * ss, height * ss), (0, 0, 0, 0))
        draw = ImageDraw.Draw(image)
        a = ((self.start[0] - self.left) * ss, (self.start[1] - self.top) * ss)
        b = ((self.end[0] - self.left) * ss, (self.end[1] - self.top) * ss)
        length = max(1e-6, math.dist(a, b))
        ux, uy = (b[0] - a[0]) / length, (b[1] - a[1]) / length

        track = (*blend(th.color("card_border"), th.color("background"), 0.25), 255)
        _line(draw, a, b, track, self.width * ss * 0.55)

        if step > 0:
            p = step / STEPS
            tip = (a[0] + (b[0] - a[0]) * p, a[1] + (b[1] - a[1]) * p)
            head = self.head * ss
            ink = (*self.color, 255)
            show_head = p > 0.12
            stop = (tip[0] - ux * head * 0.7, tip[1] - uy * head * 0.7) if show_head else tip
            _line(draw, a, stop, ink, self.width * ss)
            if show_head:
                base = (tip[0] - ux * head, tip[1] - uy * head)
                nx, ny = -uy, ux
                draw.polygon([tip, (base[0] + nx * head * 0.55, base[1] + ny * head * 0.55),
                              (base[0] - nx * head * 0.55, base[1] - ny * head * 0.55)], fill=ink)

        sprite = image.resize(self.size, Image.Resampling.LANCZOS)
        self._cache[step] = sprite
        return sprite

    def draw(self, frame: Image.Image, progress: float, alpha: float = 1.0) -> None:
        """progress: 0 = only the faint track, 1 = the arrow fully drawn."""
        composite(frame, self._sprite(round(clamp01(progress) * STEPS)), self.left, self.top, alpha=alpha)

    def point_at(self, u: float) -> tuple[float, float]:
        """A point along the connector (u = 0 at the start, 1 at the end)."""
        return (self.start[0] + (self.end[0] - self.start[0]) * u, self.start[1] + (self.end[1] - self.start[1]) * u)


def packet_sprite(theme: Theme, diameter: int, color) -> Image.Image:
    """A small glowing dot. Its centre is the centre of the picture (3x the diameter wide)."""
    d = max(6, int(diameter))
    size = d * 3
    glow = Image.new("L", (size, size), 0)
    ImageDraw.Draw(glow).ellipse([d, d, 2 * d - 1, 2 * d - 1], fill=200)
    glow = glow.filter(ImageFilter.GaussianBlur(d * 0.6))
    layer = Image.new("RGBA", (size, size), (*color, 0))
    layer.paste((*color, 255), (0, 0, size, size), glow)
    layer.alpha_composite(circle_sprite(theme, d, color), (d, d))
    return layer


def glow_circle(theme: Theme, diameter: int, color) -> Image.Image:
    """A soft glow shaped like a disc (1.9x the diameter wide), used to emphasise a round node."""
    d = max(8, int(diameter))
    size = int(d * 1.9)
    offset = (size - d) // 2
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).ellipse([offset, offset, offset + d - 1, offset + d - 1], fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(d * 0.18))
    layer = Image.new("RGBA", (size, size), (*color, 0))
    layer.paste((*color, 255), (0, 0, size, size), mask)
    return layer