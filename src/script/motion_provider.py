"""motion_provider.py - Gemini writes a scene plan for the motion_explainer layout: narration plus
one animated graphic per scene (see src/video/gfx/components).

Settings: script.motion.* (prompt files and rules, see settings.yaml). Everything the AI returns is
checked by motion_rules.validate_ai_script. If a rule is broken, Gemini is told exactly what was
wrong and asked again (script.motion.attempts times).
  - A HARD problem (unsafe, unusable, or far too small) must be fixed: after the attempts the run stops.
  - STYLE problems (pacing, variety) are asked about too, but after the attempts the best plan that is
    safe is used anyway. Its problems are written into script.meta and into review.md. Read such plans carefully.
Model fallback, rounds and retries are inherited from GeminiScriptProvider.
"""
from __future__ import annotations

import json

from src.config_loader import ConfigError
from src.models import NewsItem, VideoScript
from src.script.gemini_provider import _SUMMARY_CHARS, GeminiScriptProvider, _extract_json, word_limits
from src.script.motion_rules import MotionRules, SoftRuleError, validate_ai_script
from src.utils.dates import today_string
from src.utils.logger import get_logger
from src.utils.paths import ensure_dir, resolve

log = get_logger(__name__)

DEFAULT_SCRIPT_PROMPT = "config/prompts/motion_script_prompt.txt"
DEFAULT_SCENE_PROMPT = "config/prompts/motion_scene_prompt.txt"


class GeminiMotionProvider(GeminiScriptProvider):
    def _read_text(self, key: str, default: str) -> str:
        path = resolve(self.cfg.setting(key, default))
        if not path.is_file():
            raise ConfigError(f"Prompt file not found: {path} (setting: {key})")
        return path.read_text(encoding="utf-8").strip()

    def _build_prompt(self, news_items: list[NewsItem], min_words: int, max_words: int) -> str:
        """The writing rules, the graphics catalog and the source material, in one prompt."""
        rules = MotionRules.from_config(self.cfg)
        text = (self._read_text("script.motion.script_prompt_file", DEFAULT_SCRIPT_PROMPT) + "\n\n"
                + self._read_text("script.motion.scene_prompt_file", DEFAULT_SCENE_PROMPT))
        fillers = {
            "MIN_WORDS": min_words, "MAX_WORDS": max_words,
            "DATE": today_string(self.cfg.setting("project.timezone")),
            "STRUCTURE": self._pick_structure(),
            "MIN_SCENES": rules.min_scenes, "MAX_SCENES": rules.max_scenes,
            "SCENE_WORDS_MAX": rules.scene_words_max, "HOOK_WORDS_MAX": rules.hook_words_max,
            "MIN_TYPES": rules.min_visual_types, "MAX_SAME": rules.max_same_in_row,
        }
        for name, value in fillers.items():
            text = text.replace(f"<<{name}>>", str(value))

        lines = []
        for number, item in enumerate(news_items, start=1):
            line = f"{number}. [{item.source}] {item.title}"
            if item.summary:
                line += f" - {item.summary[:_SUMMARY_CHARS]}"
            lines.append(line)
        return text + "\n\nSOURCE MATERIAL:\n" + "\n".join(lines)

    def _save_rejected(self, raw: str, reason: Exception) -> None:
        """Keep the last rejected answer in tmp/ so a problem can be inspected. Never stops the run."""
        try:
            path = ensure_dir("tmp") / "last_rejected_answer.txt"
            path.write_text(f"REJECTED BECAUSE: {reason}\n\n{raw}", encoding="utf-8")
        except OSError:
            pass

    @staticmethod
    def _stamp(script: VideoScript, attempt: int, model: str, problems: list[str]) -> VideoScript:
        """Record how the plan was made (it ends up in script.json and review.md)."""
        script.meta = {"provider": "gemini_motion", "model": model, "attempts": attempt,
                       "style_problems": list(problems)}
        return script

    def generate(self, news_items: list[NewsItem]) -> VideoScript:
        rules = MotionRules.from_config(self.cfg)
        min_words, max_words = word_limits(self.cfg)
        prompt = self._build_prompt(news_items, min_words, max_words)
        log.info("Asking Gemini for a scene plan: %d-%d words, %d-%d scenes",
                 min_words, max_words, rules.min_scenes, rules.max_scenes)

        feedback = ""
        last_problem: Exception | None = None
        best: SoftRuleError | None = None          # the safe plan with the fewest style problems so far
        best_info = (0, "")                        # (attempt, model) that wrote it
        for attempt in range(1, rules.attempts + 1):
            raw = self._call_model(prompt + feedback)
            used = getattr(self, "_preferred", "") or ""
            try:
                script = validate_ai_script(_extract_json(raw), self.cfg, news_items, min_words, max_words)
            except SoftRuleError as exc:           # safe, but pacing or variety rules are broken
                last_problem = exc
                if best is None or len(exc.problems) <= len(best.problems):
                    best, best_info = exc, (attempt, used)
                log.warning("Attempt %d/%d: the plan is safe but breaks style rules: %s", attempt, rules.attempts, exc)
                self._save_rejected(raw, exc)
                feedback = ("\n\nYOUR PREVIOUS ANSWER BROKE THESE RULES: " + " ".join(exc.problems[:4])
                            + "\nReturn the corrected, COMPLETE JSON. Fix these problems and keep everything else valid.")
                continue
            except json.JSONDecodeError as exc:
                last_problem = exc
                log.warning("Attempt %d/%d: the answer was not valid JSON: %s", attempt, rules.attempts, exc)
                self._save_rejected(raw, exc)
                feedback = (f"\n\nYOUR PREVIOUS ANSWER WAS NOT VALID JSON ({exc}). Return ONLY one JSON object: no comments, "
                            "no trailing commas, no text before or after it, and every key and string in double quotes.")
                continue
            except ValueError as exc:              # a hard rule was broken
                last_problem = exc
                log.warning("Attempt %d/%d: the scene plan was rejected: %s", attempt, rules.attempts, exc)
                self._save_rejected(raw, exc)
                feedback = ("\n\nYOUR PREVIOUS ANSWER WAS REJECTED because: " + str(exc)
                            + "\nReturn the corrected, COMPLETE JSON. Fix this problem and keep everything else valid.")
                continue
            log.info("Scene plan accepted: %d scenes, %d words, graphics: %s", len(script.scenes), script.word_count,
                     ", ".join(scene.visual_type for scene in script.scenes))
            return self._stamp(script, attempt, used, [])

        if best is not None:
            log.warning("Using the best safe plan after %d attempts. It still breaks these style rules, so read it "
                        "carefully: %s", rules.attempts, " | ".join(best.problems[:4]))
            return self._stamp(best.script, best_info[0], best_info[1], best.problems)
        raise RuntimeError(f"Gemini did not produce a valid scene plan after {rules.attempts} attempts. "
                           f"Last problem: {last_problem}")