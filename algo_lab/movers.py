"""The simple momentum rule on about 1,200 companies, once a day, for the trading account's Equities section.

Every setting on the signal slider is worked out in advance, so the page only has to look up the one that's locked in.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import simple, stage

ENOUGH_DAYS = 600
OLD = 7                # days behind the rest before a price counts as stale
GLITCH = 5.0           # a day this many times up or down is far more likely to be a bad price than a real one
CALM = 0.01            # a normal month this small usually means it's being bought out and the price is stuck at the offer
WEEK = 5
SPIKE, UNUSUAL = 0.10, 6        # a day this big, and this many times a normal one, that the next day undoes


def tidy(price: pd.Series) -> pd.Series:
    """Without closes that jumped and came straight back the next day.

    Yahoo sometimes has one wrong close. On 21 December 2026 more than twenty London investment trusts were 20% to 55% too high for a day, which gave
    fake signals. A real spike that goes in a day gets dropped too, which does no harm. The newest close can't be checked until there's another.
    """
    price = price[price > 0].dropna()
    r = np.log(price).diff()
    back, usual = r.shift(-1), r.rolling(simple.NOISE_DAYS).std().shift(1)
    return price[~((r.abs() > SPIKE) & (r.abs() > UNUSUAL * usual) & ((r + back).abs() < .25 * r.abs()))]


def scan(price: pd.Series) -> dict | None:
    """One company's reading at its latest close, under every signal line. None if its prices can't be used."""
    price = tidy(price)
    if len(price) < ENOUGH_DAYS:
        return None
    jump = (price / price.shift(1)).tail(simple.LOOKBACK + simple.NOISE_DAYS)
    month = float(simple.normal_month(price)[-1])
    if jump.max() > GLITCH or jump.min() < 1 / GLITCH or not month >= CALM:
        return None
    s = simple.strength(price)
    year, runs = simple.momentum(price), []
    first = int(np.argmax(s.notna().to_numpy()))
    quick, usual = simple.paces(price.to_numpy(), year.to_numpy())
    for line in simple.LINES:
        call = pd.Series(np.where(s >= line, 1, np.where(s <= -line, -1, 0)), price.index).replace(0, np.nan).ffill().fillna(0)
        changed = np.flatnonzero(np.diff(call.to_numpy(), prepend=0.0))
        began = str(price.index[changed[-1]].date()) if len(changed) else None
        now = [int(call.iloc[-1]), f"<{began}" if began and changed[-1] == first else began]        # already past the line when its prices start
        if runs and runs[-1][1:] == now:
            runs[-1][0] += 1
        else:
            runs.append([1, *now])
    way = 1 if year.iloc[-1] > 0 else -1                          # a signal the other way has the year against it, so it has no shape
    shape = stage.shape(price, way)
    return {"month": round(month * 100, 2), "wild": round(stage.wildness(price), 2), "shape": [way, shape["word"], round(shape["share"], 2), shape["days"]] if shape else None,
            "year": round(float(year.iloc[-1]), 1), "week": round(float(price.iloc[-1] / price.iloc[-1 - WEEK] - 1) * 100, 1), "strength": round(float(s.iloc[-1]), 2),
            "pace": round(float(quick[-1]), 2), "usual": round(float(usual[-1]), 2), "day": str(price.index[-1].date()), "calls": runs}


def call(row: dict, line: float) -> tuple[int, str | None]:
    """Which side the rule is on at this line, and since when. A date starting with < means before then. calls is a list of (how many lines in a row, side, since)."""
    k = simple.LINES.index(line)
    for many, side, since in row["calls"]:
        if k < many:
            return side, since
        k -= many
    raise ValueError(line)


def shape(row: dict, side: float) -> str | None:
    """Steady or Jumpy, if the last year went this side's way. None on a list saved before this was added."""
    got = row.get("shape")
    return got[1] if got and got[0] == side else None


def fresh(rows: dict[str, dict]) -> dict[str, dict]:
    """Without any whose prices stopped some time before everyone else's."""
    newest = max(pd.Timestamp(r["day"]) for r in rows.values())
    return {t: r for t, r in rows.items() if (newest - pd.Timestamp(r["day"])).days <= OLD}


def picked(rows: dict[str, dict], line: float, cut: float, side: int, newest: bool = False) -> list[dict]:
    """Everything the rule is in on one side: the biggest moves over a year first, or the newest signals first."""
    out = []
    for ticker, r in rows.items():
        way, since = call(r, line)
        if way == side:
            out.append(r | {"ticker": ticker, "side": way, "since": since, "steam": simple.reading(way * r["pace"], way * r["usual"], cut)})
    biggest = lambda r: -side * r["year"]
    out.sort(key=biggest)
    return sorted(out, key=lambda r: r["since"].lstrip("<"), reverse=True) if newest else out
