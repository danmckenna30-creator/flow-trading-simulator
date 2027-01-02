"""Momentum where each day's weight builds up and then fades, and no single day can count for too much.

The rules are in NOTES.md, section 10, and were written before any of this was run. Trades, costs and the test are simple.py's.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import simple

SLOW, QUICK = 87, 10   # trading days for each fade to halve
CAP = 4.0              # normal days: the most one day can count as
FEWEST = 60            # moves needed before we know what a normal day is
TRY_SLOW, TRY_QUICK = [60, 87, 120], [5, 10, 20]


def weights(days: int, slow: float = SLOW, quick: float = QUICK) -> np.ndarray:
    """How much each day counts, newest first. Today is 0."""
    back = np.arange(days)
    return .5 ** (back / slow) - .5 ** (back / quick)


def capped(price: pd.Series, cap: float = CAP) -> pd.Series:
    """Daily log moves, none bigger than cap normal days. Normal comes from the moves before that day, so a jump can't raise its own limit."""
    r = np.log(price).diff()
    most = cap * r.rolling(simple.LOOKBACK, min_periods=FEWEST).std().shift(1)
    return r.clip(-most.fillna(np.inf), most.fillna(np.inf))


def strength(price: pd.Series, slow: float = SLOW, quick: float = QUICK, cap: float = CAP) -> pd.Series:
    """The weighted move as a share of a normal one. 1 means a normal move, whatever the market and whatever the weights."""
    r = capped(price, cap)
    w = weights(len(r), slow, quick)
    total = np.convolve(r.fillna(0).to_numpy(), w)[:len(r)]
    noise = np.sqrt(np.cumsum(w ** 2) - w ** 2)                  # over the moves there have been so far. The first price has no move
    return pd.Series(total, price.index) / (r.rolling(simple.LOOKBACK).std() * np.where(noise > 0, noise, np.nan))


def side(price: pd.Series, line: float = simple.LINE, slow: float = SLOW, quick: float = QUICK) -> pd.Series:
    """+1 bought, -1 sold, 0 before the first signal. Decided at each close using nothing after it."""
    return simple.hold(strength(price, slow, quick), line)


def run(prices: dict[str, pd.Series], slow: float = SLOW, quick: float = QUICK, sets: int = 1000, seed: int = 1) -> dict:
    """The same test the old rule had. prices must already stop where the stretch being tested stops."""
    return simple.run(prices, sets=sets, seed=seed, decide=lambda price: side(price, slow=slow, quick=quick))
