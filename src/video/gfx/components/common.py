"""common.py - Small helpers shared by the diagram components."""
from __future__ import annotations

import math

from src.video.gfx.components.base import number_value


def pick_direction(direction: str, width: float, height: float) -> str:
    """'auto' means a column in a tall box and a row in a wide one."""
    if direction != "auto":
        return direction
    return "column" if height >= width else "row"


def read_times(spec: dict, count: int):
    """Optional list of start times (seconds), one per item. Returns None when not given."""
    times = spec.get("times")
    if times is None:
        return None
    if not isinstance(times, list) or len(times) != count:
        raise ValueError("'times' must be a list with one number per item")
    try:
        return [number_value({"t": value}, "t", 0, 600) for value in times]
    except ValueError:
        raise ValueError("'times' must be numbers between 0 and 600") from None


def default_starts(count: int, duration: float, first: float = 0.5, minimum_step: float = 0.8,
                   share: float = 0.75) -> list[float]:
    """Spread the appearance of `count` items over the first part of the scene."""
    step = max(minimum_step, (duration * share - first) / max(1, count))
    return [first + i * step for i in range(count)]


def swing(t: float, start: float, period: float) -> float:
    """A smooth 0..1..0 wave that starts at 0 when t == start (for gentle pulses)."""
    if t < start or period <= 0:
        return 0.0
    return 0.5 - 0.5 * math.cos(2 * math.pi * (t - start) / period)