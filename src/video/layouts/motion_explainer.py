"""motion_explainer.py - Animated infographic layout: one graphic per scene (cards, diagrams,
numbers, phone screens), timed to the narration, with synchronised captions.

Each scene of the script names its graphic (scene.visual_type + scene.visual, see
src/video/gfx/components). The graphics live in a box above a reserved caption band, so
captions and graphics never compete. Scenes change with a transition (fade, push, zoom, cut);
a scene's visuals start a little BEFORE its narration so the screen is never empty.

Every frame is a pure function of time, so frames can be rendered in any order.
Stock footage is not used by this layout yet (clips are ignored).
"""
from __future__ import annotations

from bisect import bisect_right

from PIL import Image, ImageDraw

from src.config_loader import Config, ConfigError
from src.models import FootageClip, VideoScript, VoiceResult
from src.utils.drawing import text_layer
from src.utils.logger import get_logger
from src.video.captions import CaptionRenderer
from src.video.gfx.components import get_component
from src.video.gfx.easing import ease, progress
from src.video.gfx.layers import GridBackground, composite
from src.video.gfx.layout_settings import LayoutSettings
from src.video.gfx.scenes import TIMED_TYPES, fallback_visual
from src.video.gfx.theme import Theme
from src.video.gfx.timing import plan_scenes, resolve_cue_times
from src.video.gfx.transitions import TRANSITIONS, blend_transition
from src.video.gfx.transitions import TRANSITIONS, blend_transition, zoom_frame

log = get_logger(__name__)

TAIL_SECONDS = 0.4         # picture kept after the voice ends (the builder adds the same amount)
MIN_VISUAL_SECONDS = 0.2   # a scene stays at least this long before the next one may start
MIN_TRANSITION = 0.08      # shorter transitions are treated as cuts
CACHE_SIZE = 3             # built scenes kept in memory


class Layout:
    def __init__(self, cfg: Config, script: VideoScript, voice: VoiceResult, footage: list[FootageClip]):
        self.cfg, self.script, self.voice = cfg, script, voice
        self.theme = Theme.from_config(cfg)
        self.width, self.height = self.theme.width, self.theme.height
        self.settings = LayoutSettings.from_config(cfg, self.theme)
        if footage:
            log.info("motion_explainer does not use stock footage yet: %d clip(s) ignored.", len(footage))

        self.total_seconds = voice.duration_seconds + TAIL_SECONDS
        self.box = self._geometry()
        self.timings = plan_scenes(script, voice, TAIL_SECONDS)
        self._plan_timing()

        self.background = GridBackground(self.theme)
        highlights = [word for scene in script.scenes for word in scene.highlight_words]
        self.captions = CaptionRenderer(cfg, voice.words, highlights, (self.width, self.height))
        self.captions.y_fraction = self.caption_center_y / self.height     # captions live in the reserved band
        self.captions.text_color = self.theme.color("text")
        self.captions.accent_color = self.theme.color("cyan")

        self._cache: dict[int, object] = {}
        self._brand = self._make_brand()

    # ---------- setup ----------
    def _geometry(self) -> tuple[int, int, int, int]:
        """The box for the graphics, and the caption band under it."""
        th, s = self.theme, self.settings
        left = round(self.width * s.side_margin)
        top = th.safe[1]
        band_bottom = self.height - th.safe[3]
        band_top = band_bottom - s.caption_band
        height = band_top - s.caption_gap - top
        if height < self.height * 0.3:
            raise ConfigError("style.yaml theme.layout.caption_band is too large: almost no room is left for the graphics.")
        self.band = (band_top, band_bottom)
        self.caption_center_y = (band_top + band_bottom) / 2
        return (left, top, self.width - 2 * left, height)

    def _plan_timing(self) -> None:
        """When does each scene's picture appear, and how long does each transition last?"""
        s, scenes = self.settings, self.script.scenes
        count = len(scenes)
        self.kinds: list[str] = []
        self.vstart: list[float] = []
        for i, scene in enumerate(scenes):
            kind = (scene.transition or s.transition).lower()
            if kind not in TRANSITIONS:
                kind = s.transition
            if i == 0:
                kind = "cut"                  # the first scene has nothing to blend with
            lead = 0.0 if kind == "cut" else s.scene_lead
            start = max(0.0, self.timings[i].start - lead)
            if i:
                start = max(start, self.vstart[i - 1] + MIN_VISUAL_SECONDS)
            self.kinds.append(kind)
            self.vstart.append(start)

        self.overlap = [0.0] * count          # how long scene i blends with the scene before it
        for i in range(1, count):
            if self.kinds[i] == "cut":
                continue
            before = self.vstart[i] - self.vstart[i - 1]
            after = (self.vstart[i + 1] - self.vstart[i]) if i + 1 < count else s.transition_seconds
            length = min(s.transition_seconds, before, after)
            self.overlap[i] = length if length >= MIN_TRANSITION else 0.0

        self.vend = [(self.vstart[i + 1] + self.overlap[i + 1]) if i + 1 < count else self.total_seconds
                     for i in range(count)]

    def _make_brand(self):
        text = self.settings.brand_text.strip()
        if not text:
            return None
        layer, (dx, dy) = text_layer(text, self.theme.font("body", "small", 0.8), self.theme.color("text_secondary"))
        return layer, dx, dy, self.box[0], self.theme.px(62)

    # ---------- scenes ----------
    def _with_times(self, index: int, visual_type: str, spec: dict) -> dict:
        """Turn 'cues' (spoken words) into 'times' (seconds) using the voice's word timings."""
        cues = spec.pop("cues", None)
        if cues and visual_type in TIMED_TYPES and "times" not in spec:
            timing = self.timings[index]
            times = resolve_cue_times(cues, self.voice.words, timing.word_lo, timing.word_hi,
                                      self.vstart[index], self.settings.anticipation)
            if times is None:
                log.warning("Scene %d: cue words not found in the narration. Items will appear evenly spaced.", index + 1)
            else:
                spec["times"] = times
        return spec

    def _component(self, index: int):
        """The built graphic of a scene (built when first needed; only a few are kept in memory)."""
        if index in self._cache:
            return self._cache[index]
        scene = self.script.scenes[index]
        visual_type, spec = scene.visual_type, dict(scene.visual or {})
        if not visual_type:
            visual_type, spec = fallback_visual(scene)
        try:
            component = get_component(visual_type)(self.theme, self._with_times(index, visual_type, spec), self.box)
        except Exception as exc:    # a broken scene must never leave a blank screen
            log.warning("Scene %d: could not build '%s' (%s). Showing a simple card instead.", index + 1, visual_type, exc)
            fallback_type, fallback_spec = fallback_visual(scene)
            component = get_component(fallback_type)(self.theme, fallback_spec, self.box)
        if len(self._cache) >= CACHE_SIZE:
            del self._cache[max(self._cache, key=lambda key: abs(key - index))]
        self._cache[index] = component
        return component

    def _scene_frame(self, index: int, t: float) -> Image.Image:
        """Background plus the scene's graphic at time t, with a slow push-in."""
        frame = self.background.frame(t)
        duration = max(0.5, self.vend[index] - self.vstart[index])
        local = t - self.vstart[index]
        self._component(index).draw(frame, local, duration)
        amount = self.settings.drift_zoom
        if amount > 0:   # a slow push-in keeps the picture alive even when nothing else is moving
            frame = zoom_frame(frame, 1.0 + amount * min(1.0, max(0.0, local / duration)))
        return frame

    # ---------- one frame ----------
    def render(self, t: float) -> Image.Image:
        """Return the full frame for time t (in seconds)."""
        index = max(0, bisect_right(self.vstart, t) - 1)
        frame = self._scene_frame(index, t)
        if index > 0 and self.overlap[index] > 0 and t < self.vstart[index] + self.overlap[index]:
            p = ease("in_out_sine", progress(t, self.vstart[index], self.overlap[index]))
            frame = blend_transition(self.kinds[index], self._scene_frame(index - 1, t), frame, p)
        self._draw_chrome(frame, t)
        return frame

    def _draw_chrome(self, frame: Image.Image, t: float) -> None:
        """Progress line, channel name and captions (drawn over the scene)."""
        th, s = self.theme, self.settings
        draw = ImageDraw.Draw(frame)
        if s.progress_bar:
            filled = round(self.width * min(1.0, t / self.total_seconds))
            top = th.px(34)
            draw.rectangle([0, top, filled, top + max(4, th.px(8))], fill=th.color("cyan"))
        if self._brand is not None:
            layer, dx, dy, x, y = self._brand
            composite(frame, layer, x - dx, y - dy, alpha=s.brand_opacity)
        self.captions.draw(frame, draw, t)

    def close(self) -> None:
        """Called by the builder when rendering ends."""
        self._cache.clear()