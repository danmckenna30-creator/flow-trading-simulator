"""The moving chart for "You vs the rule". It plays a past signal a day at a time and waits for your decision."""
from __future__ import annotations

from pathlib import Path

import streamlit.components.v1 as components

_chart = components.declare_component("rule_replay", path=str(Path(__file__).parent / "replay"))
SHOWN = ("price", "momentum", "strength", "side", "size", "seen", "enter", "leave", "cut")      # never the market or the dates


def play(case: dict, line: float, cost: float, key: str) -> dict | None:
    """Returns {took, out} once you've finished. out is the day you got out, or None if you left it to the rule."""
    return _chart(case={k: case[k] for k in SHOWN}, line=line, cost=cost, key=key, default=None)
