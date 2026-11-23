"""gauge.py - A semicircular gauge: a track, a coloured arc that fills, a needle that moves,
and the value counting up underneath.

Scene data:  {"title": "...", "value": 72, "max_value": 100, "unit": "%", "label": "...",
              "caption": "...", "tone": "warning"}
Use only real, source-backed numbers in finished videos.
"""
from __future__ import annotations

import math

from PIL import Image, ImageDraw

from src.utils.logger import get_logger
from src.video.gfx.components.base import Component, choice, clean_text, number_value
from src.video.gfx.components.textblocks import card_entrance, draw_pieces, stack_text
from src.video.gfx.easing import ease, progress
from src.video.gfx.layers import composite, tone_card
from src.video.gfx.numbers import GROUPINGS, NUMERALS, NumberText
from src.video.gfx.theme import TONES

log = get_logger(__name__)

_FIT_SCALES = (1.0, 0.9, 0.8, 0.7, 0.6)
_STEPS = 240          # the needle position is rounded to 1/240 of the arc so pictures can be cached
_TICKS = (0.0, 0.25, 0.5, 0.75, 1.0)


def _arc(draw, ss, cx, cy, radius, thickness, start, end, color) -> None:
    """An arc with round ends. Angles are in degrees, clockwise from 3 o'clock (180 = left, 270 = top)."""
    draw.arc([(cx - radius) * ss, (cy - radius) * ss, (cx + radius) * ss, (cy + radius) * ss],
             start, end, fill=color, width=max(1, round(thickness * ss)))
    middle, r = radius - thickness / 2, thickness / 2
    for angle in (start, end):
        x = cx + middle * math.cos(math.radians(angle))
        y = cy + middle * math.sin(math.radians(angle))
        draw.ellipse([(x - r) * ss, (y - r) * ss, (x + r) * ss, (y + r) * ss], fill=color)


class Gauge(Component):
    visual_type = "gauge"

    @staticmethod
    def validate(spec: dict) -> dict:
        max_value = number_value(spec, "max_value", 0.001, 1e9, required=False, default=100.0)
        return {
            "title": clean_text(spec, "title", 40),
            "value": number_value(spec, "value", 0, max_value),
            "max_value": max_value,
            "unit": clean_text(spec, "unit", 4) if "unit" in spec else "%",
            "decimals": int(number_value(spec, "decimals", 0, 2, required=False, default=0)),
            "grouping": choice(spec, "grouping", GROUPINGS, "indian"),
            "numerals": choice(spec, "numerals", NUMERALS, "latin"),
            "label": clean_text(spec, "label", 40),
            "caption": clean_text(spec, "caption", 120),
            "tone": choice(spec, "tone", TONES, "cyan"),
        }

    def __init__(self, theme, spec, box):
        super().__init__(theme, spec, box)
        self.clean = self.validate(spec)
        self._dynamic_cache: dict = {}
        self._build()

    def _build(self) -> None:
        th, c = self.theme, self.clean
        tone = self._tone = th.tone_color(c["tone"])
        self._strip = th.px(16)
        pad = th.padding
        inner = self.w - 2 * pad - self._strip
        margin = th.px(10)
        radius = (inner - 2 * margin) / 2
        thickness = max(8, round(radius * 0.2))
        hub = max(6, round(thickness * 0.5))
        self._geo = (inner, margin, radius, thickness, hub)
        self._gh = round(radius + max(hub, thickness / 2) + 2 * margin)
        gap = round(pad * 0.3)

        for scale in _FIT_SCALES:
            font = th.font("heading", "value", scale * 0.7)
            number = NumberText(font, tone, "", c["unit"], c["decimals"], c["grouping"], c["numerals"])
            title, title_h, _ = stack_text(th, [{"text": c["title"], "font": "heading", "size": "title",
                                                 "color": tone, "group": 0, "spacing": 1.38}], inner, scale, "center")
            below, below_h, _ = stack_text(th, [
                {"text": c["label"], "font": "heading", "size": "title", "color": th.color("text"),
                 "group": 1, "spacing": 1.38},
                {"text": c["caption"], "font": "body", "size": "body", "color": th.color("text_secondary"),
                 "group": 2, "spacing": 1.45}], inner, scale, "center")
            number_h = round(th.size("value", scale * 0.7) * 1.3)
            y = pad
            ys = {"title": y}
            y += title_h + (gap if title_h else 0)
            ys["gauge"] = y
            y += self._gh + th.px(6)
            ys["number"] = y
            y += number_h + (gap if below_h else 0)
            ys["below"] = y
            card_h = y + below_h + pad
            if card_h <= self.h and number.width(c["value"]) <= inner:
                break
        else:
            log.warning("Gauge does not fit its box even at the smallest size: %s", c)

        self.fit_scale, self.card_height = scale, card_h
        self._number, self._title, self._below, self._ys = number, title, below, ys
        self._card, self._margin = tone_card(th, self.w, card_h, tone)
        self._card_y = self.y + (self.h - card_h) / 2
        self._cx = self.x + (self.w + self._strip) / 2
        self._static = self._make_static()

    def _make_static(self) -> Image.Image:
        """The track and the little tick marks (drawn once)."""
        th = self.theme
        ss = th.supersample
        inner, margin, radius, thickness, _ = self._geo
        cx, cy = inner / 2, margin + radius
        big = Image.new("RGBA", (inner * ss, self._gh * ss), (0, 0, 0, 0))
        draw = ImageDraw.Draw(big)
        _arc(draw, ss, cx, cy, radius, thickness, 180, 360, (*th.color("card_border"), 255))
        tick_color = (*th.color("text_secondary"), 150)
        outer = radius - thickness - th.px(8)
        for ratio in _TICKS:
            angle = math.radians(180 + 180 * ratio)
            a = (cx + outer * math.cos(angle), cy + outer * math.sin(angle))
            b = (cx + (outer - th.px(16)) * math.cos(angle), cy + (outer - th.px(16)) * math.sin(angle))
            draw.line([(a[0] * ss, a[1] * ss), (b[0] * ss, b[1] * ss)], fill=tick_color, width=3 * ss)
        return big.resize((inner, self._gh), Image.Resampling.LANCZOS)

    def _dynamic(self, step: int) -> Image.Image:
        """The coloured arc and the needle for one needle position (cached)."""
        if step in self._dynamic_cache:
            return self._dynamic_cache[step]
        th = self.theme
        ss = th.supersample
        inner, margin, radius, thickness, hub = self._geo
        cx, cy = inner / 2, margin + radius
        big = Image.new("RGBA", (inner * ss, self._gh * ss), (0, 0, 0, 0))
        draw = ImageDraw.Draw(big)

        angle = 180 + 180 * step / _STEPS
        if step > 0:
            _arc(draw, ss, cx, cy, radius, thickness, 180, angle, (*self._tone, 255))
        rad = math.radians(angle)
        length, half = radius - thickness * 1.35, hub * 0.55
        tip = (cx + length * math.cos(rad), cy + length * math.sin(rad))
        left = (cx + half * math.cos(rad - math.pi / 2), cy + half * math.sin(rad - math.pi / 2))
        right = (cx + half * math.cos(rad + math.pi / 2), cy + half * math.sin(rad + math.pi / 2))
        ink = (*th.color("text"), 255)
        draw.polygon([(p[0] * ss, p[1] * ss) for p in (tip, left, right)], fill=ink)
        draw.ellipse([(cx - hub) * ss, (cy - hub) * ss, (cx + hub) * ss, (cy + hub) * ss], fill=ink)
        inner_hub = hub * 0.45
        draw.ellipse([(cx - inner_hub) * ss, (cy - inner_hub) * ss, (cx + inner_hub) * ss, (cy + inner_hub) * ss],
                     fill=(*th.color("card"), 255))
        sprite = big.resize((inner, self._gh), Image.Resampling.LANCZOS)
        self._dynamic_cache[step] = sprite
        return sprite

    def draw(self, frame: Image.Image, t: float, duration: float) -> None:
        th, c = self.theme, self.clean
        dx, dy, fade = card_entrance(th, t, "bottom")
        composite(frame, self._card, self.x - self._margin + dx, self._card_y - self._margin + dy, alpha=fade)

        origin_x = self.x + th.padding + self._strip
        start = th.reveal * 0.45
        draw_pieces(frame, self._title, th, origin_x, self._card_y + self._ys["title"], t, start, dx=dx, dy=dy)

        moved = ease("out_cubic", progress(t, start, th.gauge_seconds))
        current = c["value"] * moved
        step = round(min(1.0, current / c["max_value"]) * _STEPS)
        gauge_alpha = ease("out_quad", progress(t, start, th.fade))
        gauge_y = self._card_y + self._ys["gauge"] + dy
        composite(frame, self._static, origin_x, gauge_y, alpha=gauge_alpha)
        composite(frame, self._dynamic(step), origin_x, gauge_y, alpha=gauge_alpha)

        self._number.draw(frame, current, self._cx + dx, self._card_y + self._ys["number"] + dy, gauge_alpha)
        draw_pieces(frame, self._below, th, origin_x, self._card_y + self._ys["below"], t,
                    start + th.gauge_seconds * 0.5, dx=dx, dy=dy)