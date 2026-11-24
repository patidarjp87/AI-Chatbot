"""scenes.py - Checks the graphic data of a scene, and chooses a simple fallback graphic.

check_visual() is used for hand-written scene files now, and will check Gemini's scene plan later.
"""
from __future__ import annotations

from src.models import Scene
from src.video.gfx.components import get_component

# Graphics whose items can each appear on a spoken word ("cues")
TIMED_TYPES = ("checklist", "flow_diagram", "process_diagram", "timeline")
_ITEM_KEYS = {"checklist": "items", "timeline": "items", "flow_diagram": "nodes", "process_diagram": "nodes"}


def check_visual(visual_type: str, visual) -> None:
    """Raise ValueError with a readable message if the scene's graphic data is unusable."""
    component = get_component(visual_type)      # ValueError for an unknown type
    if not isinstance(visual, dict):
        raise ValueError("'visual' must be a set of fields")
    component.validate(visual)

    cues = visual.get("cues")
    if cues is None:
        return
    if visual_type not in TIMED_TYPES:
        raise ValueError(f"'cues' only work with: {', '.join(TIMED_TYPES)}")
    expected = len(visual.get(_ITEM_KEYS[visual_type]) or [])
    if (not isinstance(cues, list) or len(cues) != expected
            or not all(isinstance(cue, str) and cue.strip() for cue in cues)):
        raise ValueError(f"'cues' must be a list of {expected} words, one per item")


def fallback_visual(scene: Scene) -> tuple[str, dict]:
    """A simple graphic for a scene that has none (or whose graphic could not be built)."""
    title = " ".join((scene.on_screen_text or "").split())
    if title:
        return "title_reveal", {"title": title[:80]}
    text = " ".join((scene.text or "").split())[:160] or "·"
    return "information_card", {"text": text}