"""The moving chart for "You vs the rule". It plays a past signal a day at a time and waits for your decision."""
from __future__ import annotations

from pathlib import Path

import streamlit.components.v1 as components

from algo_lab import simple

_chart = components.declare_component("rule_replay", path=str(Path(__file__).parent / "replay"))
SHOWN = ("price", "momentum", "strength", "side", "size", "seen", "enter", "leave", "cut")      # never the market or the dates


def play(case: dict, line: float, cost: float, key: str, helper: bool = False, cut: float = simple.CUT, target: float = 0) -> dict | None:
    """helper shows whether the move is running out of steam, and cut is what counts as that. Returns {took, out, half} once you've finished. out is the day you got out, or None if you left it to the rule.
    half is the day you sold half, or None. target gets you out by itself once you're up that many pounds. 0 is off."""
    return _chart(case={k: case[k] for k in SHOWN}, steam=simple.case_steam(case, cut) if helper else None, line=line, cost=cost, target=target, key=key, default=None)
