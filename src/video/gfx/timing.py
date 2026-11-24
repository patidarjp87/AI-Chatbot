"""timing.py - When does each scene start and end, and when is a cue word spoken?

Scenes are matched to the voice's word timings by position: scene 1 owns the first N words
(N = the number of words in its narration), scene 2 the next words, and so on. A scene starts
when its first word is spoken.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from src.models import VideoScript, VoiceResult, WordTiming
from src.video.gfx.components.base import normalize_word

MIN_SCENE_SECONDS = 0.3
_PAUSE_MARKS = ".,!?।:;"


@dataclass(frozen=True)
class SceneTiming:
    start: float     # seconds: when the first word of the scene is spoken
    end: float       # seconds: when the next scene starts (the last scene ends with the video)
    word_lo: int     # index of the scene's first word in the voice's word list
    word_hi: int     # one past its last word


def plan_scenes(script: VideoScript, voice: VoiceResult, end_padding: float = 0.4) -> list[SceneTiming]:
    """Work out the narration window of every scene."""
    count = len(script.scenes)
    sizes = [max(1, len(scene.text.split())) for scene in script.scenes]
    total_words = sum(sizes)
    words = voice.words
    word_total = len(words)
    duration = voice.duration_seconds + end_padding

    lows, starts, done = [], [], 0
    for size in sizes:
        if word_total:
            low = min(round(done * word_total / total_words), word_total - 1)
            lows.append(low)
            starts.append(words[low].start)
        else:   # no word timings: spread the scenes evenly
            lows.append(0)
            starts.append(duration * done / total_words)
        done += size
    starts[0] = 0.0

    for i in range(1, count):                  # scenes must follow each other in time...
        starts[i] = max(starts[i], starts[i - 1] + MIN_SCENE_SECONDS)
    latest = duration - MIN_SCENE_SECONDS
    for i in range(count - 1, 0, -1):          # ...and still fit inside the video
        starts[i] = min(starts[i], latest - (count - 1 - i) * MIN_SCENE_SECONDS)

    ends = starts[1:] + [duration]
    highs = lows[1:] + [word_total]
    return [SceneTiming(starts[i], ends[i], lows[i], highs[i]) for i in range(count)]


def resolve_cue_times(cues: list[str], words: list[WordTiming], lo: int, hi: int, visual_start: float,
                      anticipation: float = 0.1, min_gap: float = 0.35) -> list[float] | None:
    """When should each item of a graphic appear? Each cue is a word that the narrator says.

    Returns one time per cue, in seconds after the scene's visuals start (an item appears a
    little BEFORE its word is spoken). Returns None if a cue word is not found in order, so the
    caller can fall back to even spacing.
    """
    pool = words[lo:hi]
    norms = [normalize_word(word.text) for word in pool]
    times: list[float] = []
    position = 0
    for cue in cues:
        target = normalize_word(cue)
        if not target:
            return None
        found = next((k for k in range(position, len(pool)) if target in norms[k]), None)
        if found is None:
            return None
        position = found + 1
        local = max(0.0, pool[found].start - visual_start - anticipation)
        if times:
            local = max(local, times[-1] + min_gap)
        times.append(round(local, 3))
    return times


def estimated_voice(script: VideoScript, seconds_per_word: float | None = None) -> VoiceResult:
    """A made-up voice track with speech-like word timings. For PREVIEWS AND TESTS only.

    seconds_per_word: if given, all times are scaled so the narration averages this long per
    word (pauses included). Without it, a rough built-in estimate is used.
    """
    words: list[WordTiming] = []
    now = 0.0
    for scene in script.scenes:
        for text in scene.text.split():
            length = 0.12 + 0.05 * len(text)
            words.append(WordTiming(text, now, now + length))
            now += length + 0.03 + (0.28 if text[-1] in _PAUSE_MARKS else 0.0)
    if seconds_per_word and now > 0:
        factor = seconds_per_word * len(words) / now
        words = [WordTiming(word.text, word.start * factor, word.end * factor) for word in words]
        now *= factor
    return VoiceResult(Path("estimated.mp3"), now, words)