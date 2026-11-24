"""timeline.py - Steps or events along a line. The line draws itself from marker to marker, each
marker pops in with a number, and its text slides in beside (or below) it.

Scene data:  {"title": "...", "numbered": true, "highlight": 2, "direction": "auto",
              "items": [{"label": "रुकें", "text": "...", "tone": "cyan"}, ...],
              "times": [0.5, 1.6, 2.7]}      <- optional: when each item appears (seconds)
2 to 5 items.
"""
from __future__ import annotations

from PIL import Image

from src.utils.drawing import text_layer
from src.utils.logger import get_logger
from src.video.gfx.components.base import Component, choice, clean_text, number_value
from src.video.gfx.components.common import default_starts, pick_direction, read_times, swing
from src.video.gfx.components.textblocks import draw_pieces, stack_text
from src.video.gfx.connectors import Connector, glow_circle
from src.video.gfx.draw_utils import blit
from src.video.gfx.easing import ease, progress
from src.video.gfx.layers import circle_sprite, composite
from src.video.gfx.theme import TONES

log = get_logger(__name__)

_FIT_SCALES = (1.0, 0.9, 0.8, 0.7, 0.6, 0.5)


class Timeline(Component):
    visual_type = "timeline"

    @staticmethod
    def validate(spec: dict) -> dict:
        raw = spec.get("items")
        if not isinstance(raw, list) or not 2 <= len(raw) <= 5:
            raise ValueError("'items' must be a list of 2 to 5 items")
        items = []
        for number, item in enumerate(raw, start=1):
            if not isinstance(item, dict):
                raise ValueError(f"item {number} must be a set of fields")
            try:
                items.append({
                    "label": clean_text(item, "label", 30, required=True),
                    "text": clean_text(item, "text", 80),
                    "tone": choice(item, "tone", TONES, "cyan"),
                })
            except ValueError as exc:
                raise ValueError(f"item {number}: {exc}") from None
        numbered = spec.get("numbered", True)
        if not isinstance(numbered, bool):
            raise ValueError("'numbered' must be true or false")
        return {
            "title": clean_text(spec, "title", 40),
            "items": items,
            "numbered": numbered,
            "direction": choice(spec, "direction", ("auto", "column", "row"), "auto"),
            "highlight": int(number_value(spec, "highlight", 1, len(items), required=False, default=0) or 0),
            "times": read_times(spec, len(items)),
        }

    def __init__(self, theme, spec, box):
        super().__init__(theme, spec, box)
        self.clean = self.validate(spec)
        self._build()

    def _plan(self, scale: float) -> dict:
        th, c = self.theme, self.clean
        items, n = c["items"], len(c["items"])
        direction = pick_direction(c["direction"], self.w, self.h)
        m = round(th.px(84) * scale)
        text_gap, gap = round(th.padding * 0.2), th.px(8)
        title, title_h, _ = stack_text(th, [{"text": c["title"], "font": "heading", "size": "title",
                                             "color": th.color("cyan"), "group": 0, "spacing": 1.38}],
                                       self.w, scale, "center")
        title_gap = round(th.padding * 0.5) if title_h else 0

        def blocks(item):
            return [{"text": item["label"], "font": "heading", "size": "title", "color": th.tone_color(item["tone"]),
                     "group": 0, "spacing": 1.38},
                    {"text": item["text"], "font": "body", "size": "body", "color": th.color("text_secondary"),
                     "group": 1, "spacing": 1.45}]

        markers, texts, stacks = [], [], []
        if direction == "column":
            text_w = self.w - m - th.px(30)
            stacks = [stack_text(th, blocks(item), text_w, scale, "left", gap=text_gap) for item in items]
            line_h = round(th.size("title", scale) * 1.38)
            offset = max(0, (m - line_h) / 2)
            item_hs = [max(m, offset + h) for _, h, _ in stacks]
            link = th.px(44)
            total = title_h + title_gap + sum(item_hs) + link * (n - 1)
            fits = total <= self.h
            top = self.y + (self.h - total) / 2
            y = top + title_h + title_gap
            for index in range(n):
                markers.append((self.x + m / 2, y + m / 2))
                texts.append((self.x + m + th.px(30), y + offset))
                y += item_hs[index] + link
        else:
            slot = self.w / n
            text_w = slot - th.px(16)
            stacks = [stack_text(th, blocks(item), text_w, scale, "center", gap=text_gap) for item in items]
            text_h = max(h for _, h, _ in stacks)
            total = title_h + title_gap + m + th.px(18) + text_h
            fits = total <= self.h and slot - m >= th.px(50)
            top = self.y + (self.h - total) / 2
            y = top + title_h + title_gap
            for index in range(n):
                cx = self.x + (index + 0.5) * slot
                markers.append((cx, y + m / 2))
                texts.append((cx - text_w / 2, y + m + th.px(18)))
        return {"direction": direction, "m": m, "gap": gap, "title": title, "top": top, "markers": markers,
                "texts": texts, "stacks": stacks, "fits": fits}

    def _marker(self, index: int, m: int, tone) -> Image.Image:
        th = self.theme
        sprite = circle_sprite(th, m, tone)
        ink = th.color("background")
        if self.clean["numbered"]:
            scale = m * 0.52 / th.size("title")
            font = th.font("heading", "title", scale)
            text = str(index + 1)
            layer, (dx, dy) = text_layer(text, font, ink)
            blit(sprite, layer, round((m - font.getlength(text)) / 2 - dx),
                 round((m - th.size("title", scale) * 1.3) / 2 - dy))
        else:
            dot = circle_sprite(th, round(m * 0.34), ink)
            blit(sprite, dot, (m - dot.width) // 2, (m - dot.height) // 2)
        return sprite

    def _build(self) -> None:
        th, c = self.theme, self.clean
        for scale in _FIT_SCALES:
            plan = self._plan(scale)
            if plan["fits"]:
                break
        else:
            log.warning("Timeline does not fit its box even at the smallest size: %s", c["title"])
        self.fit_scale, self.plan = scale, plan
        m = plan["m"]
        tones = [th.tone_color(item["tone"]) for item in c["items"]]
        self._markers = [self._marker(i, m, tone) for i, tone in enumerate(tones)]
        self._glows = [glow_circle(th, m, tone) for tone in tones]

        self._connectors = []
        for index in range(len(c["items"]) - 1):
            (x0, y0), (x1, y1) = plan["markers"][index], plan["markers"][index + 1]
            if plan["direction"] == "column":
                start, end = (x0, y0 + m / 2 + plan["gap"]), (x1, y1 - m / 2 - plan["gap"])
            else:
                start, end = (x0 + m / 2 + plan["gap"], y0), (x1 - m / 2 - plan["gap"], y1)
            self._connectors.append(Connector(th, start, end, tones[index + 1]))

    def draw(self, frame: Image.Image, t: float, duration: float) -> None:
        th, c, plan = self.theme, self.clean, self.plan
        n, m = len(c["items"]), plan["m"]
        starts = c["times"] or default_starts(n, duration, minimum_step=1.0)
        draw_pieces(frame, plan["title"], th, self.x, plan["top"], t, 0.0)
        focus = c["highlight"] - 1 if c["highlight"] else None

        for index in range(n):
            start = starts[index]
            if index:
                self._connectors[index - 1].draw(frame, ease("in_out_cubic", progress(t, start, 0.5)),
                                                 ease("out_quad", progress(t, start - 0.1, 0.2)))
            appear = start + (0.4 if index else 0.0)
            cx, cy = plan["markers"][index]
            pop = ease("out_back", progress(t, appear, 0.45))
            if focus == index and t >= appear:
                glow = self._glows[index]
                composite(frame, glow, cx - glow.width / 2, cy - glow.height / 2,
                          alpha=0.22 + 0.22 * swing(t, appear, th.pulse_seconds))
            composite(frame, self._markers[index], cx - m / 2, cy - m / 2, alpha=min(1.0, pop * 2), scale=max(0.01, pop))

            slide = 1.0 - ease("out_cubic", progress(t, appear + 0.1, th.reveal))
            dx, dy = (slide * th.slide * 0.6, 0.0) if plan["direction"] == "column" else (0.0, slide * th.slide * 0.3)
            tx, ty = plan["texts"][index]
            draw_pieces(frame, plan["stacks"][index][0], th, tx, ty, t, appear + 0.1, dx=dx, dy=dy)