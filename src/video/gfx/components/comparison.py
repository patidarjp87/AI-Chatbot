"""comparison.py - Two or three cards side by side (stacked on a tall Short), with a VS badge
between them. After they appear, one card can be emphasised: the others dim and it glows and pulses.

Scene data:  {"versus": "VS", "focus": 2, "direction": "auto",
              "items": [{"label": "असुरक्षित", "value": "", "text": "...", "tone": "danger", "icon": "cross"},
                        {"label": "सुरक्षित", "text": "...", "tone": "success", "icon": "check"}]}
icon: none | check | cross | warning.   focus: 1 = first card, 2 = second card...
"""
from __future__ import annotations

import math

from PIL import Image

from src.utils.drawing import text_layer
from src.utils.logger import get_logger
from src.video.gfx.components.base import Component, choice, clean_text, number_value
from src.video.gfx.components.textblocks import card_entrance, draw_pieces, stack_text
from src.video.gfx.easing import ease, progress
from src.video.gfx.icons import ICON_STEPS, icon_sprite
from src.video.gfx.layers import circle_sprite, composite, glow_sprite, tone_card
from src.video.gfx.theme import TONES

log = get_logger(__name__)

_FIT_SCALES = (1.0, 0.9, 0.8, 0.7, 0.6, 0.5)
_ICONS = ("none", "check", "cross", "warning")
_DEFAULT_TONES = ("cyan", "teal", "warning")


class Comparison(Component):
    visual_type = "comparison"

    @staticmethod
    def validate(spec: dict) -> dict:
        raw = spec.get("items")
        if not isinstance(raw, list) or not 2 <= len(raw) <= 3:
            raise ValueError("'items' must be a list of 2 or 3 items")
        items = []
        for number, item in enumerate(raw, start=1):
            if not isinstance(item, dict):
                raise ValueError(f"item {number} must be a set of fields")
            try:
                items.append({
                    "label": clean_text(item, "label", 30, required=True),
                    "value": clean_text(item, "value", 20),
                    "text": clean_text(item, "text", 90),
                    "tone": choice(item, "tone", TONES, _DEFAULT_TONES[number - 1]),
                    "icon": choice(item, "icon", _ICONS, "none"),
                })
            except ValueError as exc:
                raise ValueError(f"item {number}: {exc}") from None
        focus = int(number_value(spec, "focus", 1, len(items), required=False, default=0) or 0)
        return {
            "items": items,
            "versus": clean_text(spec, "versus", 6) or "VS",
            "focus": focus,
            "direction": choice(spec, "direction", ("auto", "column", "row"), "auto"),
        }

    def __init__(self, theme, spec, box):
        super().__init__(theme, spec, box)
        self.clean = self.validate(spec)
        self._build()

    def _plan(self, scale: float) -> dict:
        """Work out the card sizes and positions at one text size."""
        th, c = self.theme, self.clean
        n = len(c["items"])
        pad, strip = th.padding, th.px(16)
        direction = c["direction"] if c["direction"] != "auto" else ("column" if self.h >= self.w else "row")
        gap = th.px(72)
        card_w = self.w if direction == "column" else int((self.w - gap * (n - 1)) / n)
        inner = card_w - 2 * pad - strip
        icon_size = round(th.size("title", scale))

        stacks = []
        for item in c["items"]:
            indent = icon_size + th.px(14) if item["icon"] != "none" else 0
            blocks = [
                {"text": item["label"], "font": "heading", "size": "title", "color": th.tone_color(item["tone"]),
                 "indent": indent, "group": 0, "spacing": 1.38},
                {"text": item["value"], "font": "heading", "size": "subheading", "color": th.color("text"),
                 "group": 1, "spacing": 1.3},
                {"text": item["text"], "font": "body", "size": "body", "color": th.color("text_secondary"),
                 "group": 2, "spacing": 1.45},
            ]
            pieces, height, _ = stack_text(th, blocks, inner, scale, "left")
            stacks.append((pieces, height))

        card_h = max(height for _, height in stacks) + 2 * pad
        if direction == "column":
            total = n * card_h + gap * (n - 1)
            fits = total <= self.h
            top = self.y + (self.h - total) / 2
            positions = [(self.x, top + i * (card_h + gap)) for i in range(n)]
        else:
            fits = card_h <= self.h
            top = self.y + (self.h - card_h) / 2
            positions = [(self.x + i * (card_w + gap), top) for i in range(n)]
        return {"direction": direction, "gap": gap, "card_w": card_w, "card_h": card_h, "inner": inner,
                "icon_size": icon_size, "strip": strip, "stacks": stacks, "positions": positions, "fits": fits}

    def _build(self) -> None:
        th, c = self.theme, self.clean
        for scale in _FIT_SCALES:
            plan = self._plan(scale)
            if plan["fits"]:
                break
        else:
            log.warning("Comparison does not fit its box even at the smallest size: %s", c)
        self.fit_scale, self.plan = scale, plan
        self.card_height = plan["card_h"]
        self._focus = c["focus"] - 1 if c["focus"] else None

        self._cards = []
        for index, (item, (pieces, _), (x, y)) in enumerate(zip(c["items"], plan["stacks"], plan["positions"])):
            tone = th.tone_color(item["tone"])
            sprite, margin = tone_card(th, plan["card_w"], plan["card_h"], tone)
            glow, glow_margin = (None, 0)
            if self._focus == index:
                glow, glow_margin = glow_sprite(th, plan["card_w"], plan["card_h"], tone)
            self._cards.append({"sprite": sprite, "margin": margin, "glow": glow, "glow_margin": glow_margin,
                                "pieces": pieces, "x": x, "y": y, "tone": tone, "icon": item["icon"]})

        # the VS badge
        d = th.px(96)
        badge = circle_sprite(th, d, th.color("background_secondary"), ring=th.color("card_border"), ring_width=3)
        font = th.font("heading", "small", scale)
        layer, (ox, oy) = text_layer(c["versus"], font, th.color("text"))
        text_x = (d - font.getlength(c["versus"])) / 2
        text_y = (d - th.size("small", scale) * 1.25) / 2
        badge.paste(layer, (round(text_x - ox), round(text_y - oy)), layer)
        self._badge, self._badge_d = badge, d

    def draw(self, frame: Image.Image, t: float, duration: float) -> None:
        th, plan = self.theme, self.plan
        n = len(self._cards)
        step_delay = th.reveal * 0.8
        focus_at = (n - 1) * step_delay + th.reveal + 0.5
        line_h = round(th.size("title", self.fit_scale) * 1.38)

        for index, card in enumerate(self._cards):
            delay = index * step_delay
            enter = ("left" if index % 2 == 0 else "right") if plan["direction"] == "column" else "bottom"
            dx, dy, fade = card_entrance(th, t, enter, delay)
            dim = 1.0
            if self._focus is not None and index != self._focus:
                dim = 1.0 - 0.55 * ease("in_out_sine", progress(t, focus_at, 0.5))
            x, y = card["x"], card["y"]

            if card["glow"] is not None:   # the emphasised card glows and pulses gently
                swing = 0.5 - 0.5 * math.cos(2 * math.pi * max(0.0, t - focus_at) / th.pulse_seconds)
                glow_alpha = ease("out_quad", progress(t, focus_at, 0.4)) * (0.15 + 0.30 * swing)
                composite(frame, card["glow"], x - card["glow_margin"] + dx, y - card["glow_margin"] + dy,
                          alpha=glow_alpha)
            composite(frame, card["sprite"], x - card["margin"] + dx, y - card["margin"] + dy, alpha=fade * dim)

            origin_x = x + th.padding + plan["strip"]
            origin_y = y + th.padding
            draw_pieces(frame, card["pieces"], th, origin_x, origin_y, t, start=delay + th.reveal * 0.45,
                        alpha=dim, dx=dx, dy=dy)
            if card["icon"] != "none":
                step = round(ICON_STEPS * ease("out_quad", progress(t, delay + th.reveal * 0.6, 0.5)))
                icon = icon_sprite(card["icon"], plan["icon_size"], card["tone"], step, 4)
                composite(frame, icon, origin_x + dx, origin_y + (line_h - plan["icon_size"]) / 2 + dy,
                          alpha=fade * dim)

        for index in range(n - 1):   # the VS badges pop in between the cards
            x, y = self._cards[index]["x"], self._cards[index]["y"]
            if plan["direction"] == "column":
                cx, cy = x + plan["card_w"] / 2, y + plan["card_h"] + plan["gap"] / 2
            else:
                cx, cy = x + plan["card_w"] + plan["gap"] / 2, y + plan["card_h"] / 2
            pop = ease("out_back", progress(t, (index + 1) * step_delay + 0.1, 0.45))
            composite(frame, self._badge, cx - self._badge_d / 2, cy - self._badge_d / 2,
                      alpha=min(1.0, pop * 2), scale=max(0.01, pop))