"""test_motion_script.py - Checks the rules for AI-written scene plans, the repair loop and the prompts.
Works offline: Gemini is replaced by a fake."""
import copy
import json

import pytest

from src.config_loader import load_config
from src.models import NewsItem
from src.script.file_provider import parse_scene_file
from src.script.gemini_provider import word_limits
from src.script.motion_provider import GeminiMotionProvider
from src.script.motion_rules import (SoftRuleError, cues_in_order, hindi_share, numbers_in, script_to_scene_data,
                                     validate_ai_script, with_sources)
from src.video.gfx.components import COMPONENTS

NEWS = NewsItem(title="OTP धोखाधड़ी", summary="किसी को ओटीपी न बताएं। नंबर 1930 के बारे में जानकारी।",
                source="Test source", link="https://example.org/a")
BASE = "यह एक छोटा नमूना वाक्य है जो परीक्षण के लिए बना है।".split()


def narration(count: int) -> str:
    return " ".join((BASE * 4)[:count])


def good_data(counts=None) -> dict:
    cfg = load_config()
    low, high = word_limits(cfg)
    per = max(9, min(14, ((low + high) // 2) // 9))
    counts = counts or [per] * 9
    visuals = [
        ("title_reveal", {"title": "नमूना शीर्षक", "highlight": ["नमूना"]}),
        ("information_card", {"tone": "cyan", "title": "नमूना", "value": "जांचें", "text": "यह एक परीक्षण है।"}),
        ("process_diagram", {"title": "नमूना", "cues": ["छोटा", "नमूना", "वाक्य"], "nodes": [
            {"label": "पहला", "icon": "phone", "caption": "पहला चरण।"},
            {"label": "दूसरा", "icon": "lock", "tone": "warning", "caption": "दूसरा चरण।"},
            {"label": "तीसरा", "icon": "bank", "caption": "तीसरा चरण।"}]}),
        ("comparison", {"focus": 2, "items": [
            {"label": "गलत", "text": "अनजान लिंक", "tone": "danger", "icon": "cross"},
            {"label": "सही", "text": "खुद जांचना", "tone": "success", "icon": "check"}]}),
        ("phone_mockup", {"screen": "payment_request", "title": "काल्पनिक उदाहरण", "sender": "अनजान व्यक्ति",
                          "amount": 1000, "highlight": "pay", "callout": {"text": "यहां पैसे जाएंगे", "tone": "danger"}}),
        ("warning", {"severity": "danger", "title": "सावधान", "text": "ये न करें", "items": ["पिन बताना", "ओटीपी बताना"]}),
        ("checklist", {"title": "नमूना सूची", "cues": ["नमूना", "वाक्य", "परीक्षण"],
                       "items": ["पहली बात", "दूसरी बात", "तीसरी बात"]}),
        ("information_card", {"tone": "warning", "title": "याद रखें", "value": "रुकें", "text": "सोचकर करें।"}),
        ("title_reveal", {"title": "धन्यवाद"}),
    ]
    transitions = ["fade", "fade", "push", "fade", "zoom", "fade", "push", "fade", "fade"]
    scenes = [{"text": narration(count), "highlight_words": ["नमूना", "गैरमौजूद"], "visual_type": kind,
               "visual": copy.deepcopy(spec), "transition": move}
              for count, (kind, spec), move in zip(counts, visuals, transitions)]
    return {"title": "नमूना वीडियो", "slug": "Sample Video!", "description": "नमूना विवरण।\n\nSources: invented",
            "hashtags": ["#Shorts", "#DigitalSamajh"], "scenes": scenes}


def check(data):
    cfg = load_config()
    low, high = word_limits(cfg)
    return validate_ai_script(data, cfg, [NEWS], low, high)


# ---------- a good plan ----------
def test_a_good_plan_is_accepted_and_cleaned():
    script = check(good_data())
    assert len(script.scenes) == 9 and script.slug == "sample-video"
    assert script.scenes[0].highlight_words == ["नमूना"]                 # the unspoken word was dropped
    assert script.description.endswith("- Test source: https://example.org/a")
    assert "invented" not in script.description                         # the AI's own source list is discarded


def test_a_plan_survives_saving_and_loading_again():
    script = check(good_data())
    again = parse_scene_file(script_to_scene_data(script), load_config(), "round trip")
    assert [s.visual_type for s in again.scenes] == [s.visual_type for s in script.scenes]
    assert again.word_count == script.word_count


# ---------- every rule ----------
def broken(change):
    data = good_data()
    change(data)
    return data


CASES = [
    ("scenes", lambda d: d.update(scenes=d["scenes"][:5])),                                       # too few scenes
    ("visual_type", lambda d: d["scenes"][3].update(visual_type="", visual={})),                  # scene without a graphic
    ("hologram", lambda d: d["scenes"][3].update(visual_type="hologram")),                       # unknown graphic
    ("Hindi", lambda d: d["scenes"][2].update(text="This is an English sentence about scams and money.")),
    ("web address", lambda d: d["scenes"][2].update(text=narration(10) + " www.example.com")),
    ("paytm", lambda d: d["scenes"][1]["visual"].update(title="Paytm")),                          # real brand in a graphic                          # real brand in a graphic                          # real brand in a graphic
    ("not in the source", lambda d: d["scenes"][1].update(
        visual_type="statistic", visual={"value": 777, "label": "नमूना"})),                       # made-up number
    ("in a row", lambda d: [d["scenes"][i].update(visual_type="information_card",
                                                  visual={"tone": "cyan", "value": "ठीक"}) for i in (1, 2, 3)]),
    ("in total", lambda d: d.update(scenes=[dict(d["scenes"][0], text=narration(10))] +
                                    [dict(s, text=narration(20)) for s in d["scenes"][1:]])),     # too many words
]


@pytest.mark.parametrize("fragment,change", CASES, ids=[case[0] for case in CASES])
def test_rule_breaking_plans_are_rejected_with_a_clear_message(fragment, change):
    with pytest.raises(ValueError, match=fragment):
        check(broken(change))


def test_a_number_from_the_source_is_allowed():
    data = good_data()
    data["scenes"][1].update(visual_type="statistic", visual={"value": 1930, "label": "नमूना"})
    assert check(data).scenes[1].visual_type == "statistic"


# ---------- helpers ----------
def test_numbers_are_read_in_any_script_and_without_commas():
    assert numbers_in("₹5,000 और १२३, 1,00,000, 12.50") == {"5000", "123", "100000", "12.50", "12.5"}


def test_hindi_share_and_cue_order():
    assert hindi_share("ओटीपी न बताएं") > 0.95 and hindi_share("Hello there") == 0.0
    assert cues_in_order("आप पिन डालते हैं फिर बैंक", ["पिन", "बैंक"]) is None
    assert cues_in_order("आप पिन डालते हैं फिर बैंक", ["बैंक", "पिन"]) == "पिन"


def test_sources_are_rebuilt_from_the_real_list():
    text = with_sources("विवरण\nSources: made up\n- another made up line", [NEWS, NEWS])
    assert text == "विवरण\n\nSources:\n- Test source: https://example.org/a"


# ---------- the repair loop (a fake stands in for Gemini) ----------
def _provider(answers):
    provider = GeminiMotionProvider.__new__(GeminiMotionProvider)
    provider.cfg = load_config()
    provider.prompts = []
    provider._build_prompt = lambda items, low, high: "BASE"

    def fake_model(prompt):
        provider.prompts.append(prompt)
        return answers.pop(0)

    provider._call_model = fake_model
    return provider


def test_a_rejected_plan_is_repaired_on_the_next_attempt():
    provider = _provider([json.dumps({"title": "x", "scenes": []}),
                          json.dumps(good_data(), ensure_ascii=False)])
    script = provider.generate([NEWS])
    assert len(script.scenes) == 9 and len(provider.prompts) == 2
    assert "REJECTED" in provider.prompts[1] and "scenes" in provider.prompts[1]


def test_giving_up_after_the_allowed_attempts():
    provider = _provider(["not json at all"] * 20)
    with pytest.raises(RuntimeError, match="valid scene plan"):
        provider.generate([NEWS])
    assert 1 <= len(provider.prompts) <= 8


# ---------- the prompts ----------
def test_prompts_fill_every_placeholder_and_describe_every_graphic():
    provider = GeminiMotionProvider.__new__(GeminiMotionProvider)
    provider.cfg = load_config()
    prompt = provider._build_prompt([NEWS], 90, 125)
    assert "<<" not in prompt and ">>" not in prompt
    for name in COMPONENTS:
        assert name in prompt, f"the catalog does not describe '{name}'"
    assert "SOURCE MATERIAL" in prompt and "1930" in prompt

def test_bad_cues_are_dropped_instead_of_rejecting_the_plan():
    data = good_data()
    data["scenes"][2]["visual"]["cues"] = ["गायब", "नमूना", "वाक्य"]       # a cue word that is never spoken
    data["scenes"][6]["visual"]["cues"] = ["सिर्फ-एक"]                      # the wrong number of cues
    script = check(data)
    assert "cues" not in script.scenes[2].visual and "cues" not in script.scenes[6].visual


def test_a_phone_mockup_without_the_fiction_label_gets_it_added():
    data = good_data()
    data["scenes"][4]["visual"].pop("title")
    assert "काल्पनिक" in check(data).scenes[4].visual["title"]


def test_lock_in_a_comparison_is_corrected_to_a_safe_icon():
    data = good_data()
    data["scenes"][3]["visual"]["items"][0]["icon"] = "lock"
    script = check(data)
    assert script.scenes[3].visual["items"][0]["icon"] == "warning"


def test_style_problems_carry_a_usable_plan():
    data = good_data()
    data["scenes"] = data["scenes"][:7]                                     # too few scenes
    with pytest.raises(SoftRuleError) as info:
        check(data)
    assert len(info.value.script.scenes) == 7 and info.value.problems


def test_a_safe_plan_with_style_problems_is_used_after_the_tries_run_out():
    data = good_data()
    data["scenes"] = data["scenes"][:7]
    provider = _provider([json.dumps(data, ensure_ascii=False)] * 10)
    script = provider.generate([NEWS])
    assert len(script.scenes) == 7 and len(provider.prompts) == 4


def test_invalid_json_gets_a_clear_message_and_a_light_repair():
    from src.script.gemini_provider import _extract_json
    assert _extract_json('{"a": [1, 2,], // note\n "b": 1}') == {"a": [1, 2], "b": 1}

def test_json_repair_never_touches_text_inside_strings():
    from src.script.gemini_provider import _extract_json
    raw = '{"u": "https://example.org/a", "t": "a // not a comment, ]", "n": [1, 2,], "k": 1, // note\n "z": 2}'
    assert _extract_json(raw) == {"u": "https://example.org/a", "t": "a // not a comment, ]",
                                  "n": [1, 2], "k": 1, "z": 2}


def test_valid_icons_are_left_alone_and_a_bad_comparison_icon_is_repaired():
    script = check(good_data())
    assert [n["icon"] for n in script.scenes[2].visual["nodes"]] == ["phone", "lock", "bank"]   # valid: unchanged
    data = good_data()
    data["scenes"][3]["visual"]["items"][0]["icon"] = "lock"       # not allowed in a comparison card
    items = check(data).scenes[3].visual["items"]
    assert items[0]["icon"] in ("none", "check", "cross", "warning")
    assert items[1]["icon"] == "check"                             # untouched