"""generate_scenes.py - Asks Gemini for a scene plan and saves it as a YAML file you can preview and render.
NO voice, NO video and NO upload happen here. Topics come from the TEST topic list (not source-verified).

Run from the project root:
    python scripts/generate_scenes.py
    python scripts/generate_scenes.py --topic otp_fraud --structure myth_vs_fact
Then:
    python scripts/preview_layout.py output/scene_drafts/FILE.yaml     (pictures, no voice)
    python scripts/render_sample.py  output/scene_drafts/FILE.yaml     (full video, needs internet for the voice)
"""
import argparse
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.config_loader import ConfigError, load_config  # noqa: E402
from src.news import get_news_provider  # noqa: E402
from src.script import get_script_provider  # noqa: E402
from src.script.motion_rules import script_to_scene_data  # noqa: E402
from src.utils.dates import today_string  # noqa: E402
from src.utils.logger import get_logger, setup_logging  # noqa: E402

HEADER = ("# Written by Gemini and checked by the code. NOT reviewed by a human and NOT source-verified:\n"
          "# read it carefully and do not publish without checking every sentence.\n")


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate a scene plan with Gemini.")
    parser.add_argument("--topic", default="", help="id of a test topic, for example otp_fraud")
    parser.add_argument("--structure", default="", help="force a script structure, for example myth_vs_fact")
    args = parser.parse_args()
    try:
        cfg = load_config()
        setup_logging(cfg.setting("logging.level", "INFO"))
        cfg.settings["script"]["provider"] = "gemini_motion"           # for this run only
        if args.topic:
            cfg.settings["news"].setdefault("evergreen", {})["topic_id"] = args.topic
        if args.structure:
            cfg.settings["script"]["force_structure"] = args.structure

        script = get_script_provider(cfg).generate(get_news_provider(cfg).fetch())
    except ConfigError as exc:
        print(f"Config problem: {exc}")
        return 2
    except Exception:
        get_logger(__name__).exception("Could not produce a scene plan")
        return 1

    out_dir = ROOT / cfg.setting("output.dir", "output") / "scene_drafts"
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{today_string(cfg.setting('project.timezone'))}_{script.slug or 'draft'}.yaml"
    body = yaml.safe_dump(script_to_scene_data(script), allow_unicode=True, sort_keys=False, width=100)
    path.write_text(HEADER + body, encoding="utf-8")

    rate = float(cfg.setting("script.speaking_rate_wpm", 144))
    print(f"\n{script.title}")
    for number, scene in enumerate(script.scenes, start=1):
        print(f"  {number:>2}. {scene.visual_type:<16} {len(scene.text.split()):>2} words  {scene.transition or 'fade':<5}  {scene.text}")
    print(f"\n{script.word_count} words: about {script.word_count / rate * 60:.0f} seconds at {rate:.0f} words per minute.")
    print(f"Saved: {path}")
    print(f"Next:  python scripts/preview_layout.py {path.relative_to(ROOT).as_posix()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())