"""Step 2. The filter that turns noisy yields into buy or sell.

Today's yield minus the yield 100 days ago is the sum of the last 100 daily moves. Divide by
100 and it is their average. Averaging is a low-pass filter: the day-to-day noise mostly
cancels and the slow drift is left.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

LOOKBACK = 100      # days. Chosen before seeing any results. See NOTES.md


def drift(yields: pd.Series, lookback: int = LOOKBACK) -> pd.Series:
    """The filtered signal: the average daily move in bp. Uses nothing after that day."""
    return (yields - yields.shift(lookback)) * 100 / lookback


def decide(yields: pd.Series, lookback: int = LOOKBACK) -> pd.Series:
    """+1 to buy gilts when yields have been falling, -1 to sell when they have been rising.

    If the yield is exactly where it was, keep the last decision.
    """
    direction = -np.sign(drift(yields, lookback).round(9)).dropna()
    return direction.replace(0, np.nan).ffill().dropna().rename("decision")


def switches(decision: pd.Series) -> int:
    return int((decision.diff().abs() > 0).sum())


def signal_to_noise(yields: pd.Series, lookback: int = LOOKBACK) -> float:
    """How big the average drift is next to what pure noise would leave behind.

    If yields were a coin toss with no trend at all, this would come out at about 1.
    """
    moves = yields.diff().dropna() * 100
    left_by_noise = moves.std() / np.sqrt(lookback)
    return float(np.sqrt((drift(yields, lookback).dropna() ** 2).mean()) / left_by_noise)


def range_from_noise(yields: pd.Series, lookback: int = LOOKBACK, runs: int = 400, seed: int = 1) -> tuple[float, float]:
    """The same score for yields that are coin tosses: nine runs in ten land in this range."""
    rng, scores = np.random.default_rng(seed), []
    for _ in range(runs):
        fake = pd.Series(np.cumsum(rng.standard_normal(len(yields))) / 100)
        scores.append(signal_to_noise(fake, lookback))
    return tuple(np.percentile(scores, [5, 95]))
