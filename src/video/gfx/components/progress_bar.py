"""progress_bar.py - One to four horizontal bars that fill while their numbers count up.

Scene data:  {"title": "...", "unit": "%", "max_value": 100,
              "bars": [{"label": "...", "value": 80, "tone": "success"}, ...]}
Shortcut for one bar: {"label": "...", "value": 80, "tone": "cyan"}
Use only real, source-backed numbers in finished videos.
"""
from __future__ import annotations

from PIL import Image

from src.utils.drawing import blend, text_layer
from src.utils.logger import get_logger
from src.video.gfx.components.base import Component, choice, clean_text, number_value
from src.video.gfx.components.textblocks import card_entrance, draw_pieces, stack_text
from src.video.gfx.easing import ease, progress
from src.video.gfx.layers import composite, rounded_rect_sprite, tone_card
from src.video.gfx.numbers import GROUPINGS, NUMERALS, NumberText
from src.video.gfx.theme import TONES

log = get_logger(__name__)

_FIT_SCALES = (1.0, 0.9, 0.8, 0.7, 0.6)


class ProgressBars(Component):
    visual_type = "progress_bar"

    @staticmethod
    def validate(spec: dict) -> dict:
        max_value = number_value(spec, "max_value", 0.001, 1e9, required=False, default=100.0)
        raw = spec.get("bars")
        if raw is None and "value" in spec:   # shortcut for a single bar
            raw = [{"label": spec.get("label"), "value": spec.get("value"), "tone": spec.get("tone")}]
        if not isinstance(raw, list) or not 1 <= len(raw) <= 4:
            raise ValueError("'bars' must be a list of 1 to 4 bars")
        bars = []
        for number, item in enumerate(raw, start=1):
            if not isinstance(item, dict):
                raise ValueError(f"bar {number} must be a set of fields")
            try:
                bars.append({
                    "label": clean_text(item, "label", 40, required=True),
                    "value": number_value(item, "value", 0, max_value),
                    "tone": choice(item, "tone", TONES, "cyan"),
                })
            except ValueError as exc:
                raise ValueError(f"bar {number}: {exc}") from None
        return {
            "title": clean_text(spec, "title", 40),
            "bars": bars,
            "max_value": max_value,
            "unit": clean_text(spec, "unit", 4) if "unit" in spec else "%",
            "decimals": int(number_value(spec, "decimals", 0, 2, required=False, default=0)),
            "grouping": choice(spec, "grouping", GROUPINGS, "indian"),
            "numerals": choice(spec, "numerals", NUMERALS, "latin"),
        }

    def __init__(self, theme, spec, box):
        super().__init__(theme, spec, box)
        self.clean = self.validate(spec)
        self._fills: dict = {}
        self._build()

    def _build(self) -> None:
        th, c = self.theme, self.clean
        self._strip = th.px(16)
        pad = th.padding
        self._inner = inner = self.w - 2 * pad - self._strip
        self._bar_h = th.px(34)
        row_gap, line_gap = th.px(40), th.px(10)
        title_color = th.tone_color(c["bars"][0]["tone"])
        self._track = rounded_rect_sprite(th, inner, self._bar_h, self._bar_h // 2,
                                          blend(th.color("card"), th.color("background"), 0.55))

        for scale in _FIT_SCALES:
            label_font = th.font("body", "body", scale)
            value_font = th.font("heading", "title", scale)
            label_h = round(th.size("body", scale) * 1.45)
            title, title_h, _ = stack_text(th, [{"text": c["title"], "font": "heading", "size": "title",
                                                 "color": title_color, "group": 0, "spacing": 1.38}],
                                           inner, scale, "left")
            rows, fits = [], True
            y = pad + title_h + (round(pad * 0.5) if title_h else 0)
            for bar in c["bars"]:
                tone = th.tone_color(bar["tone"])
                number = NumberText(value_font, tone, "", c["unit"], c["decimals"], c["grouping"], c["numerals"])
                if label_font.getlength(bar["label"]) + number.width(bar["value"]) + th.px(24) > inner:
                    fits = False
                layer, (dx, dy) = text_layer(bar["label"], label_font, th.color("text"))
                rows.append({"layer": layer, "dx": dx, "dy": dy, "number": number, "tone": tone,
                             "bar": bar, "label_y": y, "bar_y": y + label_h + line_gap})
                y += label_h + line_gap + self._bar_h + row_gap
            card_h = y - row_gap + pad
            if fits and card_h <= self.h:
                break
        else:
            log.warning("Progress bars do not fit their box even at the smallest size: %s", c)

        self.fit_scale, self.card_height = scale, card_h
        self._title, self._rows = title, rows
        self._card, self._margin = tone_card(th, self.w, card_h, title_color)
        self._card_y = self.y + (self.h - card_h) / 2

    def _fill(self, width: int, tone) -> Image.Image:
        key = (width, tone)
        if key not in self._fills:
            self._fills[key] = rounded_rect_sprite(self.theme, width, self._bar_h, self._bar_h // 2, tone)
        return self._fills[key]

    def draw(self, frame: Image.Image, t: float, duration: float) -> None:
        th, c = self.theme, self.clean
        dx, dy, fade = card_entrance(th, t, "bottom")
        composite(frame, self._card, self.x - self._margin + dx, self._card_y - self._margin + dy, alpha=fade)

        origin_x = self.x + th.padding + self._strip
        draw_pieces(frame, self._title, th, origin_x, self._card_y + th.padding, t, th.reveal * 0.45, dx=dx, dy=dy)

        for index, row in enumerate(self._rows):
            start = th.reveal * 0.45 + index * th.stagger * 2
            row_fade = ease("out_quad", progress(t, start, th.fade))
            filled = ease("out_cubic", progress(t, start + 0.1, th.bar_seconds))
            top = self._card_y + dy

            composite(frame, row["layer"], origin_x - row["dx"], top + row["label_y"] - row["dy"], alpha=row_fade)
            composite(frame, self._track, origin_x, top + row["bar_y"], alpha=row_fade)

            ratio = row["bar"]["value"] / c["max_value"]
            width = round(self._inner * ratio * filled)
            if width >= 2:
                composite(frame, self._fill(max(width, self._bar_h), row["tone"]), origin_x, top + row["bar_y"],
                          alpha=row_fade)

            current = row["bar"]["value"] * filled
            number = row["number"]
            number.draw(frame, current, origin_x + self._inner - number.width(current) / 2,
                        top + row["label_y"], alpha=row_fade)