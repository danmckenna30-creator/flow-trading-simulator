"""A guess at a future's price between Yahoo's hourly updates: the last real price, moved by what a matching fund has done since.

It's only for looking at. Orders, profit and exits never use it.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

FUNDS = {"GC=F": "GLD", "SI=F": "SLV", "PL=F": "PPLT", "HG=F": "CPER", "CL=F": "USO", "BZ=F": "BNO", "NG=F": "UNG", "ZN=F": "IEF", "ZB=F": "TLT", "ES=F": "SPY", "NQ=F": "QQQ",
         "RTY=F": "IWM"}
BAR = pd.Timedelta(minutes=5)
CLOSE, ENOUGH = 0.9, 100       # how much of the future's moves the fund has to explain lately, and over how many past stretches


def guess(future: pd.Series, fund: pd.Series, now: pd.Timestamp) -> dict | None:
    """Both are five-minute closing prices by UTC start time. None if there's nothing worth guessing.

    within is how far out the same guess was 4 times in 5, over the last two weeks, in %.
    """
    future, fund = future[future.index <= now], fund[fund.index <= now]
    if len(future) < ENOUGH or len(fund) < ENOUGH:
        return None
    last, newest = future.index[-1], fund.index[-1]
    if newest - last < 2 * BAR or now - newest > pd.Timedelta(minutes=30) or last not in fund.index or newest - last > pd.Timedelta(hours=2):
        return None                                # up to date already, the fund is shut, or it wasn't trading at the last real price
    x = pd.concat([np.log(future).rename("future"), np.log(fund).rename("fund")], axis=1, join="inner").dropna()
    later = x.reindex(x.index + (newest - last)).set_axis(x.index)
    moved = (later - x).dropna()
    if len(moved) < ENOUGH or moved["fund"].std() == 0 or moved["future"].std() == 0:
        return None
    missed = (moved["future"] - moved["fund"]).abs()
    if 1 - (missed ** 2).sum() / (moved["future"] ** 2).sum() < CLOSE:
        return None
    change = float(fund.iloc[-1] / fund[last] - 1)
    return {"price": float(future.iloc[-1]) * (1 + change), "real": float(future.iloc[-1]), "change": change * 100, "since": last + BAR, "at": newest + BAR,
            "within": float(missed.quantile(.8)) * 100}
