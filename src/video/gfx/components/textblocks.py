"""textblocks.py - Helpers shared by the card-style components: stacking blocks of text inside
a card, drawing them with a staggered reveal, and the card's entrance motion."""
from __future__ import annotations

from dataclasses import dataclass

from PIL import Image

from src.utils.drawing import text_layer
from src.video.gfx.components.base import wrap_balanced, wrap_words
from src.video.gfx.easing import ease, progress
from src.video.gfx.layers import composite
from src.video.gfx.theme import Theme


@dataclass
class Piece:
    """One line of text as a picture. (x, y) is relative to the start of the stack."""
    group: int
    layer: Image.Image
    ox: int
    oy: int
    x: float
    y: float


def stack_text(theme: Theme, blocks: list[dict], width: float, scale: float = 1.0,
               align: str = "left", gap: int | None = None):
    """Lay out blocks of text one below another.

    A block is a dict: text, font ('heading' or 'body'), size (a key from the theme sizes),
    color, spacing (line height factor), group (animation order), indent (pixels), key (a name
    so you can find where the block starts).
    Returns (pieces, total_height, tops) where tops maps each block's key to its y position.
    """
    gap = round(theme.padding * 0.4) if gap is None else gap
    pieces: list[Piece] = []
    tops: dict = {}
    y = 0
    for block in blocks:
        text = block.get("text", "")
        if not text:
            continue
        if pieces:
            y += gap
        if "key" in block:
            tops[block["key"]] = y
        indent = block.get("indent", 0)
        available = max(10, width - indent)
        font = theme.font(block["font"], block["size"], scale)
        size = theme.size(block["size"], scale)
        words = text.split()
        lines = wrap_balanced(words, font, available) if align == "center" else wrap_words(words, font, available)
        for line_words in lines:
            line = " ".join(line_words)
            layer, (ox, oy) = text_layer(line, font, block["color"])
            x = indent + ((available - font.getlength(line)) / 2 if align == "center" else 0)
            pieces.append(Piece(block.get("group", 0), layer, ox, oy, x, y))
            y += round(size * block.get("spacing", 1.4))
    return pieces, y, tops


def draw_pieces(frame: Image.Image, pieces: list[Piece], theme: Theme, x: float, y: float, t: float,
                start: float = 0.0, alpha: float = 1.0, dx: float = 0.0, dy: float = 0.0,
                starts: list[float] | None = None) -> None:
    """Draw text pieces. Each group fades in after the previous one (or at starts[group])."""
    for piece in pieces:
        begin = starts[piece.group] if starts is not None else start + piece.group * theme.stagger
        appear = ease(theme.ease_name, progress(t, begin, theme.fade))
        composite(frame, piece.layer, x + piece.x - piece.ox + dx,
                  y + piece.y - piece.oy + dy + (1 - appear) * theme.slide * 0.15, alpha=appear * alpha)


def card_entrance(theme: Theme, t: float, enter_from: str = "bottom", delay: float = 0.0):
    """How a card moves in: returns (dx, dy, fade)."""
    p = ease("out_cubic", progress(t, delay, theme.reveal))
    shift = (1 - p) * theme.slide
    dx = {"left": -shift * 2, "right": shift * 2}.get(enter_from, 0.0)
    dy = shift if enter_from == "bottom" else 0.0
    fade = ease("out_quad", progress(t, delay, theme.fade))
    return dx, dy, fade