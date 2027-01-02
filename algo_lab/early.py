"""Getting into momentum trades earlier, with the safety limit and a check for wild markets.

The rules are in NOTES.md, section 15, and were written before any of this was run. Sizes, costs and the limit are limit.py's.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import limit, simple, steady

WILD = 1.5             # times the last year's volatility
WAYS = {"Old rule": (252, .5), "Lower line": (252, .25), "No line": (252, 0.0), "Six months": (126, .5), "Three months": (63, .5), "One month": (21, .5)}
VERSIONS = {name + (", wait if wild" if calm else ""): (look, line, calm) for calm in (False, True) for name, (look, line) in WAYS.items()}
SPLIT = 2015
LEAST = 0.3            # the Sharpe ratio it needs from SPLIT on


def wild(price: pd.Series) -> np.ndarray:
    """Whether the last month is much more volatile than the last year, at each close."""
    r = np.log(price).diff()
    return (r.rolling(simple.MONTH).std() >= WILD * r.rolling(simple.LOOKBACK).std()).to_numpy()


def side(price: pd.Series, lookback: int, line: float, calm: bool) -> np.ndarray:
    """+1, -1 or 0 at each close, using nothing after it. Every version starts after 252 days of moves."""
    s = simple.strength(price, lookback)
    s.iloc[:simple.LOOKBACK] = np.nan
    want = simple.hold(s, line).to_numpy()
    if not calm:
        return want
    out, stormy, now = np.zeros(len(want)), wild(price), 0.0
    for i, w in enumerate(want):
        if w != now:
            now = 0.0 if stormy[i] else w
        out[i] = now
    return out


def by_month(price: pd.Series, rows: np.ndarray, months: pd.PeriodIndex, most: float | None = limit.MOST, hold: float = limit.CHEAP, cost: float = simple.COST) -> np.ndarray:
    """Pounds a month for lots of sides at once, one in each row. The same money as limit.trades, worked out a day at a time."""
    p, usual, n = price.to_numpy(), simple.normal_month(price), len(price)
    gone = np.diff(price.index.to_numpy()) / np.timedelta64(365, "D")
    look = np.zeros(n, bool)
    look[steady.month_ends(price.index)] = most is not None
    where, want = months.get_indexer(price.index.to_period("M")), np.asarray(rows, float).T
    units, out = np.zeros(want.shape[1]), np.zeros((len(months), want.shape[1]))
    for i in range(1, n):
        seen = i - 1
        made = units * (p[i] - p[seen]) - hold * gone[seen] * p[seen] * np.abs(units)
        turned = want[seen] != (want[seen - 1] if seen else 0.0)
        if i == n - 1:
            made -= cost * p[i] * np.abs(units)
            units = np.zeros_like(units)
        else:
            if turned.any():
                fresh = want[seen] * (simple.WORTH / usual[seen] / p[i] if usual[seen] > 0 else 0.0)
                made -= np.where(turned, cost * p[i] * (np.abs(units) + np.abs(fresh)), 0.0)
                units = np.where(turned, fresh, units)
            if look[seen]:
                big = ~turned & (np.abs(units) * p[seen] * usual[seen] > most * simple.WORTH)
                if big.any():
                    small = np.where(big, np.sign(units) * most * simple.WORTH / usual[seen] / p[i], units)
                    made -= cost * p[i] * np.abs(units - small)
                    units = small
        if where[i] >= 0:
            out[where[i]] += made
    return out.T


def every(prices: dict[str, pd.Series], months: pd.PeriodIndex, **how) -> dict[str, pd.DataFrame]:
    """Each version's pounds a month, one column for each market."""
    return {v: pd.DataFrame({m: by_month(p, side(p, *rule)[None], months, **how)[0] for m, p in prices.items()}, months) for v, rule in VERSIONS.items()}


def random_bests(prices: dict[str, pd.Series], months: pd.PeriodIndex, sets: int = 1000, seed: int = 1, **how) -> np.ndarray:
    """Each version's Sharpe ratio in each random set. In a set, all of a market's versions move by the same number of days."""
    rng, total = np.random.default_rng(seed), np.zeros((len(VERSIONS), sets, len(months)))
    for p in prices.values():
        shifts = simple.fair_shifts(len(p) - simple.LOOKBACK, rng, sets)
        for k, rule in enumerate(VERSIONS.values()):
            total[k] += by_month(p, steady.moved(side(p, *rule), simple.LOOKBACK, shifts), months, **how)
    return steady.sharpe(total)


def luck(monthly: pd.DataFrame, winner: str, draws: int = 10_000, seed: int = 1) -> float:
    """The chance the best of all the versions looks this good with nothing there. Whole quarters, every version together."""
    q = monthly.groupby(monthly.index.asfreq("Q")).sum().to_numpy()
    pick = np.random.default_rng(seed).integers(len(q), size=(draws, len(q)))
    best = steady.ratio((q - q.mean(axis=0))[pick], 1).max(axis=1)
    return float((best >= steady.ratio(q, 0)[list(monthly).index(winner)]).mean())


def halves(monthly: pd.Series) -> dict:
    """The same figures for the years before 2015 and the years since."""
    return {name: {"total": float(x.sum()), "sharpe": float(steady.sharpe(x.to_numpy())), "fall": limit.fall(x)}
            for name, x in (("all", monthly), ("before", monthly[monthly.index.year < SPLIT]), ("since", monthly[monthly.index.year >= SPLIT]))}


def joined(early: pd.Series, late: pd.Series) -> pd.Series:
    """One market's two stored pieces, with the later one scaled to carry on from where the first stops."""
    shared = early.index.intersection(late.index)[-1]
    after = late[late.index > shared]
    return pd.concat([early[:shared], after * early[shared] / late[shared]])


def run(prices: dict[str, pd.Series], sets: int = 1000, draws: int = 10_000, seed: int = 1) -> dict:
    months = limit.months(prices)
    monthly = pd.DataFrame({v: x.sum(axis=1) for v, x in every(prices, months).items()})
    found = {v: halves(monthly[v]) for v in monthly}
    best = max(found, key=lambda v: found[v]["all"]["sharpe"])
    random = random_bests(prices, months, sets, seed)
    for k, v in enumerate(VERSIONS):
        found[v]["beats_alone"] = float((random[k] < found[v]["all"]["sharpe"]).mean())
    out = {"versions": found, "winner": best, "beats": float((random.max(axis=0) < found[best]["all"]["sharpe"]).mean()), "random_best": float(np.median(random.max(axis=0))),
           "luck": luck(monthly, best, draws, seed), "years": len(months) / 12, "count": len(prices)}
    return out | {"passed": passed(out)}


def passed(r: dict) -> bool:
    best = r["versions"][r["winner"]]
    return bool(best["before"]["total"] > 0 and best["since"]["sharpe"] >= LEAST and r["beats"] >= .95 and r["luck"] < .05)
