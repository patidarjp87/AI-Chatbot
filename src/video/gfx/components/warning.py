"""warning.py - A warning card: a pulsing warning icon, a title, a short text, and up to four
"do not do this" lines whose crosses draw themselves one after another.

Scene data:  {"severity": "danger", "title": "यह कभी न करें", "text": "...",
              "items": ["यूपीआई पिन डालना", "ओटीपी बताना"]}
severity: warning (amber) or danger (red).
"""
from __future__ import annotations

from PIL import Image

from src.utils.logger import get_logger
from src.video.gfx.components.base import Component, choice, clean_text
from src.video.gfx.components.textblocks import card_entrance, draw_pieces, stack_text
from src.video.gfx.easing import ease, lerp, progress, pulse
from src.video.gfx.icons import ICON_STEPS, icon_sprite
from src.video.gfx.layers import composite, tone_card

log = get_logger(__name__)

_FIT_SCALES = (1.0, 0.9, 0.8, 0.7, 0.6, 0.5)


class WarningCard(Component):
    visual_type = "warning"

    @staticmethod
    def validate(spec: dict) -> dict:
        raw = spec.get("items") or []
        if not isinstance(raw, list) or len(raw) > 4:
            raise ValueError("'items' must be a list of at most 4 lines")
        items = []
        for number, item in enumerate(raw, start=1):
            text = " ".join(str(item).split()) if isinstance(item, (str, int, float)) else ""
            if not text:
                raise ValueError(f"item {number} is empty or not text")
            if len(text) > 50:
                raise ValueError(f"item {number} is too long ({len(text)} characters, the maximum is 50)")
            items.append(text)
        return {
            "severity": choice(spec, "severity", ("warning", "danger"), "danger"),
            "title": clean_text(spec, "title", 40, required=True),
            "text": clean_text(spec, "text", 120),
            "items": items,
        }

    def __init__(self, theme, spec, box):
        super().__init__(theme, spec, box)
        self.clean = self.validate(spec)
        self._build()

    def _build(self) -> None:
        th, c = self.theme, self.clean
        tone = self._tone = th.tone_color(c["severity"])
        self._strip = th.px(16)
        pad = th.padding
        inner = self.w - 2 * pad - self._strip
        gap = round(pad * 0.4)

        for scale in _FIT_SCALES:
            icon_size = max(24, round(th.px(130) * scale))
            item_icon = round(th.size("title", scale))
            head, head_h, _ = stack_text(th, [
                {"text": c["title"], "font": "heading", "size": "subheading", "color": tone, "group": 0, "spacing": 1.3},
                {"text": c["text"], "font": "body", "size": "body", "color": th.color("text_secondary"),
                 "group": 1, "spacing": 1.45}], inner, scale, "center")
            blocks = [{"text": text, "font": "body", "size": "title", "color": th.color("text"),
                       "indent": item_icon + th.px(16), "group": i, "key": i, "spacing": 1.4}
                      for i, text in enumerate(c["items"])]
            rows, rows_h, tops = stack_text(th, blocks, inner, scale, "left", gap=round(pad * 0.5))
            y = pad
            ys = {"icon": y}
            y += icon_size + gap
            ys["head"] = y
            y += head_h + (gap if rows_h else 0)
            ys["rows"] = y
            card_h = y + rows_h + pad
            if card_h <= self.h:
                break
        else:
            log.warning("Warning card does not fit its box even at the smallest size: %s", c)

        self.fit_scale, self.card_height = scale, card_h
        self._icon_size, self._item_icon, self._line_h = icon_size, item_icon, round(th.size("title", scale) * 1.4)
        self._head, self._rows, self._tops, self._ys = head, rows, tops, ys
        self._card, self._margin = tone_card(th, self.w, card_h, tone)
        self._card_y = self.y + (self.h - card_h) / 2

    def draw(self, frame: Image.Image, t: float, duration: float) -> None:
        th = self.theme
        dx, dy, fade = card_entrance(th, t, "bottom")
        composite(frame, self._card, self.x - self._margin + dx, self._card_y - self._margin + dy, alpha=fade)

        # the icon pops in, then pulses gently
        pop = lerp(0.6, 1.0, ease("out_back", progress(t, 0.1, th.reveal)))
        settle = th.reveal + 0.2
        pulse_scale = pulse(t - settle, th.pulse_seconds, 0.07) if t > settle else 1.0
        icon = icon_sprite("warning", self._icon_size, self._tone, ICON_STEPS, 4)
        icon_x = self.x + (self.w + self._strip) / 2 - self._icon_size / 2 + dx
        composite(frame, icon, icon_x, self._card_y + self._ys["icon"] + dy,
                  alpha=ease("out_quad", progress(t, 0.1, th.fade)), scale=pop * pulse_scale)

        origin_x = self.x + th.padding + self._strip
        start = th.reveal * 0.45
        draw_pieces(frame, self._head, th, origin_x, self._card_y + self._ys["head"], t, start, dx=dx, dy=dy)

        rows_y = self._card_y + self._ys["rows"]
        for index in range(len(self.clean["items"])):
            row_start = start + 0.5 + index * th.stagger * 2
            pieces = [p for p in self._rows if p.group == index]
            draw_pieces(frame, pieces, th, origin_x, rows_y, t, row_start, dx=dx, dy=dy)
            step = round(ICON_STEPS * ease("out_quad", progress(t, row_start + 0.1, 0.45)))
            cross = icon_sprite("cross", self._item_icon, self._tone, step, 4)
            composite(frame, cross, origin_x + dx, rows_y + self._tops[index] + (self._line_h - self._item_icon) / 2 + dy,
                      alpha=ease("out_quad", progress(t, row_start, th.fade)))