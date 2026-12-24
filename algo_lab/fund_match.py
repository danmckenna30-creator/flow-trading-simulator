"""Levels, step 1: how much money follows each type of trend fund?

Work out what each type should have held each week, compare it with what big money managers
really held in seven futures markets, and find the mix that matches best. Nothing here looks
at profit.
"""
from __future__ import annotations

from itertools import combinations

import numpy as np
import pandas as pd

LOOKBACKS = [20, 50, 100, 200, 250]        # days. Chosen before running it. See NOTES.md
FIT_END = pd.Timestamp("2018-12-31")


def sides(prices: pd.Series, lookbacks=LOOKBACKS) -> pd.DataFrame:
    """What each type of fund holds at each close: +1 long, -1 short, 0 if the price is exactly level."""
    prices = prices.dropna()
    return pd.DataFrame({n: np.sign(prices - prices.shift(n)) for n in lookbacks}).dropna()


def _centred(table: pd.DataFrame, sample: pd.DataFrame) -> tuple[pd.DataFrame, pd.Series]:
    """Put every market on the same scale, using only the sample to measure the scale."""
    by = sample.groupby("market")
    markets, middle = table["market"], by[["held", *LOOKBACKS]].mean()
    x = table[LOOKBACKS] - middle[LOOKBACKS].reindex(markets).to_numpy()
    held = (table["held"] - middle["held"].reindex(markets).to_numpy()) / by["held"].std().reindex(markets).to_numpy()
    return x, held


def find_mix(table: pd.DataFrame) -> pd.Series:
    """The share of money in each type that best matches real positions. None can be negative.

    Least squares on every combination of types, keeping the best one with no negative shares.
    """
    x, held = _centred(table, table)
    best, shares = np.inf, np.zeros(len(LOOKBACKS))
    for size in range(1, len(LOOKBACKS) + 1):
        for chosen in combinations(range(len(LOOKBACKS)), size):
            a = x.to_numpy()[:, chosen]
            w = np.linalg.lstsq(a, held.to_numpy(), rcond=None)[0]
            miss = ((held.to_numpy() - a @ w) ** 2).sum()
            if (w >= 0).all() and miss < best:
                best, shares = miss, np.zeros(len(LOOKBACKS))
                shares[list(chosen)] = w
    return pd.Series(shares / shares.sum(), index=LOOKBACKS, name="share")


def match(table: pd.DataFrame, mix: pd.Series) -> pd.Series:
    """How closely the mix tracks real positions in each market. 1 is perfect, 0 is no link."""
    guess = table[LOOKBACKS] @ mix
    return pd.Series({m: guess[g.index].corr(g["held"]) for m, g in table.groupby("market")})


def placebo(table: pd.DataFrame, mix: pd.Series, runs: int = 1000, seed: int = 1) -> np.ndarray:
    """The average match when the signals come from the wrong years, at least one year out."""
    rng, scores = np.random.default_rng(seed), []
    guess = table[LOOKBACKS] @ mix
    groups = [(guess[g.index].to_numpy(), g["held"].to_numpy()) for _, g in table.groupby("market")]
    for _ in range(runs):
        scores.append(np.mean([np.corrcoef(np.roll(a, rng.integers(52, len(a) - 52)), b)[0, 1] for a, b in groups]))
    return np.array(scores)


def holdings(table: pd.DataFrame, mix: pd.Series) -> pd.Series:
    """Our guess at what funds held, on the same scale as the real thing. Scale set on the years the mix was found on."""
    guess, early, out = table[LOOKBACKS] @ mix, table["date"] <= FIT_END, []
    for _, rows in table.groupby("market"):
        g, seen = guess[rows.index], early[rows.index]
        slope, middle = np.polyfit(g[seen], rows["held"][seen], 1)
        out.append(middle + slope * g)
    return pd.concat(out).reindex(table.index)
