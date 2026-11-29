"""checklist.py - A card with a title and 2 to 5 safety steps. Each step appears with a highlight
sweep, and its checkmark draws itself. Steps appear one at a time.

Scene data:  {"title": "3 सुरक्षा टिप्स", "tone": "success",
              "items": ["अनजान लिंक न खोलें", "पिन किसी को न बताएं"],
              "times": [0.8, 2.0]}      <- optional: when each item appears (seconds into the scene)
Without 'times' the items are spread over the first 70% of the scene.
"""
from __future__ import annotations

from PIL import Image

from src.utils.logger import get_logger
from src.video.gfx.components.base import Component, choice, clean_text, number_value
from src.video.gfx.components.textblocks import card_entrance, draw_pieces, stack_text
from src.video.gfx.easing import ease, progress
from src.video.gfx.icons import ICON_STEPS, icon_sprite
from src.video.gfx.layers import composite, rounded_rect_sprite, tone_card
from src.video.gfx.theme import TONES

log = get_logger(__name__)

_FIT_SCALES = (1.0, 0.9, 0.8, 0.7, 0.6, 0.5)


class Checklist(Component):
    visual_type = "checklist"

    @staticmethod
    def validate(spec: dict) -> dict:
        raw = spec.get("items")
        if not isinstance(raw, list) or not 2 <= len(raw) <= 5:
            raise ValueError("'items' must be a list of 2 to 5 items")
        items = []
        for number, item in enumerate(raw, start=1):
            text = " ".join(str(item).split()) if isinstance(item, (str, int, float)) else ""
            if not text:
                raise ValueError(f"item {number} is empty or not text")
            if len(text) > 60:
                raise ValueError(f"item {number} is too long ({len(text)} characters, the maximum is 60)")
            items.append(text)
        times = spec.get("times")
        if times is not None:
            if not isinstance(times, list) or len(times) != len(items):
                raise ValueError("'times' must be a list with one number per item")
            try:
                times = [number_value({"t": value}, "t", 0, 600) for value in times]
            except ValueError:
                raise ValueError("'times' must be numbers between 0 and 600") from None
        return {
            "title": clean_text(spec, "title", 40),
            "items": items,
            "tone": choice(spec, "tone", TONES, "success"),
            "times": times,
        }

    def __init__(self, theme, spec, box):
        super().__init__(theme, spec, box)
        self.clean = self.validate(spec)
        self._build()

    def _build(self) -> None:
        th, c = self.theme, self.clean
        tone = self._tone = th.tone_color(c["tone"])
        self._strip = th.px(16)
        pad = th.padding
        self._inner = inner = self.w - 2 * pad - self._strip
        row_gap = round(pad * 0.55)

        for scale in _FIT_SCALES:
            icon = round(th.size("title", scale) * 1.15)
            title, title_h, _ = stack_text(th, [{"text": c["title"], "font": "heading", "size": "title",
                                                 "color": tone, "group": 0, "spacing": 1.38}], inner, scale, "left")
            blocks = [{"text": text, "font": "body", "size": "title", "color": th.color("text"),
                       "indent": icon + th.px(20), "group": i, "key": i, "spacing": 1.4}
                      for i, text in enumerate(c["items"])]
            rows, rows_h, tops = stack_text(th, blocks, inner, scale, "left", gap=row_gap)
            y = pad
            ys = {"title": y}
            y += title_h + (round(pad * 0.6) if title_h else 0)
            ys["rows"] = y
            card_h = y + rows_h + pad
            if card_h <= self.h:
                break
        else:
            log.warning("Checklist does not fit its box even at the smallest size: %s", c)

        self.fit_scale, self.card_height = scale, card_h
        self._icon, self._line_h = icon, round(th.size("title", scale) * 1.4)
        self._title, self._rows, self._tops, self._ys = title, rows, tops, ys
        self._card, self._margin = tone_card(th, self.w, card_h, tone)
        self._card_y = self.y + (self.h - card_h) / 2

        # the highlight bar that sweeps across each row
        self._highlights = []
        for i in range(len(c["items"])):
            top = tops[i]
            bottom = (tops[i + 1] - row_gap) if i + 1 < len(c["items"]) else rows_h
            height = max(th.px(40), bottom - top + th.px(12))
            self._highlights.append((top - th.px(6), rounded_rect_sprite(th, inner + th.px(24), height, th.px(18), tone)))

    def _default_times(self, duration: float) -> list[float]:
        count = len(self.clean["items"])
        first = 0.7
        window = max(1.0, duration * 0.7 - first)
        step = max(0.5, window / count)
        return [first + i * step for i in range(count)]

    def draw(self, frame: Image.Image, t: float, duration: float) -> None:
        th = self.theme
        dx, dy, fade = card_entrance(th, t, "bottom")
        composite(frame, self._card, self.x - self._margin + dx, self._card_y - self._margin + dy, alpha=fade)

        origin_x = self.x + th.padding + self._strip
        draw_pieces(frame, self._title, th, origin_x, self._card_y + self._ys["title"], t,
                    th.reveal * 0.45, dx=dx, dy=dy)

        starts = self.clean["times"] or self._default_times(duration)
        rows_y = self._card_y + self._ys["rows"] + dy
        for index, start in enumerate(starts):
            top, bar = self._highlights[index]
            sweep = ease("in_out_cubic", progress(t, start, 0.5))
            faded = 1.0 - ease("out_quad", progress(t, start + 0.5, 0.5))
            if sweep > 0 and faded > 0:
                part = bar.crop((0, 0, max(1, int(bar.width * sweep)), bar.height))
                composite(frame, part, origin_x - th.px(12) + dx, rows_y + top, alpha=0.16 * faded)

            pieces = [p for p in self._rows if p.group == index]
            draw_pieces(frame, pieces, th, origin_x, rows_y - dy, t, start, dx=dx, dy=dy)
            step = round(ICON_STEPS * ease("out_quad", progress(t, start + 0.15, 0.5)))
            badge = icon_sprite("check_badge", self._icon, self._tone, step, 4)
            composite(frame, badge, origin_x + dx,
                      rows_y + self._tops[index] + (self._line_h - self._icon) / 2,
                      alpha=ease("out_quad", progress(t, start, th.fade)))