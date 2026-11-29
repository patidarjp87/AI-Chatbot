"""numbers.py - Number formatting and the counting-number animation.

Digits are drawn one by one in equal-width cells ("tabular"), so a counting number does not
wobble sideways. Prefix and suffix (for example ₹ or %) are drawn as whole pieces of text, so
Hindi words in them still join correctly.
"""
from __future__ import annotations

from PIL import Image

from src.utils.drawing import text_layer
from src.video.gfx.layers import composite

GROUPINGS = ("indian", "international", "none")
NUMERALS = ("latin", "devanagari")
_DEVANAGARI_DIGITS = str.maketrans("0123456789", "०१२३४५६७८९")


def format_number(value: float, decimals: int = 0, grouping: str = "indian", numerals: str = "latin") -> str:
    """1930 -> '1,930'; 100000 -> '1,00,000' (indian) or '100,000' (international)."""
    if grouping not in GROUPINGS:
        raise ValueError(f"grouping must be one of: {', '.join(GROUPINGS)}")
    text = f"{abs(value):.{decimals}f}"
    whole, _, fraction = text.partition(".")
    if len(whole) > 3 and grouping != "none":
        if grouping == "international":
            whole = f"{int(whole):,}"
        else:
            head, tail = whole[:-3], whole[-3:]
            groups: list[str] = []
            while len(head) > 2:
                groups.insert(0, head[-2:])
                head = head[:-2]
            if head:
                groups.insert(0, head)
            whole = ",".join(groups + [tail])
    result = whole + ("." + fraction if fraction else "")
    if value < 0 and any(ch in "123456789" for ch in text):
        result = "-" + result
    if numerals == "devanagari":
        result = result.translate(_DEVANAGARI_DIGITS)
    return result


class NumberText:
    """A number (with optional prefix and suffix) that can be drawn at any value."""

    def __init__(self, font, color, prefix: str = "", suffix: str = "", decimals: int = 0,
                 grouping: str = "indian", numerals: str = "latin"):
        self.font, self.color = font, color
        self.decimals, self.grouping, self.numerals = decimals, grouping, numerals
        digits = "०१२३४५६७८९" if numerals == "devanagari" else "0123456789"
        self._digits = set(digits)
        self._cell = max(font.getlength(d) for d in digits)
        space = font.getlength(" ")
        self._prefix = self._piece(prefix)
        self._suffix = self._piece(suffix)
        # words need a small gap next to the number; symbols such as ₹ and % do not
        self._prefix_gap = space * 0.6 if prefix and prefix[-1].isalnum() else 0.0
        self._suffix_gap = space * 0.6 if suffix and suffix[0].isalnum() else 0.0
        self._glyphs: dict = {}

    def _piece(self, text: str):
        if not text:
            return None
        layer, (dx, dy) = text_layer(text, self.font, self.color)
        return (layer, dx, dy, self.font.getlength(text))

    def _glyph(self, ch: str):
        if ch not in self._glyphs:
            layer, (dx, dy) = text_layer(ch, self.font, self.color)
            self._glyphs[ch] = (layer, dx, dy)
        return self._glyphs[ch]

    def text_for(self, value: float) -> str:
        return format_number(value, self.decimals, self.grouping, self.numerals)

    def _widths(self, chars: str) -> list[float]:
        return [self._cell if ch in self._digits else self.font.getlength(ch) for ch in chars]

    def width(self, value: float) -> float:
        """Total width in pixels when showing this value."""
        total = sum(self._widths(self.text_for(value)))
        if self._prefix:
            total += self._prefix[3] + self._prefix_gap
        if self._suffix:
            total += self._suffix[3] + self._suffix_gap
        return total

    def draw(self, frame: Image.Image, value: float, center_x: float, top_y: float, alpha: float = 1.0) -> None:
        """Draw the number centred on center_x, with the top of the text line at top_y."""
        chars = self.text_for(value)
        widths = self._widths(chars)
        x = center_x - self.width(value) / 2
        if self._prefix:
            layer, dx, dy, width = self._prefix
            composite(frame, layer, x - dx, top_y - dy, alpha=alpha)
            x += width + self._prefix_gap
        for ch, width in zip(chars, widths):
            layer, dx, dy = self._glyph(ch)
            offset = (width - self.font.getlength(ch)) / 2 if ch in self._digits else 0.0
            composite(frame, layer, x + offset - dx, top_y - dy, alpha=alpha)
            x += width
        if self._suffix:
            layer, dx, dy, _ = self._suffix
            composite(frame, layer, x + self._suffix_gap - dx, top_y - dy, alpha=alpha)