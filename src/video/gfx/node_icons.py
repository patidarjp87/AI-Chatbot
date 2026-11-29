"""node_icons.py - Flat icons for diagram nodes, drawn with Pillow (smooth edges).

Kinds: person, phone, bank, rupee, link, lock, message, shield, plus check, cross and warning
(from icons.py). All are original shapes: no logos, no real app or bank imagery.
"""
from __future__ import annotations

from PIL import Image, ImageDraw

from src.utils.drawing import text_layer
from src.video.gfx.draw_utils import blit
from src.video.gfx.icons import ICON_STEPS, icon_sprite
from src.video.gfx.theme import Theme

DRAWN_KINDS = ("person", "phone", "bank", "rupee", "link", "lock", "message", "shield")
ANIMATED_KINDS = ("check", "cross", "warning")
ICON_KINDS = ("none",) + DRAWN_KINDS + ANIMATED_KINDS
_SS = 4          # draw 4x larger, then shrink, for smooth edges
_HOLE = (0, 0, 0, 0)   # drawing this punches a transparent hole


def _person(image, d, big, ink, w):
    r = big * 0.17
    d.ellipse([big * 0.5 - r, big * 0.33 - r, big * 0.5 + r, big * 0.33 + r], fill=ink)
    d.pieslice([big * 0.17, big * 0.57, big * 0.83, big * 1.23], 180, 360, fill=ink)


def _phone(image, d, big, ink, w):
    d.rounded_rectangle([big * 0.28, big * 0.06, big * 0.72, big * 0.94], radius=big * 0.09, outline=ink, width=round(w))
    d.line([(big * 0.42, big * 0.17), (big * 0.58, big * 0.17)], fill=ink, width=round(w * 0.8))
    r = big * 0.035
    d.ellipse([big * 0.5 - r, big * 0.82 - r, big * 0.5 + r, big * 0.82 + r], fill=ink)


def _bank(image, d, big, ink, w):
    d.polygon([(big * 0.5, big * 0.08), (big * 0.93, big * 0.36), (big * 0.07, big * 0.36)], fill=ink)
    for x in (0.18, 0.44, 0.70):
        d.rectangle([big * x, big * 0.44, big * (x + 0.12), big * 0.74], fill=ink)
    d.rectangle([big * 0.08, big * 0.80, big * 0.92, big * 0.90], fill=ink)


def _link(image, d, big, ink, w):
    layer = Image.new("RGBA", image.size, _HOLE)
    ld = ImageDraw.Draw(layer)
    h = big * 0.30
    top = (big - h) / 2
    ld.rounded_rectangle([big * 0.04, top, big * 0.62, top + h], radius=h / 2, outline=ink, width=round(w))
    ld.rounded_rectangle([big * 0.38, top, big * 0.96, top + h], radius=h / 2, outline=ink, width=round(w))
    image.alpha_composite(layer.rotate(45, resample=Image.Resampling.BICUBIC))


def _lock(image, d, big, ink, w):
    d.rounded_rectangle([big * 0.20, big * 0.46, big * 0.80, big * 0.92], radius=big * 0.08, fill=ink)
    d.arc([big * 0.30, big * 0.10, big * 0.70, big * 0.82], 180, 360, fill=ink, width=round(w * 1.1))
    r = big * 0.06
    d.ellipse([big * 0.5 - r, big * 0.62 - r, big * 0.5 + r, big * 0.62 + r], fill=_HOLE)
    d.rectangle([big * 0.5 - r * 0.5, big * 0.62, big * 0.5 + r * 0.5, big * 0.78], fill=_HOLE)


def _message(image, d, big, ink, w):
    d.rounded_rectangle([big * 0.08, big * 0.14, big * 0.92, big * 0.70], radius=big * 0.14, fill=ink)
    d.polygon([(big * 0.24, big * 0.64), (big * 0.22, big * 0.92), (big * 0.52, big * 0.66)], fill=ink)
    r = big * 0.05
    for x in (0.30, 0.50, 0.70):
        d.ellipse([big * x - r, big * 0.42 - r, big * x + r, big * 0.42 + r], fill=_HOLE)


def _shield(image, d, big, ink, w):
    points = [(0.5, 0.06), (0.88, 0.20), (0.86, 0.54), (0.5, 0.94), (0.14, 0.54), (0.12, 0.20)]
    d.polygon([(x * big, y * big) for x, y in points], fill=ink)
    tick = [(0.34, 0.50), (0.46, 0.62), (0.68, 0.36)]
    d.line([(x * big, y * big) for x, y in tick], fill=_HOLE, width=round(w * 0.9), joint="curve")


_DRAWERS = {"person": _person, "phone": _phone, "bank": _bank, "link": _link,
            "lock": _lock, "message": _message, "shield": _shield}


def _rupee(theme: Theme, size: int, color) -> Image.Image:
    """A ring with the rupee sign inside (the sign is text, so it uses the theme font)."""
    big_size = size * _SS
    image = Image.new("RGBA", (big_size, big_size), _HOLE)
    width = round(big_size * 0.07)
    ImageDraw.Draw(image).ellipse([width / 2, width / 2, big_size - width / 2 - 1, big_size - width / 2 - 1],
                                  outline=(*color, 255), width=width)
    sprite = image.resize((size, size), Image.Resampling.LANCZOS)
    scale = size * 0.62 / theme.size("title")
    font = theme.font("heading", "title", scale)
    layer, (dx, dy) = text_layer("₹", font, tuple(color))
    x = (size - font.getlength("₹")) / 2
    y = (size - theme.size("title", scale) * 1.25) / 2
    blit(sprite, layer, round(x - dx), round(y - dy))
    return sprite


def node_icon(theme: Theme, kind: str, size: int, color) -> Image.Image:
    """An RGBA icon picture (size x size pixels) in one colour."""
    if kind not in ICON_KINDS or kind == "none":
        raise ValueError(f"Unknown icon '{kind}'. Available: {', '.join(k for k in ICON_KINDS if k != 'none')}")
    size = max(8, int(size))
    color = tuple(color)
    if kind in ANIMATED_KINDS:
        return icon_sprite(kind, size, color, ICON_STEPS, 4)
    if kind == "rupee":
        return _rupee(theme, size, color)
    big = size * _SS
    image = Image.new("RGBA", (big, big), _HOLE)
    _DRAWERS[kind](image, ImageDraw.Draw(image), big, (*color, 255), big * 0.075)
    return image.resize((size, size), Image.Resampling.LANCZOS)