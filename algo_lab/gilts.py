"""Step 1. What holding a 10-year gilt made each day, in % of the amount held.

Three parts:

price     the yield moved, so the bond is worth more or less
interest  what the gilt pays for the days you held it, and what it gains by getting a
          little shorter each day on a sloping curve
funding   the cost of borrowing the money to buy it, at SONIA

Selling is the same with the signs flipped, which is how a futures position works too.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

YEARS = 10


def bond_price(yield_pct, coupon_pct, years: float = YEARS):
    """Price per 100 of a bond paying twice a year."""
    y, n = np.asarray(yield_pct, float) / 200, 2 * years
    discount = (1 + y) ** -n
    annuity = np.where(np.abs(y) < 1e-9, n, (1 - discount) / np.where(np.abs(y) < 1e-9, 1, y))
    return np.asarray(coupon_pct, float) / 2 * annuity + 100 * discount


def value_of_a_bp(yield_pct: pd.Series) -> pd.Series:
    """How much the price moves, in %, when the yield moves 1bp."""
    up, down = bond_price(yield_pct + 0.005, yield_pct), bond_price(yield_pct - 0.005, yield_pct)
    return pd.Series(down - up, yield_pct.index)


def daily_profit(gilts: pd.DataFrame, sonia: pd.Series) -> pd.DataFrame:
    """Each row is the profit from the previous close to that day's close."""
    y = gilts["10Y"]
    before, days = y.shift(1), y.index.to_series().diff().dt.days
    price = pd.Series(bond_price(y, before) - 100, y.index)

    # A bond bought at par yesterday is slightly under 10 years today. On an upward
    # sloping curve that means a slightly lower yield, and a slightly higher price.
    slope = (gilts["10Y"] - gilts["5Y"]).shift(1) / 5
    per_point = (bond_price(before - 0.5, before) - bond_price(before + 0.5, before))
    interest = (before + slope * per_point) * days / 365

    overnight = sonia.reindex(sonia.index.union(y.index)).ffill().reindex(y.index).shift(1)
    funding = -overnight * days / 365
    out = pd.DataFrame({"price": price, "interest": interest, "funding": funding}).iloc[1:]
    out["total"] = out.sum(axis=1)
    return out
