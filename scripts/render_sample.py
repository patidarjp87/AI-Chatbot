"""render_sample.py - Builds a complete video from a scene file with the motion_explainer layout.
NOTHING IS UPLOADED, and settings.yaml is not changed.

Run from the project root (needs internet for the Hindi voice):
    python scripts/render_sample.py                       (the UPI sample)
    python scripts/render_sample.py other_scenes.yaml
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.config_loader import ConfigError, load_config  # noqa: E402
from src.pipeline import run  # noqa: E402
from src.utils.logger import get_logger, setup_logging  # noqa: E402


def main() -> int:
    try:
        cfg = load_config()
        # Settings used for this run only (the file settings.yaml stays as it is)
        settings = cfg.settings
        settings["news"]["provider"] = "evergreen"      # needs no internet; its topic is ignored by the file provider
        settings["script"]["provider"] = "file"
        settings["script"].setdefault("file", {})["path"] = sys.argv[1] if len(sys.argv) > 1 else "config/samples/upi_explainer.yaml"
        settings["video"]["layout"] = "motion_explainer"
        settings["footage"]["provider"] = "none"         # this layout does not use stock footage yet
        settings["upload"]["provider"] = "manual"        # never upload from this script
        setup_logging(cfg.setting("logging.level", "INFO"))
        run_dir = run(cfg)
    except ConfigError as exc:
        print(f"Config problem: {exc}")
        return 2
    except Exception:
        get_logger(__name__).exception("Render failed")
        return 1
    print(f"\nVideo: {run_dir / 'video.mp4'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())