"""test_gfx_phone.py - Checks the phone mockup: validation, all four screens, the typing dots,
the callout timing and the side-by-side layout on a wide box. Works offline."""
import pytest
from PIL import ImageChops

from src.config_loader import load_config
from src.video.gfx.components import get_component
from src.video.gfx.layers import GridBackground
from src.video.gfx.theme import Theme

SCREENS = {
    "payment_request": {"screen": "payment_request", "sender": "नमूना संपर्क", "sender_note": "डिज़ाइन टेस्ट",
                        "amount": 1000, "note": "यह एक टेस्ट है", "highlight": "pay",
                        "callout": {"text": "सिर्फ डिज़ाइन टेस्ट।", "tone": "danger"}},
    "pin_entry": {"screen": "pin_entry", "prompt": "नमूना स्क्रीन", "digits": 4, "highlight": "dots",
                  "callout": {"text": "सिर्फ डिज़ाइन टेस्ट।"}},
    "message": {"screen": "message", "contact": "नमूना संपर्क", "subtitle": "आज",
                "messages": ["यह पहला नमूना संदेश है।", "यह दूसरा नमूना संदेश है।"],
                "link": "link.example/xyz", "highlight": "link"},
    "result": {"screen": "result", "amount": 1000, "caption": "यह एक टेस्ट है", "detail_label": "प्राप्तकर्ता",
               "detail_value": "नमूना संपर्क", "tone": "danger", "icon": "warning"},
}


def _make(spec, box=None):
    theme = Theme.from_config(load_config())
    left, top, right, bottom = theme.safe
    box = box or (left, top, theme.width - left - right, theme.height - top - bottom)
    return theme, get_component("phone_mockup")(theme, spec, box), box, GridBackground(theme)


@pytest.mark.parametrize("name", sorted(SCREENS))
def test_each_screen_draws_inside_its_box(name):
    theme, component, box, background = _make(SCREENS[name])
    before = background.frame(6.0)
    after = before.copy()
    component.draw(after, 6.0, 8.0)
    area = ImageChops.difference(before, after).getbbox()
    margin = theme.px(100)
    assert area is not None
    assert area[0] >= box[0] - margin and area[2] <= box[0] + box[2] + margin
    assert area[1] >= box[1] - margin and area[3] <= box[1] + box[3] + margin


@pytest.mark.parametrize("name", sorted(SCREENS))
def test_each_screen_builds_up_over_time(name):
    theme, component, box, background = _make(SCREENS[name])

    def frame(t):
        image = background.frame(t)
        component.draw(image, t, 8.0)
        return image

    early, middle, late = frame(0.9), frame(2.4), frame(6.0)
    assert ImageChops.difference(early, middle).getbbox() is not None
    assert ImageChops.difference(middle, late).getbbox() is not None


def test_pin_dots_fill_one_by_one():
    theme, component, box, background = _make(SCREENS["pin_entry"])
    screen = component._screen
    sx, sy = component.screen_xy
    region = (int(sx + screen.dot_xs[0]), int(sy + screen.dots_y),
              int(sx + screen.dot_xs[-1] + screen.dot_d), int(sy + screen.dots_y + screen.dot_d))

    def red(t):
        image = background.frame(t)
        component.draw(image, t, 8.0)
        return sum(1 for r, g, b in image.crop(region).getdata() if r > 220 and g < 140 and b < 170)

    start = theme.reveal * 0.6 + screen.t0
    assert red(start - 0.2) < red(start + screen.step * 2 + 0.5) < red(start + screen.step * 4 + 0.5)


def test_callout_appears_after_the_screen_has_built_up():
    theme, component, box, background = _make(SCREENS["payment_request"])
    callout = component.layout["callout"]
    area = (int(callout["x"]), int(callout["y"]), int(callout["x"] + callout["w"]), int(callout["y"] + callout["h"]))

    def changed(t):
        image = background.frame(t)
        component.draw(image, t, 8.0)
        return ImageChops.difference(image.crop(area), background.frame(t).crop(area)).getbbox() is not None

    assert not changed(1.0)
    assert changed(5.0)


def test_wide_box_puts_the_callout_beside_the_phone():
    theme, component, box, background = _make(SCREENS["payment_request"], box=(40, 300, 1000, 600))
    layout = component.layout
    assert layout["wide"]
    assert layout["callout"]["x"] > layout["phone_x"] + layout["phone_w"]
    image = background.frame(6.0)
    component.draw(image, 6.0, 8.0)
    assert image.size == (theme.width, theme.height)


def test_bad_phone_data_gives_clear_errors():
    bad = [
        {},                                                                  # no screen
        {"screen": "tablet"},                                                # unknown screen
        {"screen": "payment_request", "amount": 100},                        # no sender
        {"screen": "payment_request", "sender": "a"},                        # no amount
        {"screen": "pin_entry", "digits": 3},                                # 4 to 6 only
        {"screen": "message", "contact": "a", "messages": []},               # at least one message
        {"screen": "message", "contact": "a", "messages": ["1", "2", "3", "4"]},
        {"screen": "result", "amount": 5, "icon": "star"},                   # unknown icon
        {"screen": "result", "amount": 5, "callout": {"tone": "danger"}},    # callout needs text
    ]
    for spec in bad:
        with pytest.raises(ValueError):
            get_component("phone_mockup").validate(spec)