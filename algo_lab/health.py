"""Is the rule still working? A running tally of how its new signals on companies are doing, with an alarm if it turns bad.

It's a CUSUM, which adds up bad weeks and forgets good ones. It can only say the rule is doing worse than picking companies at
random, because nobody knows what normal is for it on shares. Rules are in NOTES.md, section 11.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import simple

SLACK = 0.25           # how bad a week has to be before it counts
LINE = 5.1             # a false alarm about once every three years. tests/test_health.py checks it
WEEKS = 12             # needed before it says anything
SPREAD, TOGETHER = {"d5": 1.07, "m1": .95}, {"d5": .06, "m1": .04}      # how noisy one signal is, and how alike signals in the same week are
MOST = 6.0             # one signal counts as at most this many normal moves
DAYS = {"d5": 5, "m1": 21}
SOON, NORMAL, WATCH, STRUGGLING = "Too early", "Normal", "Watch", "Struggling"


def weeks(log: list[dict], k: str) -> pd.Series:
    """One reading a week, where 0 is no better than chance and 1 is a normal amount of luck. Signals that move together count for less."""
    done = [(pd.Timestamp(s["seen"]).to_period("W").start_time, s[k] / (s["month"] * np.sqrt(DAYS[k] / simple.MONTH))) for s in log if k in s and s.get("month")]
    if not done:
        return pd.Series(dtype=float, index=pd.DatetimeIndex([]))
    table = pd.DataFrame(done, columns=["week", "z"])
    by = table.assign(z=table["z"].clip(-MOST, MOST)).groupby("week")["z"].agg(["mean", "count"])
    return by["mean"] / (SPREAD[k] * np.sqrt((1 + (by["count"] - 1) * TOGETHER[k]) / by["count"]))


def tally(z: np.ndarray) -> np.ndarray:
    out, level = np.zeros(len(z)), 0.0
    for i, x in enumerate(z):
        level = max(0.0, level - x - SLACK)
        out[i] = level
    return out


def check(log: list[dict]) -> dict:
    """Where the tally is now. Struggling needs the one-month results since it started rising to be bad as well."""
    early, month = weeks(log, "d5"), weeks(log, "m1")
    level = pd.Series(tally(early.to_numpy()), early.index)
    out = {"weeks": len(early), "level": float(level.iloc[-1]) if len(level) else 0.0, "line": LINE, "tally": level, "month": None}
    if len(early) < WEEKS:
        return out | {"state": SOON}
    if out["level"] < LINE:
        return out | {"state": NORMAL}
    calm = level.index[level == 0]
    since = month[month.index > calm[-1]] if len(calm) else month
    out["month"] = float(since.mean()) if len(since) else None
    return out | {"state": STRUGGLING if len(since) and out["month"] < 0 else WATCH}


def false_alarms(line: float, runs: int = 4000, longest: int = 2000, seed: int = 1) -> float:
    """Weeks between false alarms, on average, when the rule has no edge either way."""
    rng, level, first = np.random.default_rng(seed), np.zeros(runs), np.full(runs, longest)
    for week in range(longest):
        level = np.maximum(0, level - rng.normal(size=runs) - SLACK)
        first = np.where((first == longest) & (level >= line), week + 1, first)
    return float(first.mean())
