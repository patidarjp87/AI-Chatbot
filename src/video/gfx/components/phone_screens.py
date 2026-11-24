"""phone_screens.py - Original, ILLUSTRATIVE phone screens for the phone mockup.

They are made of simple shapes and text. They do NOT copy any real app, bank or government
interface and show no logos. Four screens: payment_request, pin_entry, message, result.
Each screen is built once; draw() then paints it at time t. Times are seconds after the
screen starts. Short default labels (button names and so on) are in DEFAULT_LABELS below.
"""
from __future__ import annotations

import math

from PIL import Image

from src.utils.drawing import blend, text_layer
from src.video.gfx.components.base import choice, clean_text, number_value
from src.video.gfx.components.common import swing
from src.video.gfx.components.textblocks import draw_pieces, stack_text
from src.video.gfx.draw_utils import blit
from src.video.gfx.easing import ease, progress
from src.video.gfx.icons import ICON_STEPS, icon_sprite
from src.video.gfx.layers import circle_sprite, composite
from src.video.gfx.node_icons import node_icon
from src.video.gfx.numbers import GROUPINGS, NUMERALS, NumberText
from src.video.gfx.shapes import outline_sprite, panel_sprite, ring_sprite
from src.video.gfx.theme import TONES

# Default texts. A scene can override each one with its own field.
DEFAULT_LABELS = {
    "payment_header": "भुगतान अनुरोध",
    "pay": "भुगतान करें",
    "decline": "मना करें",
    "pin_header": "पिन डालें",
    "message_input": "संदेश लिखें",
    "result_title": "भुगतान सफल",
}
# Which keypad keys flash while the dots fill. Arbitrary keys; the dots hide the digits.
PRESS_PATTERN = (5, 2, 8, 0, 3, 6)


class Highlight:
    """A pulsing outline around a rectangle, plus an optional tap ripple. Positions are relative
    to the screen."""

    def __init__(self, theme, rect, tone, radius, ripple=True):
        self.th = theme
        x, y, w, h = rect
        pad = theme.px(8)
        self.x, self.y = x - pad, y - pad
        width = max(3, theme.px(5))
        self.sprite = outline_sprite(theme, w + 2 * pad, h + 2 * pad, radius + pad, tone, width)
        self.ripple = ring_sprite(theme, max(8, round(min(w, h) * 1.3)), tone, width) if ripple else None
        self.cx, self.cy = x + w / 2, y + h / 2

    def draw(self, frame, t, start, ox, oy, alpha):
        th = self.th
        appear = ease("out_quad", progress(t, start, th.fade))
        if appear <= 0:
            return
        wave = swing(t, start, th.pulse_seconds)
        composite(frame, self.sprite, ox + self.x, oy + self.y, alpha=alpha * appear * (0.55 + 0.45 * wave))
        if self.ripple is not None:   # a ring that grows from the tapped spot and fades
            u = ((t - start) / th.pulse_seconds) % 1.0
            composite(frame, self.ripple, ox + self.cx - self.ripple.width / 2, oy + self.cy - self.ripple.height / 2,
                      alpha=alpha * appear * 0.5 * (1 - u), scale=0.6 + 0.8 * u)


class Screen:
    name = ""

    def __init__(self, theme, w, h, fields, u):
        self.th, self.w, self.h, self.f, self.u = theme, int(w), int(h), fields, u
        self.pad = round(0.06 * self.w)
        self.inner = self.w - 2 * self.pad
        self.top = round(0.055 * self.h)     # keeps clear of the phone's notch
        self.tone = theme.tone_color(fields["tone"])
        self.highlight = None
        self.callout_at = 1.5                # when the callout card should appear (seconds after the screen starts)
        self._build()

    def _build(self) -> None:
        raise NotImplementedError

    def draw(self, frame, t, ox, oy, alpha, start) -> None:
        raise NotImplementedError

    # ----- helpers -----
    def text(self, text, kind, size, base, color, width, align="left", spacing=1.35):
        """Text laid out in `width` pixels. Returns (pieces, height). `base` scales the size with the phone."""
        pieces, height, _ = stack_text(
            self.th, [{"text": text, "font": kind, "size": size, "color": color, "group": 0, "spacing": spacing}],
            width, base * self.u, align)
        return pieces, height

    def fade(self, t, start):
        return ease("out_quad", progress(t, start, self.th.fade))

    def show(self, frame, pieces, x, y, t, start, alpha):
        draw_pieces(frame, pieces, self.th, x, y, t, start, alpha=alpha)

    def sprite(self, frame, sprite, x, y, t, start, alpha):
        composite(frame, sprite, x, y, alpha=alpha * self.fade(t, start))

    def header(self, label):
        """A title at the top with a thin line under it."""
        th = self.th
        self.header_p, height = self.text(label, "heading", "small", 0.95, th.color("text"), self.inner)
        self.divider = panel_sprite(th, self.inner, max(2, th.px(2)), 1, fill=th.color("card_border"))
        self.divider_y = self.top + height + th.px(10)
        self.content_y = self.divider_y + th.px(2) + round(0.02 * self.h)

    def draw_header(self, frame, t, ox, oy, alpha, start):
        self.show(frame, self.header_p, ox + self.pad, oy + self.top, t, start, alpha)
        self.sprite(frame, self.divider, ox + self.pad, oy + self.divider_y, t, start + 0.1, alpha)

    def avatar(self, diameter):
        """A round avatar with a person icon."""
        th = self.th
        sprite = circle_sprite(th, diameter, th.color("card"), ring=th.color("card_border"),
                               ring_width=max(2, th.px(3)))
        icon = node_icon(th, "person", round(diameter * 0.55), th.color("text_secondary"))
        blit(sprite, icon, (sprite.width - icon.width) // 2, (sprite.height - icon.height) // 2)
        return sprite


class PaymentRequestScreen(Screen):
    name = "payment_request"

    @staticmethod
    def validate(spec: dict) -> dict:
        return {
            "header": clean_text(spec, "header", 24) or DEFAULT_LABELS["payment_header"],
            "sender": clean_text(spec, "sender", 28, required=True),
            "sender_note": clean_text(spec, "sender_note", 34),
            "amount": number_value(spec, "amount", 0, 1e9),
            "note": clean_text(spec, "note", 60),
            "pay_label": clean_text(spec, "pay_label", 18) or DEFAULT_LABELS["pay"],
            "decline_label": clean_text(spec, "decline_label", 18) or DEFAULT_LABELS["decline"],
            "highlight": choice(spec, "highlight", ("none", "pay", "decline", "amount", "sender"), "none"),
            "tone": choice(spec, "tone", TONES, "danger"),
            "grouping": choice(spec, "grouping", GROUPINGS, "indian"),
            "numerals": choice(spec, "numerals", NUMERALS, "latin"),
        }

    def _build(self) -> None:
        th, f, W, H, pad, inner, u = self.th, self.f, self.w, self.h, self.pad, self.inner, self.u
        self.header(f["header"])
        y = self.content_y + round(0.03 * H)
        d = round(0.22 * W)
        self.avatar_sprite, self.avatar_xy = self.avatar(d), ((W - d) // 2, y)
        y += d + round(0.02 * H)
        self.name_p, h = self.text(f["sender"], "heading", "title", 0.78, th.color("text"), inner, "center")
        self.name_y = y
        y += h
        self.sub_p, h = self.text(f["sender_note"], "body", "small", 0.8, th.color("text_secondary"), inner, "center")
        self.sub_y = y
        y += h + round(0.035 * H)

        for base in (0.6, 0.5, 0.42, 0.35):   # make the amount smaller if it is very wide
            font = th.font("heading", "value", base * u)
            self.number = NumberText(font, th.color("text"), "₹", "", 0, f["grouping"], f["numerals"])
            if self.number.width(f["amount"]) <= inner:
                break
        self.amount_y = y
        self.amount_h = round(th.size("value", base * u) * 1.3)
        y += self.amount_h
        self.note_p, _ = self.text(f["note"], "body", "small", 0.85, th.color("text_secondary"), inner, "center")
        self.note_y = y

        btn_h, gap = round(0.095 * H), round(0.04 * W)
        btn_w = (inner - gap) // 2
        by = H - pad - btn_h
        decline = panel_sprite(th, btn_w, btn_h, btn_h // 2, fill=th.color("card"),
                               border=th.color("card_border"), border_width=max(2, th.px(3)))
        pay = panel_sprite(th, btn_w, btn_h, btn_h // 2, fill=self.tone)
        rects, self.buttons = {}, []
        for sprite, x, label, color, key in ((decline, pad, f["decline_label"], th.color("text"), "decline"),
                                             (pay, pad + btn_w + gap, f["pay_label"], th.color("background"), "pay")):
            pieces, ph = self.text(label, "heading", "small", 0.9, color, btn_w - th.px(20), "center")
            self.buttons.append((sprite, x, by, pieces, by + (btn_h - ph) / 2))
            rects[key] = (x, by, btn_w, btn_h, btn_h // 2)

        aw = round(self.number.width(f["amount"])) + 2 * th.px(24)
        rects["amount"] = ((W - aw) // 2, self.amount_y - th.px(6), aw, self.amount_h, th.px(24))
        rects["sender"] = (pad, self.avatar_xy[1] - th.px(10), inner,
                           self.name_y + h - self.avatar_xy[1] + th.px(20), th.px(24))
        target = f["highlight"]
        if target != "none":
            x, y0, w, hh, radius = rects[target]
            self.highlight = Highlight(th, (x, y0, w, hh), self.tone, radius, ripple=target in ("pay", "decline"))
        self.callout_at = 1.9

    def draw(self, frame, t, ox, oy, alpha, start) -> None:
        th, f, W, pad = self.th, self.f, self.w, self.pad
        self.draw_header(frame, t, ox, oy, alpha, start)
        s1 = start + 0.2
        self.sprite(frame, self.avatar_sprite, ox + self.avatar_xy[0], oy + self.avatar_xy[1], t, s1, alpha)
        self.show(frame, self.name_p, ox + pad, oy + self.name_y, t, s1 + 0.1, alpha)
        self.show(frame, self.sub_p, ox + pad, oy + self.sub_y, t, s1 + 0.2, alpha)
        s2 = start + 0.7
        self.number.draw(frame, f["amount"], ox + W / 2, oy + self.amount_y, alpha * self.fade(t, s2))
        self.show(frame, self.note_p, ox + pad, oy + self.note_y, t, s2 + 0.2, alpha)
        s3 = start + 1.2
        for sprite, x, y, pieces, text_y in self.buttons:
            self.sprite(frame, sprite, ox + x, oy + y, t, s3, alpha)
            self.show(frame, pieces, ox + x + th.px(10), oy + text_y, t, s3 + 0.1, alpha)
        if self.highlight is not None:
            self.highlight.draw(frame, t, start + self.callout_at - 0.1, ox, oy, alpha)


class PinEntryScreen(Screen):
    name = "pin_entry"

    @staticmethod
    def validate(spec: dict) -> dict:
        return {
            "header": clean_text(spec, "header", 24) or DEFAULT_LABELS["pin_header"],
            "prompt": clean_text(spec, "prompt", 70),
            "digits": int(number_value(spec, "digits", 4, 6, required=False, default=4)),
            "highlight": choice(spec, "highlight", ("none", "dots"), "none"),
            "tone": choice(spec, "tone", TONES, "danger"),
        }

    def _key_sprite(self, digit: int, size: int) -> Image.Image:
        th = self.th
        sprite = circle_sprite(th, size, th.color("card"), ring=th.color("card_border"), ring_width=max(2, th.px(3)))
        scale = size * 0.45 / th.size("title")
        font = th.font("heading", "title", scale)
        text = str(digit)
        layer, (dx, dy) = text_layer(text, font, th.color("text"))
        blit(sprite, layer, round((size - font.getlength(text)) / 2 - dx),
             round((size - th.size("title", scale) * 1.3) / 2 - dy))
        return sprite

    def _build(self) -> None:
        th, f, W, H, pad, u = self.th, self.f, self.w, self.h, self.pad, self.u
        self.header(f["header"])
        y = self.content_y + round(0.03 * H)
        self.prompt_p, h = self.text(f["prompt"], "body", "small", 0.9, th.color("text"), self.inner, "center")
        self.prompt_y = y
        y += h + round(0.05 * H)

        n = f["digits"]
        self.dot_d = d = round(0.06 * W)
        spacing = round(0.045 * W)
        total = n * d + (n - 1) * spacing
        x0 = (W - total) // 2
        self.dot_xs = [x0 + i * (d + spacing) for i in range(n)]
        self.dots_y = y
        self.empty_dot = ring_sprite(th, d, th.color("text_secondary"), max(2, th.px(3)))
        self.full_dot = circle_sprite(th, d, self.tone)
        y += d + round(0.045 * H)

        kgap = round(0.025 * W)
        key = max(24, int(min((self.inner - 2 * kgap) // 3, (H - pad - y - 3 * kgap) // 4)))
        gx0 = (W - (3 * key + 2 * kgap)) // 2
        self.key_xy = {}
        for r, row in enumerate(((1, 2, 3), (4, 5, 6), (7, 8, 9), (None, 0, None))):
            for c, digit in enumerate(row):
                if digit is not None:
                    self.key_xy[digit] = (gx0 + c * (key + kgap), y + r * (key + kgap))
        self.key_sprites = {digit: self._key_sprite(digit, key) for digit in self.key_xy}
        self.flash = circle_sprite(th, key, self.tone)

        self.step, self.t0 = 0.55, 1.0
        if f["highlight"] == "dots":
            rect = (x0 - th.px(18), self.dots_y - th.px(14), total + th.px(36), d + th.px(28))
            self.highlight = Highlight(th, rect, self.tone, rect[3] // 2, ripple=False)
        self.callout_at = self.t0 + n * self.step + 0.2

    def draw(self, frame, t, ox, oy, alpha, start) -> None:
        th, f = self.th, self.f
        self.draw_header(frame, t, ox, oy, alpha, start)
        self.show(frame, self.prompt_p, ox + self.pad, oy + self.prompt_y, t, start + 0.2, alpha)
        t0 = start + self.t0
        dots_alpha = alpha * self.fade(t, start + 0.3)
        for i, x in enumerate(self.dot_xs):
            composite(frame, self.empty_dot, ox + x, oy + self.dots_y, alpha=dots_alpha)
            p = ease("out_back", progress(t, t0 + i * self.step, 0.25))
            composite(frame, self.full_dot, ox + x, oy + self.dots_y, alpha=alpha * min(1.0, p * 2), scale=max(0.01, p))

        keys_alpha = alpha * self.fade(t, start + 0.5)
        for digit, (x, y) in self.key_xy.items():
            composite(frame, self.key_sprites[digit], ox + x, oy + y, alpha=keys_alpha)
        for i in range(f["digits"]):   # each key flashes briefly as its dot fills
            p = progress(t, t0 + i * self.step, 0.32)
            if 0 < p < 1:
                x, y = self.key_xy[PRESS_PATTERN[i % len(PRESS_PATTERN)]]
                composite(frame, self.flash, ox + x, oy + y, alpha=alpha * 0.55 * math.sin(math.pi * p))
        if self.highlight is not None:
            self.highlight.draw(frame, t, t0 + f["digits"] * self.step + 0.2, ox, oy, alpha)


class MessageScreen(Screen):
    name = "message"

    @staticmethod
    def validate(spec: dict) -> dict:
        raw = spec.get("messages")
        if not isinstance(raw, list) or not 1 <= len(raw) <= 3:
            raise ValueError("'messages' must be a list of 1 to 3 messages")
        messages = []
        for number, item in enumerate(raw, start=1):
            text = " ".join(str(item).split()) if isinstance(item, (str, int, float)) else ""
            if not text:
                raise ValueError(f"message {number} is empty or not text")
            if len(text) > 90:
                raise ValueError(f"message {number} is too long ({len(text)} characters, the maximum is 90)")
            messages.append(text)
        return {
            "contact": clean_text(spec, "contact", 24, required=True),
            "subtitle": clean_text(spec, "subtitle", 24),
            "messages": messages,
            "link": clean_text(spec, "link", 30),
            "highlight": choice(spec, "highlight", ("none", "link"), "none"),
            "tone": choice(spec, "tone", TONES, "danger"),
        }

    def _bubbles(self, scale: float):
        th, f = self.th, self.f
        bp = round(0.045 * self.w)
        bubble_w = round(0.86 * self.inner)
        gap = round(0.022 * self.h)
        y = self.bubbles_top
        bubbles = []
        for text in f["messages"]:
            pieces, h = self.text(text, "body", "small", scale, th.color("text"), bubble_w - 2 * bp, "left", 1.4)
            bubbles.append({"pieces": pieces, "y": y, "h": h + 2 * bp})
            y += h + 2 * bp + gap
        return bubbles, y, bubble_w, bp, gap

    def _build(self) -> None:
        th, f, W, H, pad, inner, u = self.th, self.f, self.w, self.h, self.pad, self.inner, self.u
        d = round(0.12 * W)
        self.avatar_sprite, self.avatar_xy = self.avatar(d), (pad, self.top)
        self.tx = pad + d + th.px(16)
        width = inner - d - th.px(16)
        self.name_p, nh = self.text(f["contact"], "heading", "small", 0.95, th.color("text"), width)
        self.sub_p, sh = self.text(f["subtitle"], "body", "small", 0.7, th.color("text_secondary"), width)
        self.name_y = self.top + (d - nh - sh) / 2
        self.sub_y = self.name_y + nh
        self.divider = panel_sprite(th, inner, max(2, th.px(2)), 1, fill=th.color("card_border"))
        self.divider_y = self.top + d + th.px(16)
        self.bubbles_top = self.divider_y + th.px(2) + round(0.03 * H)

        cp = round(0.035 * W)
        self.bar_h = bar_h = round(0.075 * H)
        self.bar_y = H - pad - bar_h
        self.chip = None
        chip_h = 0
        if f["link"]:   # find a text size where the link fits on one line
            for scale in (0.85, 0.75, 0.65, 0.55):
                font = th.font("body", "small", scale * u)
                icon = round(th.size("small", scale * u) * 1.2)
                width_needed = font.getlength(f["link"]) + icon + th.px(14) + 2 * cp
                if width_needed <= inner:
                    break
            chip_h = icon + 2 * cp
            chip_w = min(inner, round(width_needed))
            sprite = panel_sprite(th, chip_w, chip_h, chip_h // 2, fill=blend(th.color("card"), self.tone, 0.14),
                                  border=self.tone, border_width=max(2, th.px(3)))
            blit(sprite, node_icon(th, "link", icon, self.tone), cp, (chip_h - icon) // 2)
            layer, (dx, dy) = text_layer(f["link"], font, self.tone)
            blit(sprite, layer, round(cp + icon + th.px(14) - dx),
                 round((chip_h - th.size("small", scale * u) * 1.3) / 2 - dy))
            self.chip = {"sprite": sprite, "w": chip_w, "h": chip_h}

        for scale in (0.85, 0.75, 0.65, 0.55):   # use the biggest text where everything fits
            bubbles, y_end, bubble_w, bp, gap = self._bubbles(scale)
            if y_end + (chip_h + gap if self.chip else 0) <= self.bar_y - gap:
                break
        self.bp = bp
        for bubble in bubbles:
            bubble["sprite"] = panel_sprite(th, bubble_w, bubble["h"], th.px(26), fill=th.color("card"),
                                            border=th.color("card_border"), border_width=max(2, th.px(3)))
        self.bubble_list = bubbles
        if self.chip:
            self.chip["y"] = y_end
            if f["highlight"] == "link":
                self.highlight = Highlight(th, (pad, y_end, self.chip["w"], chip_h), self.tone, chip_h // 2)

        self.bar = panel_sprite(th, inner, bar_h, bar_h // 2, border=th.color("card_border"),
                                border_width=max(2, th.px(3)))
        self.bar_p, ph = self.text(DEFAULT_LABELS["message_input"], "body", "small", 0.8,
                                   th.color("text_secondary"), inner - 2 * cp)
        self.bar_text_xy = (pad + cp, self.bar_y + (bar_h - ph) / 2)
        count = len(f["messages"])
        self.chip_at = 0.4 + count * 1.0
        self.callout_at = self.chip_at + (0.6 if self.chip else 0.0)

    def draw(self, frame, t, ox, oy, alpha, start) -> None:
        th, pad = self.th, self.pad
        self.sprite(frame, self.avatar_sprite, ox + self.avatar_xy[0], oy + self.avatar_xy[1], t, start, alpha)
        self.show(frame, self.name_p, ox + self.tx, oy + self.name_y, t, start + 0.05, alpha)
        self.show(frame, self.sub_p, ox + self.tx, oy + self.sub_y, t, start + 0.1, alpha)
        self.sprite(frame, self.divider, ox + pad, oy + self.divider_y, t, start + 0.1, alpha)

        for i, bubble in enumerate(self.bubble_list):
            when = start + 0.4 + i * 1.0
            p = ease("out_cubic", progress(t, when, th.reveal * 0.8))
            lift = (1 - p) * th.px(26)
            composite(frame, bubble["sprite"], ox + pad, oy + bubble["y"] + lift, alpha=alpha * p)
            draw_pieces(frame, bubble["pieces"], th, ox + pad + self.bp, oy + bubble["y"] + self.bp, t, when + 0.1,
                        alpha=alpha, dy=lift)
        if self.chip is not None:
            when = start + self.chip_at
            p = ease("out_cubic", progress(t, when, th.reveal * 0.8))
            composite(frame, self.chip["sprite"], ox + pad, oy + self.chip["y"] + (1 - p) * th.px(26), alpha=alpha * p)
            if self.highlight is not None:
                self.highlight.draw(frame, t, when + 0.6, ox, oy, alpha)

        self.sprite(frame, self.bar, ox + pad, oy + self.bar_y, t, start + 0.2, alpha)
        self.show(frame, self.bar_p, ox + self.bar_text_xy[0], oy + self.bar_text_xy[1], t, start + 0.3, alpha)


class ResultScreen(Screen):
    name = "result"

    @staticmethod
    def validate(spec: dict) -> dict:
        return {
            "title": clean_text(spec, "title", 24) or DEFAULT_LABELS["result_title"],
            "amount": number_value(spec, "amount", 0, 1e9),
            "caption": clean_text(spec, "caption", 60),
            "detail_label": clean_text(spec, "detail_label", 24),
            "detail_value": clean_text(spec, "detail_value", 30),
            "icon": choice(spec, "icon", ("check", "warning", "cross"), "check"),
            "tone": choice(spec, "tone", TONES, "success"),
            "grouping": choice(spec, "grouping", GROUPINGS, "indian"),
            "numerals": choice(spec, "numerals", NUMERALS, "latin"),
        }

    def _build(self) -> None:
        th, f, W, H, pad, inner, u = self.th, self.f, self.w, self.h, self.pad, self.inner, self.u
        y = round(0.11 * H)
        d = round(0.34 * W)
        self.badge = circle_sprite(th, d, th.color("card"), ring=self.tone, ring_width=max(3, th.px(6)))
        self.badge_xy, self.icon_size = ((W - d) // 2, y), round(d * 0.5)
        y += d + round(0.03 * H)
        self.title_p, h = self.text(f["title"], "heading", "title", 0.95, th.color("text"), inner, "center")
        self.title_y = y
        y += h + round(0.015 * H)
        for base in (0.62, 0.52, 0.44, 0.36):
            font = th.font("heading", "value", base * u)
            self.number = NumberText(font, self.tone, "₹", "", 0, f["grouping"], f["numerals"])
            if self.number.width(f["amount"]) <= inner:
                break
        self.amount_y = y
        y += round(th.size("value", base * u) * 1.3)
        self.caption_p, _ = self.text(f["caption"], "body", "small", 0.85, th.color("text_secondary"), inner, "center")
        self.caption_y = y

        self.panel = None
        if f["detail_label"] or f["detail_value"]:
            cp = round(0.04 * W)
            label_p, lh = self.text(f["detail_label"], "body", "small", 0.7, th.color("text_secondary"), inner - 2 * cp)
            value_p, vh = self.text(f["detail_value"], "heading", "small", 0.9, th.color("text"), inner - 2 * cp)
            ph = lh + vh + 2 * cp
            self.panel = {"sprite": panel_sprite(th, inner, ph, th.px(26), fill=th.color("card"),
                                                 border=th.color("card_border"), border_width=max(2, th.px(3))),
                          "y": H - pad - ph, "label": label_p, "value": value_p, "cp": cp, "lh": lh}
        self.callout_at = 1.6

    def draw(self, frame, t, ox, oy, alpha, start) -> None:
        th, f, W, pad = self.th, self.f, self.w, self.pad
        pop = ease("out_back", progress(t, start + 0.2, 0.5))
        bx, by = self.badge_xy
        composite(frame, self.badge, ox + bx, oy + by, alpha=alpha * min(1.0, pop * 2), scale=max(0.01, pop))
        step = round(ICON_STEPS * ease("out_quad", progress(t, start + 0.55, 0.5)))
        icon = icon_sprite(f["icon"], self.icon_size, self.tone, step, 4)
        composite(frame, icon, ox + bx + (self.badge.width - self.icon_size) / 2,
                  oy + by + (self.badge.height - self.icon_size) / 2, alpha=alpha)
        self.show(frame, self.title_p, ox + pad, oy + self.title_y, t, start + 0.7, alpha)
        counted = ease("out_cubic", progress(t, start + 0.9, th.count_seconds))
        self.number.draw(frame, f["amount"] * counted, ox + W / 2, oy + self.amount_y,
                         alpha * self.fade(t, start + 0.9))
        self.show(frame, self.caption_p, ox + pad, oy + self.caption_y, t, start + 1.1, alpha)
        if self.panel is not None:
            p, cp = self.panel, self.panel["cp"]
            self.sprite(frame, p["sprite"], ox + pad, oy + p["y"], t, start + 1.3, alpha)
            self.show(frame, p["label"], ox + pad + cp, oy + p["y"] + cp, t, start + 1.4, alpha)
            self.show(frame, p["value"], ox + pad + cp, oy + p["y"] + cp + p["lh"], t, start + 1.5, alpha)


SCREENS = {cls.name: cls for cls in (PaymentRequestScreen, PinEntryScreen, MessageScreen, ResultScreen)}