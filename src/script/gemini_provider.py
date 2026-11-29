"""gemini_provider.py - Writes the script and the scene plan with Google Gemini.

Settings (settings.yaml -> script.gemini): models, attempts_per_model,
retry_delay_seconds, api_key_env, temperature. Also script.structures and
script.force_structure (the script pattern rotates by date).
The instructions for the AI live in config/prompts/*.txt, so you can change the
tone without touching any code.

One request returns everything as JSON: title, slug, description, hashtags, layout and
scenes. We check the answer and ask again (up to MAX_ATTEMPTS) if it is invalid or too long.

If a model is busy (503) or unavailable, the next model in the list is tried.
"""
from __future__ import annotations

import json
import re
from datetime import date
import time

from src.config_loader import Config, ConfigError
from src.models import NewsItem, Scene, VideoScript
from src.script.base import ScriptProvider
from src.utils.dates import today_string
from src.utils.logger import get_logger
from src.utils.paths import resolve
from src.utils.retry import retry

log = get_logger(__name__)

MAX_ATTEMPTS = 3            # how many times we ask for a valid script (bad JSON or too long)
_SUMMARY_CHARS = 1500       # how much of each source text we send to Gemini
_MIN_WORD_RATIO = 0.7       # the script should use at least 70% of the word budget
_YOUTUBE_TITLE_LIMIT = 100  # YouTube rejects longer titles
_SLUG_LIMIT = 40

# Error codes from Google, and what we do about them
_TRANSIENT_CODES = {429, 500, 502, 503, 504}  # busy or temporarily broken: wait, then try another model
_NEXT_MODEL_CODES = {403, 404}                # this model can't be used with this key: try another

# Names of connection-problem errors. They are checked by NAME so this works whichever HTTP library the SDK uses.
_NETWORK_ERROR_NAMES = {"ReadError", "WriteError", "ConnectError", "ConnectTimeout", "ReadTimeout", "WriteTimeout",
                        "PoolTimeout", "TimeoutException", "RemoteProtocolError", "NetworkError", "TransportError",
                        "ProtocolError"}


def _is_network_error(exc: BaseException) -> bool:
    """True for a dropped or stalled connection (not an answer from Google)."""
    if isinstance(getattr(exc, "code", None), int):   # Google answered with an HTTP code: not a network problem
        return False
    seen: set[int] = set()
    while exc is not None and id(exc) not in seen:
        seen.add(id(exc))
        if isinstance(exc, (OSError, TimeoutError)) or type(exc).__name__ in _NETWORK_ERROR_NAMES:
            return True
        exc = exc.__cause__ or exc.__context__
    return False


class _EmptyAnswer(RuntimeError):
    """Gemini answered with no text (it may have been blocked)."""


def _is_transient(exc: Exception) -> bool:
    """True if waiting a little and trying again could work (a busy model or a connection problem)."""
    return getattr(exc, "code", None) in _TRANSIENT_CODES or _is_network_error(exc)


def word_limits(cfg: Config) -> tuple[int, int]:
    """Return (min_words, max_words) that fit the video length in settings.yaml."""
    rate = cfg.setting("script.speaking_rate_wpm", 150)
    _, _, max_seconds = cfg.video_size
    max_words = int(rate * max_seconds / 60 * 0.9)  # 10% safety margin
    return int(max_words * _MIN_WORD_RATIO), max_words

def _string_mask(text: str) -> list[bool]:
    """True for every character that is inside a JSON string (including its quotes)."""
    mask, inside, escaped = [], False, False
    for ch in text:
        if inside:
            mask.append(True)
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                inside = False
        else:
            mask.append(ch == '"')
            if ch == '"':
                inside = True
    return mask


def _repair_json(text: str) -> str:
    """Remove // comments and trailing commas, never touching anything inside a string."""
    mask = _string_mask(text)
    kept, i = [], 0
    while i < len(text):                                   # pass 1: comments
        if not mask[i] and text.startswith("//", i):
            newline = text.find("\n", i)
            i = len(text) if newline == -1 else newline
            continue
        kept.append(text[i])
        i += 1
    text = "".join(kept)
    mask = _string_mask(text)
    out = []
    for i, ch in enumerate(text):                          # pass 2: trailing commas
        if ch == "," and not mask[i]:
            j = i + 1
            while j < len(text) and text[j] in " \t\r\n":
                j += 1
            if j < len(text) and text[j] in "}]":
                continue
        out.append(ch)
    return "".join(out)


def _extract_json(raw: str) -> dict:
    """Pull the JSON object out of Gemini's answer, even if it added code fences or small mistakes."""
    text = raw.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end == -1:
        raise ValueError("no JSON object found in the answer")
    snippet = text[start:end + 1]
    try:
        return json.loads(snippet)
    except json.JSONDecodeError:
        return json.loads(_repair_json(snippet))


def _as_list(value) -> list:
    """Accept a list, a single string, or nothing, and always return a list."""
    if isinstance(value, list):
        return value
    return [value] if value else []


def parse_script(raw: str, cfg: Config) -> VideoScript:
    """Turn Gemini's JSON answer into a VideoScript. Raises ValueError if it is unusable."""
    data = _extract_json(raw)

    scenes_raw = data.get("scenes")
    if not isinstance(scenes_raw, list) or not scenes_raw:
        raise ValueError("'scenes' is missing or empty")

    scenes: list[Scene] = []
    for number, item in enumerate(scenes_raw, start=1):
        if not isinstance(item, dict):
            raise ValueError(f"scene {number} is not an object")
        text = str(item.get("text", "")).strip()
        if not text:
            raise ValueError(f"scene {number} has no text")
        highlights = [str(w).strip() for w in _as_list(item.get("highlight_words")) if str(w).strip()]
        scenes.append(Scene(
            text=text,
            keyword=str(item.get("keyword", "")).strip(),
            on_screen_text=str(item.get("on_screen_text", "")).strip(),
            highlight_words=highlights[:3],
            presenter_moment=bool(item.get("presenter_moment", False)),
        ))

    # Hashtags: make sure each starts with '#', and add #Shorts for Shorts videos
    hashtags = []
    for tag in _as_list(data.get("hashtags")):
        tag = str(tag).strip().replace(" ", "")
        if tag:
            hashtags.append(tag if tag.startswith("#") else "#" + tag)
    if cfg.setting("video.format") == "shorts" and "#shorts" not in [h.lower() for h in hashtags]:
        hashtags.insert(0, "#Shorts")

    # Layout: only allow ones listed in style.yaml, otherwise use the default from settings
    allowed = cfg.style_value("allowed_layouts", ["default"])
    layout = str(data.get("layout", "")).strip()
    if layout not in allowed:
        layout = cfg.setting("video.layout", "default")

    # Slug: a short English name for the output folder (letters, digits and hyphens only)
    slug = re.sub(r"[^a-z0-9]+", "-", str(data.get("slug", "")).lower()).strip("-")[:_SLUG_LIMIT].strip("-")

    date_text = today_string(cfg.setting("project.timezone"))
    title = str(data.get("title", "")).strip() or f"Daily update - {date_text}"
    return VideoScript(
        title=title[:_YOUTUBE_TITLE_LIMIT],
        description=str(data.get("description", "")).strip(),
        hashtags=hashtags,
        scenes=scenes,
        layout=layout,
        slug=slug,
    )


def fit_length(script: VideoScript, max_words: int) -> VideoScript:
    """If the script is too long, drop scenes (keeping the opening and the outro)."""
    while script.word_count > max_words and len(script.scenes) > 2:
        removed = script.scenes.pop(-2)
        log.warning("Script was too long. Dropped a scene: %s", removed.text[:60])
    return script


class GeminiScriptProvider(ScriptProvider):
    def __init__(self, cfg: Config):
        super().__init__(cfg)
        key = cfg.secret(cfg.setting("script.gemini.api_key_env", "GEMINI_API_KEY"))
        try:
            from google import genai  # imported here so 'sample' mode works without it
        except ImportError as exc:
            raise ConfigError("google-genai is not installed. Run: pip install -r requirements.txt") from exc

        # A list of models (tried in order). The old single 'model:' setting still works.
        models = cfg.setting("script.gemini.models") or [cfg.setting("script.gemini.model")]
        if isinstance(models, str):
            models = [models]
        self._models = [str(model).strip() for model in models if model]
        if not self._models:
            raise ConfigError("script.gemini.models is empty in settings.yaml")

        self._attempts = int(cfg.setting("script.gemini.attempts_per_model", 2))
        self._retry_delay = float(cfg.setting("script.gemini.retry_delay_seconds", 10))
        self._rounds = max(1, int(cfg.setting("script.gemini.rounds", 3)))
        self._round_wait = max(0.0, float(cfg.setting("script.gemini.round_wait_seconds", 45)))
        self._max_total = max(30.0, float(cfg.setting("script.gemini.max_total_minutes", 10)) * 60)
        self._temperature = float(cfg.setting("script.gemini.temperature", 0.7))
        timeout = float(cfg.setting("script.gemini.timeout_seconds", 120))
        if timeout <= 0:
            raise ConfigError("script.gemini.timeout_seconds must be greater than 0")
        self._client = genai.Client(api_key=key, http_options={"timeout": int(timeout * 1000)})  # the SDK counts milliseconds

    # ---------- building the request ----------
    def _read_prompt(self, setting_key: str) -> str:
        """Read a prompt text file whose path is set in settings.yaml."""
        path = resolve(self.cfg.setting(setting_key, ""))
        if not path.is_file():
            raise ConfigError(f"Prompt file not found: {path} (setting: {setting_key})")
        return path.read_text(encoding="utf-8").strip()

    def _pick_structure(self) -> str:
        """Choose today's script structure from settings (script.structures), rotating by date."""
        structures = self.cfg.setting("script.structures") or []
        if not structures:
            return "Use whichever clear structure suits the topic."
        forced = str(self.cfg.setting("script.force_structure", "") or "")
        if forced:
            for item in structures:
                if item.get("name") == forced:
                    return str(item.get("instruction", ""))
            names = ", ".join(str(item.get("name")) for item in structures)
            raise ConfigError(f"script.force_structure '{forced}' not found. Available: {names}")
        ordinal = date.fromisoformat(today_string(self.cfg.setting("project.timezone"))).toordinal()
        item = structures[ordinal % len(structures)]
        log.info("Script structure today: %s", item.get("name"))
        return str(item.get("instruction", ""))

    def _build_prompt(self, news_items: list[NewsItem], min_words: int, max_words: int) -> str:
        """Combine the writing rules, the output format and the source material into one prompt."""
        text = self._read_prompt("script.script_prompt_file") + "\n\n" + self._read_prompt("script.scene_prompt_file")

        fillers = {
            "MIN_WORDS": min_words,
            "MAX_WORDS": max_words,
            "DATE": today_string(self.cfg.setting("project.timezone")),
            "LAYOUTS": ", ".join(self.cfg.style_value("allowed_layouts", ["default"])),
            "SCENE_MIN": self.cfg.setting("video.scene_seconds_min", 2),
            "SCENE_MAX": self.cfg.setting("video.scene_seconds_max", 4),
            "STRUCTURE": self._pick_structure(),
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

    # ---------- calling Gemini ----------
    def _call_one_model(self, model: str, prompt: str) -> str:
        """Send the prompt to ONE model and return the raw text answer."""
        response = self._client.models.generate_content(
            model=model,
            contents=prompt,
            config={"response_mime_type": "application/json", "temperature": self._temperature},
        )
        text = getattr(response, "text", None)
        if not text:
            raise _EmptyAnswer(f"{model} returned an empty answer (it may have been blocked).")
        log.info("Gemini answered using model %s", model)
        return text

    def _try_models(self, prompt: str, deadline: float | None = None):
        """One pass over the models, starting with the one that answered last time.

        Returns (answer, last_error). The answer is None when every model failed (or the time limit passed).
        - Busy errors (503...) and dropped connections: wait a little, retry, then move to the next model.
        - Model not usable (403/404) or empty answer: move to the next model at once.
        - Anything else (for example a bad key): stop immediately, because retrying cannot help.
        """
        models = list(self._models)
        preferred = getattr(self, "_preferred", None)
        if preferred in models:
            models.remove(preferred)
            models.insert(0, preferred)

        last_error: Exception | None = None
        for model in models:
            if deadline is not None and time.monotonic() >= deadline:
                log.warning("Time limit reached; not trying %s.", model)
                break
            attempt = retry(
                attempts=self._attempts,
                delay=self._retry_delay,
                giveup=lambda exc: not _is_transient(exc),
            )(self._call_one_model)
            try:
                answer = attempt(model, prompt)
            except _EmptyAnswer as exc:
                last_error = exc
                log.warning("%s Trying the next model.", exc)
                continue
            except Exception as exc:
                code = getattr(exc, "code", None)
                if _is_transient(exc) or code in _NEXT_MODEL_CODES:
                    last_error = exc
                    log.warning("Model %s is unavailable (%s). Trying the next model.", model,
                                code or type(exc).__name__)
                    continue
                raise  # a real problem, such as a bad key
            self._preferred = model
            return answer, None
        return None, last_error

    def _call_model(self, prompt: str) -> str:
        """Go through the models; if all are busy, wait and go through them again (script.gemini.rounds)."""
        rounds = max(1, int(getattr(self, "_rounds", 1)))
        wait = float(getattr(self, "_round_wait", 0))
        limit = getattr(self, "_max_total", None)
        deadline = time.monotonic() + limit if limit else None
        last_error: Exception | None = None
        for number in range(1, rounds + 1):
            answer, last_error = self._try_models(prompt, deadline)
            if answer is not None:
                return answer
            if number < rounds:
                if deadline is not None and time.monotonic() + wait >= deadline:
                    log.warning("Time limit reached; giving up.")
                    break
                log.warning("Every model is busy. Waiting %.0f s, then trying again (round %d of %d).",
                            wait, number + 1, rounds)
                time.sleep(wait)
        raise RuntimeError(f"All Gemini models failed. Last error: {last_error}") from last_error

  
    # ---------- the main method ----------
    def generate(self, news_items: list[NewsItem]) -> VideoScript:
        min_words, max_words = word_limits(self.cfg)
        prompt = self._build_prompt(news_items, min_words, max_words)
        log.info("Asking Gemini (models: %s) for a script of %d-%d words",
                 ", ".join(self._models), min_words, max_words)

        feedback = ""
        too_long: VideoScript | None = None
        for attempt in range(1, MAX_ATTEMPTS + 1):
            raw = self._call_model(prompt + feedback)
            try:
                script = parse_script(raw, self.cfg)
            except ValueError as exc:
                log.warning("Attempt %d/%d: unusable answer (%s)", attempt, MAX_ATTEMPTS, exc)
                feedback = f"\n\nYour previous answer was invalid: {exc}. Return valid JSON exactly as specified."
                continue

            if script.word_count > max_words:
                log.warning("Attempt %d/%d: script has %d words (max %d)",
                            attempt, MAX_ATTEMPTS, script.word_count, max_words)
                too_long = script
                feedback = (f"\n\nYour previous script had {script.word_count} words. "
                            f"It must be at most {max_words}. Shorten it.")
                continue
            return script

        if too_long is not None:  # still too long after all attempts: trim it
            return fit_length(too_long, max_words)
        raise RuntimeError(f"Gemini did not return a usable script after {MAX_ATTEMPTS} attempts.")