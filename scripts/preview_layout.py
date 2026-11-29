"""preview_layout.py - Previews the motion_explainer layout WITHOUT a voice, internet or FFmpeg.

Run from the project root:
    python scripts/preview_layout.py                       (the UPI sample)
    python scripts/preview_layout.py other_scenes.yaml     (another scene file)
    python scripts/preview_layout.py --full 4              (also saves scene 4 at full size)
The voice timing is ESTIMATED, so real timing will differ a little.
Saves into output/preview/:
  layout_overview.png      one picture per scene (near the end of the scene)
  layout_transitions.png   three pictures across each scene change
It also prints the scene times and an estimate of the render time.
"""
import argparse
import math
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import yaml  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

from src.config_loader import ConfigError, load_config  # noqa: E402
from src.script.file_provider import parse_scene_file  # noqa: E402
from src.utils.logger import setup_logging  # noqa: E402
from src.utils.paths import resolve  # noqa: E402
from src.video.gfx.timing import estimated_voice  # noqa: E402
from src.video.layouts.motion_explainer import Layout  # noqa: E402

THUMB_W = 240


def make_sheet(frames, columns: int) -> Image.Image:
    """frames: list of (label, image). Returns a contact sheet."""
    width, height = frames[0][1].size
    thumb_h = round(THUMB_W * height / width)
    rows = math.ceil(len(frames) / columns)
    sheet = Image.new("RGB", (columns * (THUMB_W + 10) + 10, rows * (thumb_h + 34) + 10), (24, 24, 24))
    draw = ImageDraw.Draw(sheet)
    for k, (label, image) in enumerate(frames):
        row, col = divmod(k, columns)
        x, y = 10 + col * (THUMB_W + 10), 10 + row * (thumb_h + 34)
        draw.text((x, y), label, fill=(220, 220, 220))
        sheet.paste(image.resize((THUMB_W, thumb_h), Image.Resampling.LANCZOS), (x, y + 20))
    return sheet


# Measured on a real run: 129 Hindi words took 60.2 s with hi-IN-MadhurNeural at normal speed
SECONDS_PER_WORD = 0.467


def voice_speed(cfg) -> float:
    """The voice speed from settings (voice.edge.rate, for example '+12%' gives 1.12)."""
    text = str(cfg.setting("voice.edge.rate", "+0%")).strip().rstrip("%")
    try:
        return max(0.5, 1 + float(text) / 100)
    except ValueError:
        return 1.0

def main() -> int:
    parser = argparse.ArgumentParser(description="Preview the motion_explainer layout.")
    parser.add_argument("file", nargs="?", default="config/samples/upi_explainer.yaml")
    parser.add_argument("--full", type=int, default=0, help="also save this scene (1, 2, ...) at full size")
    args = parser.parse_args()

    try:
        cfg = load_config()
        setup_logging("INFO")
        path = resolve(args.file)
        script = parse_scene_file(yaml.safe_load(path.read_text(encoding="utf-8")), cfg, path.name)
        voice = estimated_voice(script, seconds_per_word=SECONDS_PER_WORD / voice_speed(cfg))
        layout = Layout(cfg, script, voice, [])
    except (ConfigError, OSError, yaml.YAMLError) as exc:
        print(f"Problem: {exc}")
        return 2

    out = ROOT / "output" / "preview"
    out.mkdir(parents=True, exist_ok=True)
    fps = cfg.setting("video.fps", 30)

    print(f"\nEstimated voice length: {voice.duration_seconds:.1f} s ({len(voice.words)} words)")
    for i, scene in enumerate(script.scenes):
        print(f"  scene {i + 1:>2}  {scene.visual_type or '(none)':<16} narration from {layout.timings[i].start:5.1f}s   "
              f"visuals {layout.vstart[i]:5.1f}-{layout.vend[i]:5.1f}s   enters by {layout.kinds[i]}")

    overview = []
    for i in range(len(script.scenes)):
        t = layout.vstart[i] + 0.85 * (layout.vend[i] - layout.vstart[i])
        frame = layout.render(t)
        overview.append((f"scene {i + 1}  t={t:.1f}s", frame))
        if args.full == i + 1:
            frame.save(out / f"layout_scene{i + 1:02d}_full.png")
    make_sheet(overview, columns=min(7, len(overview))).save(out / "layout_overview.png")

    changes = []
    for i in range(1, len(script.scenes)):
        if layout.overlap[i] > 0:
            for share in (0.25, 0.5, 0.75):
                changes.append((f"{i}->{i + 1} {layout.kinds[i]} {int(share * 100)}%",
                                layout.render(layout.vstart[i] + layout.overlap[i] * share)))
        else:
            changes.append((f"{i}->{i + 1} cut", layout.render(layout.vstart[i] + 0.02)))
    if changes:
        make_sheet(changes, columns=6).save(out / "layout_transitions.png")

    layout.close()   # forget the built scenes, so the timing below includes building them
    builds, frames_ms = [], []
    for i in range(len(script.scenes)):
        t0 = layout.vstart[i] + layout.overlap[i] + 0.02
        start = time.perf_counter()
        layout.render(t0)
        builds.append(time.perf_counter() - start)
        for k in range(1, 16):
            start = time.perf_counter()
            layout.render(t0 + k / fps)
            frames_ms.append((time.perf_counter() - start) * 1000)
    average = sum(frames_ms) / len(frames_ms)
    total_frames = math.ceil(layout.total_seconds * fps)
    estimate = total_frames * average / 1000 + sum(builds)
    print(f"\nAbout {average:.0f} ms per frame; building a scene takes up to {max(builds) * 1000:.0f} ms.")
    print(f"Estimated render time for {total_frames} frames: about {estimate:.0f} s (plus voice, and FFmpeg encoding).")
    print(f"\nOpen the pictures in: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())