"""list_models.py - Lists the Gemini models your API key can see, and can TEST which ones really answer.

Run from the project root:
    python scripts/list_models.py                       (list models that support generateContent)
    python scripts/list_models.py --all                 (list every model, whatever it supports)
    python scripts/list_models.py --probe               (also send one tiny request to each likely text model)
    python scripts/list_models.py --probe --include-all (probe image, agent and preview models too)
"""
import argparse
import json
import os
import sys
import time
from pathlib import Path

from dotenv import load_dotenv
from google import genai

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")

# Models whose name contains one of these are not text writers, so they are not probed unless --include-all
SKIP_WORDS = ("image", "tts", "live", "embedding", "nano-banana", "antigravity", "deep-research", "omni", "audio", "veo")
PROMPT = 'Reply with exactly this JSON and nothing else: {"ok": true}'


def short(value, limit=60) -> str:
    return " ".join(str(value).split())[:limit]


def probe(client, name: str) -> str:
    """Send one tiny request. Returns a one-line result."""
    start = time.perf_counter()
    try:
        response = client.models.generate_content(
            model=name, contents=PROMPT, config={"response_mime_type": "application/json"})
    except Exception as exc:
        code = getattr(exc, "code", None) or type(exc).__name__
        return f"FAILED  {code}: {short(exc, 90)}"
    seconds = time.perf_counter() - start
    try:
        json.loads(response.text or "")
        return f"OK      {seconds:.1f}s, valid JSON"
    except (ValueError, TypeError):
        return f"WORKS BUT the JSON is not valid ({seconds:.1f}s)"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--all", action="store_true", help="list every model")
    parser.add_argument("--probe", action="store_true", help="test likely text models with one tiny request")
    parser.add_argument("--include-all", action="store_true", help="with --probe: also test image, agent and preview models")
    args = parser.parse_args()

    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not key:
        print("GEMINI_API_KEY is missing. Put it in your .env file.")
        return 2
    client = genai.Client(api_key=key, http_options={"timeout": 60000})

    models = []
    for model in client.models.list():
        actions = list(getattr(model, "supported_actions", None) or [])
        if args.all or "generateContent" in actions:
            models.append((model.name.removeprefix("models/"), actions, model))

    print(f"{len(models)} models:\n")
    for name, actions, model in models:
        limits = f"in {getattr(model, 'input_token_limit', '?')} / out {getattr(model, 'output_token_limit', '?')} tokens"
        print(f"  {name:<44} {limits:<34} {short(getattr(model, 'display_name', ''), 30)}")

    if args.probe:
        print("\nProbing (one tiny request each, about 1 second apart)...\n")
        working = []
        for name, actions, _ in models:
            if "generateContent" not in actions:
                continue
            if not args.include_all and any(word in name for word in SKIP_WORDS):
                continue
            result = probe(client, name)
            print(f"  {name:<44} {result}", flush=True)
            if result.startswith("OK"):
                working.append(name)
            time.sleep(1)
        print("\nWorking text models (put them in settings.yaml, strongest first):")
        for name in working:
            print(f"      - {name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())