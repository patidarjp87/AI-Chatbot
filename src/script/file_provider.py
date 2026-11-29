"""file_provider.py - Reads a hand-written scene list (a YAML file) and turns it into a VideoScript.

Settings (settings.yaml -> script.file): path
Every scene is checked strictly (narration, graphic type and data, cue words, transition), so
a typo stops the run with a message that names the scene, instead of producing a broken video.
See config/samples/upi_explainer.yaml for the format.
"""
from __future__ import annotations

import re

import yaml

from src.config_loader import Config, ConfigError
from src.models import NewsItem, Scene, VideoScript
from src.script.base import ScriptProvider
from src.utils.logger import get_logger
from src.utils.paths import resolve
from src.video.gfx.scenes import check_visual
from src.video.gfx.transitions import TRANSITIONS

log = get_logger(__name__)

MAX_SCENES = 20
_TITLE_LIMIT = 100
_NARRATION_LIMIT = 400


def _as_list(value) -> list:
    if isinstance(value, list):
        return value
    return [value] if value else []


def _parse_scene(item) -> Scene:
    """Check one scene. Raises ValueError with a readable message."""
    if not isinstance(item, dict):
        raise ValueError("must be a set of fields")
    text = " ".join(str(item.get("text") or "").split())
    if not text:
        raise ValueError("'text' (the narration) is required")
    if len(text) > _NARRATION_LIMIT:
        raise ValueError(f"'text' is too long ({len(text)} characters, the maximum is {_NARRATION_LIMIT})")

    visual_type = str(item.get("visual_type") or "").strip()
    visual = item.get("visual") or {}
    if visual_type:
        check_visual(visual_type, visual)
    elif visual:
        raise ValueError("'visual' needs a 'visual_type'")

    transition = str(item.get("transition") or "").strip().lower()
    if transition and transition not in TRANSITIONS:
        raise ValueError(f"'transition' must be one of: {', '.join(TRANSITIONS)} (got '{transition}')")

    highlights = [str(word).strip() for word in _as_list(item.get("highlight_words")) if str(word).strip()]
    return Scene(
        text=text,
        keyword=str(item.get("keyword") or "").strip(),
        on_screen_text=str(item.get("on_screen_text") or "").strip(),
        highlight_words=highlights[:4],
        presenter_moment=False,
        visual_type=visual_type,
        visual=dict(visual),
        transition=transition,
    )


def parse_scene_file(data, cfg: Config, source: str = "scene file") -> VideoScript:
    """Turn the contents of a scene file into a VideoScript (ConfigError if anything is wrong)."""
    if not isinstance(data, dict):
        raise ConfigError(f"{source} must contain 'title:' and 'scenes:'")
    title = " ".join(str(data.get("title") or "").split())
    if not title:
        raise ConfigError(f"{source}: 'title' is required")
    raw = data.get("scenes")
    if not isinstance(raw, list) or not 1 <= len(raw) <= MAX_SCENES:
        raise ConfigError(f"{source}: 'scenes' must be a list of 1 to {MAX_SCENES} scenes")

    scenes = []
    for number, item in enumerate(raw, start=1):
        try:
            scenes.append(_parse_scene(item))
        except ValueError as exc:
            raise ConfigError(f"{source}: scene {number}: {exc}") from None

    hashtags = []
    for tag in _as_list(data.get("hashtags")):
        tag = str(tag).strip().replace(" ", "")
        if tag:
            hashtags.append(tag if tag.startswith("#") else "#" + tag)
    if cfg.setting("video.format") == "shorts" and "#shorts" not in [h.lower() for h in hashtags]:
        hashtags.insert(0, "#Shorts")

    slug = re.sub(r"[^a-z0-9]+", "-", str(data.get("slug") or "").lower()).strip("-")[:40].strip("-")
    return VideoScript(
        title=title[:_TITLE_LIMIT],
        description=str(data.get("description") or "").strip(),
        hashtags=hashtags,
        scenes=scenes,
        layout=str(data.get("layout") or "motion_explainer"),
        slug=slug,
    )


class FileScriptProvider(ScriptProvider):
    def generate(self, news_items: list[NewsItem]) -> VideoScript:
        path = resolve(self.cfg.setting("script.file.path", "config/samples/upi_explainer.yaml"))
        if not path.is_file():
            raise ConfigError(f"Scene file not found: {path} (setting: script.file.path)")
        try:
            data = yaml.safe_load(path.read_text(encoding="utf-8"))
        except yaml.YAMLError as exc:
            raise ConfigError(f"{path.name} is not valid YAML: {exc}") from exc
        script = parse_scene_file(data, self.cfg, path.name)
        log.info("Loaded %d scenes from %s", len(script.scenes), path.name)
        return script