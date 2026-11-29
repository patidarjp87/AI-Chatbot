# Digital Samajh Explainer Generator

Builds short animated Hindi explainer videos (YouTube Shorts, 1080x1920, about 45-59 seconds) about online scams, cyber safety, digital payments, AI and everyday technology for Indian viewers.

A topic goes in. A finished video, a review sheet and (optionally) a private YouTube upload come out.

> **Status: working prototype.** Topics currently come from a hand-written TEST list that is **not source-verified**. Do not publish videos made from it. While that list is the source, uploads are forced to private. See [Known limitations and roadmap](#known-limitations-and-roadmap).

---

## What it makes

- A vertical video with a dark navy "technical grid" look, one animated graphic per scene (cards, flow diagrams, process diagrams, timelines, comparisons, checklists, gauges, counting numbers, illustrative phone screens), scene transitions, and captions that follow the voice word by word.
- Hindi narration (Edge TTS voice `hi-IN-MadhurNeural`), with Devanagari text drawn correctly (joined letters and vowel signs).
- `review.md` next to every video: sources, which AI model wrote the plan, every narration line, the numbers shown as facts (checked against the source) and a "before you post" checklist.

## How a video is made

```
topic (config/topics_evergreen.yaml)
   -> Gemini writes a scene plan: Hindi narration + one animated graphic per scene
   -> strict checks: numbers must be in the source, no real brands, Hindi only, no web addresses,
      no absolute claims or promises, pacing rules, minimum size. Problems are sent back to Gemini
      (repair loop); small things are repaired by the code.
   -> Hindi voice (edge-tts) with word timings
   -> the motion_explainer layout draws every frame (Pillow) and FFmpeg encodes the video
   -> video.mp4 + review.md + script.json (+ optional PRIVATE YouTube upload)
```

Every step is a swappable **provider**: a small class chosen by one line in `config/settings.yaml`.

| Step | Providers built | Placeholders (not built) |
|---|---|---|
| Topic / news | `evergreen` (test list), `rss` | |
| Script | `gemini_motion` (animated explainers), `gemini` (older stock-footage style), `file` (hand-written YAML), `sample` | |
| Voice | `edge` | `elevenlabs`, `recorded` |
| Footage | `pixabay`, `none` | |
| Upload | `manual` (just save), `youtube` | |
| Presenter / avatar | `none` | `recorded`, `avatar` |

The `motion_explainer` layout does not use stock footage; it draws its own graphics.

---

## Requirements

- Python. Developed on 3.15; the GitHub workflow uses 3.12 (3.12 is the safer choice for new setups).
- Git (Git Bash on Windows) and VS Code are convenient.
- A Google Gemini API key (https://aistudio.google.com).
- Internet access (the Hindi voice and Gemini are online services).
- Fonts in `assets/fonts/`: `Hind-Bold.ttf` (required) and `Hind-Medium.ttf` (optional; Hind-Bold is used if it is missing). Hind covers Hindi and English; check the font's licence on Google Fonts before redistributing it.
- Optional: a Pixabay key (only for the older stock-footage layout) and YouTube API credentials (only for uploading).

Main Python packages (see `requirements.txt`): Pillow, uharfbuzz and freetype-py (Hindi text shaping), edge-tts, google-genai, PyYAML, python-dotenv, requests, feedparser, imageio-ffmpeg (bundled FFmpeg), google-api-python-client and google-auth-oauthlib (YouTube), pytest.

---

## Quick start (Windows, Git Bash)

```bash
git clone <your-repo-url>
cd <your-repo-folder>

python -m venv .venv
source .venv/Scripts/activate
pip install -r requirements.txt

cp .env.example .env          # then open .env and paste your keys (no quotes, no spaces around "=")
python -m pytest              # offline tests: everything should pass
```

Make a video:

```bash
python -m src.main
```

Open the newest folder in `output/`: `video.mp4`, `review.md`, `script.json`, `news.json`, `voiceover.mp3`.

Never commit `.env`, `client_secret.json` or `youtube_token.json` (they are in `.gitignore`).

---

## Commands

| Command | What it does |
|---|---|
| `python -m src.main` | Full pipeline: topic -> plan -> voice -> video -> upload step (manual by default) |
| `python -m src.main --set key=value` | Same, with a setting changed for this run only (repeatable). Example: `--set news.evergreen.topic_id=otp_fraud` |
| `python scripts/generate_scenes.py [--topic ID] [--structure NAME]` | Asks Gemini for a scene plan and saves it to `output/scene_drafts/*.yaml` (no voice, no video) |
| `python scripts/preview_layout.py [file.yaml] [--full N]` | Pictures of every scene and transition, with an estimate of the render time (no voice, no internet) |
| `python scripts/render_sample.py [file.yaml]` | Renders a full video from a scene file. Never uploads |
| `python scripts/preview_graphics.py [--guides]` | Pictures of every graphic component |
| `python scripts/upload_existing.py [folder]` | Uploads an already-made video using the `upload.youtube` settings |
| `python scripts/youtube_login.py` | One-time YouTube login (creates `youtube_token.json`) |
| `python scripts/list_models.py [--probe]` | Lists the Gemini models your key can see; `--probe` tests which ones really answer |
| `python scripts/check_hindi_text.py FONT...` | Draws Hindi test text with a font |
| `python scripts/check_hindi_voice.py` | Tests the Hindi voices and word timings |
| `python scripts/check_sources.py` | Checks which source websites can be opened from this computer |
| `python -m pytest` | All offline tests |

Typical loop while developing a scene plan:

```bash
python scripts/generate_scenes.py --topic otp_fraud --structure myth_vs_fact
python scripts/preview_layout.py output/scene_drafts/<file>.yaml      # look at the pictures
python scripts/render_sample.py  output/scene_drafts/<file>.yaml      # then the real video
```

---

## Configuration

Nothing is hard-coded. Change behaviour by editing these files:

| File | Controls |
|---|---|
| `config/settings.yaml` | Providers, video format and size, Gemini model list and retry rules, voice name and speed, scene-plan rules, upload mode, output folder |
| `config/style.yaml` | Colours, fonts, caption look, animation `pace`, transitions, layout margins and the caption band, phone mockup size |
| `config/topics_evergreen.yaml` | The topic list (id, category, title, brief) |
| `config/prompts/*.txt` | The instructions given to Gemini (tone, structure, graphics catalog, output format) |
| `config/samples/*.yaml` | Hand-written scene lists (the UPI sample) |
| `.env` | Secret keys (never committed) |

Useful settings:

- `voice.edge.rate` (for example `"+12%"`): speaking speed.
- `theme.motion.pace` in `style.yaml`: one number that makes all animations and transitions faster or slower.
- `theme.motion.drift_zoom`: slow push-in on each scene (0 turns it off).
- `script.gemini.models`: models tried in order. Names change over time, so run `python scripts/list_models.py --probe` to see what your key can use.
- `script.motion.*`: scene count and length limits, hard floors, blocked brand names, risky phrases.
- `script.structures` and `script.force_structure`: the script pattern rotates by date (scenario, myth vs fact, three signs, how it works, mistakes, step by step, question and surprise).

Environment keys: `GEMINI_API_KEY`, `PIXABAY_API_KEY` (older layout only), `YOUTUBE_CLIENT_ID`, `YOUTUBE_CLIENT_SECRET`, `YOUTUBE_REFRESH_TOKEN`, `ELEVENLABS_API_KEY` (future).

---

## Scene plans

A scene plan is a YAML or JSON list of scenes. Each scene has the narration, one graphic and optional extras:

```yaml
title: "UPI पिन: कब डालें, कब नहीं?"
slug: upi-pin-safety
description: "..."
hashtags: ["#Shorts", "#DigitalSamajh"]
scenes:
  - text: "पैसे पाने के लिए कभी पिन की जरूरत नहीं होती।"
    highlight_words: ["पिन"]
    visual_type: information_card
    transition: fade               # fade | push | zoom | cut
    visual:
      tone: cyan
      title: "याद रखें"
      value: "पिन = पैसे जाएंगे"
  - text: "तो ये तीन बातें याद रखिए। पैसे पाने के लिए पिन न डालें। स्क्रीन पर नाम पढ़ें।"
    visual_type: checklist
    visual:
      title: "सुरक्षा टिप्स"
      items: ["पैसे पाने के लिए पिन न डालें", "स्क्रीन पर नाम पढ़ें"]
      cues: ["पैसे", "स्क्रीन"]     # each item appears when its word is spoken
```

Graphics (`visual_type`): `title_reveal`, `information_card`, `statistic`, `progress_bar`, `gauge`, `comparison`, `warning`, `checklist`, `flow_diagram`, `process_diagram`, `timeline`, `phone_mockup` (screens: `payment_request`, `pin_entry`, `message`, `result`). The full field list is in `config/prompts/motion_scene_prompt.txt`.

Every graphic validates its data and fits itself inside its box (text shrinks if needed). A scene that cannot be built falls back to a simple card instead of leaving the screen blank.

### Content rules enforced by the code

- Numbers shown as facts (statistic, gauge, progress bar) must appear in the source material.
- Real brand or bank names are rejected in graphics (list in `settings.yaml`).
- Phone screens are always illustrative, labelled "काल्पनिक उदाहरण" (fictional example); the code adds the label if missing.
- Narration must be Hindi (Devanagari) and contain no web addresses.
- Absolute claims and recovery promises ("100% safe", "your money will come back") are rejected. The phrase list is a safety net and only catches what is written in it.
- Plans far below the minimum scenes or words are rejected. Smaller pacing problems are reported in `review.md`.
- The "Sources:" lines of the description are written by the code from the real source list; anything the AI writes there is discarded.

---

## YouTube upload

Upload modes (`upload.youtube.mode`): `private`, `scheduled` (private with a publish time set `publish_delay_hours` ahead) and `public`.

While the topic list is the test list (`news.provider: evergreen`), non-private uploads are blocked by a safety check in `src/pipeline.py`.

Setup, once:

1. Create a YouTube channel.
2. Create a Google Cloud project, enable the **YouTube Data API v3**, and create an OAuth client of type **Desktop app**. Save the downloaded file as `client_secret.json` in the project root.
3. Set the consent screen's publishing status to **In production** (needs home page, privacy policy and terms links on the Branding page). In *Testing* mode the login expires after about 7 days.
4. Run `python scripts/youtube_login.py`, sign in with the channel's account, and copy the three values from `youtube_token.json` into `.env` (and into GitHub Secrets for the cloud).

Notes:

- Projects that Google has not audited may have uploads forced to private, and a scheduled publish time may then not apply. Check the log line `YouTube reports: privacy=..., publishAt=...`.
- If the login expires, the run stops with exit code 2 and a message; run `youtube_login.py` again.
- Decide the "altered or synthetic content" label (`contains_synthetic_media`) from what the video actually shows, using YouTube's current rules.

---

## GitHub Actions

`.github/workflows/daily.yml` builds the video in the cloud:

- Starts on a schedule (02:30 UTC = 08:00 IST, only from the default branch) or with **Run workflow** (inputs: topic id, script structure, upload to YouTube as private).
- Installs packages, checks the font, runs the tests, builds the video (3 attempts with 5-minute waits when Google is busy; no retry for configuration problems), and saves `output/` as an artifact for 7 days (a `debug-N` artifact with the last rejected Gemini answer is saved if the run fails).
- Scheduled runs upload to YouTube (private) only if the repository variable `AUTO_UPLOAD` is `true`.

Repository secrets: `GEMINI_API_KEY`, and `YOUTUBE_CLIENT_ID`, `YOUTUBE_CLIENT_SECRET`, `YOUTUBE_REFRESH_TOKEN` if you upload.

To try a branch before merging: push it, open **Actions**, click **Run workflow**, and choose your branch under **Use workflow from**.

`.github/workflows/check-sources.yml` is a manual job that checks which source websites open from GitHub's computers.

Free-tier limits and prices change; check GitHub's and Google's current pages.

---

## Troubleshooting

| Problem | What to do |
|---|---|
| `503 UNAVAILABLE` / `504 DEADLINE_EXCEEDED` from Gemini | The model is busy. The code retries, tries the next model, waits and goes around again (`rounds`). If everything fails, wait and run again. Check the model list with `python scripts/list_models.py --probe`. |
| `404 NOT_FOUND` for a model | Google retired it or your key cannot use it. Remove it from `script.gemini.models`. |
| `429 RESOURCE_EXHAUSTED` | Quota used up for that model. Remove it, or wait. |
| Connection aborted (`WinError 10053`) or stalled calls | Local network, VPN, antivirus or sleep. Requests time out after `timeout_seconds` and are retried. |
| The plan keeps being rejected | Read the warning lines; the last rejected answer is saved in `tmp/last_rejected_answer.txt`. Weak (lite) models break rules more often. |
| Hindi letters look unjoined or boxes appear | `uharfbuzz` / `freetype-py` are missing (look for "Falling back to Pillow") or the font has no Hindi. Run `pip install -r requirements.txt`. |
| `Missing key 'GEMINI_API_KEY'` | Check `.env` is in the project root and the line has no quotes or spaces. |
| `The YouTube login expired` | Re-run `python scripts/youtube_login.py` and update `.env` and the GitHub Secrets. |
| Video feels slow | Raise `theme.motion.pace`, raise `voice.edge.rate`, or split long scenes. |

---

## Project structure

```
.github/workflows/    daily.yml, check-sources.yml
assets/               fonts/ (Hind), music/, logo/, presenter/
config/               settings.yaml, style.yaml, topics_evergreen.yaml, prompts/, samples/
scripts/              command-line tools (see Commands)
src/
  main.py             entry point (--set overrides, exit codes 0 / 1 / 2)
  pipeline.py         runs the steps in order and writes the output folder
  config_loader.py    reads settings, style and keys
  models.py           data shapes passed between steps
  news/               topic providers (evergreen, rss)
  script/             script providers (gemini_motion, gemini, file, sample) and the rules for AI plans
  voice/              voice providers (edge)
  footage/            stock footage providers (pixabay, none)
  upload/             upload providers (manual, youtube)
  presenter/          placeholders for a future on-camera presenter
  video/
    builder.py        sends frames to FFmpeg with the voice
    captions.py       word-synced captions
    layouts/          default.py (older look), motion_explainer.py (animated infographics)
    gfx/              theme, animation maths, sprites, icons, connectors, transitions, timing
      components/     one file per graphic (cards, diagrams, phone screens ...)
  utils/              logging, retry, paths, text engine for Hindi, drawing helpers, review sheet
tests/                offline tests (pytest)
output/               generated videos (not committed)
```

Adding things:

- **A new graphic:** create a component in `src/video/gfx/components/`, register it in that folder's `__init__.py`, add it to the catalog in `config/prompts/motion_scene_prompt.txt`, and add tests.
- **A new provider** (voice, footage, upload ...): add a class that follows the folder's `base.py`, register it in the folder's `__init__.py`, then select it in `settings.yaml`.
- **A new look:** edit `config/style.yaml`, or add a layout file in `src/video/layouts/` and list it under `allowed_layouts`.

---

## Safety and content principles

- Educational and defensive only: how to recognise and avoid problems, never how to carry out fraud or bypass security.
- Never promise that stolen money can be recovered; no personal legal or financial advice.
- No real banking, payment-app or government interfaces or logos; no real people's private information; no stock footage standing in for real victims or criminals.
- A person must read `review.md` and the sources before anything is posted.
- Follow YouTube's policies on reused and mass-produced content, altered or synthetic content, and copyright. Add real original value to every video; vary topics and structures.

---

## Known limitations and roadmap

Not done yet:

- **Source-backed research.** Topics come from a hand-written test list. Planned: fetch official sources (CERT-In, I4C, RBI, TRAI, PIB and others), build a fact pack, write scripts only from it, keep a 90-day topic history, and follow the 40/25/20/15 content mix. Some government sites block or time out cloud computers (NPCI returned 403; cybercrime.gov.in timed out from GitHub).
- **Connection to the research repo** (competitor and idea research) through an approved-ideas file.
- **Long-form (16:9, 5-8 minutes).** Theme settings exist, but long-form layouts are not built or tested.
- **A more natural or personal voice.** Edge TTS is limited in expression and is an unofficial free service that could change.
- **Music, presenter or avatar, channel-specific thumbnails.** Music is off; presenter providers are placeholders.
- **Gemini availability.** Strong models are often busy; lite models write weaker plans. `review.md` shows which model wrote each plan.
- **No automatic check that a graphic matches its narration.** Review by eye.

---

## Credits

- Fonts: Hind (Google Fonts). Check the licence on the font's page.
- Voice: Microsoft Edge TTS voices through the `edge-tts` package.
- Scripts: Google Gemini API.
- Video encoding: FFmpeg (bundled through `imageio-ffmpeg`).
- Add a `LICENSE` file for your own code before sharing the repository.
