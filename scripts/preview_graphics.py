"""preview_graphics.py - Draws the motion-graphics components to PICTURES so you can check the look.

Run from the project root:
    python scripts/preview_graphics.py            (all samples)
    python scripts/preview_graphics.py --guides   (also draws the safe-area rectangle)
Saves into output/preview/: for each sample, a full-size picture of the final moment and a
contact sheet showing six moments of the animation. The sample texts are for previews only.
"""
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PIL import Image, ImageDraw  # noqa: E402

from src.config_loader import load_config  # noqa: E402
from src.utils.logger import setup_logging  # noqa: E402
from src.video.gfx.components import get_component  # noqa: E402
from src.video.gfx.layers import GridBackground  # noqa: E402
from src.video.gfx.theme import Theme  # noqa: E402

SAMPLES = {
            "flow": ("flow_diagram", {
        "title": "नमूना प्रवाह", "highlight": 3, "nodes": [
            {"label": "अनजान व्यक्ति", "text": "नकली अनुरोध भेजता है", "icon": "person", "tone": "danger"},
            {"label": "भुगतान अनुरोध", "text": "आपके फोन पर आता है", "icon": "message", "tone": "warning"},
            {"label": "आप", "text": "पिन डालने से पहले रुकें", "icon": "phone", "tone": "cyan"},
            {"label": "पैसे जाते हैं", "text": "भुगतान पूरा हो जाता है", "icon": "rupee", "tone": "danger"}]}),
    "process": ("process_diagram", {
        "title": "नमूना प्रक्रिया", "nodes": [
            {"label": "आपका फोन", "icon": "phone", "caption": "आप ऐप में रकम और यूपीआई आईडी डालते हैं।"},
            {"label": "यूपीआई सिस्टम", "icon": "link", "caption": "अनुरोध सिस्टम के जरिए आगे जाता है।"},
            {"label": "आपका बैंक", "icon": "bank", "caption": "पिन से मंजूरी के बाद बैंक रकम की जांच करता है।"},
            {"label": "सामने वाले का बैंक", "icon": "bank", "tone": "teal", "caption": "रकम सामने वाले के खाते तक पहुंचती है।"}]}),
    "timeline": ("timeline", {
        "title": "नमूना समयरेखा", "highlight": 2, "items": [
            {"label": "रुकें", "text": "जल्दबाजी में कुछ न करें।"},
            {"label": "जांचें", "text": "आधिकारिक ऐप खोलकर खुद देखें।", "tone": "teal"},
            {"label": "पिन छिपाएं", "text": "पिन किसी को न बताएं।", "tone": "warning"},
            {"label": "रिपोर्ट करें", "text": "संदेह हो तो आधिकारिक माध्यम चुनें।", "tone": "success"}]}),
    "phone_request": ("phone_mockup", {
        "screen": "payment_request", "title": "नमूना भुगतान अनुरोध", "sender": "नमूना संपर्क",
        "sender_note": "डिज़ाइन टेस्ट", "amount": 1000, "note": "यह केवल एक टेस्ट है", "highlight": "pay",
        "callout": {"text": "यह केवल डिज़ाइन टेस्ट की स्क्रीन है।", "tone": "danger"}}),
    "phone_pin": ("phone_mockup", {
        "screen": "pin_entry", "prompt": "नमूना स्क्रीन: पिन डालें", "digits": 4, "highlight": "dots",
        "callout": {"text": "यह केवल डिज़ाइन टेस्ट है।", "tone": "warning"}}),
    "phone_message": ("phone_mockup", {
        "screen": "message", "contact": "नमूना संपर्क", "subtitle": "आज",
        "messages": ["यह पहला नमूना संदेश है।", "यह दूसरा नमूना संदेश है।"],
        "link": "link.example/xyz", "highlight": "link",
        "callout": {"text": "यह केवल डिज़ाइन टेस्ट है।", "tone": "danger"}}),
    "phone_result": ("phone_mockup", {
        "screen": "result", "amount": 1000, "caption": "यह केवल डिज़ाइन टेस्ट है।",
        "detail_label": "प्राप्तकर्ता", "detail_value": "नमूना संपर्क", "tone": "danger", "icon": "warning",
        "callout": {"text": "डिज़ाइन टेस्ट का नतीजा।", "tone": "warning"}}),
}
TIMES = [0.0, 0.8, 1.8, 3.0, 4.2, 6.0]
DURATION = 7.0
THUMB_WIDTH = 270


def main() -> int:
    guides = "--guides" in sys.argv
    cfg = load_config()
    setup_logging("INFO")
    theme = Theme.from_config(cfg)
    background = GridBackground(theme)
    left, top, right, bottom = theme.safe
    box = (left, top, theme.width - left - right, theme.height - top - bottom)

    out_dir = ROOT / "output" / "preview"
    out_dir.mkdir(parents=True, exist_ok=True)
    thumb_h = round(THUMB_WIDTH * theme.height / theme.width)

    for name, (visual_type, spec) in SAMPLES.items():
        component = get_component(visual_type)(theme, spec, box)

        def render(t: float) -> Image.Image:
            frame = background.frame(t)
            component.draw(frame, t, DURATION)
            return frame

        sheet = Image.new("RGB", (len(TIMES) * (THUMB_WIDTH + 10) + 10, thumb_h + 40), (24, 24, 24))
        for i, t in enumerate(TIMES):
            thumb = render(t).resize((THUMB_WIDTH, thumb_h), Image.Resampling.LANCZOS)
            x = 10 + i * (THUMB_WIDTH + 10)
            sheet.paste(thumb, (x, 30))
            ImageDraw.Draw(sheet).text((x, 8), f"t = {t:.1f}s", fill=(220, 220, 220))
        sheet.save(out_dir / f"{name}_sheet.png")

        final = render(TIMES[-1])
        if guides:
            ImageDraw.Draw(final).rectangle([box[0], box[1], box[0] + box[2], box[1] + box[3]],
                                            outline=(255, 80, 80), width=3)
        final.save(out_dir / f"{name}_final.png")

        start = time.perf_counter()
        for i in range(30):
            render(i / 30)
        per_frame = (time.perf_counter() - start) / 30 * 1000
        extra = f", text scale {component.fit_scale}" if hasattr(component, "fit_scale") else ""
        print(f"{name}: saved pictures; about {per_frame:.0f} ms per frame{extra}")

    print(f"\nOpen the pictures in: {out_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())