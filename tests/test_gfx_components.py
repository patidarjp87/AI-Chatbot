"""test_gfx_components.py - Checks every component: validation, drawing, determinism and that nothing
is drawn outside its box. Works offline."""
import pytest
from PIL import ImageChops

from src.config_loader import load_config
from src.video.gfx.components import COMPONENTS, get_component
from src.video.gfx.icons import ICON_STEPS, icon_sprite
from src.video.gfx.layers import GridBackground
from src.video.gfx.numbers import format_number
from src.video.gfx.theme import Theme

SPECS = {
    "title_reveal": {"kicker": "डिजिटल समझ", "title": "UPI पेमेंट कैसे काम करता है?", "highlight": ["UPI"]},
    "information_card": {"tone": "danger", "title": "सावधान", "value": "रुकें!", "text": "सावधान रहें।"},
    "statistic": {"tone": "danger", "label": "नमूना", "value": 4500, "prefix": "₹", "caption": "सिर्फ टेस्ट"},
    "progress_bar": {"title": "नमूना", "bars": [{"label": "बार ए", "value": 80, "tone": "success"},
                                              {"label": "बार बी", "value": 35, "tone": "danger"}]},
    "gauge": {"title": "नमूना", "value": 72, "label": "उच्च स्तर", "caption": "टेस्ट", "tone": "warning"},
    "comparison": {"focus": 2, "items": [
        {"label": "असुरक्षित", "text": "अनजान लिंक पर क्लिक करना", "icon": "cross", "tone": "danger"},
        {"label": "सुरक्षित", "text": "आधिकारिक ऐप से खुद जांचना", "icon": "check", "tone": "success"}]},
    "warning": {"severity": "danger", "title": "यह कभी न करें", "text": "ये काम न करें:",
                "items": ["यूपीआई पिन डालना", "ओटीपी बताना"]},
    "checklist": {"title": "3 सुरक्षा टिप्स", "items": ["अनजान लिंक न खोलें", "पिन किसी को न बताएं", "कॉल काट दें"]},
        "flow_diagram": {"title": "नमूना प्रवाह", "highlight": 3, "nodes": [
        {"label": "अनजान व्यक्ति", "text": "नकली अनुरोध भेजता है", "icon": "person", "tone": "danger"},
        {"label": "भुगतान अनुरोध", "text": "आपके फोन पर आता है", "icon": "message", "tone": "warning"},
        {"label": "आप", "text": "पिन डालते हैं", "icon": "phone", "tone": "cyan"}]},
    "process_diagram": {"title": "नमूना प्रक्रिया", "nodes": [
        {"label": "आपका फोन", "icon": "phone", "caption": "आप ऐप में विवरण डालते हैं।"},
        {"label": "यूपीआई", "icon": "link", "caption": "अनुरोध सिस्टम तक जाता है।"},
        {"label": "बैंक", "icon": "bank", "caption": "बैंक रकम की जांच करता है।", "tone": "teal"}]},
    "timeline": {"title": "नमूना समयरेखा", "items": [
        {"label": "रुकें", "text": "जल्दबाजी न करें"},
        {"label": "जांचें", "text": "आधिकारिक ऐप खोलें"},
        {"label": "रिपोर्ट करें", "text": "आधिकारिक माध्यम चुनें", "tone": "success"}]},
    "phone_mockup": {"screen": "payment_request", "sender": "नमूना संपर्क", "amount": 1000, "highlight": "pay",
        "callout": {"text": "सिर्फ डिज़ाइन टेस्ट।", "tone": "danger"}},
}
FINAL_T, DURATION = 3.5, 4.5


def _setup():
    theme = Theme.from_config(load_config())
    left, top, right, bottom = theme.safe
    box = (left, top, theme.width - left - right, theme.height - top - bottom)
    return theme, box, GridBackground(theme)


def test_every_registered_component_has_a_test_spec():
    assert set(SPECS) == set(COMPONENTS)


@pytest.mark.parametrize("name", sorted(SPECS))
def test_component_draws_something_inside_its_box(name):
    theme, box, background = _setup()
    component = get_component(name)(theme, SPECS[name], box)
    before = background.frame(FINAL_T)
    after = before.copy()
    component.draw(after, FINAL_T, DURATION)
    assert after.size == (theme.width, theme.height)
    area = ImageChops.difference(before, after).getbbox()
    assert area is not None, "nothing was drawn"
    margin = theme.px(100)   # room for the card shadow and glow
    assert area[0] >= box[0] - margin and area[1] >= box[1] - margin
    assert area[2] <= box[0] + box[2] + margin and area[3] <= box[1] + box[3] + margin


@pytest.mark.parametrize("name", sorted(SPECS))
def test_component_gives_the_same_picture_in_any_order(name):
    theme, box, background = _setup()
    component = get_component(name)(theme, SPECS[name], box)

    def render(t):
        frame = background.frame(t)
        component.draw(frame, t, DURATION)
        return frame

    first = render(1.3)
    render(0.2)
    render(3.5)
    assert ImageChops.difference(first, render(1.3)).getbbox() is None


@pytest.mark.parametrize("name", sorted(SPECS))
def test_component_is_empty_before_it_starts(name):
    theme, box, background = _setup()
    component = get_component(name)(theme, SPECS[name], box)
    before = background.frame(0.0)
    after = before.copy()
    component.draw(after, 0.0, DURATION)
    changed = ImageChops.difference(before, after).getbbox()
    assert changed is None or (changed[2] - changed[0]) * (changed[3] - changed[1]) < 2000


def test_bad_scene_data_gives_clear_errors():
    bad = [
        ("statistic", {"label": "x"}),                                   # no value
        ("statistic", {"value": "abc"}),                                 # not a number
        ("progress_bar", {"bars": []}),                                  # no bars
        ("progress_bar", {"bars": [{"label": "a", "value": 150}]}),      # more than the maximum
        ("gauge", {"value": 150}),                                       # more than the maximum
        ("comparison", {"items": [{"label": "only one"}]}),              # needs 2 or 3
        ("warning", {"title": "x", "items": ["1", "2", "3", "4", "5"]}), # too many lines
        ("checklist", {"items": ["only one"]}),                          # needs 2 to 5
        ("statistic", {"value": 5, "tone": "purple"}),                   # unknown tone
    ]
    for name, spec in bad:
        with pytest.raises(ValueError):
            get_component(name).validate(spec)


def test_number_formatting():
    assert format_number(1930) == "1,930"
    assert format_number(100000) == "1,00,000"
    assert format_number(1234567, grouping="international") == "1,234,567"
    assert format_number(12.5, decimals=1) == "12.5"
    assert format_number(250, numerals="devanagari") == "२५०"
    assert format_number(-4500) == "-4,500"


def test_icons_draw_themselves():
    color = (255, 255, 255)
    assert icon_sprite("check", 64, color, 0).getchannel("A").getbbox() is None
    half = sum(1 for a in icon_sprite("check", 64, color, ICON_STEPS // 2).getchannel("A").getdata() if a)
    full = sum(1 for a in icon_sprite("check", 64, color, ICON_STEPS).getchannel("A").getdata() if a)
    assert 0 < half < full
    assert icon_sprite("warning", 64, color).getchannel("A").getbbox() is not None


def test_unknown_icon_is_rejected():
    with pytest.raises(ValueError):
        icon_sprite("smiley", 64, (255, 255, 255))