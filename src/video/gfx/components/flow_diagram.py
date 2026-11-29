"""flow_diagram.py - A chain of cards joined by arrows that draw themselves, with small glowing
"packets" travelling along the arrows. One card can be emphasised (it glows and pulses).

Scene data:  {"title": "...", "highlight": 3, "direction": "auto",
              "nodes": [{"label": "अनजान व्यक्ति", "text": "...", "tone": "danger", "icon": "person"}, ...],
              "times": [0.5, 1.4, 2.4]}     <- optional: when each card appears (seconds)
2 to 5 nodes. icon: none, person, phone, bank, rupee, link, lock, message, shield, check, cross, warning.
direction: auto (column on a tall box, row on a wide one), column or row.
"""
from __future__ import annotations

import math

from PIL import Image

from src.utils.logger import get_logger
from src.video.gfx.components.base import Component, choice, clean_text, number_value
from src.video.gfx.components.common import default_starts, pick_direction, read_times, swing
from src.video.gfx.components.textblocks import card_entrance, draw_pieces, stack_text
from src.video.gfx.connectors import Connector, packet_sprite
from src.video.gfx.easing import ease, progress
from src.video.gfx.layers import composite, glow_sprite, tone_card
from src.video.gfx.node_icons import ICON_KINDS, node_icon
from src.video.gfx.theme import TONES

log = get_logger(__name__)

_FIT_SCALES = (1.0, 0.9, 0.8, 0.7, 0.6, 0.5)


class FlowDiagram(Component):
    visual_type = "flow_diagram"

    @staticmethod
    def validate(spec: dict) -> dict:
        raw = spec.get("nodes")
        if not isinstance(raw, list) or not 2 <= len(raw) <= 5:
            raise ValueError("'nodes' must be a list of 2 to 5 nodes")
        nodes = []
        for number, item in enumerate(raw, start=1):
            if not isinstance(item, dict):
                raise ValueError(f"node {number} must be a set of fields")
            try:
                nodes.append({
                    "label": clean_text(item, "label", 28, required=True),
                    "text": clean_text(item, "text", 70),
                    "tone": choice(item, "tone", TONES, "cyan"),
                    "icon": choice(item, "icon", ICON_KINDS, "none"),
                })
            except ValueError as exc:
                raise ValueError(f"node {number}: {exc}") from None
        return {
            "title": clean_text(spec, "title", 40),
            "nodes": nodes,
            "direction": choice(spec, "direction", ("auto", "column", "row"), "auto"),
            "highlight": int(number_value(spec, "highlight", 1, len(nodes), required=False, default=0) or 0),
            "times": read_times(spec, len(nodes)),
        }

    def __init__(self, theme, spec, box):
        super().__init__(theme, spec, box)
        self.clean = self.validate(spec)
        self._build()

    def _plan(self, scale: float) -> dict:
        """Work out card sizes and positions at one text size."""
        th, c = self.theme, self.clean
        nodes, n = c["nodes"], len(c["nodes"])
        direction = pick_direction(c["direction"], self.w, self.h)
        pad, strip = round(th.padding * 0.7), th.px(16)
        icon, icon_gap, link = round(th.size("title", scale) * 1.7), th.px(24), th.px(78)
        text_gap = round(pad * 0.25)

        title, title_h, _ = stack_text(th, [{"text": c["title"], "font": "heading", "size": "title",
                                             "color": th.color("cyan"), "group": 0, "spacing": 1.38}],
                                       self.w, scale, "center")
        title_gap = round(th.padding * 0.5) if title_h else 0
        card_w = self.w if direction == "column" else int((self.w - link * (n - 1)) / n)

        built = []
        for node in nodes:
            has_icon = node["icon"] != "none"
            blocks = [
                {"text": node["label"], "font": "heading", "size": "title", "color": th.tone_color(node["tone"]),
                 "group": 0, "spacing": 1.38},
                {"text": node["text"], "font": "body", "size": "body", "color": th.color("text_secondary"),
                 "group": 1, "spacing": 1.45},
            ]
            if direction == "column":
                indent = icon + icon_gap if has_icon else 0
                pieces, h, _ = stack_text(th, blocks, card_w - 2 * pad - strip - indent, scale, "left", gap=text_gap)
                height = max(h, icon if has_icon else 0) + 2 * pad
            else:
                indent = 0
                pieces, h, _ = stack_text(th, blocks, card_w - 2 * pad - strip, scale, "center", gap=text_gap)
                height = pad + (icon + icon_gap // 2 if has_icon else 0) + h + pad
            built.append({"pieces": pieces, "text_h": h, "indent": indent, "has_icon": has_icon, "height": height})
        card_h = max(item["height"] for item in built)

        if direction == "column":
            total = title_h + title_gap + n * card_h + (n - 1) * link
            fits = total <= self.h
            top = self.y + (self.h - total) / 2
            xy = [(self.x, top + title_h + title_gap + i * (card_h + link)) for i in range(n)]
        else:
            total = title_h + title_gap + card_h
            fits = total <= self.h and card_w >= th.px(200)
            top = self.y + (self.h - total) / 2
            xy = [(self.x + i * (card_w + link), top + title_h + title_gap) for i in range(n)]
        return {"direction": direction, "pad": pad, "strip": strip, "icon": icon, "card_w": card_w,
                "card_h": card_h, "built": built, "xy": xy, "fits": fits, "title": title, "top": top}

    def _build(self) -> None:
        th, c = self.theme, self.clean
        for scale in _FIT_SCALES:
            plan = self._plan(scale)
            if plan["fits"]:
                break
        else:
            log.warning("Flow diagram does not fit its box even at the smallest size: %s", c["title"] or c["nodes"][0])
        self.fit_scale, self.plan, self.card_height = scale, plan, plan["card_h"]
        column = plan["direction"] == "column"
        focus = c["highlight"] - 1 if c["highlight"] else None

        self._cards = []
        for index, (node, item, (x, y)) in enumerate(zip(c["nodes"], plan["built"], plan["xy"])):
            tone = th.tone_color(node["tone"])
            card, margin = tone_card(th, plan["card_w"], plan["card_h"], tone)
            glow, glow_margin = glow_sprite(th, plan["card_w"], plan["card_h"], tone) if focus == index else (None, 0)
            icon = node_icon(th, node["icon"], plan["icon"], tone) if item["has_icon"] else None
            if column:
                text_xy = (x + plan["pad"] + plan["strip"] + item["indent"], y + (plan["card_h"] - item["text_h"]) / 2)
                icon_xy = (x + plan["pad"] + plan["strip"], y + (plan["card_h"] - plan["icon"]) / 2)
            else:
                text_xy = (x + plan["pad"] + plan["strip"], y + plan["card_h"] - plan["pad"] - item["text_h"])
                icon_xy = (x + (plan["card_w"] + plan["strip"] - plan["icon"]) / 2, y + plan["pad"])
            self._cards.append({"card": card, "margin": margin, "glow": glow, "glow_margin": glow_margin,
                                "icon": icon, "icon_xy": icon_xy, "text_xy": text_xy, "pieces": item["pieces"],
                                "x": x, "y": y})

        self._connectors = []
        gap = th.px(8)
        for index in range(len(c["nodes"]) - 1):
            (x0, y0), (x1, y1) = plan["xy"][index], plan["xy"][index + 1]
            if column:
                start, end = (x0 + plan["card_w"] / 2, y0 + plan["card_h"] + gap), (x1 + plan["card_w"] / 2, y1 - gap)
            else:
                start, end = (x0 + plan["card_w"] + gap, y0 + plan["card_h"] / 2), (x1 - gap, y1 + plan["card_h"] / 2)
            color = th.tone_color(c["nodes"][index + 1]["tone"])
            self._connectors.append((Connector(th, start, end, color), packet_sprite(th, th.px(22), color)))

    def draw(self, frame: Image.Image, t: float, duration: float) -> None:
        th, c, plan = self.theme, self.clean, self.plan
        n = len(c["nodes"])
        starts = c["times"] or default_starts(n, duration)
        column = plan["direction"] == "column"
        focus = c["highlight"] - 1 if c["highlight"] else None
        draw_pieces(frame, plan["title"], th, self.x, plan["top"], t, 0.0)

        for index, card in enumerate(self._cards):
            start = starts[index]
            enter = ("left" if index % 2 == 0 else "right") if column else "bottom"
            dx, dy, fade = card_entrance(th, t, enter, start)
            if card["glow"] is not None and focus == index:
                settled = start + th.reveal
                glow_alpha = ease("out_quad", progress(t, settled, 0.4)) * (0.15 + 0.30 * swing(t, settled, th.pulse_seconds))
                composite(frame, card["glow"], card["x"] - card["glow_margin"] + dx,
                          card["y"] - card["glow_margin"] + dy, alpha=glow_alpha)
            composite(frame, card["card"], card["x"] - card["margin"] + dx, card["y"] - card["margin"] + dy, alpha=fade)
            if card["icon"] is not None:
                composite(frame, card["icon"], card["icon_xy"][0] + dx, card["icon_xy"][1] + dy, alpha=fade)
            draw_pieces(frame, card["pieces"], th, card["text_xy"][0], card["text_xy"][1], t,
                        start + th.reveal * 0.45, dx=dx, dy=dy)

        period = th.pulse_seconds * 0.9
        for index, (connector, packet) in enumerate(self._connectors):
            arrive = starts[index + 1]
            visible = ease("out_quad", progress(t, arrive - 0.6, 0.2))
            connector.draw(frame, ease("in_out_cubic", progress(t, arrive - 0.55, 0.5)), visible)
            if t >= arrive:    # after the card appears, a packet keeps travelling along the arrow
                u = ((t - arrive) / period) % 1.0
                x, y = connector.point_at(u)
                composite(frame, packet, x - packet.width / 2, y - packet.height / 2, alpha=min(1.0, min(u, 1 - u) * 6))