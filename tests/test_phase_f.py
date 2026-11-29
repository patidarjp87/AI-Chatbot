"""test_phase_f.py - Checks command-line overrides, the hard floors and risky-phrase rules, the review sheet
and the daily workflow file. Offline."""
import json

import pytest
import yaml

from src.config_loader import ConfigError, apply_overrides, load_config
from src.models import NewsItem, Scene, VideoScript
from src.script.motion_checks import hard_checks
from src.utils.paths import ROOT_DIR
from src.utils.review import build_review

SENTENCE = "यह एक नमूना वाक्य है जो परीक्षण के लिए है।"      # 10 words


def _script(scene_count: int, words_each: int) -> VideoScript:
    words = SENTENCE.split()
    scenes = [Scene(text=" ".join((words * 5)[:words_each]), visual_type="information_card", visual={"text": "x"})
              for _ in range(scene_count)]
    return VideoScript(title="शीर्षक", description="विवरण", hashtags=[], scenes=scenes)


# ---------- overrides ----------
def test_overrides_change_settings_for_this_run_only():
    cfg = load_config()
    apply_overrides(cfg, ["logging.level=DEBUG", "upload.youtube.made_for_kids=false", "script.motion.floor_share=0.5",
                          "news.evergreen.topic_id=otp_fraud"])
    assert cfg.setting("logging.level") == "DEBUG"
    assert cfg.setting("upload.youtube.made_for_kids") is False
    assert cfg.setting("script.motion.floor_share") == 0.5
    assert cfg.setting("news.evergreen.topic_id") == "otp_fraud"
    assert load_config().setting("logging.level") != "DEBUG"


@pytest.mark.parametrize("bad", ["noequals", "=value", "typo_section.key=1", "script.provider.deeper=1"])
def test_bad_overrides_are_rejected(bad):
    with pytest.raises(ConfigError):
        apply_overrides(load_config(), [bad])


# ---------- hard checks ----------
def test_a_plan_far_below_the_floors_is_rejected():
    cfg = load_config()
    with pytest.raises(ValueError, match="scenes"):
        hard_checks(_script(4, 12), cfg, 88)       # 4 scenes: below 75% of 8
    with pytest.raises(ValueError, match="words"):
        hard_checks(_script(8, 6), cfg, 88)        # 48 words: below 75% of 88
    hard_checks(_script(7, 11), cfg, 88)           # 7 scenes and 77 words are allowed (a style problem, not a hard one)


@pytest.mark.parametrize("phrase", ["100% सेफ", "पूरी तरह सुरक्षित", "आपके पैसे वापस मिल जाएंगे"])
def test_absolute_claims_and_recovery_promises_are_rejected(phrase):
    script = _script(8, 11)
    script.scenes[3].text += " " + phrase
    with pytest.raises(ValueError, match="absolute"):
        hard_checks(script, load_config(), 88)


def test_claims_in_the_description_and_in_graphics_are_rejected_and_careful_wording_is_allowed():
    script = _script(8, 11)
    script.description = "अपना फोन 100% सेफ रखें"
    with pytest.raises(ValueError, match="description"):
        hard_checks(script, load_config(), 88)

    script = _script(8, 11)
    script.scenes[2].visual = {"text": "यह पूरी तरह सुरक्षित है"}
    with pytest.raises(ValueError, match="graphic"):
        hard_checks(script, load_config(), 88)

    script = _script(8, 11)
    script.scenes[1].text += " इससे फोन बहुत ज्यादा सुरक्षित रहता है"
    hard_checks(script, load_config(), 88)


# ---------- review sheet ----------
def test_review_sheet_warns_when_there_are_no_source_links():
    script = _script(8, 11)
    script.meta = {"model": "test-model", "attempts": 2,
                   "style_problems": ["The plan has 7 scenes; it must have 8 to 12 scenes."]}
    text = build_review(script, [NewsItem(title="t", summary="", source="Test list")], 41.5)
    assert "NOT VERIFIED" in text and "test-model" in text and "7 scenes" in text and "41.5" in text
    assert all(scene.text in text for scene in script.scenes[:2])


def test_review_sheet_checks_numbers_against_the_source():
    script = _script(8, 11)
    script.scenes[1] = Scene(text=SENTENCE, visual_type="statistic", visual={"value": 1930, "label": "x"})
    script.scenes[2] = Scene(text=SENTENCE, visual_type="gauge", visual={"value": 77, "label": "x"})
    news = [NewsItem(title="हेल्पलाइन 1930", summary="", source="S", link="https://example.org")]
    text = build_review(script, news, None)
    assert "shows 1930 (in the source)" in text and "shows 77 (NOT in the source)" in text
    assert "NOT VERIFIED" not in text


def test_meta_survives_script_json():
    script = _script(8, 11)
    script.meta = {"model": "m", "attempts": 1, "style_problems": []}
    data = json.loads(json.dumps(script.to_dict(), ensure_ascii=False))
    again = VideoScript(scenes=[Scene(**scene) for scene in data.pop("scenes")], **data)
    assert again.meta == script.meta


# ---------- the workflow ----------
def test_daily_workflow_is_valid_and_safe():
    path = ROOT_DIR / ".github" / "workflows" / "daily.yml"
    text = path.read_text(encoding="utf-8")
    data = yaml.safe_load(text)
    triggers = data.get("on", data.get(True))          # PyYAML reads the word 'on' as True
    assert "schedule" in triggers and "workflow_dispatch" in triggers
    assert data["permissions"] == {"contents": "read"}
    assert "gemini_motion" in text and "python -m pytest" in text and "python -m src.main" in text
    assert "secrets.GEMINI_API_KEY" in text and "${{ inputs.topic_id }}" in text
    run_steps = [step.get("run", "") for step in data["jobs"]["build-video"]["steps"]]
    assert not any("${{" in run for run in run_steps), "inputs must reach scripts through env variables, not inside run:"