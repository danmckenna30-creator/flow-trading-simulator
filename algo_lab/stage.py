"""Where a move has got to: how wild it is, whether it was steady or jumpy, and one word that pulls the checks together.

Nothing here opens, closes or sizes a trade. Rules are in NOTES.md, section 11.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import simple

WILD = 1.5             # times the last year's volatility
JUMP = 3.0             # normal days
FEWEST = 60            # moves needed before we know what a normal day is
STEADY, JUMPY = "Steady", "Jumpy"
MOSTLY = 0.5           # of the year's move coming from jumps makes it jumpy
OLD, NEW = simple.LOOKBACK, simple.MONTH       # trading days: a signal older than this is late, and up to this is recent
OVER, TURNING, LATE, EARLY, RIDING = "Over", "Turning", "Late", "Early", "Riding it"
CAREFUL, STAY_OUT = "Careful", "Not right now"


def wildness(price: pd.Series) -> float:
    """The last month's volatility as a multiple of the last year's."""
    r = np.log(price).diff()
    return float(r.tail(simple.MONTH).std() / r.tail(simple.LOOKBACK).std())


def warning(times: float, side: float, pace: float) -> str | None:
    """pace is the average move a month over the last three months. None if it isn't wild, or there's no signal to be careful with."""
    if not side or not times >= WILD:
        return None
    return CAREFUL if round(side * pace, 6) > 0 else STAY_OUT


def jumps(moves: pd.Series) -> pd.Series:
    """Which days were far bigger than usual. Usual comes from the days before, so a jump can't hide itself."""
    return moves.abs() > JUMP * moves.rolling(simple.LOOKBACK, min_periods=FEWEST).std().shift(1)


def shape(price: pd.Series, side: float) -> dict | None:
    """How much of the last year's move came on jumps. None if there's no signal or the year is against it."""
    r = np.log(price).diff()
    year, big = r.tail(simple.LOOKBACK), jumps(r).tail(simple.LOOKBACK)
    total = side * float(year.sum())
    if not side or not total > 1e-6:
        return None
    share = side * float(year[big].sum()) / total
    return {"word": JUMPY if share >= MOSTLY else STEADY, "share": share, "days": int(big.sum())}


def stage(reading: dict, shape: dict | None, news: dict | None) -> tuple[str, str]:
    """One word for where the move is, and why. news is from speed.clock, and None when there isn't one."""
    health = reading["health"]
    if health in (simple.GONE, simple.FLIPPED):
        return OVER, "The last year has gone against this signal, so the move behind it has finished."
    if health == simple.OUT:
        return TURNING, "It's run out of steam over the last three months. Some moves are only resting, but this is when to look hard at getting out."
    if reading["age"] > OLD:
        return LATE, "The signal is over a year old, and momentum tends to fade after about that long."
    jumpy = shape is not None and shape["word"] == JUMPY
    if jumpy and (news is None or news["done"]):
        return LATE, "Most of the move came on a few big days" + (", and news like that is usually in the price by now." if news else ", so most of it may already be over.")
    if reading["age"] <= NEW and health == simple.BUILDING and not jumpy:
        return EARLY, "The signal is new, and it got here steadily and is speeding up. Lots of new signals still fizzle out."
    return RIDING, "It's still moving the right way, but it isn't new." if reading["age"] > NEW else "It's moving the right way, but it isn't both steady and speeding up."
