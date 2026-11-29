"""main.py - Start here. Run from the project root with:  python -m src.main

Examples:
    python -m src.main
    python -m src.main --set upload.provider=manual --set news.evergreen.topic_id=otp_fraud
Each --set changes one setting of config/settings.yaml for THIS RUN ONLY (the file is not changed).

Exit codes: 0 = success, 1 = failed (worth retrying), 2 = config problem (retrying cannot help).
"""
import argparse
import sys

from src.config_loader import ConfigError, apply_overrides, load_config
from src.pipeline import run
from src.utils.logger import get_logger, setup_logging

EXIT_FAILED = 1
EXIT_CONFIG_PROBLEM = 2


def parse_args(argv=None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Make today's video.")
    parser.add_argument("--set", dest="overrides", action="append", default=[], metavar="KEY=VALUE",
                        help="change a setting for this run only, for example upload.provider=manual (repeatable)")
    return parser.parse_args(argv)


def main(argv=None) -> int:
    args = parse_args(argv)
    try:
        cfg = load_config()
        apply_overrides(cfg, args.overrides)
    except ConfigError as exc:
        print(f"Config problem: {exc}")
        return EXIT_CONFIG_PROBLEM

    setup_logging(cfg.setting("logging.level", "INFO"))
    log = get_logger(__name__)
    try:
        run(cfg)
    except ConfigError as exc:
        log.error("Config problem: %s", exc)
        return EXIT_CONFIG_PROBLEM
    except Exception:
        log.exception("Pipeline failed")
        return EXIT_FAILED
    return 0


if __name__ == "__main__":
    sys.exit(main())