"""process_diagram.py - Shows how a system works: round icon nodes joined by lines, glowing
"packets" travelling between them, and ONE caption at a time that explains the current step.
The viewer meets one idea, then the next.

Scene data:  {"title": "...", "direction": "auto",
              "nodes": [{"label": "आपका फोन", "icon": "phone", "tone": "cyan",
                         "caption": "आप ऐप में विवरण डालते हैं।"}, ...],
              "times": [0.5, 1.8, 3.1]}      <- optional: when each step begins
2 to 5 nodes. A node without an icon shows its step number.
"""
from __future__ import annotations

from PIL import Image

from src.utils.drawing import text_layer
from src.utils.logger import get_logger
from src.video.gfx.components.base import Component, choice, clean_text
from src.video.gfx.components.common import default_starts, pick_direction, read_times, swing
from src.video.gfx.components.textblocks import draw_pieces, stack_text
from src.video.gfx.connectors import Connector, glow_circle, packet_sprite
from src.video.gfx.draw_utils import blit
from src.video.gfx.easing import ease, progress
from src.video.gfx.layers import circle_sprite, composite, tone_card
from src.video.gfx.node_icons import ICON_KINDS, node_icon
from src.video.gfx.theme import TONES

log = get_logger(__name__)

_FIT_SCALES = (1.0, 0.9, 0.8, 0.7, 0.6, 0.5)


class ProcessDiagram(Component):
    visual_type = "process_diagram"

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
                    "label": clean_text(item, "label", 24, required=True),
                    "caption": clean_text(item, "caption", 110, required=True),
                    "icon": choice(item, "icon", ICON_KINDS, "none"),
                    "tone": choice(item, "tone", TONES, "cyan"),
                })
            except ValueError as exc:
                raise ValueError(f"node {number}: {exc}") from None
        return {
            "title": clean_text(spec, "title", 40),
            "nodes": nodes,
            "direction": choice(spec, "direction", ("auto", "column", "row"), "auto"),
            "times": read_times(spec, len(nodes)),
        }

    def __init__(self, theme, spec, box):
        super().__init__(theme, spec, box)
        self.clean = self.validate(spec)
        self._build()

    def _plan(self, scale: float) -> dict:
        th, c = self.theme, self.clean
        nodes, n = c["nodes"], len(c["nodes"])
        direction = pick_direction(c["direction"], self.w, self.h)
        d = round(th.px(150) * scale)
        pad, strip = round(th.padding * 0.7), th.px(16)
        link, cap_gap, label_gap, side_gap = round(th.px(70) * scale), th.px(40), th.px(14), th.px(30)

        title, title_h, _ = stack_text(th, [{"text": c["title"], "font": "heading", "size": "title",
                                             "color": th.color("cyan"), "group": 0, "spacing": 1.38}],
                                       self.w, scale, "center")
        title_gap = round(th.padding * 0.5) if title_h else 0
        cap_inner = self.w - 2 * pad - strip
        captions = [stack_text(th, [{"text": node["caption"], "font": "body", "size": "body",
                                     "color": th.color("text"), "group": 0, "spacing": 1.45}],
                               cap_inner, scale, "left") for node in nodes]
        cap_h = max(height for _, height, _ in captions) + 2 * pad

        def label_block(node):
            return [{"text": node["label"], "font": "heading", "size": "title", "color": th.color("text"),
                     "group": 0, "spacing": 1.38}]

        column = direction == "column"
        if column:
            font = th.font("heading", "title", scale)
            label_w = min(self.w - d - side_gap, max(font.getlength(node["label"]) for node in nodes))
            labels = [stack_text(th, label_block(node), label_w, scale, "left") for node in nodes]
            x0 = self.x + (self.w - (d + side_gap + label_w)) / 2
            nodes_h = n * d + (n - 1) * link
            total = title_h + title_gap + nodes_h + cap_gap + cap_h
            fits = total <= self.h
        else:
            slot = self.w / n
            label_w = slot - th.px(12)
            labels = [stack_text(th, label_block(node), label_w, scale, "center") for node in nodes]
            nodes_h = d + label_gap + max(height for _, height, _ in labels)
            total = title_h + title_gap + nodes_h + cap_gap + cap_h
            fits = total <= self.h and slot - d >= th.px(50)

        top = self.y + (self.h - total) / 2
        top_nodes = top + title_h + title_gap
        centers, label_xy = [], []
        for index in range(n):
            if column:
                cx, cy = x0 + d / 2, top_nodes + index * (d + link) + d / 2
                label_xy.append((x0 + d + side_gap, cy - labels[index][1] / 2))
            else:
                cx, cy = self.x + (index + 0.5) * slot, top_nodes + d / 2
                label_xy.append((cx - label_w / 2, top_nodes + d + label_gap))
            centers.append((cx, cy))
        return {"direction": direction, "d": d, "pad": pad, "strip": strip, "title": title, "top": top,
                "labels": labels, "label_xy": label_xy, "centers": centers, "captions": captions,
                "cap_h": cap_h, "cap_xy": (self.x, top_nodes + nodes_h + cap_gap), "fits": fits}

    def _medallion(self, node: dict, index: int, d: int, tone) -> Image.Image:
        th = self.theme
        sprite = circle_sprite(th, d, th.color("card"), ring=tone, ring_width=max(3, th.px(6)))
        if node["icon"] != "none":
            icon = node_icon(th, node["icon"], round(d * 0.5), tone)
            blit(sprite, icon, (d - icon.width) // 2, (d - icon.height) // 2)
        else:   # no icon: show the step number
            scale = d * 0.55 / th.size("title")
            font = th.font("heading", "title", scale)
            text = str(index + 1)
            layer, (dx, dy) = text_layer(text, font, tone)
            blit(sprite, layer, round((d - font.getlength(text)) / 2 - dx),
                 round((d - th.size("title", scale) * 1.3) / 2 - dy))
        return sprite

    def _build(self) -> None:
        th, c = self.theme, self.clean
        for scale in _FIT_SCALES:
            plan = self._plan(scale)
            if plan["fits"]:
                break
        else:
            log.warning("Process diagram does not fit its box even at the smallest size: %s", c["title"])
        self.fit_scale, self.plan = scale, plan
        d = plan["d"]

        self._nodes = []
        for index, node in enumerate(c["nodes"]):
            tone = th.tone_color(node["tone"])
            card, margin = tone_card(th, self.w, plan["cap_h"], tone)
            self._nodes.append({"med": self._medallion(node, index, d, tone), "glow": glow_circle(th, d, tone),
                                "caption_card": card, "caption_margin": margin})

        self._connectors = []
        gap = th.px(8)
        for index in range(len(c["nodes"]) - 1):
            (x0, y0), (x1, y1) = plan["centers"][index], plan["centers"][index + 1]
            if plan["direction"] == "column":
                start, end = (x0, y0 + d / 2 + gap), (x1, y1 - d / 2 - gap)
            else:
                start, end = (x0 + d / 2 + gap, y0), (x1 - d / 2 - gap, y1)
            color = th.tone_color(c["nodes"][index + 1]["tone"])
            self._connectors.append((Connector(th, start, end, color), packet_sprite(th, th.px(22), color)))

    def draw(self, frame: Image.Image, t: float, duration: float) -> None:
        th, c, plan = self.theme, self.clean, self.plan
        n, d = len(c["nodes"]), plan["d"]
        starts = c["times"] or default_starts(n, duration, minimum_step=1.1)
        draw_pieces(frame, plan["title"], th, self.x, plan["top"], t, 0.0)
        active = max([i for i in range(n) if starts[i] <= t], default=-1)
        period = th.pulse_seconds * 1.2

        for index, (connector, packet) in enumerate(self._connectors):
            begin = starts[index + 1]
            connector.draw(frame, ease("in_out_cubic", progress(t, begin, 0.5)),
                           ease("out_quad", progress(t, begin - 0.1, 0.2)))
            if t >= begin + 0.5:   # once drawn, a packet keeps travelling along the line
                u = ((t - begin - 0.5) / period) % 1.0
                x, y = connector.point_at(u)
                composite(frame, packet, x - packet.width / 2, y - packet.height / 2, alpha=min(1.0, min(u, 1 - u) * 6))

        for index, node in enumerate(self._nodes):
            appear = starts[index] + (0.45 if index else 0.0)
            cx, cy = plan["centers"][index]
            pop = ease("out_back", progress(t, appear, 0.45))
            if index == active and t >= appear:
                glow = node["glow"]
                composite(frame, glow, cx - glow.width / 2, cy - glow.height / 2,
                          alpha=0.22 + 0.22 * swing(t, appear, th.pulse_seconds))
            composite(frame, node["med"], cx - d / 2, cy - d / 2, alpha=min(1.0, pop * 2), scale=max(0.01, pop))
            lx, ly = plan["label_xy"][index]
            draw_pieces(frame, plan["labels"][index][0], th, lx, ly, t, appear + 0.1)

        # one caption at a time: each fades in, then out when the next step begins
        for index, node in enumerate(self._nodes):
            fade_in = ease("out_quad", progress(t, starts[index] + 0.2, 0.3))
            fade_out = ease("out_quad", progress(t, starts[index + 1], 0.25)) if index + 1 < n else 0.0
            alpha = fade_in * (1.0 - fade_out)
            if alpha <= 0.003:
                continue
            x, y = plan["cap_xy"]
            composite(frame, node["caption_card"], x - node["caption_margin"], y - node["caption_margin"], alpha=alpha)
            draw_pieces(frame, plan["captions"][index][0], th, x + plan["pad"] + plan["strip"], y + plan["pad"],
                        t, starts[index] + 0.2, alpha=alpha)