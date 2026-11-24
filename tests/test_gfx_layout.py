"""test_gfx_layout.py - Checks scene timing, cue words, transitions, the sample scene file, the
motion_explainer layout and a tiny end-to-end video. Offline (the video test needs FFmpeg and is
skipped without it)."""
import re
import subprocess
import wave
from pathlib import Path

import pytest
import yaml
from PIL import Image, ImageChops

from src.config_loader import ConfigError, load_config
from src.models import Scene, VideoScript, VoiceResult, WordTiming
from src.script.file_provider import parse_scene_file
from src.utils.paths import resolve
from src.video.gfx.components import COMPONENTS
from src.video.gfx.timing import estimated_voice, plan_scenes, resolve_cue_times
from src.video.gfx.transitions import TRANSITIONS, blend_transition
from src.video.layouts.motion_explainer import Layout
from src.video.gfx.theme import Theme
from src.video.gfx.transitions import zoom_frame

SAMPLE = "config/samples/upi_explainer.yaml"

def _cfg():
    """The config with the slow push-in switched off, so tests can compare against the plain background."""
    cfg = load_config()
    cfg.style.setdefault("theme", {}).setdefault("motion", {})["drift_zoom"] = 0.0
    return cfg

def _sample():
    cfg = _cfg()
    data = yaml.safe_load(resolve(SAMPLE).read_text(encoding="utf-8"))
    script = parse_scene_file(data, cfg, "sample")
    return cfg, script, estimated_voice(script)


def _ink(layout, frame, t) -> float:
    """Share of the graphics box that differs from the plain background (0 = empty)."""
    x, y, w, h = layout.box
    box = (x, y, x + w, y + h)
    diff = ImageChops.difference(frame.crop(box), layout.background.frame(t).crop(box))
    mask = diff.convert("L").point(lambda value: 255 if value > 6 else 0)
    return mask.histogram()[255] / (w * h)


# ---------- timing ----------
def test_scenes_follow_the_word_timings():
    cfg, script, voice = _sample()
    timings = plan_scenes(script, voice, 0.4)
    assert timings[0].start == 0.0
    assert timings[-1].end == pytest.approx(voice.duration_seconds + 0.4)
    for before, after in zip(timings, timings[1:]):
        assert after.start > before.start and before.end == after.start
        assert after.start == pytest.approx(voice.words[after.word_lo].start)
    assert sum(t.word_hi - t.word_lo for t in timings) == len(voice.words)


def test_scenes_are_spread_evenly_without_word_timings():
    cfg, script, _ = _sample()
    timings = plan_scenes(script, VoiceResult(Path("x.mp3"), 10.0, []), 0.4)
    assert timings[0].start == 0.0 and timings[-1].end == pytest.approx(10.4)
    assert all(b.start > a.start for a, b in zip(timings, timings[1:]))


def test_cue_words_give_times_in_order():
    words = [WordTiming(w, i * 0.5, i * 0.5 + 0.4) for i, w in enumerate("आप ऐप में रकम डालते हैं। फिर पिन से मंज़ूरी देते हैं।".split())]
    assert resolve_cue_times(["डालते", "पिन"], words, 0, len(words), visual_start=0.0, anticipation=0.1) == [
        pytest.approx(1.9), pytest.approx(3.4)]
    assert resolve_cue_times(["गायब"], words, 0, len(words), 0.0) is None            # word not spoken
    assert resolve_cue_times(["पिन", "डालते"], words, 0, len(words), 0.0) is None    # wrong order


# ---------- transitions ----------
def test_transitions_start_and_end_on_the_right_frame():
    a, b = Image.new("RGB", (100, 200), (255, 0, 0)), Image.new("RGB", (100, 200), (0, 0, 255))
    for kind in TRANSITIONS:
        assert blend_transition(kind, a, b, 0.0) is a
        assert blend_transition(kind, a, b, 1.0) is b
        middle = blend_transition(kind, a, b, 0.5)
        assert middle.size == a.size
        if kind != "cut":
            assert ImageChops.difference(middle, a).getbbox() is not None
            assert ImageChops.difference(middle, b).getbbox() is not None
    with pytest.raises(ValueError):
        blend_transition("spin", a, b, 0.5)


# ---------- the scene file ----------
def test_sample_scene_file_is_valid_and_complete():
    cfg, script, _ = _sample()
    types = {scene.visual_type for scene in script.scenes}
    assert {"title_reveal", "process_diagram", "phone_mockup", "checklist"} <= types
    assert types <= set(COMPONENTS)
    assert script.layout == "motion_explainer" and 100 <= script.word_count <= 150


def _file(**scene):
    return {"title": "t", "scenes": [dict({"text": "यह एक टेस्ट है।"}, **scene)]}


BAD_FILES = [
    {"scenes": [{"text": "x"}]},                                                        # no title
    {"title": "t", "scenes": []},                                                       # no scenes
    _file(text=""),                                                                     # no narration
    _file(visual_type="hologram", visual={}),                                           # unknown graphic
    _file(visual_type="checklist", visual={"items": ["only one"]}),                     # graphic data wrong
    _file(visual_type="checklist", visual={"items": ["a", "b", "c"], "cues": ["a", "b"]}),   # cue count
    _file(visual_type="information_card", visual={"text": "x", "cues": ["x"]}),         # cues not allowed
    _file(visual={"text": "x"}),                                                        # visual without a type
    _file(transition="spin"),                                                           # unknown transition
]


@pytest.mark.parametrize("data", BAD_FILES)
def test_bad_scene_files_give_clear_errors(data):
    with pytest.raises(ConfigError):
        parse_scene_file(data, load_config(), "test")


# ---------- the layout ----------
def test_graphics_and_captions_have_separate_areas():
    cfg, script, voice = _sample()
    layout = Layout(cfg, script, voice, [])
    x, y, w, h = layout.box
    band_top, band_bottom = layout.band
    assert y + h <= band_top < layout.caption_center_y < band_bottom <= layout.height - layout.theme.safe[3]
    assert x > 0 and x + w < layout.width


def test_no_blank_graphics_around_scene_changes():
    cfg, script, voice = _sample()
    layout = Layout(cfg, script, voice, [])
    for i, timing in enumerate(layout.timings[1:], start=2):
        for offset in (-0.15, -0.05, 0.0, 0.1, 0.25):
            t = timing.start + offset
            assert _ink(layout, layout.render(t), t) > 0.003, f"scene {i}: the graphics area looks empty at {offset:+.2f}s"


def test_every_scene_draws_inside_the_box():
    cfg, script, voice = _sample()
    layout = Layout(cfg, script, voice, [])
    x, y, w, h = layout.box
    margin = layout.theme.px(100)    # room for shadows and glows
    for i in range(len(script.scenes)):
        t = layout.vstart[i] + 0.85 * (layout.vend[i] - layout.vstart[i])
        diff = ImageChops.difference(layout.render(t).crop((0, y, layout.width, y + h)),
                                     layout.background.frame(t).crop((0, y, layout.width, y + h)))
        area = diff.getbbox()
        assert area is not None
        assert area[0] >= x - margin and area[2] <= x + w + margin, f"scene {i + 1} reaches the side margin"


def test_frames_are_the_same_in_any_order():
    cfg, script, voice = _sample()
    layout = Layout(cfg, script, voice, [])
    first = layout.render(12.0)
    layout.render(3.0)
    layout.render(40.0)
    assert ImageChops.difference(first, layout.render(12.0)).getbbox() is None


def test_a_broken_scene_falls_back_to_a_card():
    cfg = _cfg()
    broken = Scene(text="यह एक टेस्ट है।", visual_type="checklist", visual={"items": ["केवल एक"]})
    script = VideoScript(title="t", description="", hashtags=[], scenes=[broken], layout="motion_explainer")
    layout = Layout(cfg, script, estimated_voice(script), [])
    assert _ink(layout, layout.render(2.0), 2.0) > 0.01


# ---------- a tiny video, end to end ----------
def test_short_video_has_the_right_size_and_length(tmp_path):
    from src.video.builder import build_video, ffmpeg_path
    try:
        ffmpeg = ffmpeg_path()
    except RuntimeError:
        pytest.skip("FFmpeg is not available")

    cfg = load_config()
    scene = Scene(text="यह एक छोटा टेस्ट है।", visual_type="title_reveal", visual={"title": "टेस्ट"})
    script = VideoScript(title="t", description="", hashtags=[], scenes=[scene], layout="motion_explainer")
    voice = estimated_voice(script)
    audio = tmp_path / "silence.wav"
    with wave.open(str(audio), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(16000)
        handle.writeframes(b"\x00\x00" * int(16000 * voice.duration_seconds))
    voice = VoiceResult(audio_path=audio, duration_seconds=voice.duration_seconds, words=voice.words)

    video = build_video(cfg, script, voice, [], tmp_path / "out.mp4")
    info = subprocess.run([ffmpeg, "-hide_banner", "-i", str(video)], capture_output=True, text=True, errors="replace").stderr
    width, height, _ = cfg.video_size
    assert f"{width}x{height}" in info
    hours, minutes, seconds = re.search(r"Duration: (\d+):(\d+):([\d.]+)", info).groups()
    length = int(hours) * 3600 + int(minutes) * 60 + float(seconds)
    assert abs(length - (voice.duration_seconds + 0.4)) < 0.25

def test_pace_makes_every_animation_proportionally_faster():
    cfg = load_config()
    motion = cfg.style.setdefault("theme", {}).setdefault("motion", {})
    motion["pace"] = 1.0
    normal = Theme.from_config(cfg)
    motion["pace"] = 2.0
    fast = Theme.from_config(cfg)
    for name in ("fade", "reveal", "stagger", "count_seconds", "bar_seconds", "gauge_seconds", "pulse_seconds"):
        assert getattr(fast, name) == pytest.approx(getattr(normal, name) / 2)


def test_pace_outside_the_allowed_range_is_rejected():
    cfg = load_config()
    cfg.style.setdefault("theme", {}).setdefault("motion", {})["pace"] = 9
    with pytest.raises(ConfigError):
        Theme.from_config(cfg)


def test_slow_push_in_changes_the_picture_and_keeps_the_size():
    image = Image.effect_noise((200, 300), 40).convert("RGB")
    assert zoom_frame(image, 1.0) is image
    zoomed = zoom_frame(image, 1.05)
    assert zoomed.size == image.size
    assert ImageChops.difference(image, zoomed).getbbox() is not None