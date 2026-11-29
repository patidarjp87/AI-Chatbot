"""motion_checks.py - Extra HARD checks for AI scene plans (called from motion_rules.validate_ai_script):
  - minimum size ("floors"): a plan far shorter than the targets is rejected instead of used
  - absolute claims and recovery promises ("100% safe", "your money will come back")
Settings: script.motion.floor_share (default 0.75) and script.motion.risky_phrases.
The phrase list is a safety net: it only catches the phrases written in it.
"""
from __future__ import annotations

from src.config_loader import Config, ConfigError
from src.models import VideoScript

DEFAULT_RISKY_PHRASES = (
    "100%", "१००%", "100 प्रतिशत", "पूरी तरह सुरक्षित", "हमेशा सुरक्षित", "कभी हैक नहीं", "हैक नहीं हो सकता",
    "हैक नहीं कर पाएगा", "गारंटी", "guaranteed", "पैसे वापस मिल जाएंगे", "पैसे वापस मिल जाएगा",
    "पैसे वापस मिलेंगे", "पैसे वापस मिलेगा", "रकम वापस मिल जाएगी",
)


def _number(cfg: Config, key: str, default: float, low: float, high: float) -> float:
    value = cfg.setting(key, default)
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ConfigError(f"settings.yaml {key} must be a number (got {value!r})") from None
    if not low <= number <= high:
        raise ConfigError(f"settings.yaml {key} must be between {low:g} and {high:g} (got {number:g})")
    return number


def risky_phrases(cfg: Config) -> tuple[str, ...]:
    raw = cfg.setting("script.motion.risky_phrases", list(DEFAULT_RISKY_PHRASES))
    if not isinstance(raw, list) or not all(isinstance(item, str) for item in raw):
        raise ConfigError("settings.yaml script.motion.risky_phrases must be a list of phrases")
    return tuple(item.strip().lower() for item in raw if item.strip())


def _strings(value) -> list[str]:
    """Every piece of text inside nested data."""
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [text for item in value.values() for text in _strings(item)]
    if isinstance(value, list):
        return [text for item in value for text in _strings(item)]
    return []


def hard_checks(script: VideoScript, cfg: Config, min_words: int) -> None:
    """Raise ValueError if the plan is far too small, or makes an absolute claim or a promise."""
    floor = _number(cfg, "script.motion.floor_share", 0.75, 0.0, 1.0)
    min_scenes = _number(cfg, "script.motion.min_scenes", 8, 1, 30)

    if len(script.scenes) < min_scenes * floor:
        raise ValueError(f"The plan has only {len(script.scenes)} scenes; it must have at least "
                         f"{min_scenes:g} scenes (the minimum allowed is {min_scenes * floor:.0f}). Add more scenes.")
    if script.word_count < min_words * floor:
        raise ValueError(f"The narration has only {script.word_count} words in total; it must have at least "
                         f"{min_words} words. Write a longer script.")

    phrases = risky_phrases(cfg)
    places = [("the title", script.title), ("the description", script.description)]
    for number, scene in enumerate(script.scenes, start=1):
        places.append((f"scene {number} narration", scene.text))
        places.append((f"scene {number} graphic", " ".join(_strings(scene.visual))))
    for where, text in places:
        lowered = text.lower()
        for phrase in phrases:
            if phrase in lowered:
                raise ValueError(f"{where}: avoid the absolute claim or promise '{phrase}'. Say it more carefully "
                                 f"(for example 'much safer' or 'harder to'), and never promise that money will come back.")