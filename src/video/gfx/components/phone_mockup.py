"""phone_mockup.py - An original, illustrative phone showing a fictional screen that builds up step
by step, with an optional callout card (below the phone, or beside it on a wide box).

Scene data (flat):
  {"screen": "payment_request" | "pin_entry" | "message" | "result",
   "title": "...",                                  <- optional small heading above the phone
   "callout": {"text": "...", "tone": "danger", "start": 2.5},   <- optional; 'start' in seconds
   ...the fields of the chosen screen (see phone_screens.py)...}
All screens are illustrative: no real app, bank, or government interface or logo.
"""
from __future__ import annotations

from PIL import Image

from src.utils.drawing import blend
from src.utils.logger import get_logger
from src.video.gfx.components.base import Component, choice, clean_text, number_value
from src.video.gfx.components.phone_screens import SCREENS
from src.video.gfx.components.textblocks import card_entrance, draw_pieces, stack_text
from src.video.gfx.draw_utils import blit
from src.video.gfx.layers import card_shadow_margin, composite, rounded_card, rounded_rect_sprite, tone_card
from src.video.gfx.shapes import panel_sprite
from src.video.gfx.theme import TONES

log = get_logger(__name__)

_FIT_SCALES = (1.0, 0.9, 0.8, 0.7, 0.6, 0.5)


class PhoneMockup(Component):
    visual_type = "phone_mockup"

    @staticmethod
    def validate(spec: dict) -> dict:
        name = str(spec.get("screen") or "").lower()
        if name not in SCREENS:
            raise ValueError(f"'screen' must be one of: {', '.join(SCREENS)} (got '{name}')")
        fields = SCREENS[name].validate(spec)
        callout = spec.get("callout")
        if callout is not None:
            if not isinstance(callout, dict):
                raise ValueError("'callout' must be a set of fields")
            callout = {
                "text": clean_text(callout, "text", 90, required=True),
                "tone": choice(callout, "tone", TONES, "danger"),
                "start": number_value(callout, "start", 0, 600, required=False, default=None),
            }
        return {"screen": name, "fields": fields, "title": clean_text(spec, "title", 40), "callout": callout}

    def __init__(self, theme, spec, box):
        super().__init__(theme, spec, box)
        self.clean = self.validate(spec)
        self._build()

    def _layout(self, scale: float) -> dict:
        """Work out where the title, phone and callout go at one text size."""
        th, c = self.theme, self.clean
        pad, strip, gap = round(th.padding * 0.7), th.px(16), th.px(36)
        callout_gap = max(gap, card_shadow_margin(th))
        wide = self.w > self.h * 1.2
        co = c["callout"]

        title, title_h, _ = stack_text(th, [{"text": c["title"], "font": "heading", "size": "title",
                                             "color": th.color("cyan"), "group": 0, "spacing": 1.38}],
                                       self.w, scale, "center")
        title_gap = gap if title_h else 0

        def callout_text(width):
            return stack_text(th, [{"text": co["text"], "font": "heading", "size": "title",
                                    "color": th.color("text"), "group": 0, "spacing": 1.38}],
                              width - 2 * pad - strip, scale, "left")

        callout = None
        if wide:
            phone_h = self.h - title_h - title_gap
            phone_w = phone_h * th.phone_aspect
            if co:
                c_w = self.w - phone_w - 2 * gap
                pieces, text_h, _ = callout_text(c_w)
                c_h = text_h + 2 * pad
                fits = phone_h > 0 and c_w >= th.px(320) and c_h <= self.h
                phone_x = self.x
            else:
                fits = phone_h > 0
                phone_x = self.x + (self.w - phone_w) / 2
            phone_y = self.y + title_h + title_gap
            if co:
                callout = {"x": phone_x + phone_w + 2 * gap, "y": phone_y + (phone_h - c_h) / 2,
                           "w": c_w, "h": c_h, "pieces": pieces}
            title_y = self.y
        else:
            c_h, pieces = 0, []
            if co:
                pieces, text_h, _ = callout_text(self.w)
                c_h = text_h + 2 * pad
            avail = self.h - title_h - title_gap - (c_h + callout_gap if co else 0)
            phone_h = avail
            phone_w = phone_h * th.phone_aspect
            if phone_w > self.w * th.phone_max_width:
                phone_w = self.w * th.phone_max_width
                phone_h = phone_w / th.phone_aspect
            fits = phone_h >= self.h * 0.5
            total = title_h + title_gap + phone_h + (callout_gap + c_h if co else 0)
            top = self.y + (self.h - total) / 2
            title_y = top
            phone_x, phone_y = self.x + (self.w - phone_w) / 2, top + title_h + title_gap
            if co:
                callout = {"x": self.x, "y": phone_y + phone_h + callout_gap,
                           "w": self.w, "h": c_h, "pieces": pieces}
        return {"wide": wide, "fits": fits, "title": title, "title_y": title_y, "phone_x": phone_x,
                "phone_y": phone_y, "phone_w": phone_w, "phone_h": phone_h, "callout": callout,
                "pad": pad, "strip": strip}

    def _build(self) -> None:
        th, c = self.theme, self.clean
        for scale in _FIT_SCALES:
            layout = self._layout(scale)
            if layout["fits"]:
                break
        else:
            log.warning("Phone mockup does not fit its box even at the smallest size: %s", c["screen"])
        self.layout, self.fit_scale = layout, scale

        pw, ph = round(layout["phone_w"]), round(layout["phone_h"])
        self.phone_height, bezel = ph, th.phone_bezel
        body_color = blend(th.color("background"), (0, 0, 0), 0.55)
        self._body, self._margin = rounded_card(th, pw, ph, body_color, th.color("card_border"))
        sw, sh = pw - 2 * bezel, ph - 2 * bezel
        screen_bg = panel_sprite(th, sw, sh, max(8, th.radius - bezel // 2),
                                 fill=blend(th.color("background"), th.color("card"), 0.25))
        blit(self._body, screen_bg, self._margin + bezel, self._margin + bezel)
        notch = rounded_rect_sprite(th, round(sw * 0.26), max(8, th.px(14)), th.px(7), body_color)
        blit(self._body, notch, self._margin + (pw - notch.width) // 2, self._margin + bezel + th.px(10))

        self._bezel = bezel
        self.screen_xy = (layout["phone_x"] + bezel, layout["phone_y"] + bezel)
        u = sw / max(1, th.px(504))   # 1.0 when the screen is as wide as the design reference
        self._screen = SCREENS[c["screen"]](th, sw, sh, c["fields"], u)

        self._callout_card = None
        if layout["callout"] is not None:
            tone = th.tone_color(c["callout"]["tone"])
            box = layout["callout"]
            self._callout_card, self._callout_margin = tone_card(th, round(box["w"]), round(box["h"]), tone)

    def draw(self, frame: Image.Image, t: float, duration: float) -> None:
        th, layout = self.theme, self.layout
        draw_pieces(frame, layout["title"], th, self.x, layout["title_y"], t, 0.0)

        dx, dy, fade = card_entrance(th, t, "bottom")
        composite(frame, self._body, layout["phone_x"] - self._margin + dx, layout["phone_y"] - self._margin + dy,
                  alpha=fade)
        self._screen.draw(frame, t, self.screen_xy[0] + dx, self.screen_xy[1] + dy, fade, th.reveal * 0.6)

        if self._callout_card is not None:
            box, co = layout["callout"], self.clean["callout"]
            start = co["start"] if co["start"] is not None else th.reveal * 0.6 + self._screen.callout_at
            cdx, cdy, cfade = card_entrance(th, t, "bottom", start)
            composite(frame, self._callout_card, box["x"] - self._callout_margin + cdx,
                      box["y"] - self._callout_margin + cdy, alpha=cfade)
            draw_pieces(frame, box["pieces"], th, box["x"] + layout["pad"] + layout["strip"], box["y"] + layout["pad"],
                        t, start + th.reveal * 0.45, dx=cdx, dy=cdy)