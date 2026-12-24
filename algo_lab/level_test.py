"""Levels, steps 2 and 3: when trend funds are forced to switch, does the price keep going?

Each day, add up the share of trend money that has to switch sides. Then see where the price
goes over the next few days, starting from that day's close. The day of the switch never
counts, because a price that crosses a level upwards has gone up by definition.

Fake levels, where no funds are waiting, show what would have happened anyway.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .fund_match import LOOKBACKS
from .periods import Locked

BUILD_END, MOCK_END = pd.Timestamp("2014-12-31"), pd.Timestamp("2019-12-31")
AHEAD = 5              # trading days
BIG = 0.30             # share of trend money
NOISE_DAYS = 60

SAME, WEIGHTED, BIG_ONLY = "All levels the same", "Weighted by money", "Big switches only"
WAYS = [SAME, WEIGHTED, BIG_ONLY]


def stretch(frame, name: str, unlock: bool = False):
    if name == "build":
        return frame[frame.index <= BUILD_END]
    if name == "mock":
        return frame[(frame.index > BUILD_END) & (frame.index <= MOCK_END)]
    if name == "fresh":        # for markets not looked at before: every year that isn't locked
        return frame[frame.index <= MOCK_END]
    if name == "final" and unlock:
        return frame[frame.index > MOCK_END]
    raise Locked("2020 onwards stays locked until there is something worth testing.")


def usual_move(price: pd.Series) -> pd.Series:
    """The market's normal daily move, using only the days before."""
    return price.pct_change().rolling(NOISE_DAYS).std().shift(1)


def switches(price: pd.Series, offset: float = 0.0) -> pd.DataFrame:
    """Which types switch each day: +1 forced to buy, -1 forced to sell, 0 no change.

    offset moves every level by that many normal days' moves, which makes fake ones.
    """
    shift = 1 + offset * usual_move(price).fillna(0)
    side = pd.DataFrame({n: np.sign(price - price.shift(n) * shift).where(price.shift(n).notna()) for n in LOOKBACKS})
    side = side.replace(0, np.nan).ffill()
    return (side.diff() / 2).iloc[max(LOOKBACKS) + 1:]


def days_that_matter(price: pd.Series, mix: pd.Series, offset: float = 0.0, ahead: int = AHEAD) -> pd.DataFrame:
    """One row per day: money forced to switch, how many types switched, and what the price did next."""
    s = switches(price, offset)
    percent = (price.shift(-ahead) / price - 1) * 100
    return pd.DataFrame({"money": s @ mix, "ups": (s > 0).sum(axis=1), "downs": (s < 0).sum(axis=1),
                         "after": percent / 100 / usual_move(price), "percent": percent}).dropna()


def kept_going(days: pd.DataFrame, measure: str = "after") -> dict[str, float]:
    """How far the price went the funds' way: "after" is in normal days' moves, "percent" in %."""
    count, money, after = days["ups"] - days["downs"], days["money"], days[measure]
    big = money.abs() >= BIG
    return {SAME: float((count * after).sum() / max((days["ups"] + days["downs"]).sum(), 1)),
            WEIGHTED: float((money * after).sum() / max(money.abs().sum(), 1e-12)),
            BIG_ONLY: float((np.sign(money[big]) * after[big]).mean()) if big.any() else 0.0}


def chance_of_nothing(days: pd.DataFrame, runs: int = 5000, seed: int = 1) -> float:
    """How likely it is that big switches really do nothing, or push the wrong way.

    Resamples whole calendar months, because days close together, and markets on the same day,
    are not separate pieces of evidence. `days` is indexed by date.
    """
    big = days[days["money"].abs() >= BIG]
    went = (np.sign(big["money"]) * big["after"]).groupby(big.index.to_period("M")).agg(["sum", "count"]).to_numpy()
    pick = np.random.default_rng(seed).integers(len(went), size=(runs, len(went)))
    total = went[pick].sum(axis=1)
    return float((total[:, 0] / total[:, 1] <= 0).mean())


def run(prices: dict[str, pd.Series], mix: pd.Series, name: str, unlock: bool = False, fakes: int = 500, seed: int = 1,
        ahead: int = AHEAD) -> dict:
    """The real levels against many sets of fake ones, over one stretch of years, all markets together."""
    def score(offsets):
        parts = [stretch(days_that_matter(p, mix, o, ahead), name, unlock) for p, o in zip(prices.values(), offsets)]
        # Leave out days whose result would only be known after the stretch has ended.
        return pd.concat([d.iloc[:-ahead] for d in parts])

    rng, n = np.random.default_rng(seed), len(prices)
    real = score([0.0] * n)
    fake = [kept_going(score(rng.uniform(2, 8, n) * rng.choice([-1, 1], n))) for _ in range(fakes)]
    out = {"switch_days": int((real["money"] != 0).sum()), "big_days": int((real["money"].abs() >= BIG).sum()),
           "chance_of_nothing": chance_of_nothing(real), "ways": {}}
    percent = kept_going(real, "percent")
    for way, value in kept_going(real).items():
        others = np.array([f[way] for f in fake])
        out["ways"][way] = {"real": value, "fake_low": float(np.percentile(others, 5)), "fake_middle": float(np.median(others)),
                            "fake_high": float(np.percentile(others, 95)), "beats": float((value > others).mean()),
                            "percent": percent[way]}
    return out
