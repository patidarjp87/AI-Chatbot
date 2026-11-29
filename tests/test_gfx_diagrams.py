"""test_gfx_diagrams.py - Checks icons, connectors and the three diagram components. Offline."""
import pytest
from PIL import Image, ImageChops

from src.config_loader import load_config
from src.video.gfx.components import get_component
from src.video.gfx.connectors import Connector, glow_circle, packet_sprite
from src.video.gfx.layers import GridBackground
from src.video.gfx.node_icons import ICON_KINDS, node_icon
from src.video.gfx.theme import Theme

SPECS = {
    "flow_diagram": {"title": "नमूना", "highlight": 2, "nodes": [
        {"label": "पहला", "text": "छोटा विवरण", "icon": "person", "tone": "danger"},
        {"label": "दूसरा", "text": "छोटा विवरण", "icon": "message", "tone": "warning"},
        {"label": "तीसरा", "text": "छोटा विवरण", "icon": "phone"}]},
    "process_diagram": {"title": "नमूना", "nodes": [
        {"label": "फोन", "icon": "phone", "caption": "पहला चरण।"},
        {"label": "सिस्टम", "caption": "दूसरा चरण।"},
        {"label": "बैंक", "icon": "bank", "caption": "तीसरा चरण।", "tone": "teal"}]},
    "timeline": {"title": "नमूना", "highlight": 1, "items": [
        {"label": "रुकें", "text": "पहला"}, {"label": "जांचें", "text": "दूसरा"}, {"label": "करें", "text": "तीसरा"}]},
}


def _theme() -> Theme:
    return Theme.from_config(load_config())


def test_every_icon_draws_in_the_requested_size():
    theme = _theme()
    for kind in ICON_KINDS:
        if kind == "none":
            continue
        sprite = node_icon(theme, kind, 96, (255, 255, 255))
        assert sprite.size == (96, 96), kind
        assert sprite.getchannel("A").getbbox() is not None, f"{kind} is empty"


def test_unknown_icon_is_rejected():
    with pytest.raises(ValueError):
        node_icon(_theme(), "smiley", 96, (255, 255, 255))


def test_connector_draws_progressively():
    theme = _theme()
    connector = Connector(theme, (200, 300), (200, 500), (67, 217, 229))
    base = Image.new("RGB", (400, 800), (16, 24, 39))
    track, part, full = base.copy(), base.copy(), base.copy()
    connector.draw(track, 0.0)
    connector.draw(part, 0.4)
    connector.draw(full, 1.0)
    assert ImageChops.difference(base, track).getbbox() is not None      # the faint track is visible
    assert ImageChops.difference(track, part).getbbox() is not None      # the arrow has started
    assert ImageChops.difference(part, full).getbbox() is not None       # and keeps growing
    assert connector.point_at(0.5) == (200, 400)


def test_glow_sprites_are_transparent_around_the_edges():
    theme = _theme()
    for sprite in (packet_sprite(theme, 20, (255, 0, 0)), glow_circle(theme, 100, (255, 0, 0))):
        assert sprite.getchannel("A").getpixel((0, 0)) == 0
        assert sprite.getchannel("A").getbbox() is not None


@pytest.mark.parametrize("name", sorted(SPECS))
def test_wide_boxes_use_the_row_layout_and_stay_inside(name):
    theme = _theme()
    box = (40, 300, 1000, 900)
    component = get_component(name)(theme, dict(SPECS[name], direction="row"), box)
    assert component.plan["direction"] == "row"
    before = GridBackground(theme).frame(5.0)
    after = before.copy()
    component.draw(after, 5.0, 6.0)
    area = ImageChops.difference(before, after).getbbox()
    margin = theme.px(100)
    assert area is not None
    assert area[0] >= box[0] - margin and area[2] <= box[0] + box[2] + margin
    assert area[1] >= box[1] - margin and area[3] <= box[1] + box[3] + margin


def test_process_diagram_shows_one_caption_at_a_time():
    theme = _theme()
    left, top, right, bottom = theme.safe
    box = (left, top, theme.width - left - right, theme.height - top - bottom)
    spec = dict(SPECS["process_diagram"], times=[0.5, 2.5, 4.5])
    component = get_component("process_diagram")(theme, spec, box)
    background = GridBackground(theme)

    def caption_area(t):
        frame = background.frame(t)
        component.draw(frame, t, 7.0)
        x, y = component.plan["cap_xy"]
        return frame.crop((int(x), int(y), int(x + component.w), int(y + component.plan["cap_h"])))

    assert ImageChops.difference(caption_area(1.5), caption_area(3.5)).getbbox() is not None   # step 1 -> step 2
    assert ImageChops.difference(caption_area(3.5), caption_area(5.5)).getbbox() is not None   # step 2 -> step 3


def test_bad_diagram_data_gives_clear_errors():
    bad = [
        ("flow_diagram", {"nodes": [{"label": "only one"}]}),                         # needs 2 to 5
        ("flow_diagram", {"nodes": [{"label": "a", "icon": "smiley"}, {"label": "b"}]}),
        ("flow_diagram", {"nodes": [{"label": "a"}, {"label": "b"}], "highlight": 5}),
        ("process_diagram", {"nodes": [{"label": "a"}, {"label": "b"}]}),             # captions are required
        ("process_diagram", {"nodes": [{"label": "a", "caption": "x"}, {"label": "b", "caption": "y"}],
                             "times": [1]}),                                          # one time per node
        ("timeline", {"items": [{"label": "only one"}]}),
        ("timeline", {"items": [{"label": "a"}, {"label": "b"}], "numbered": "yes"}),
    ]
    for name, spec in bad:
        with pytest.raises(ValueError):
            get_component(name).validate(spec)