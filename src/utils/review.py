"""review.py - Writes a short, human-readable REVIEW sheet next to every video (review.md).

A person must read it before anything is published: it lists the sources, how the plan was made,
every narration line, the numbers shown as facts (checked against the source), and a checklist.
"""
from __future__ import annotations

from collections import Counter

from src.models import NewsItem, VideoScript
from src.script.motion_rules import claimed_numbers, number_key, numbers_in

CHECKLIST = (
    "Every sentence matches the source material (open the sources; do not rely on this sheet alone).",
    "No promise or absolute claim: nothing like '100% safe', 'cannot be hacked' or 'money will come back'.",
    "No real bank, payment-app or company name or logo appears anywhere.",
    "Phone screens are labelled as fictional examples.",
    "Listen to the voice once: no word is mispronounced and the pace feels right.",
    "Watch the video once: nothing overlaps or is cut off, and the captions match the voice.",
    "The tone is calm and helpful; nobody is blamed or mocked.",
)


def _cell(text) -> str:
    """Text safe for one cell of a markdown table."""
    return " ".join(str(text).split()).replace("|", "/")


def build_review(script: VideoScript, news_items: list[NewsItem], duration_seconds: float | None = None) -> str:
    """The review sheet as markdown text."""
    meta = script.meta or {}
    linked = bool(news_items) and all(item.link for item in news_items)

    lines = [f"# Review sheet: {script.title}", "",
             "> Written by an AI and checked only by automatic rules. A person must read this before posting.", "",
             "## Status"]
    if linked:
        lines.append("- Source status: the sources have links. Open them and compare the facts yourself.")
    else:
        lines.append("- Source status: **NOT VERIFIED** (no source links). Do not publish this video.")
    for item in news_items:
        lines.append(f"- Source: {_cell(item.source or 'unnamed')}" + (f" ({item.link})" if item.link else " (no link)"))
    if meta.get("model"):
        lines.append(f"- Plan written by: {meta['model']} (attempt {meta.get('attempts', '?')})")
    problems = meta.get("style_problems") or []
    if problems:
        lines.append("- **The plan still breaks these style rules. Read it extra carefully:**")
        lines.extend(f"  - {_cell(problem)}" for problem in problems)

    kinds = Counter(scene.visual_type or "(none)" for scene in script.scenes)
    lines += ["", "## Video",
              f"- Scenes: {len(script.scenes)}; narration words: {script.word_count}",
              f"- Graphics: " + ", ".join(f"{kind} x{count}" for kind, count in kinds.items())]
    if duration_seconds is not None:
        lines.append(f"- Voice length: {duration_seconds:.1f} s")

    lines += ["", "## Scenes", "| # | Graphic | Enters by | Narration |", "|---|---|---|---|"]
    for number, scene in enumerate(script.scenes, start=1):
        lines.append(f"| {number} | {_cell(scene.visual_type or '(none)')} | {_cell(scene.transition or 'fade')} "
                     f"| {_cell(scene.text)} |")

    source_numbers: set[str] = set()
    for item in news_items:
        source_numbers |= numbers_in(f"{item.title} {item.summary}")
    number_lines = []
    for number, scene in enumerate(script.scenes, start=1):
        for value in claimed_numbers(scene.visual_type, scene.visual):
            try:
                key = number_key(value)
            except (TypeError, ValueError):
                continue
            status = "in the source" if key in source_numbers else "NOT in the source"
            number_lines.append(f"- scene {number}: {scene.visual_type} shows {key} ({status})")
    lines += ["", "## Numbers shown as facts"] + (number_lines or ["- none"])

    lines += ["", "## YouTube description", "```", script.description, "```", "",
              "## Hashtags", " ".join(script.hashtags), "", "## Before you post"]
    lines.extend(f"- [ ] {item}" for item in CHECKLIST)
    return "\n".join(lines) + "\n"