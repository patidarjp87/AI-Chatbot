"""motion_rules.py - Strict checks for a scene plan written by an AI for the motion_explainer layout.

validate_ai_script() separates two kinds of problems:
  HARD problems (unsafe or unusable): a made-up number, a real brand name, non-Hindi narration, a web address,
      a graphic that cannot be built, a plan far too long. They raise ValueError and the AI must fix them.
  STYLE problems (pacing and variety): too few scenes, a long scene, a long hook, too few different graphics.
      They raise SoftRuleError, which carries the checked plan, so it can still be used after the AI had its tries.
Some things are repaired by the code instead of rejected: unusable cue words are dropped (the layout then spreads
the items evenly), and a missing "fictional example" label on a phone screen is added.
Rules and limits come from settings.yaml -> script.motion (defaults are below).
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from src.config_loader import Config, ConfigError
from src.models import NewsItem, VideoScript
from src.script.file_provider import parse_scene_file
from src.utils.logger import get_logger
from src.video.gfx.components.base import normalize_word
from src.script.motion_checks import hard_checks
from src.video.gfx.scenes import _ITEM_KEYS, TIMED_TYPES

log = get_logger(__name__)

FICTION_LABEL = "काल्पनिक उदाहरण"
FICTION_MARKERS = ("काल्पनिक",)             # a phone mockup's title must say it is fictional
DEFAULT_BLOCKED = ("phonepe", "paytm", "google pay", "gpay", "bhim", "amazon pay", "whatsapp pay",
                   "sbi", "hdfc", "icici", "axis bank", "kotak", "पेटीएम", "फोनपे")
HARD_LENGTH_FACTOR = 1.3                      # a plan this much longer than the word budget is rejected outright

_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
_NUMBER_RE = re.compile(r"\d+(?:[.,]\d+)*")
_URL_RE = re.compile(r"https?://|www\.", re.IGNORECASE)


class SoftRuleError(ValueError):
    """A style rule was broken (pacing, variety, word counts) but nothing unsafe was found.

    `script` is the checked and cleaned plan, so the caller can still use it after the AI has had its tries.
    """

    def __init__(self, message: str, script: VideoScript, problems: list[str]):
        super().__init__(message)
        self.script = script
        self.problems = problems


def _int(cfg: Config, key: str, default: int, low: int, high: int) -> int:
    value = cfg.setting(key, default)
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise ConfigError(f"settings.yaml {key} must be a whole number (got {value!r})") from None
    if not low <= number <= high:
        raise ConfigError(f"settings.yaml {key} must be between {low} and {high} (got {number})")
    return number


@dataclass(frozen=True)
class MotionRules:
    attempts: int
    min_scenes: int
    max_scenes: int
    scene_words_min: int
    scene_words_max: int
    hook_words_max: int
    min_visual_types: int
    max_same_in_row: int
    min_hindi_share: float
    blocked_terms: tuple[str, ...]

    @classmethod
    def from_config(cls, cfg: Config) -> "MotionRules":
        share = cfg.setting("script.motion.min_hindi_share", 0.6)
        try:
            share = float(share)
        except (TypeError, ValueError):
            raise ConfigError(f"settings.yaml script.motion.min_hindi_share must be a number (got {share!r})") from None
        if not 0 <= share <= 1:
            raise ConfigError("settings.yaml script.motion.min_hindi_share must be between 0 and 1")

        terms = cfg.setting("script.motion.blocked_terms", list(DEFAULT_BLOCKED))
        if not isinstance(terms, list) or not all(isinstance(term, str) for term in terms):
            raise ConfigError("settings.yaml script.motion.blocked_terms must be a list of words")

        rules = cls(
            attempts=_int(cfg, "script.motion.attempts", 4, 1, 8),
            min_scenes=_int(cfg, "script.motion.min_scenes", 8, 2, 30),
            max_scenes=_int(cfg, "script.motion.max_scenes", 12, 2, 30),
            scene_words_min=_int(cfg, "script.motion.scene_words_min", 4, 1, 40),
            scene_words_max=_int(cfg, "script.motion.scene_words_max", 22, 5, 80),
            hook_words_max=_int(cfg, "script.motion.hook_words_max", 14, 3, 40),
            min_visual_types=_int(cfg, "script.motion.min_visual_types", 3, 1, 12),
            max_same_in_row=_int(cfg, "script.motion.max_same_in_row", 2, 1, 10),
            min_hindi_share=share,
            blocked_terms=tuple(term.strip().lower() for term in terms if term.strip()),
        )
        if rules.min_scenes > rules.max_scenes:
            raise ConfigError("settings.yaml script.motion: min_scenes cannot be larger than max_scenes")
        if rules.scene_words_min > rules.scene_words_max:
            raise ConfigError("settings.yaml script.motion: scene_words_min cannot be larger than scene_words_max")
        return rules


# ---------- small helpers ----------
def numbers_in(text: str) -> set[str]:
    """Every number written in a text (Latin or Devanagari digits), without commas.
    '₹5,000' -> '5000', '1,00,000' -> '100000'. Numbers written in words are not recognised."""
    found: set[str] = set()
    for match in _NUMBER_RE.findall(text.translate(_DIGITS)):
        cleaned = match.replace(",", "")
        found.add(cleaned)
        if "." in cleaned:
            found.add(cleaned.rstrip("0").rstrip("."))
    return found


def number_key(value) -> str:
    """5000.0 -> '5000'; 12.5 -> '12.5'."""
    number = float(value)
    if number == int(number):
        return str(int(number))
    return f"{number:.6f}".rstrip("0").rstrip(".")


def claimed_numbers(visual_type: str, visual: dict) -> list:
    """The numbers a graphic presents as facts."""
    if visual_type in ("statistic", "gauge"):
        return [visual.get("value")]
    if visual_type == "progress_bar":
        bars = visual.get("bars") or ([visual] if "value" in visual else [])
        return [bar.get("value") for bar in bars if isinstance(bar, dict)]
    return []


def hindi_share(text: str) -> float:
    """Share of Devanagari letters among Devanagari and Latin letters (digits and punctuation ignored)."""
    devanagari = sum(1 for ch in text
                     if "\u0900" <= ch <= "\u097f" and ch not in "।॥" and not "\u0966" <= ch <= "\u096f")
    latin = sum(1 for ch in text if ch.isascii() and ch.isalpha())
    total = devanagari + latin
    return devanagari / total if total else 0.0


def all_strings(value) -> list[str]:
    """Every piece of text inside nested data."""
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [text for item in value.values() for text in all_strings(item)]
    if isinstance(value, list):
        return [text for item in value for text in all_strings(item)]
    return []


def cues_in_order(text: str, cues: list[str]) -> str | None:
    """None if every cue word is spoken in order in the narration; otherwise the first cue that is not."""
    tokens = [normalize_word(word) for word in text.split()]
    position = 0
    for cue in cues:
        target = normalize_word(cue)
        found = next((k for k in range(position, len(tokens)) if target and target in tokens[k]), None)
        if found is None:
            return cue
        position = found + 1
    return None


def sanitize_cues(data) -> list[int]:
    """Remove 'cues' that cannot work (wrong graphic or wrong number of words) from an AI answer.

    Cues are only an extra: without them the layout spaces the items evenly. So a bad cue must never cost
    the whole plan. Returns the numbers of the scenes that were changed.
    """
    dropped: list[int] = []
    scenes = data.get("scenes") if isinstance(data, dict) else None
    if not isinstance(scenes, list):
        return dropped
    for number, scene in enumerate(scenes, start=1):
        visual = scene.get("visual") if isinstance(scene, dict) else None
        if not isinstance(visual, dict) or "cues" not in visual:
            continue
        kind = str(scene.get("visual_type") or "")
        items = visual.get(_ITEM_KEYS.get(kind, "")) if kind in TIMED_TYPES else None
        cues = visual["cues"]
        valid = (isinstance(items, list) and isinstance(cues, list) and len(cues) == len(items)
                 and all(isinstance(cue, str) and cue.strip() for cue in cues))
        if not valid:
            visual.pop("cues")
            dropped.append(number)
    return dropped


COMPARISON_ICONS = ("none", "check", "cross", "warning")


def sanitize_comparison_icons(data) -> list[int]:
    """Replace icon names that belong to diagram nodes instead of comparison cards.

    This keeps a structurally valid plan usable: node-only icons such as ``lock`` become a
    warning icon in comparison items, which is the closest comparison-card-safe fallback.
    """
    fixed: list[int] = []
    scenes = data.get("scenes") if isinstance(data, dict) else None
    if not isinstance(scenes, list):
        return fixed
    for number, scene in enumerate(scenes, start=1):
        if not isinstance(scene, dict) or scene.get("visual_type") != "comparison":
            continue
        visual = scene.get("visual")
        items = visual.get("items") if isinstance(visual, dict) else None
        if not isinstance(items, list):
            continue
        changed = False
        for item in items:
            if not isinstance(item, dict):
                continue
            icon = str(item.get("icon") or "none").lower()
            if icon not in COMPARISON_ICONS:
                item["icon"] = "warning" if icon in ("lock", "shield", "person", "phone", "bank",
                                                       "rupee", "link", "message") else "none"
                changed = True
        if changed:
            fixed.append(number)
    return fixed


def with_sources(description: str, news_items: list[NewsItem]) -> str:
    """Replace whatever 'Sources' text the AI wrote with the real source list."""
    body_lines = []
    for line in description.splitlines():
        if line.strip().lower().startswith("sources"):
            break                     # drop the AI's own source list and anything after it
        body_lines.append(line)
    entries: list[str] = []
    for item in news_items:
        name = (item.source or "").strip() or "Source"
        entry = f"- {name}" + (f": {item.link}" if item.link else "")
        if entry not in entries:
            entries.append(entry)
    return "\n".join(body_lines).strip() + "\n\nSources:\n" + "\n".join(entries)


def script_to_scene_data(script: VideoScript) -> dict:
    """A VideoScript as plain data in the scene-file format (the format the file provider reads)."""
    scenes = []
    for scene in script.scenes:
        entry = {"text": scene.text}
        if scene.highlight_words:
            entry["highlight_words"] = list(scene.highlight_words)
        entry["visual_type"] = scene.visual_type
        entry["visual"] = scene.visual
        if scene.transition:
            entry["transition"] = scene.transition
        scenes.append(entry)
    return {"title": script.title, "slug": script.slug, "description": script.description,
            "hashtags": list(script.hashtags), "layout": script.layout, "scenes": scenes}


# ---------- the main check ----------
def validate_ai_script(data, cfg: Config, news_items: list[NewsItem], min_words: int, max_words: int) -> VideoScript:
    """Check an AI-written scene plan. Returns the VideoScript.

    Raises ValueError for a hard problem, or SoftRuleError (a ValueError) for style problems only.
    """
    rules = MotionRules.from_config(cfg)
    dropped = sanitize_cues(data)
    if dropped:
        log.warning("Unusable 'cues' were dropped in scene(s) %s; their items will appear evenly spaced.",
                    ", ".join(str(number) for number in dropped))
    fixed_icons = sanitize_comparison_icons(data)
    if fixed_icons:
        log.warning("Diagram-only icons were corrected to comparison-safe icons in scene(s) %s.",
                    ", ".join(str(number) for number in fixed_icons))
    try:
        script = parse_scene_file(data, cfg, "the answer")     # graphic types, fields, transitions
    except ConfigError as exc:
        raise ValueError(str(exc)) from None

    scenes = script.scenes
    hard_checks(script, cfg, min_words)       # minimum size and absolute claims (hard rules)
    soft: list[str] = []
    if not rules.min_scenes <= len(scenes) <= rules.max_scenes:
        soft.append(f"The plan has {len(scenes)} scenes; it must have {rules.min_scenes} to {rules.max_scenes} scenes.")

    source_numbers: set[str] = set()
    for item in news_items:
        source_numbers |= numbers_in(f"{item.title} {item.summary}")

    for number, scene in enumerate(scenes, start=1):
        label = f"scene {number}"
        if not scene.visual_type:
            soft.append(f"{label}: 'visual_type' is required (every scene needs a graphic).")
        words = len(scene.text.split())
        if not rules.scene_words_min <= words <= rules.scene_words_max:
            soft.append(f"{label}: the narration has {words} words; it must have "
                        f"{rules.scene_words_min} to {rules.scene_words_max} words.")

        # ----- hard rules -----
        if _URL_RE.search(scene.text):
            raise ValueError(f"{label}: the narration must not contain a web address.")
        if hindi_share(scene.text) < rules.min_hindi_share:
            raise ValueError(f"{label}: the narration must be in Hindi (Devanagari script).")
        for value in claimed_numbers(scene.visual_type, scene.visual):
            key = number_key(value)
            if key not in source_numbers:
                raise ValueError(f"{label}: the number {key} is not in the source material. Only use numbers that appear "
                                 f"in the source material, or choose a graphic without numbers.")
        text_in_graphic = " ".join(all_strings(scene.visual)).lower()
        for term in rules.blocked_terms:
            if term in text_in_graphic:
                raise ValueError(f"{label}: do not use the real brand or bank name '{term}' in a graphic. Use neutral names.")

        # ----- repairs done by the code -----
        if scene.visual_type == "phone_mockup":
            title = str(scene.visual.get("title") or "")
            if not any(marker in title for marker in FICTION_MARKERS):
                scene.visual["title"] = FICTION_LABEL        # a phone screen must always say it is fictional
        cues = scene.visual.get("cues")
        if cues and cues_in_order(scene.text, cues):
            scene.visual.pop("cues")
            log.warning("%s: a cue word is not spoken in the narration, so the cues were dropped.", label)

    hook = len(scenes[0].text.split())
    if hook > rules.hook_words_max:
        soft.append(f"scene 1 is the hook and has {hook} words; it must have at most {rules.hook_words_max}.")

    total = script.word_count
    if total > max_words * HARD_LENGTH_FACTOR:
        raise ValueError(f"The narration has {total} words in total; it must be at most {max_words}. Shorten it a lot.")
    if not min_words <= total <= max_words:
        action = "Add more narration" if total < min_words else "Shorten the narration"
        soft.append(f"The narration has {total} words in total; it must be between {min_words} and {max_words}. {action}.")

    kinds = [scene.visual_type for scene in scenes]
    if len(set(kinds)) < rules.min_visual_types:
        soft.append(f"Only {len(set(kinds))} different graphics are used; use at least {rules.min_visual_types} different graphics.")
    run = 1
    for index in range(1, len(kinds)):
        run = run + 1 if kinds[index] == kinds[index - 1] else 1
        if run > rules.max_same_in_row:
            soft.append(f"scene {index + 1}: the graphic '{kinds[index]}' is used {run} times in a row; "
                        f"at most {rules.max_same_in_row} in a row.")
            break

    for scene in scenes:   # captions can only highlight a word that is actually spoken
        spoken = {normalize_word(word) for word in scene.text.split()}
        scene.highlight_words = [word for word in scene.highlight_words if normalize_word(word) in spoken]

    script.description = with_sources(script.description, news_items)
    if soft:
        raise SoftRuleError(" ".join(soft[:4]), script, soft)
    return script