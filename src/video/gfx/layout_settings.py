"""layout_settings.py - Reads and validates the motion_explainer settings (style.yaml -> theme)."""
from __future__ import annotations

from dataclasses import dataclass

from src.config_loader import Config, ConfigError
from src.video.gfx.transitions import TRANSITIONS


def _number(cfg: Config, key: str, default: float, low: float, high: float) -> float:
    value = cfg.style_value(key, default)
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ConfigError(f"style.yaml {key} must be a number (got {value!r})") from None
    if not low <= number <= high:
        raise ConfigError(f"style.yaml {key} must be between {low:g} and {high:g} (got {number:g})")
    return number


@dataclass(frozen=True)
class LayoutSettings:
    side_margin: float        # fraction of the width kept empty on each side
    caption_band: int         # pixels reserved for captions
    caption_gap: int          # pixels between the graphics and the caption band
    progress_bar: bool
    brand_text: str
    brand_opacity: float
    transition: str           # default transition
    transition_seconds: float
    scene_lead: float         # visuals start this long before their narration
    anticipation: float       # cued items appear this long before their word
    drift_zoom: float         # how much each scene slowly pushes in (0 = off)

    @classmethod
    def from_config(cls, cfg: Config, theme) -> "LayoutSettings":
        transition = str(cfg.style_value("theme.motion.transition", "fade")).lower()
        if transition not in TRANSITIONS:
            raise ConfigError(f"style.yaml theme.motion.transition must be one of: {', '.join(TRANSITIONS)}")
        return cls(
            side_margin=_number(cfg, "theme.layout.side_margin", 0.09, 0.0, 0.3),
            caption_band=theme.px(_number(cfg, "theme.layout.caption_band", 210, 60, 600)),
            caption_gap=theme.px(_number(cfg, "theme.layout.caption_gap", 24, 0, 200)),
            progress_bar=bool(cfg.style_value("theme.layout.progress_bar", True)),
            brand_text=str(cfg.style_value("theme.layout.brand_text", "") or ""),
            brand_opacity=_number(cfg, "theme.layout.brand_opacity", 0.55, 0.0, 1.0),
            transition=transition,
            transition_seconds=_number(cfg, "theme.motion.transition_seconds", 0.35, 0.05, 1.5) / theme.pace,
            scene_lead=_number(cfg, "theme.motion.scene_lead", 0.25, 0.0, 1.0),
            anticipation=_number(cfg, "theme.motion.cue_anticipation", 0.1, 0.0, 0.6),
            drift_zoom=_number(cfg, "theme.motion.drift_zoom", 0.03, 0.0, 0.12),
        )