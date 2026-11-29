"""statistic.py - A big number that counts up inside a card, with a label above and a caption below.

Scene data:  {"tone": "danger", "label": "...", "value": 4500, "prefix": "₹", "suffix": "",
              "decimals": 0, "grouping": "indian", "numerals": "latin", "caption": "...",
              "count_seconds": 1.4}
Use only real, source-backed numbers in finished videos.
"""
from __future__ import annotations

from PIL import Image

from src.utils.logger import get_logger
from src.video.gfx.components.base import Component, choice, clean_text, number_value
from src.video.gfx.components.textblocks import card_entrance, draw_pieces, stack_text
from src.video.gfx.easing import ease, progress
from src.video.gfx.layers import composite, tone_card
from src.video.gfx.numbers import GROUPINGS, NUMERALS, NumberText
from src.video.gfx.theme import TONES

log = get_logger(__name__)

_FIT_SCALES = (1.0, 0.9, 0.8, 0.7, 0.6, 0.5)
_VALUE_LINE = 1.3


class Statistic(Component):
    visual_type = "statistic"

    @staticmethod
    def validate(spec: dict) -> dict:
        return {
            "value": number_value(spec, "value", -1e12, 1e12),
            "prefix": clean_text(spec, "prefix", 6),
            "suffix": clean_text(spec, "suffix", 14),
            "decimals": int(number_value(spec, "decimals", 0, 3, required=False, default=0)),
            "grouping": choice(spec, "grouping", GROUPINGS, "indian"),
            "numerals": choice(spec, "numerals", NUMERALS, "latin"),
            "label": clean_text(spec, "label", 40),
            "caption": clean_text(spec, "caption", 120),
            "tone": choice(spec, "tone", TONES, "cyan"),
            "count_seconds": number_value(spec, "count_seconds", 0.2, 8, required=False, default=None),
        }

    def __init__(self, theme, spec, box):
        super().__init__(theme, spec, box)
        self.clean = self.validate(spec)
        self._build()

    def _build(self) -> None:
        th, c = self.theme, self.clean
        tone = th.tone_color(c["tone"])
        self._strip = th.px(16)
        pad = th.padding
        inner = self.w - 2 * pad - self._strip
        gap = round(pad * 0.3)

        for scale in _FIT_SCALES:   # use the biggest size where everything fits
            font = th.font("heading", "value", scale)
            number = NumberText(font, tone, c["prefix"], c["suffix"], c["decimals"], c["grouping"], c["numerals"])
            top, top_h, _ = stack_text(th, [{"text": c["label"], "font": "heading", "size": "title", "color": tone,
                                             "group": 0, "spacing": 1.38}], inner, scale, "center")
            low, low_h, _ = stack_text(th, [{"text": c["caption"], "font": "body", "size": "body",
                                             "color": th.color("text_secondary"), "group": 1, "spacing": 1.45}],
                                       inner, scale, "center")
            value_h = round(th.size("value", scale) * _VALUE_LINE)
            y = pad
            ys = {"top": y}
            y += top_h + (gap if top_h else 0)
            ys["number"] = y
            y += value_h + (gap if low_h else 0)
            ys["low"] = y
            card_h = y + low_h + pad
            if number.width(c["value"]) <= inner and card_h <= self.h:
                break
        else:
            log.warning("Statistic does not fit its box even at the smallest size: %s", c)

        self.fit_scale, self.card_height = scale, card_h
        self._number, self._top, self._low, self._ys = number, top, low, ys
        self._card, self._margin = tone_card(th, self.w, card_h, tone)
        self._card_y = self.y + (self.h - card_h) / 2
        self._cx = self.x + (self.w + self._strip) / 2   # centre of the text area

    def draw(self, frame: Image.Image, t: float, duration: float) -> None:
        th, c = self.theme, self.clean
        dx, dy, fade = card_entrance(th, t, "bottom")
        composite(frame, self._card, self.x - self._margin + dx, self._card_y - self._margin + dy, alpha=fade)

        origin_x = self.x + th.padding + self._strip
        start = th.reveal * 0.45
        draw_pieces(frame, self._top, th, origin_x, self._card_y + self._ys["top"], t, start, dx=dx, dy=dy)

        count_seconds = c["count_seconds"] or th.count_seconds
        counted = ease("out_cubic", progress(t, start, count_seconds))
        alpha = ease("out_quad", progress(t, start, th.fade * 0.6))
        self._number.draw(frame, c["value"] * counted, self._cx + dx, self._card_y + self._ys["number"] + dy, alpha)

        draw_pieces(frame, self._low, th, origin_x, self._card_y + self._ys["low"], t,
                    start + count_seconds * 0.6, dx=dx, dy=dy)