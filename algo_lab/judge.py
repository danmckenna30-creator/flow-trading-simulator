"""The crowd game: the computer finds a crowd, you decide what to do about it, and both get scored.

The computer's version is to ride every one. A call is right if the share beat, or lagged, similar shares over the
next month, whichever you said it would.
"""
from __future__ import annotations

from math import comb

import numpy as np
import pandas as pd

from . import crowd

SIGNAL = {"window": 5, "climb": 1.0, "crowd": 3.0}         # an early one: five days of climbing, and a crowd three times normal
AHEAD = crowd.MONTH                                        # trading days
BEFORE = 60                                                # how much of the past is shown
DAYS_TO_CALL = 3                                           # trading days to make a live call
RIDE, SKIP, AGAINST = "Ride it", "Skip it", "Bet against it"
CALLS = [RIDE, SKIP, AGAINST]
SURE = ["A bit", "Fairly", "Very"]
REASONS = ["Looks like hype", "Looks like a real reason", "Just getting started", "Gone too far already", "Gut feel"]


def profit(call: str, result: float, size: str, days: int = AHEAD) -> float:
    """What a call made, in %, after costs. result is how much the share beat similar shares by."""
    if call == SKIP:
        return 0.0
    cost = 200 * crowd.COST[size]
    return result - cost if call == RIDE else -result - cost - 100 * crowd.BORROW[size] * days / 252


def right(call: str, result: float) -> bool | None:
    return None if call == SKIP else bool(result > 0) == (call == RIDE)


def needed(calls: list[str], won: list[bool]) -> int | None:
    """How many have to be right to beat the same calls dealt out at random, 19 times in 20.

    Most crowds end up lagging, so always betting against gets over half right with no skill. Shuffling your own
    calls allows for that. None means every call was the same, so there's nothing to shuffle.
    """
    n, rides, winners = len(calls), calls.count(RIDE), sum(won)
    chances = {}
    for hits in range(max(0, rides + winners - n), min(rides, winners) + 1):         # rides that land on a winner
        chances[n - rides - winners + 2 * hits] = comb(winners, hits) * comb(n - winners, rides - hits) / comb(n, rides)
    if len(chances) < 2:
        return None
    total, bar = 0.0, max(chances) + 1
    for k in sorted(chances, reverse=True):
        total += chances[k]
        if total >= 0.05:
            break
        bar = k
    return bar


def scores(calls: list[dict]) -> dict:
    """calls each have call, sure, why, result and size. Averages are for every case shown, so a skip counts as 0."""
    t = pd.DataFrame(calls)
    t["profit"] = [profit(c, r, z) for c, r, z in zip(t["call"], t["result"], t["size"])]
    t["computer"] = [profit(RIDE, r, z) for r, z in zip(t["result"], t["size"])]
    t["both"] = np.where(t["call"] == RIDE, t["profit"], 0.0)
    t["right"] = [right(c, r) for c, r in zip(t["call"], t["result"])]
    made = t[t["call"] != SKIP]
    group = lambda by, order: [{"name": k, "calls": len(g), "right": float(g["right"].astype(float).mean()), "average": float(g["profit"].mean())}
                               for k in order if len(g := made[made[by] == k])]
    return {"shown": len(t), "made": len(made), "right": int(made["right"].astype(bool).sum()), "needed": needed(made["call"].tolist(), (made["result"] > 0).tolist()),
            "you": float(t["profit"].mean()), "computer": float(t["computer"].mean()), "both": float(t["both"].mean()),
            "running": t[["profit", "computer", "both"]].cumsum(),
            "by_call": group("call", CALLS), "by_sure": group("sure", SURE), "by_why": group("why", REASONS)}


# ── Live crowds ────────────────────────────────────────────────────────────

def can_call(case: dict, newest: str) -> bool:
    """A live crowd can be called for a few trading days after it appears."""
    return newest in case["days"] and case["days"].index(newest) - case["start"] < DAYS_TO_CALL


def live_result(case: dict, made: str) -> dict:
    """How a live call is doing. It gets in at the first close after the day the call was made."""
    later = [k for k, day in enumerate(case["days"]) if day > made]
    if not later:
        return {"status": "Waiting for the next close", "result": 0.0, "days": 0}
    start = later[0]
    end = min(start + AHEAD, len(case["days"]) - 1)
    gain = lambda line: line[end] / line[start] - 1
    return {"status": "Done" if end == start + AHEAD else "Open", "result": (gain(case["price"]) - gain(case["similar"])) * 100,
            "days": end - start}
