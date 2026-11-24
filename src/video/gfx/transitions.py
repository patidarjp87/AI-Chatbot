"""transitions.py - The picture shown while one scene gives way to the next.

Both scenes are drawn as complete frames, and this blends them. p runs from 0 (all of the
outgoing scene) to 1 (all of the incoming scene).
    fade  - cross-fade
    push  - the old scene moves up and out while the new one rises from below (the grid moves too)
    zoom  - the old scene grows and fades while the new one settles into place
    cut   - an instant switch
"""
from __future__ import annotations

from PIL import Image

TRANSITIONS = ("fade", "push", "zoom", "cut")
_ZOOM_AMOUNT = 0.06


def _scale_crop(image: Image.Image, factor: float) -> Image.Image:
    """Enlarge a frame around its centre and cut it back to the original size."""
    if factor <= 1.0005:
        return image
    width, height = image.size
    big = image.resize((round(width * factor), round(height * factor)), Image.Resampling.BILINEAR)
    left, top = (big.width - width) // 2, (big.height - height) // 2
    return big.crop((left, top, left + width, top + height))


def blend_transition(kind: str, a: Image.Image, b: Image.Image, p: float) -> Image.Image:
    """The frame for progress p of a transition from frame `a` (outgoing) to frame `b` (incoming)."""
    if kind not in TRANSITIONS:
        raise ValueError(f"Unknown transition '{kind}'. Available: {', '.join(TRANSITIONS)}")
    if p <= 0:
        return a
    if p >= 1 or kind == "cut":
        return b
    if kind == "fade":
        return Image.blend(a, b, p)
    if kind == "push":
        width, height = a.size
        out = Image.new("RGB", (width, height))
        shift = round(height * p)
        out.paste(a, (0, -shift))
        out.paste(b, (0, height - shift))
        return out
    outgoing = _scale_crop(a, 1 + _ZOOM_AMOUNT * p)         # zoom
    incoming = _scale_crop(b, 1 + _ZOOM_AMOUNT * (1 - p))
    return Image.blend(outgoing, incoming, p)


def zoom_frame(image: Image.Image, factor: float) -> Image.Image:
    """Enlarge a frame slightly around its centre (the slow push-in used on every scene)."""
    return _scale_crop(image, factor)